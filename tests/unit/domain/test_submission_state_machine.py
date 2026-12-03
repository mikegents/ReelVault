"""RV-013: Submission state machine (spec FR-2, ARCHITECTURE §4)."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime, timedelta, timezone

import pytest

from reelvault.domain import (
    ALLOWED_TRANSITIONS,
    DomainError,
    ErrorCode,
    InvalidStatusTransition,
    MissingStatusReason,
    ReviewReason,
    Submission,
    SubmissionStatus,
)

S = SubmissionStatus
T0 = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)

# The diagram in docs/ARCHITECTURE.md §4, written out independently of the
# implementation so the test fails if either side drifts.
EXPECTED_ALLOWED: frozenset[tuple[SubmissionStatus, SubmissionStatus]] = frozenset(
    {
        (S.RECEIVED, S.QUEUED),
        (S.QUEUED, S.RETRIEVING),
        (S.RETRIEVING, S.ANALYZING),
        (S.ANALYZING, S.ENRICHING),
        (S.ENRICHING, S.COMPLETED),
        (S.ENRICHING, S.NEEDS_REVIEW),
        (S.ANALYZING, S.NEEDS_REVIEW),
        (S.RETRIEVING, S.NEEDS_REVIEW),
        (S.RECEIVED, S.FAILED),
        (S.QUEUED, S.FAILED),
        (S.RETRIEVING, S.FAILED),
        (S.ANALYZING, S.FAILED),
        (S.ENRICHING, S.FAILED),
        (S.FAILED, S.QUEUED),
        (S.NEEDS_REVIEW, S.QUEUED),
        (S.NEEDS_REVIEW, S.COMPLETED),
        (S.COMPLETED, S.QUEUED),
    }
)

ALL_PAIRS = list(itertools.product(list(S), repeat=2))


def _submission_in(status: SubmissionStatus) -> Submission:
    """Build a submission sitting in ``status`` with the invariants that status needs."""
    return Submission(
        status=status,
        review_reason=ReviewReason.LOW_CONFIDENCE if status is S.NEEDS_REVIEW else None,
        error_code=ErrorCode.INTERNAL if status is S.FAILED else None,
    )


def _kwargs_for(target: SubmissionStatus) -> dict[str, object]:
    if target is S.NEEDS_REVIEW:
        return {"review_reason": ReviewReason.AMBIGUOUS_MATCH}
    if target is S.FAILED:
        return {"error_code": ErrorCode.TIMEOUT}
    return {}


def _pair_id(pair: tuple[SubmissionStatus, SubmissionStatus]) -> str:
    return f"{pair[0].value}->{pair[1].value}"


def test_there_are_eight_statuses_and_64_pairs() -> None:
    assert [s.value for s in S] == [
        "RECEIVED",
        "QUEUED",
        "RETRIEVING",
        "ANALYZING",
        "ENRICHING",
        "COMPLETED",
        "NEEDS_REVIEW",
        "FAILED",
    ]
    assert len(ALL_PAIRS) == 64


def test_transition_table_matches_architecture_diagram() -> None:
    actual = {(src, dst) for src, dsts in ALLOWED_TRANSITIONS.items() for dst in dsts}
    assert actual == EXPECTED_ALLOWED


@pytest.mark.parametrize("pair", ALL_PAIRS, ids=_pair_id)
def test_every_pair_is_allowed_or_raises(pair: tuple[SubmissionStatus, SubmissionStatus]) -> None:
    """AC1: table-driven over all 64 (from, to) pairs."""
    src, dst = pair
    sub = _submission_in(src)

    if pair in EXPECTED_ALLOWED:
        event = sub.transition_to(dst, at=T0, **_kwargs_for(dst))  # type: ignore[arg-type]
        assert sub.status is dst
        assert event.from_status is src
        assert event.to_status is dst
        assert sub.can_transition_to(S.QUEUED) is ((dst, S.QUEUED) in EXPECTED_ALLOWED)
    else:
        with pytest.raises(InvalidStatusTransition) as exc_info:
            sub.transition_to(dst, at=T0, **_kwargs_for(dst))  # type: ignore[arg-type]
        assert exc_info.value.from_status is src
        assert exc_info.value.to_status is dst
        # A rejected transition leaves the submission untouched.
        assert sub.status is src
        assert sub.events == []


@pytest.mark.parametrize("pair", ALL_PAIRS, ids=_pair_id)
def test_can_transition_to_agrees_with_table(
    pair: tuple[SubmissionStatus, SubmissionStatus],
) -> None:
    src, dst = pair
    assert _submission_in(src).can_transition_to(dst) is (pair in EXPECTED_ALLOWED)


def test_invalid_transition_is_a_domain_error_with_readable_message() -> None:
    sub = Submission()
    with pytest.raises(DomainError, match="RECEIVED -> COMPLETED"):
        sub.transition_to(S.COMPLETED, at=T0)


def test_new_submission_starts_received_with_no_history() -> None:
    sub = Submission()
    assert sub.status is S.RECEIVED
    assert sub.review_reason is None
    assert sub.error_code is None
    assert sub.events == []


# --- AC3: NEEDS_REVIEW needs a reason code, FAILED needs an error code ---------------


@pytest.mark.parametrize("src", [S.RETRIEVING, S.ANALYZING, S.ENRICHING])
def test_needs_review_without_reason_is_rejected(src: SubmissionStatus) -> None:
    sub = _submission_in(src)
    with pytest.raises(MissingStatusReason, match="NEEDS_REVIEW"):
        sub.transition_to(S.NEEDS_REVIEW, at=T0)
    assert sub.status is src
    assert sub.events == []


@pytest.mark.parametrize("src", [S.RECEIVED, S.QUEUED, S.RETRIEVING, S.ANALYZING, S.ENRICHING])
def test_failed_without_error_code_is_rejected(src: SubmissionStatus) -> None:
    sub = _submission_in(src)
    with pytest.raises(MissingStatusReason, match="FAILED"):
        sub.transition_to(S.FAILED, at=T0)
    assert sub.status is src
    assert sub.events == []


def test_needs_review_records_reason() -> None:
    sub = _submission_in(S.RETRIEVING)
    event = sub.transition_to(
        S.NEEDS_REVIEW, at=T0, review_reason=ReviewReason.MEDIA_UNAVAILABLE_AWAITING_UPLOAD
    )
    assert sub.review_reason is ReviewReason.MEDIA_UNAVAILABLE_AWAITING_UPLOAD
    assert sub.error_code is None
    assert event.reason == "MEDIA_UNAVAILABLE_AWAITING_UPLOAD"


def test_failed_records_error_code() -> None:
    sub = _submission_in(S.ANALYZING)
    event = sub.transition_to(S.FAILED, at=T0, error_code=ErrorCode.ANALYSIS_INVALID_OUTPUT)
    assert sub.error_code is ErrorCode.ANALYSIS_INVALID_OUTPUT
    assert sub.review_reason is None
    assert event.reason == "ANALYSIS_INVALID_OUTPUT"


def test_review_reason_on_other_target_is_rejected() -> None:
    sub = _submission_in(S.ENRICHING)
    with pytest.raises(ValueError, match="review_reason"):
        sub.transition_to(S.COMPLETED, at=T0, review_reason=ReviewReason.LOW_CONFIDENCE)
    assert sub.status is S.ENRICHING


def test_error_code_on_other_target_is_rejected() -> None:
    sub = _submission_in(S.ENRICHING)
    with pytest.raises(ValueError, match="error_code"):
        sub.transition_to(
            S.NEEDS_REVIEW,
            at=T0,
            review_reason=ReviewReason.LOW_CONFIDENCE,
            error_code=ErrorCode.TIMEOUT,
        )
    assert sub.status is S.ENRICHING


def test_leaving_failed_clears_error_code() -> None:
    sub = _submission_in(S.FAILED)
    sub.transition_to(S.QUEUED, at=T0, note="retry")
    assert sub.error_code is None


def test_leaving_needs_review_clears_reason() -> None:
    sub = _submission_in(S.NEEDS_REVIEW)
    sub.transition_to(S.COMPLETED, at=T0, note="user resolved")
    assert sub.review_reason is None


@pytest.mark.parametrize(
    ("status", "kwargs"),
    [
        (S.NEEDS_REVIEW, {}),
        (S.FAILED, {}),
        (S.QUEUED, {"review_reason": ReviewReason.LOW_CONFIDENCE}),
        (S.QUEUED, {"error_code": ErrorCode.INTERNAL}),
    ],
)
def test_constructor_enforces_reason_invariants(
    status: SubmissionStatus, kwargs: dict[str, object]
) -> None:
    with pytest.raises((MissingStatusReason, ValueError)):
        Submission(status=status, **kwargs)  # type: ignore[arg-type]


# --- FR-2.2: every transition is recorded ----------------------------------------------


def test_happy_path_records_one_event_per_transition() -> None:
    sub = Submission()
    path = [S.QUEUED, S.RETRIEVING, S.ANALYZING, S.ENRICHING, S.COMPLETED]
    for i, status in enumerate(path):
        sub.transition_to(status, at=T0 + timedelta(seconds=i))

    assert [(e.from_status, e.to_status) for e in sub.events] == [
        (S.RECEIVED, S.QUEUED),
        (S.QUEUED, S.RETRIEVING),
        (S.RETRIEVING, S.ANALYZING),
        (S.ANALYZING, S.ENRICHING),
        (S.ENRICHING, S.COMPLETED),
    ]
    assert [e.at for e in sub.events] == [T0 + timedelta(seconds=i) for i in range(5)]
    assert all(e.reason is None for e in sub.events)


def test_awaiting_upload_then_resume_same_submission() -> None:
    """FR-3.3: media unavailable -> NEEDS_REVIEW, the user's upload resumes the same submission."""
    sub = Submission()
    sub.transition_to(S.QUEUED, at=T0)
    sub.transition_to(S.RETRIEVING, at=T0)
    sub.transition_to(
        S.NEEDS_REVIEW, at=T0, review_reason=ReviewReason.MEDIA_UNAVAILABLE_AWAITING_UPLOAD
    )
    sub.transition_to(S.QUEUED, at=T0, note="media supplied")
    assert sub.status is S.QUEUED
    assert sub.events[-1].reason == "media supplied"
    assert len(sub.events) == 4


def test_events_view_cannot_be_used_to_rewrite_history() -> None:
    sub = Submission()
    sub.transition_to(S.QUEUED, at=T0)
    events = sub.events
    events.clear()
    assert len(sub.events) == 1


def test_status_event_is_immutable() -> None:
    sub = Submission()
    event = sub.transition_to(S.QUEUED, at=T0)
    with pytest.raises(AttributeError):
        event.to_status = S.FAILED  # type: ignore[misc]


def test_naive_timestamp_is_rejected() -> None:
    sub = Submission()
    with pytest.raises(ValueError, match="timezone"):
        sub.transition_to(S.QUEUED, at=datetime(2026, 12, 3, 12, 0))  # noqa: DTZ001 - naive on purpose
    assert sub.events == []


def test_timestamp_is_normalised_to_utc() -> None:
    sub = Submission()
    est = timezone(timedelta(hours=-5))
    event = sub.transition_to(S.QUEUED, at=datetime(2026, 12, 3, 7, 0, tzinfo=est))
    assert event.at == T0
    assert event.at.tzinfo is UTC


def test_status_values_are_strings_for_persistence() -> None:
    assert S.NEEDS_REVIEW == "NEEDS_REVIEW"
    assert ReviewReason.LOW_CONFIDENCE == "LOW_CONFIDENCE"
    assert ErrorCode.TIMEOUT == "TIMEOUT"
