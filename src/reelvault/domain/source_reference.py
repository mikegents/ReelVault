"""Canonical identity of submitted content, the basis for dedup (spec FR-12.1)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

_SHA256 = re.compile(r"[0-9a-f]{64}")


class Platform(StrEnum):
    INSTAGRAM = "INSTAGRAM"
    UPLOAD = "UPLOAD"
    TEXT = "TEXT"


_EXTERNAL_PLATFORMS = frozenset({Platform.INSTAGRAM})


@dataclass(frozen=True, slots=True)
class SourceReference:
    """External content (platform + external ID + canonical URL) or hashed local content.

    URL canonicalization and host validation belong to ingestion (RV-020). This type only
    holds the result and checks it is internally consistent.
    """

    platform: Platform
    external_id: str | None = None
    canonical_url: str | None = None
    content_sha256: str | None = None

    def __post_init__(self) -> None:
        if self.content_sha256 is not None:
            digest = self.content_sha256.lower()
            if not _SHA256.fullmatch(digest):
                raise ValueError("content_sha256 must be 64 hex characters")
            object.__setattr__(self, "content_sha256", digest)

        if self.platform in _EXTERNAL_PLATFORMS:
            if not self.external_id:
                raise ValueError(f"{self.platform} references require an external_id")
            if not self.canonical_url:
                raise ValueError(f"{self.platform} references require a canonical_url")
            if not self.canonical_url.startswith("https://"):
                raise ValueError("canonical_url must use https")
        else:
            if self.content_sha256 is None:
                raise ValueError(f"{self.platform} references require a content_sha256")
            if self.external_id is not None:
                raise ValueError(f"{self.platform} references must not have an external_id")

    @property
    def dedup_key(self) -> tuple[str, str]:
        """Per-user dedup key: platform plus external ID, or platform plus content hash."""
        key = self.external_id if self.platform in _EXTERNAL_PLATFORMS else self.content_sha256
        # __post_init__ guarantees the key exists; the fallback only satisfies the type checker.
        return (self.platform.value, key or "")

    @classmethod
    def instagram(cls, shortcode: str, canonical_url: str) -> SourceReference:
        return cls(Platform.INSTAGRAM, external_id=shortcode, canonical_url=canonical_url)

    @classmethod
    def upload(cls, content_sha256: str) -> SourceReference:
        return cls(Platform.UPLOAD, content_sha256=content_sha256)

    @classmethod
    def text(cls, content_sha256: str) -> SourceReference:
        return cls(Platform.TEXT, content_sha256=content_sha256)
