"""Domain error types and the user-facing failure codes (spec §8.2)."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from reelvault.domain.submission import SubmissionStatus


class ErrorCode(StrEnum):
    """Why a submission ended in ``FAILED`` (spec §8.2, FR-2.4)."""

    URL_NOT_SUPPORTED = "URL_NOT_SUPPORTED"
    MEDIA_UNAVAILABLE = "MEDIA_UNAVAILABLE"
    MEDIA_INVALID = "MEDIA_INVALID"
    MEDIA_TOO_LARGE = "MEDIA_TOO_LARGE"
    MEDIA_TOO_LONG = "MEDIA_TOO_LONG"
    RATE_LIMITED = "RATE_LIMITED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    ANALYSIS_INVALID_OUTPUT = "ANALYSIS_INVALID_OUTPUT"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    INTERNAL = "INTERNAL"


class DomainError(Exception):
    """Base class for violations of a domain rule."""


class InvalidStatusTransition(DomainError):  # noqa: N818 - name fixed by the spec
    """A submission was asked to move along an edge the state machine does not allow."""

    def __init__(self, from_status: SubmissionStatus, to_status: SubmissionStatus) -> None:
        self.from_status = from_status
        self.to_status = to_status
        super().__init__(f"Invalid submission status transition {from_status} -> {to_status}")


class MissingStatusReason(DomainError, ValueError):  # noqa: N818 - matches its sibling
    """``NEEDS_REVIEW`` was entered without a reason code, or ``FAILED`` without an error code."""
