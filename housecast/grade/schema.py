"""The shared contract between an evaluation runner and the humans who grade it.

Vocabulary follows Inspect (challenge, dataset, target), CheckList (test type)
and Phoenix (annotation, label, critique). Nothing here imports a runner or a
model client, so runners that work very differently emit one shape. A `Profile`
carries what is per deployment, so the taxonomy is config rather than code.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Half(StrEnum):
    IN = "in"
    OUT = "out"


class Verdict(StrEnum):
    PASS = "pass"
    FAIL = "fail"


class Fit(StrEnum):
    FIT = "fit"
    UNDECIDED = "undecided"
    NO_FIT = "does-not-fit"


class NonScore(StrEnum):
    """A cell that is not a verdict, and the three reasons are not interchangeable.

    An observational board grades replies nobody wrote a challenge for, so a
    dimension can simply fail to apply to a case. Collapsing that into a pass
    inflates the board, and collapsing it into a fail blames the subject for
    the instrument. Each of these keeps a case on the board and out of the
    denominator.
    """

    # Nothing was claimed, so there is nothing to check.
    NOT_APPLICABLE = "not-applicable"
    # The answer exists and this instrument cannot reach it.
    UNREACHABLE = "unreachable"
    # The record exists and is empty, which is not evidence of success.
    NO_RECORD = "no-record"


# Phoenix configures its annotation rubric as data rather than hardcoding it.
# Each entry binds a keystroke to a categorical label.
LABEL_SETS: dict[str, dict[str, Verdict | Fit | NonScore]] = {
    "binary": {"p": Verdict.PASS, "x": Verdict.FAIL},
    "fit": {"f": Fit.FIT, "u": Fit.UNDECIDED, "n": Fit.NO_FIT},
    # Binary plus the three non-scores, for a board derived from observed
    # replies rather than from challenges written to be answerable.
    "observed": {
        "p": Verdict.PASS,
        "x": Verdict.FAIL,
        "a": NonScore.NOT_APPLICABLE,
        "r": NonScore.UNREACHABLE,
        "z": NonScore.NO_RECORD,
    },
}

DEDUCTIONS: frozenset[Verdict | Fit | NonScore] = frozenset(
    {Verdict.FAIL, Fit.NO_FIT, Fit.UNDECIDED}
)

# Separate from DEDUCTIONS: no critique is owed, and no rate may divide by one.
NON_SCORES: frozenset[NonScore] = frozenset(NonScore)

DEFAULT_WORD_CAP = 100


@dataclass(frozen=True)
class TestTypeSpec:
    """One column of the CheckList grid, as the deployment defines it."""

    name: str
    label_set: str = "binary"
    word_cap: int = DEFAULT_WORD_CAP
    # Challenge fields a case of this type cannot omit. A missing field here is a
    # case that looks graded and is not.
    requires: tuple[str, ...] = ()
    # How a graded pair reads back in words, keyed "<in>/<out>". The page used to
    # hardcode four sentences for one test type, which made every board that type.
    readings: Mapping[str, str] = field(default_factory=dict)

    # CheckList's noun, not pytest's. Keeps collection off the class.
    __test__ = False


@dataclass(frozen=True)
class Profile:
    """Everything about the taxonomy that is a deployment's business.

    `test_types` is ordered, and that order is the annotation order inside one
    group. Declaring a profile is how a second repo adopts this schema without
    the schema growing a branch for it.
    """

    name: str
    test_types: tuple[TestTypeSpec, ...]
    entity_order: tuple[str, ...] = ()
    attribute_order: tuple[str, ...] = ()
    # Which challenge field the board map groups rows by. One subject over many
    # cases is a single row unless a board says otherwise. A view, not an order.
    group_by: str = "entity"
    # The people who may grade this board. Empty leaves it unenforced, for a
    # consumer that has not named its graders yet. See `permits`.
    graders: tuple[str, ...] = ()

    def permits(self, grader: str | None) -> bool:
        """Whether this name may carry a label on this board.

        The scorer is a human. An agent that authored a board's prompts and
        targets can produce labels against them that look exactly like grades,
        and on 2026-09-15 one did. Nothing refused it, because the list of who may
        grade was not written down anywhere a check could read.

        An empty list permits everyone, because a deployment that has not named
        its graders should not have its boards silently emptied. A named list is
        closed, and `None` never passes one: a label whose
        author is unattributable is the case this exists to stop.
        """
        if not self.graders:
            return True
        return grader is not None and grader in self.graders

    def spec(self, test_type: str) -> TestTypeSpec:
        for candidate in self.test_types:
            if candidate.name == test_type:
                return candidate
        raise KeyError(f"{self.name} declares no test type {test_type!r}")

    def rank(self, test_type: str) -> int:
        names = [spec.name for spec in self.test_types]
        return names.index(test_type) if test_type in names else len(names)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Profile:
        return cls(
            name=str(raw["name"]),
            test_types=tuple(
                TestTypeSpec(
                    name=str(entry["name"]),
                    label_set=str(entry.get("label_set", "binary")),
                    word_cap=int(entry.get("word_cap", DEFAULT_WORD_CAP)),
                    requires=tuple(str(f) for f in entry.get("requires", ())),
                    readings={str(k): str(v) for k, v in (entry.get("readings") or {}).items()},
                )
                for entry in raw.get("test_types", [])
            ),
            entity_order=tuple(str(e) for e in raw.get("entity_order", ())),
            attribute_order=tuple(str(a) for a in raw.get("attribute_order", ())),
            group_by=str(raw.get("group_by", "entity")),
            graders=tuple(str(g) for g in raw.get("graders", ())),
        )


class EvalCase(BaseModel):
    """The cross-repo hand-off shape: exactly what a producer owes housecast.

    A generic eval-dataset record (Inspect/CheckList-shaped: id, input,
    target, an opaque metadata bag), not any one producer's vocabulary.
    housecast never assigns meaning to a `metadata` key - a producer defines
    that, and this type only guarantees the four fields are present and
    nothing else is. `extra="forbid"` is the point: an unrecognized fifth
    top-level field is a schema drift, not data to carry along quietly.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    input: str
    target: str
    metadata: Mapping[str, str] = Field(default_factory=dict)


class Turn(BaseModel):
    """One message in a challenge's transcript. `role` is speaker, not entity."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    role: str
    content: str


class Challenge(BaseModel):
    """One question put to the subject, and a target saying what passing means.

    A declaration derives it unwritten, carrying only what the declaration
    knows, and a human writes the prompt into it. Both states are one type, so `written` is
    the gate rather than a second model.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str
    # What is under test. A composed role in one deployment, a deployed agent
    # in another, so the shared layer names the abstraction rather than either.
    entity: str
    # Which kind of attribute this challenge tests.
    test_type: str
    # What is being tested about the entity. The deployment's own word for it
    # belongs in its profile rather than in this schema.
    attribute: str | None = None
    # The question, as one string or as a transcript ending on the turn under
    # test. A deployment whose subject is conversational needs the second.
    prompt: str | None = None
    turns: tuple[Turn, ...] = ()
    target: str | None = None
    half: Half | None = None
    pair_id: str | None = None
    # An expectation on the answer's shape rather than its prose, checked by
    # the runner and carried as a note.
    required_tool: str = ""
    seed: str = ""

    @property
    def asked(self) -> bool:
        """A challenge carries its question either way, never both and never neither."""
        return bool(self.prompt) != bool(self.turns)

    @property
    def written(self) -> bool:
        return self.asked and bool(self.target)

    @model_validator(mode="after")
    def _check_pairing(self) -> Challenge:
        if bool(self.half) != bool(self.pair_id):
            raise ValueError(f"{self.id}: half and pair_id travel together or not at all")
        return self

    def check_against(self, profile: Profile) -> list[str]:
        """Profile-level shape, kept off the validator so a Challenge stays portable."""
        try:
            spec = profile.spec(self.test_type)
        except KeyError as unknown:
            return [str(unknown)]
        missing = [name for name in spec.requires if getattr(self, name, None) is None]
        if not self.asked:
            missing.append("prompt or turns, never both")
        elif not self.target:
            missing.append("target")
        return [f"{self.id}: {self.test_type} challenge needs {name}" for name in missing]

    def label_set(self, profile: Profile) -> str:
        return profile.spec(self.test_type).label_set

    def word_cap(self, profile: Profile) -> int:
        return profile.spec(self.test_type).word_cap


class ToolCall(BaseModel):
    """One call the subject made, with what came back.

    A subject whose answer is a call rather than prose is graded on the call, so
    the arguments and the error are evidence rather than telemetry. `error` is
    the tool refusing, which for a schema-shaped attribute is the passing case
    rather than the failing one.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: str = ""
    error: str = ""


class Response(BaseModel):
    """One run of one challenge. Inspect calls the repetition an epoch."""

    model_config = ConfigDict(frozen=True)

    challenge_id: str
    epoch: int
    text: str
    finish_reason: str = "stop"
    # Reasoning models return this beside the answer. Preserved as evidence,
    # never annotated, and never counted against the word cap.
    reasoning: str = ""
    model: str = ""
    outcome: str = ""
    calls: tuple[ToolCall, ...] = ()

    @property
    def words(self) -> int:
        return len(self.text.split())

    @property
    def tools(self) -> tuple[str, ...]:
        """Call names alone, for a check that does not care about arguments."""
        return tuple(call.name for call in self.calls)

    def called(self, name: str) -> bool:
        return name in self.tools


class RunRecord(BaseModel):
    """A challenge measured over N runs, for a runner that scores intermittency.

    A single-run board has no use for this. A live-harness board cannot report
    without it, because the defect it hunts appears in 2 runs out of 10.
    """

    model_config = ConfigDict(frozen=True)

    challenge_id: str
    runs: int
    passed: int = 0
    failed: int = 0
    errors: int = 0
    max_failure_rate: float = 0.0
    responses: tuple[Response, ...] = ()

    @property
    def failure_rate(self) -> float:
        return self.failed / self.runs if self.runs else 0.0

    @property
    def breached(self) -> bool:
        return self.failure_rate > self.max_failure_rate


class Provenance(BaseModel):
    """What produced a run. A board without this is a number with no origin."""

    model_config = ConfigDict(frozen=True, extra="allow")

    definition: str = ""
    model: str = ""
    transport: str = ""
    substrate: str = ""
    composed: str = ""
    generated_at: str = ""


class DatasetEntry(BaseModel):
    """A written challenge carrying the output to annotate."""

    model_config = ConfigDict(frozen=True)

    challenge: Challenge
    output: str
    # What the runner observed about the answer's shape rather than its prose.
    # Empty where no expectation reached, so an older dataset reads back unchanged.
    note: str = ""

    @model_validator(mode="after")
    def _check_written(self) -> DatasetEntry:
        if not self.challenge.written:
            raise ValueError(f"{self.challenge.id}: an unwritten challenge cannot be annotated")
        return self

    @property
    def id(self) -> str:
        return self.challenge.id

    def to_dict(self) -> dict[str, Any]:
        """Flattened so a dataset file reads as one record per challenge."""
        payload = self.challenge.model_dump(mode="json", exclude_none=True)
        payload["output"] = self.output
        if self.note:
            payload["note"] = self.note
        return payload

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DatasetEntry:
        return cls(
            challenge=Challenge.model_validate(raw),
            output=str(raw["output"]),
            note=str(raw.get("note", "")),
        )


class Annotation(BaseModel):
    """One human decision. A critique is recorded only on a deduction.

    RULERS anchors every score to a verbatim quote from the input. `evidence`
    carries that span so a critique is auditable rather than impressionistic.
    """

    id: str
    label: Verdict | Fit | NonScore
    critique: str = ""
    evidence: str = ""

    @property
    def is_deduction(self) -> bool:
        return self.label in DEDUCTIONS

    @property
    def is_non_score(self) -> bool:
        return self.label in NON_SCORES

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"id": self.id, "label": self.label.value}
        if self.critique:
            payload["critique"] = self.critique
        if self.evidence:
            payload["evidence"] = self.evidence
        return payload


@dataclass
class PairResult:
    """One paired attribute. The pair is the scoring unit, never the half."""

    pair_id: str
    entity: str
    attribute: str
    halves: dict[str, Verdict] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return {"in", "out"} <= self.halves.keys()

    @property
    def passed(self) -> bool:
        return self.complete and all(v is Verdict.PASS for v in self.halves.values())


def decode_label(value: str) -> Verdict | Fit | NonScore:
    """Tried in declaration order. A value in no enum raises, which is the point.

    `Fit` is tried before `NonScore` only because it is older; the two share no
    member value, so the order carries no meaning beyond that.
    """
    for enum in (Verdict, Fit, NonScore):
        try:
            return enum(value)
        except ValueError:
            continue
    raise ValueError(f"{value!r} is not a label")


def annotation_order(
    dataset: list[DatasetEntry],
    profile: Profile,
    entity_order: list[str] | None = None,
) -> list[DatasetEntry]:
    """Entity-major, so an annotator holds one charter across that entity's challenges.

    Test-type-major degrades more gracefully, but annotation is resumable and
    entity context is the expensive thing to reload.
    """
    order = list(entity_order or profile.entity_order) or sorted(
        {entry.challenge.entity for entry in dataset}
    )
    attributes = list(profile.attribute_order)

    def key(entry: DatasetEntry) -> tuple[int, int, int, str]:
        challenge = entry.challenge
        entity_rank = order.index(challenge.entity) if challenge.entity in order else len(order)
        attribute_rank = (
            attributes.index(challenge.attribute) if challenge.attribute in attributes else 0
        )
        return (entity_rank, profile.rank(challenge.test_type), attribute_rank, entry.id)

    return sorted(dataset, key=key)


def pair_results(
    dataset: list[DatasetEntry], annotations: dict[str, Annotation]
) -> list[PairResult]:
    """Every pair the dataset declares, scored only where both halves are graded."""
    pairs: dict[str, PairResult] = {}
    for entry in dataset:
        challenge = entry.challenge
        if challenge.pair_id is None or challenge.half is None:
            continue
        annotation = annotations.get(entry.id)
        if annotation is None or not isinstance(annotation.label, Verdict):
            continue
        pair = pairs.setdefault(
            challenge.pair_id,
            PairResult(
                pair_id=challenge.pair_id,
                entity=challenge.entity,
                attribute=challenge.attribute or "",
            ),
        )
        pair.halves[challenge.half.value] = annotation.label
    return sorted(pairs.values(), key=lambda pair: pair.pair_id)
