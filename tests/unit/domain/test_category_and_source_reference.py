"""RV-013: Category, ErrorCode, ReviewReason and SourceReference."""

from __future__ import annotations

import pytest

from reelvault.domain import (
    Category,
    ErrorCode,
    Platform,
    ReviewReason,
    SourceReference,
)

SHA = "a" * 64


def test_categories_match_spec() -> None:
    assert [c.value for c in Category] == [
        "VIDEO_GAME",
        "RECIPE",
        "FUNNY_CONTENT",
        "TRAVEL",
        "PRODUCT",
        "DIY_PROJECT",
        "EDUCATIONAL",
        "TECHNOLOGY",
        "FITNESS",
        "MUSIC",
        "MOVIE_OR_TV",
        "UNKNOWN",
    ]


def test_unknown_category_value_is_rejected() -> None:
    with pytest.raises(ValueError, match="CRYPTO"):
        Category("CRYPTO")


def test_error_codes_match_spec() -> None:
    assert {c.value for c in ErrorCode} == {
        "URL_NOT_SUPPORTED",
        "MEDIA_UNAVAILABLE",
        "MEDIA_INVALID",
        "MEDIA_TOO_LARGE",
        "MEDIA_TOO_LONG",
        "RATE_LIMITED",
        "BUDGET_EXCEEDED",
        "ANALYSIS_INVALID_OUTPUT",
        "PROVIDER_UNAVAILABLE",
        "TIMEOUT",
        "INTERNAL",
    }


def test_review_reasons_match_spec() -> None:
    assert {r.value for r in ReviewReason} == {
        "LOW_CONFIDENCE",
        "AMBIGUOUS_MATCH",
        "MEDIA_UNAVAILABLE_AWAITING_UPLOAD",
        "CONFLICTING_INFORMATION",
    }


# --- SourceReference ----------------------------------------------------------------


def test_instagram_reference_dedup_key_is_platform_and_shortcode() -> None:
    ref = SourceReference.instagram("C0deXyZ", "https://www.instagram.com/reel/C0deXyZ/")
    assert ref.platform is Platform.INSTAGRAM
    assert ref.dedup_key == ("INSTAGRAM", "C0deXyZ")


def test_upload_reference_dedup_key_is_sha256() -> None:
    ref = SourceReference.upload(SHA)
    assert ref.platform is Platform.UPLOAD
    assert ref.external_id is None
    assert ref.dedup_key == ("UPLOAD", SHA)


def test_text_reference_dedup_key_is_sha256() -> None:
    ref = SourceReference.text(SHA)
    assert ref.platform is Platform.TEXT
    assert ref.dedup_key == ("TEXT", SHA)


def test_sha256_is_normalised_to_lowercase() -> None:
    assert SourceReference.upload("AB" * 32).content_sha256 == "ab" * 32


@pytest.mark.parametrize("bad", ["", "a" * 63, "g" * 64, "a" * 65])
def test_bad_sha256_is_rejected(bad: str) -> None:
    with pytest.raises(ValueError, match="sha256"):
        SourceReference.upload(bad)


def test_instagram_requires_external_id_and_url() -> None:
    with pytest.raises(ValueError, match="external_id"):
        SourceReference(platform=Platform.INSTAGRAM, canonical_url="https://www.instagram.com/p/x/")
    with pytest.raises(ValueError, match="canonical_url"):
        SourceReference(platform=Platform.INSTAGRAM, external_id="x")


def test_instagram_url_must_be_https() -> None:
    with pytest.raises(ValueError, match="https"):
        SourceReference.instagram("x", "http://www.instagram.com/p/x/")


@pytest.mark.parametrize("platform", [Platform.UPLOAD, Platform.TEXT])
def test_content_platforms_require_hash_and_no_external_id(platform: Platform) -> None:
    with pytest.raises(ValueError, match="sha256"):
        SourceReference(platform=platform)
    with pytest.raises(ValueError, match="external_id"):
        SourceReference(platform=platform, content_sha256=SHA, external_id="x")


def test_same_source_is_equal_and_hashable() -> None:
    a = SourceReference.instagram("x", "https://www.instagram.com/p/x/")
    b = SourceReference.instagram("x", "https://www.instagram.com/p/x/")
    assert a == b
    assert len({a, b}) == 1
