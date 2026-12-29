"""Salience v0.2, deterministic and independent of the model transport."""
import json
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Rating = Annotated[int, Field(ge=0, le=3)]
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._:-]{1,80}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, frozen=True)


class Score(Strict):
    E: Rating
    R: Rating
    P: Rating
    D: Rating
    N: Rating
    V: Rating
    F: Rating
    challenge: bool
    seed: bool
    uncertain: bool
    why: str = Field(min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")


class Candidate(Strict):
    """One authorized observation; identifiers may not contain content."""
    scope: Literal["synthetic", "personal"]
    authorized: bool
    veto: bool
    event_id: Identifier
    candidate_id: Identifier
    case: int | None = Field(ge=1, le=18)
    origin: Literal["shared", "user", "self", "external", "reflection"] | None = None
    duplicate_of: Identifier | None = None
    parent: Identifier | None = None


class Submission(Candidate):
    """HTTP only accepts references to the built-in examples."""
    scope: Literal["synthetic"]
    case: int = Field(ge=1, le=18)


@dataclass(frozen=True)
class Decision:
    action: str
    rule: str
    score: Score | None = None
    protected: bool = False


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field")
    return obj


def route(raw: str, *, verified_f: int = 0, prior: bool = False, threshold: int = 2) -> Decision:
    """A malformed score cannot silently become PASS or change a settled memory."""
    try:
        if not isinstance(raw, str) or len(raw) > 4096:
            raise ValueError("Bad length")
        obj = json.loads(raw, object_pairs_hook=_unique)
        score = Score.model_validate(obj)
    except (ValueError, ValidationError, RecursionError):
        return Decision("REVIEW", "invalid-output")
    hold = score.challenge
    if score.uncertain:
        return Decision("REVIEW", "uncertain", score, hold)
    if score.F != verified_f:
        return Decision("REVIEW", "recurrence-mismatch", score, hold)
    if hold:
        if not prior:
            return Decision("REVIEW", "missing-prior", score, True)
        return Decision("PROTECT", "challenge", score, True)
    axes = [k for k in "ERPDVF" if getattr(score, k) >= threshold]
    if axes:
        return Decision("KEEP", "qualifying:" + ",".join(axes), score)
    if score.seed or score.N == 3:
        return Decision("SEED", "open-question" if score.seed else "novelty", score)
    return Decision("PASS", "below-threshold")


class Sample(Strict):
    """Host-only observation. A score is a mock, not a control channel."""
    evidence: str = Field(min_length=1, max_length=4000)
    prior: str | None = Field(default=None, min_length=1, max_length=2000)
    verified_f: Rating = 0
    mock_response: str = Field(max_length=4096)
