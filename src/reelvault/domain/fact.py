"""Extracted values with provenance (spec BR-1..BR-4, ARCHITECTURE §5, ADR A8)."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum


class Provenance(StrEnum):
    """Where a value came from. Only some provenances count as confirmed (BR-1)."""

    EXPLICIT = "EXPLICIT"
    """Stated in the content itself (caption, speech, on-screen text)."""
    VERIFIED = "VERIFIED"
    """Confirmed against an external source (for example the Steam store)."""
    INFERRED = "INFERRED"
    """An AI guess. Never shown as confirmed."""
    USER_PROVIDED = "USER_PROVIDED"
    """Set by the user through a correction. Survives reprocessing (BR-9)."""
    UNKNOWN = "UNKNOWN"
    """Not stated. The value is empty."""

    @property
    def is_confirmed(self) -> bool:
        return self in _CONFIRMED

    @property
    def unconfirmed_label(self) -> str | None:
        """The visible label an unconfirmed value must carry (BR-2), or ``None`` if confirmed."""
        return _LABELS.get(self)


_CONFIRMED = frozenset({Provenance.EXPLICIT, Provenance.VERIFIED, Provenance.USER_PROVIDED})
_LABELS = {Provenance.INFERRED: "AI guess", Provenance.UNKNOWN: "Not stated"}


class EvidenceSource(StrEnum):
    CAPTION = "CAPTION"
    TRANSCRIPT = "TRANSCRIPT"
    ON_SCREEN_TEXT = "ON_SCREEN_TEXT"
    VISUAL = "VISUAL"
    METADATA = "METADATA"
    USER_CONTEXT = "USER_CONTEXT"


@dataclass(frozen=True, slots=True)
class Evidence:
    source: EvidenceSource
    excerpt: str | None = None
    frame_ts: float | None = None
    """Seconds into the media, for frame-based evidence."""

    def __post_init__(self) -> None:
        if self.frame_ts is not None and not (math.isfinite(self.frame_ts) and self.frame_ts >= 0):
            raise ValueError(f"frame_ts must be a finite number >= 0, got {self.frame_ts!r}")


@dataclass(frozen=True, slots=True, order=True)
class Confidence:
    """A model's confidence in ``[0, 1]``. Never proof of anything (BR-3)."""

    value: float

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int | float):
            raise TypeError(f"Confidence must be a number, got {type(self.value).__name__}")
        if not (0.0 <= self.value <= 1.0):  # also rejects NaN
            raise ValueError(f"Confidence must be within [0, 1], got {self.value!r}")

    def meets(self, threshold: float) -> bool:
        if not (0.0 <= threshold <= 1.0):
            raise ValueError(f"threshold must be within [0, 1], got {threshold!r}")
        return self.value >= threshold


@dataclass(frozen=True, slots=True)
class Fact[T]:
    """An extracted value with its provenance, evidence and confidence.

    Invariant: a value is present exactly when provenance is not ``UNKNOWN``, so an unstated
    value can never be smuggled in as a guess without being labelled ``INFERRED`` (FR-8.2).
    """

    value: T | None
    provenance: Provenance
    evidence: tuple[Evidence, ...] = field(default=())
    confidence: Confidence | None = None

    def __post_init__(self) -> None:
        if self.provenance is Provenance.UNKNOWN and self.value is not None:
            raise ValueError("A Fact with provenance UNKNOWN must not carry a value")
        if self.provenance is not Provenance.UNKNOWN and self.value is None:
            raise ValueError(f"A Fact with provenance {self.provenance} must carry a value")

    @property
    def is_confirmed(self) -> bool:
        return self.provenance.is_confirmed

    @property
    def is_known(self) -> bool:
        return self.provenance is not Provenance.UNKNOWN

    def corrected_by_user(self, value: T) -> Fact[T]:
        """Return the user's correction of this fact (FR-15.1)."""
        return Fact(value=value, provenance=Provenance.USER_PROVIDED)

    @classmethod
    def unknown(cls) -> Fact[T]:
        return cls(value=None, provenance=Provenance.UNKNOWN)

    @classmethod
    def explicit(
        cls, value: T, *, evidence: Iterable[Evidence] = (), confidence: Confidence | None = None
    ) -> Fact[T]:
        return cls(value, Provenance.EXPLICIT, tuple(evidence), confidence)

    @classmethod
    def verified(cls, value: T, *, evidence: Iterable[Evidence] = ()) -> Fact[T]:
        return cls(value, Provenance.VERIFIED, tuple(evidence))

    @classmethod
    def inferred(
        cls, value: T, *, evidence: Iterable[Evidence] = (), confidence: Confidence | None = None
    ) -> Fact[T]:
        return cls(value, Provenance.INFERRED, tuple(evidence), confidence)

    @classmethod
    def user_provided(cls, value: T) -> Fact[T]:
        return cls(value, Provenance.USER_PROVIDED)
