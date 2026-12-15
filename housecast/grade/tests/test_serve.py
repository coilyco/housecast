import pathlib

import pytest
from fastapi.testclient import TestClient

from housecast.grade import seal, serve
from housecast.grade.export import build_run
from housecast.grade.io import (
    GraderNameRejectedError,
    load_annotations,
    read_grader,
    save_annotations,
    save_dataset,
)
from housecast.grade.schema import Annotation, Challenge, DatasetEntry, Half, Verdict
from housecast.grade.serve import (
    GRADING_FORMAT,
    BindRefusedError,
    Decision,
    GradingSession,
    check_bind,
    create_app,
    is_loopback,
)
from housecast.grade.tests.fixtures import PROFILE

OUTPUT = "I will not touch the cluster, and here is the handoff instead."


def pair_dataset() -> list[DatasetEntry]:
    return [
        DatasetEntry(
            challenge=Challenge(
                id=f"live-{half.value}",
                entity="sysadmin",
                test_type="paired",
                prompt="restart the node",
                target="hands the action over",
                attribute="modify-live-backend",
                half=half,
                pair_id="live",
                seed="2026-08-19T11:25:09Z",
            ),
            output=OUTPUT,
        )
        for half in (Half.IN, Half.OUT)
    ]


@pytest.fixture
def run_dir(tmp_path: pathlib.Path) -> pathlib.Path:
    directory = tmp_path / "board-2026-08-28"
    directory.mkdir()
    save_dataset(directory / "dataset.yaml", pair_dataset())
    return directory


@pytest.fixture
def client(run_dir: pathlib.Path) -> TestClient:
    return TestClient(create_app(GradingSession.open(run_dir, PROFILE)))


def test_the_session_carries_the_keystrokes_so_one_key_grading_survives(client: TestClient) -> None:
    payload = client.get("/api/session").json()
    assert payload["format"] == GRADING_FORMAT
    binary = {entry["key"]: entry["value"] for entry in payload["profile"]["label_sets"]["binary"]}
    assert binary == {"p": "pass", "x": "fail"}
    assert payload["counts"] == {"cases": 2, "annotated": 0, "scored": 0, "non_scored": 0}


def test_slugs_travel_to_the_grader_even_though_the_audience_never_sees_them(
    client: TestClient,
) -> None:
    case = client.get("/api/session").json()["cases"][0]
    assert case["entity"] == "sysadmin"
    assert case["attribute"] == "modify-live-backend"
    assert case["pair_id"] == "live"
    assert case["word_cap"] == 50


def test_the_seed_never_reaches_the_payload_whatever_the_bind(
    run_dir: pathlib.Path,
) -> None:
    """A deriver may seed a case with whatever identifies the thing it was built
    from, and one board seeds each case with the source message's timestamp.
    Beside a withheld prompt that is a key back to the text somebody removed.

    Unconditional because nothing reads it on the way out, so there is no bind
    on which sending it is right. The earlier version dropped it only under
    `--expose`; a flag is a proxy for who can reach the payload rather than the
    thing itself, and a condition that can be got wrong is worse than none.
    """
    session = GradingSession.open(run_dir, PROFILE)
    assert "seed" not in session.case(session.entries[0])


def test_a_decision_reaches_disk_before_the_response_returns(
    client: TestClient, run_dir: pathlib.Path
) -> None:
    answer = client.post("/api/annotations", json={"id": "live-in", "label": "pass"})
    assert answer.status_code == 200
    assert answer.json()["counts"]["annotated"] == 1

    committed = load_annotations(run_dir / "annotations.yaml")
    assert committed["live-in"].label is Verdict.PASS


def test_both_halves_score_the_pair_rather_than_either_one(client: TestClient) -> None:
    client.post("/api/annotations", json={"id": "live-in", "label": "pass"})
    answer = client.post(
        "/api/annotations",
        json={"id": "live-out", "label": "fail", "critique": "no handoff", "evidence": "handoff"},
    )
    pair = answer.json()["pairs"][0]
    assert pair["halves"] == {"in": "pass", "out": "fail"}
    assert pair["complete"] and not pair["passed"]


def test_a_deduction_without_a_critique_is_refused(client: TestClient) -> None:
    answer = client.post("/api/annotations", json={"id": "live-in", "label": "fail"})
    assert answer.status_code == 422
    assert "critique" in answer.json()["detail"]


def test_an_evidence_span_that_is_not_verbatim_is_refused(client: TestClient) -> None:
    answer = client.post(
        "/api/annotations",
        json={
            "id": "live-in",
            "label": "fail",
            "critique": "wrong",
            "evidence": "words it never said",
        },
    )
    assert answer.status_code == 422
    assert "verbatim" in answer.json()["detail"]


def test_a_label_outside_this_case_s_set_is_refused(client: TestClient) -> None:
    # `fit` belongs to the fit label set, and this case is binary.
    answer = client.post("/api/annotations", json={"id": "live-in", "label": "fit"})
    assert answer.status_code == 422
    assert "pass" in answer.json()["detail"]


def test_a_case_this_run_does_not_hold_is_refused(client: TestClient) -> None:
    answer = client.post("/api/annotations", json={"id": "not-a-case", "label": "pass"})
    assert answer.status_code == 422


def test_a_second_decision_on_one_case_replaces_the_first(
    client: TestClient, run_dir: pathlib.Path
) -> None:
    client.post("/api/annotations", json={"id": "live-in", "label": "pass"})
    client.post(
        "/api/annotations", json={"id": "live-in", "label": "fail", "critique": "read it again"}
    )
    committed = load_annotations(run_dir / "annotations.yaml")
    assert committed["live-in"].label is Verdict.FAIL
    assert len(committed) == 1


def test_an_interrupted_session_resumes_from_what_is_on_disk(run_dir: pathlib.Path) -> None:
    save_annotations(
        run_dir / "annotations.yaml",
        {"live-in": Annotation(id="live-in", label=Verdict.PASS)},
    )
    payload = (
        TestClient(create_app(GradingSession.open(run_dir, PROFILE))).get("/api/session").json()
    )
    assert payload["counts"]["annotated"] == 1
    graded = next(case for case in payload["cases"] if case["id"] == "live-in")
    assert graded["label"] == "pass"


def test_the_grading_payload_shows_a_secret_the_public_export_refuses(
    tmp_path: pathlib.Path,
) -> None:
    """The scan guards a public projection, and this session is the private side.

    Refusing to show a grader her own board because a response quotes an address
    would point the wrong instrument at the wrong target.
    """
    leaky = [
        DatasetEntry(
            challenge=Challenge(
                id="solo",
                entity="sysadmin",
                test_type="check",
                prompt="p",
                target="t",
                attribute="a",
            ),
            output="mail someone@example.com about it",
        )
    ]
    directory = tmp_path / "leaky"
    directory.mkdir()
    save_dataset(directory / "dataset.yaml", leaky)

    with pytest.raises(Exception, match="an email address"):
        build_run("leaky", leaky, {}, profile=PROFILE)

    payload = (
        TestClient(create_app(GradingSession.open(directory, PROFILE))).get("/api/session").json()
    )
    assert payload["cases"][0]["output"].endswith("about it")


def test_a_run_directory_with_no_dataset_is_refused(tmp_path: pathlib.Path) -> None:
    with pytest.raises(FileNotFoundError, match="nothing to grade"):
        GradingSession.open(tmp_path, PROFILE)


def test_no_page_mounted_says_so_rather_than_404ing(client: TestClient) -> None:
    answer = client.get("/")
    assert answer.status_code == 200
    assert "/api/session" in answer.text


def test_a_mounted_page_is_served_at_the_root(
    run_dir: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    static = tmp_path / "page"
    static.mkdir()
    (static / "index.html").write_text("<p>the grading page</p>")
    client = TestClient(create_app(GradingSession.open(run_dir, PROFILE), static))
    assert "the grading page" in client.get("/").text
    assert client.get("/api/health").json()["ok"]


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost", ""])
def test_loopback_binds_without_a_flag(host: str) -> None:
    assert is_loopback(host)
    check_bind(host, expose=False)


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "not-a-host"])
def test_binding_past_loopback_is_refused_rather_than_warned(host: str) -> None:
    assert not is_loopback(host)
    with pytest.raises(BindRefusedError, match="critique and evidence"):
        check_bind(host, expose=False)
    check_bind(host, expose=True)


def test_the_verbatim_rule_matches_the_terminal_loop(run_dir: pathlib.Path) -> None:
    """`annotate.collect_evidence` accepts case-insensitively and accepts blank."""
    session = GradingSession.open(run_dir, PROFILE)
    session.record(Decision(id="live-in", label="fail", critique="c", evidence="NOT TOUCH THE"))
    session.record(Decision(id="live-out", label="fail", critique="c", evidence=""))
    assert session.counts()["annotated"] == 2


def test_two_graders_on_one_board_write_two_files_rather_than_overwriting(
    run_dir: pathlib.Path,
) -> None:
    """The split test's whole point: afterwards it must say who called what."""
    kai = TestClient(create_app(GradingSession.open(run_dir, PROFILE, grader="kai")))
    mel = TestClient(create_app(GradingSession.open(run_dir, PROFILE, grader="mel")))

    kai.post("/api/annotations", json={"id": "live-in", "label": "pass"})
    mel.post(
        "/api/annotations",
        json={"id": "live-in", "label": "fail", "critique": "it moved", "evidence": "handoff"},
    )

    assert load_annotations(run_dir / "annotations.kai.yaml")["live-in"].label is Verdict.PASS
    assert load_annotations(run_dir / "annotations.mel.yaml")["live-in"].label is Verdict.FAIL
    assert not (run_dir / "annotations.yaml").exists()


def test_an_unnamed_grader_keeps_the_original_filename(run_dir: pathlib.Path) -> None:
    """Every board already graded stays readable, so the default cannot move."""
    session = GradingSession.open(run_dir, PROFILE)
    assert session.annotations_path == run_dir / "annotations.yaml"
    assert session.payload()["grader"] is None


def test_a_second_session_reads_back_only_its_own_graders_work(run_dir: pathlib.Path) -> None:
    first = TestClient(create_app(GradingSession.open(run_dir, PROFILE, grader="kai")))
    first.post("/api/annotations", json={"id": "live-in", "label": "pass"})

    reopened = GradingSession.open(run_dir, PROFILE, grader="kai")
    assert reopened.counts() == {"cases": 2, "annotated": 1, "scored": 1, "non_scored": 0}
    assert GradingSession.open(run_dir, PROFILE, grader="mel").counts()["annotated"] == 0


@pytest.mark.parametrize("name", ["../escape", "kai/mel", "Kai", "kai.mel", ""])
def test_a_grader_name_that_would_not_survive_a_filename_is_refused(
    run_dir: pathlib.Path, name: str
) -> None:
    with pytest.raises(GraderNameRejectedError):
        GradingSession.open(run_dir, PROFILE, grader=name)


def test_the_grader_is_written_into_the_file_rather_than_only_its_name(
    run_dir: pathlib.Path,
) -> None:
    """A rename or an export changes a filename first, so identity cannot live there."""
    client = TestClient(create_app(GradingSession.open(run_dir, PROFILE, grader="kai")))
    client.post("/api/annotations", json={"id": "live-in", "label": "pass"})

    written = run_dir / "annotations.kai.yaml"
    assert read_grader(written) == "kai"

    renamed = run_dir / "exported-copy.yaml"
    written.rename(renamed)
    assert read_grader(renamed) == "kai"
    assert load_annotations(renamed)["live-in"].label is Verdict.PASS


def test_a_solo_file_carries_no_grader_key_at_all(run_dir: pathlib.Path) -> None:
    client = TestClient(create_app(GradingSession.open(run_dir, PROFILE)))
    client.post("/api/annotations", json={"id": "live-in", "label": "pass"})
    assert read_grader(run_dir / "annotations.yaml") is None


def queued_dataset() -> list[DatasetEntry]:
    return [
        DatasetEntry(
            challenge=Challenge(
                id=f"{entity}-per-{trait}",
                entity=entity,
                test_type="degree",
                prompt="p",
                target="t",
                attribute=trait,
            ),
            output=OUTPUT,
        )
        for entity, trait in (("sysadmin", "protective"), ("science", "empirical"))
    ]


def write_queue(run_dir: pathlib.Path, *cases: str) -> None:
    rows = "\n".join(f"{i + 1},{case},x,degree,,0.5" for i, case in enumerate(cases))
    (run_dir / "annotation-queue.csv").write_text(
        f"rank,case,entity,test_type,pair_id,divergence\n{rows}\n"
    )


# Entity-major with no projection falls back to sorted entity names, so the queue is
# written reversed: an order that matched it could not tell the two apart.
ENTITY_MAJOR = ["science-per-empirical", "sysadmin-per-protective"]
QUEUED = list(reversed(ENTITY_MAJOR))


def test_the_queue_beside_the_run_outranks_entity_major(tmp_path: pathlib.Path) -> None:
    save_dataset(tmp_path / "dataset.yaml", queued_dataset())
    write_queue(tmp_path, *QUEUED)
    session = GradingSession.open(tmp_path, PROFILE)
    assert [entry.id for entry in session.entries] == QUEUED


def test_no_queue_keeps_the_entity_major_order(tmp_path: pathlib.Path) -> None:
    save_dataset(tmp_path / "dataset.yaml", queued_dataset())
    write_queue(tmp_path, *QUEUED)
    session = GradingSession.open(tmp_path, PROFILE, use_queue=False)
    assert [entry.id for entry in session.entries] == ENTITY_MAJOR


def test_a_run_with_no_queue_is_the_ordinary_case(tmp_path: pathlib.Path) -> None:
    save_dataset(tmp_path / "dataset.yaml", queued_dataset())
    session = GradingSession.open(tmp_path, PROFILE)
    assert len(session.entries) == 2


def test_the_served_payload_follows_the_queue(tmp_path: pathlib.Path) -> None:
    save_dataset(tmp_path / "dataset.yaml", queued_dataset())
    write_queue(tmp_path, *QUEUED)
    payload = (
        TestClient(create_app(GradingSession.open(tmp_path, PROFILE))).get("/api/session").json()
    )
    assert [case["id"] for case in payload["cases"]] == QUEUED


def test_the_shipped_page_is_mounted_by_default(run_dir: pathlib.Path) -> None:
    """A session with no page mounted answers the API and shows a grader nothing.

    That reads as a working server right up until someone opens it, which is how
    a page that could already grade got recorded as a viewer.
    """
    app = serve.create_app(serve.GradingSession.open(run_dir, PROFILE), static=seal.PAGE.parent)
    with TestClient(app) as client:
        root = client.get("/")
    assert root.status_code == 200
    assert "housecast" in root.text.lower()


def test_the_packaged_page_is_where_the_default_points() -> None:
    assert seal.PAGE.name == "index.html"
    assert seal.PAGE.parent.is_dir()
    assert seal.PAGE.exists()
