"""Pure business rules for ReelVault. Standard library only, no I/O (spec AR-1)."""

from reelvault.domain.category import Category
from reelvault.domain.errors import (
    DomainError,
    ErrorCode,
    InvalidStatusTransition,
    MissingStatusReason,
)
from reelvault.domain.fact import Confidence, Evidence, EvidenceSource, Fact, Provenance
from reelvault.domain.source_reference import Platform, SourceReference
from reelvault.domain.submission import (
    ALLOWED_TRANSITIONS,
    ReviewReason,
    StatusEvent,
    Submission,
    SubmissionStatus,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "Category",
    "Confidence",
    "DomainError",
    "ErrorCode",
    "Evidence",
    "EvidenceSource",
    "Fact",
    "InvalidStatusTransition",
    "MissingStatusReason",
    "Platform",
    "Provenance",
    "ReviewReason",
    "SourceReference",
    "StatusEvent",
    "Submission",
    "SubmissionStatus",
]
