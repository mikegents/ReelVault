"""The Submission lifecycle state machine (spec FR-2, ARCHITECTURE §4)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID, uuid4

from reelvault.domain.errors import ErrorCode, InvalidStatusTransition, MissingStatusReason


class SubmissionStatus(StrEnum):
    RECEIVED = "RECEIVED"
    QUEUED = "QUEUED"
    RETRIEVING = "RETRIEVING"
    ANALYZING = "ANALYZING"
    ENRICHING = "ENRICHING"
    COMPLETED = "COMPLETED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    FAILED = "FAILED"


class ReviewReason(StrEnum):
    """Why a submission is in ``NEEDS_REVIEW`` (spec FR-2.3, decision D-03 option A)."""

    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    AMBIGUOUS_MATCH = "AMBIGUOUS_MATCH"
    MEDIA_UNAVAILABLE_AWAITING_UPLOAD = "MEDIA_UNAVAILABLE_AWAITING_UPLOAD"
    CONFLICTING_INFORMATION = "CONFLICTING_INFORMATION"


_S = SubmissionStatus

ALLOWED_TRANSITIONS: Mapping[SubmissionStatus, frozenset[SubmissionStatus]] = MappingProxyType(
    {
        _S.RECEIVED: frozenset({_S.QUEUED, _S.FAILED}),
        _S.QUEUED: frozenset({_S.RETRIEVING, _S.FAILED}),
        _S.RETRIEVING: frozenset({_S.ANALYZING, _S.NEEDS_REVIEW, _S.FAILED}),
        _S.ANALYZING: frozenset({_S.ENRICHING, _S.NEEDS_REVIEW, _S.FAILED}),
        _S.ENRICHING: frozenset({_S.COMPLETED, _S.NEEDS_REVIEW, _S.FAILED}),
        # retry
        _S.FAILED: frozenset({_S.QUEUED}),
        # reprocess / media supplied; user resolves
        _S.NEEDS_REVIEW: frozenset({_S.QUEUED, _S.COMPLETED}),
        # explicit reprocess
        _S.COMPLETED: frozenset({_S.QUEUED}),
    }
)
"""Every allowed ``from -> to`` edge. Anything not listed raises ``InvalidStatusTransition``."""


@dataclass(frozen=True, slots=True)
class StatusEvent:
    """One recorded transition (spec FR-2.2). Append-only."""

    from_status: SubmissionStatus
    to_status: SubmissionStatus
    at: datetime
    reason: str | None = None


def _check_reason_invariants(
    status: SubmissionStatus,
    review_reason: ReviewReason | None,
    error_code: ErrorCode | None,
) -> None:
    if status is SubmissionStatus.NEEDS_REVIEW and review_reason is None:
        raise MissingStatusReason("NEEDS_REVIEW requires a review_reason")
    if status is SubmissionStatus.FAILED and error_code is None:
        raise MissingStatusReason("FAILED requires an error_code")
    if status is not SubmissionStatus.NEEDS_REVIEW and review_reason is not None:
        raise ValueError(f"review_reason is only allowed with NEEDS_REVIEW, not {status}")
    if status is not SubmissionStatus.FAILED and error_code is not None:
        raise ValueError(f"error_code is only allowed with FAILED, not {status}")


def _as_utc(at: datetime) -> datetime:
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("Status event timestamps must be timezone-aware")
    return at.astimezone(UTC)


@dataclass(eq=False)
class Submission:
    """A request to process one piece of content, carrying its lifecycle status.

    Status changes only go through :meth:`transition_to`, which enforces the state machine,
    the reason/error-code rules, and records a :class:`StatusEvent`.
    """

    id: UUID = field(default_factory=uuid4)
    status: SubmissionStatus = SubmissionStatus.RECEIVED
    review_reason: ReviewReason | None = None
    error_code: ErrorCode | None = None
    _events: list[StatusEvent] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        _check_reason_invariants(self.status, self.review_reason, self.error_code)

    @property
    def events(self) -> list[StatusEvent]:
        """A copy of the status history, oldest first."""
        return list(self._events)

    def can_transition_to(self, target: SubmissionStatus) -> bool:
        return target in ALLOWED_TRANSITIONS[self.status]

    def transition_to(
        self,
        target: SubmissionStatus,
        *,
        at: datetime,
        review_reason: ReviewReason | None = None,
        error_code: ErrorCode | None = None,
        note: str | None = None,
    ) -> StatusEvent:
        """Move to ``target`` and record the event.

        ``review_reason`` is required for ``NEEDS_REVIEW`` and ``error_code`` for ``FAILED``;
        either is refused for any other target. ``note`` is a free-form reason for other
        transitions (for example ``"retry"``). Nothing changes if validation fails.
        """
        if not self.can_transition_to(target):
            raise InvalidStatusTransition(self.status, target)
        _check_reason_invariants(target, review_reason, error_code)
        timestamp = _as_utc(at)

        if review_reason is not None:
            reason: str | None = review_reason.value
        elif error_code is not None:
            reason = error_code.value
        else:
            reason = note

        event = StatusEvent(from_status=self.status, to_status=target, at=timestamp, reason=reason)
        self.status = target
        self.review_reason = review_reason
        self.error_code = error_code
        self._events.append(event)
        return event
