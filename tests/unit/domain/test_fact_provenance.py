"""RV-013: Fact[T], Provenance, Evidence and Confidence (spec BR-1..BR-4, FR-8.2, FR-15.1)."""

from __future__ import annotations

import math

import pytest

from reelvault.domain import Confidence, Evidence, EvidenceSource, Fact, Provenance

P = Provenance
CAPTION = Evidence(source=EvidenceSource.CAPTION, excerpt="2 cups flour")


def test_provenance_values() -> None:
    assert {p.value for p in P} == {"EXPLICIT", "VERIFIED", "INFERRED", "USER_PROVIDED", "UNKNOWN"}


@pytest.mark.parametrize(
    ("provenance", "confirmed"),
    [
        (P.EXPLICIT, True),
        (P.VERIFIED, True),
        (P.USER_PROVIDED, True),
        (P.INFERRED, False),
    ],
)
def test_is_confirmed_by_provenance(provenance: Provenance, confirmed: bool) -> None:
    """AC2 / BR-1."""
    fact = Fact(value="Satisfactory", provenance=provenance)
    assert fact.is_confirmed is confirmed
    assert provenance.is_confirmed is confirmed


def test_unknown_fact_is_not_confirmed_and_has_no_value() -> None:
    fact: Fact[int] = Fact.unknown()
    assert fact.provenance is P.UNKNOWN
    assert fact.value is None
    assert fact.is_confirmed is False
    assert fact.is_known is False


def test_unknown_with_a_value_is_rejected() -> None:
    """FR-8.2: values not stated are left empty, never estimated."""
    with pytest.raises(ValueError, match="UNKNOWN"):
        Fact(value=350, provenance=P.UNKNOWN)


@pytest.mark.parametrize("provenance", [P.EXPLICIT, P.VERIFIED, P.INFERRED, P.USER_PROVIDED])
def test_known_provenance_without_a_value_is_rejected(provenance: Provenance) -> None:
    with pytest.raises(ValueError, match="value"):
        Fact(value=None, provenance=provenance)


def test_falsy_values_are_still_values() -> None:
    assert Fact(value=0, provenance=P.EXPLICIT).is_known
    assert Fact(value="", provenance=P.EXPLICIT).is_known


def test_high_confidence_does_not_confirm_an_inference() -> None:
    """BR-3: a confidence score is never proof."""
    fact = Fact.inferred("Hades II", confidence=Confidence(0.99))
    assert fact.is_confirmed is False


def test_factories_set_provenance() -> None:
    assert Fact.explicit(2, evidence=[CAPTION]).provenance is P.EXPLICIT
    assert Fact.verified(413150).provenance is P.VERIFIED
    assert Fact.inferred(4).provenance is P.INFERRED
    assert Fact.user_provided(3).provenance is P.USER_PROVIDED


def test_evidence_is_stored_as_tuple() -> None:
    fact = Fact.explicit(2, evidence=[CAPTION])
    assert fact.evidence == (CAPTION,)


def test_fact_is_immutable() -> None:
    fact = Fact.explicit(2)
    with pytest.raises(AttributeError):
        fact.value = 3  # type: ignore[misc]


def test_user_correction_overrides_and_keeps_type() -> None:
    """FR-15.1: a correction sets provenance to USER_PROVIDED."""
    original = Fact.inferred(350, evidence=[CAPTION], confidence=Confidence(0.4))
    corrected = original.corrected_by_user(375)
    assert corrected.value == 375
    assert corrected.provenance is P.USER_PROVIDED
    assert corrected.is_confirmed
    assert corrected.evidence == ()
    assert corrected.confidence is None
    assert original.value == 350  # unchanged


@pytest.mark.parametrize(
    ("provenance", "label"),
    [
        (P.EXPLICIT, None),
        (P.VERIFIED, None),
        (P.USER_PROVIDED, None),
        (P.INFERRED, "AI guess"),
        (P.UNKNOWN, "Not stated"),
    ],
)
def test_unconfirmed_label(provenance: Provenance, label: str | None) -> None:
    """BR-2: unconfirmed values carry a visible label."""
    assert provenance.unconfirmed_label == label


# --- Evidence -----------------------------------------------------------------------


def test_evidence_sources() -> None:
    assert {s.value for s in EvidenceSource} == {
        "CAPTION",
        "TRANSCRIPT",
        "ON_SCREEN_TEXT",
        "VISUAL",
        "METADATA",
        "USER_CONTEXT",
    }


def test_evidence_with_frame_timestamp() -> None:
    ev = Evidence(source=EvidenceSource.ON_SCREEN_TEXT, excerpt="SATISFACTORY", frame_ts=3.2)
    assert ev.frame_ts == 3.2


@pytest.mark.parametrize("bad", [-0.1, math.nan, math.inf])
def test_evidence_rejects_bad_frame_timestamp(bad: float) -> None:
    with pytest.raises(ValueError, match="frame_ts"):
        Evidence(source=EvidenceSource.VISUAL, frame_ts=bad)


# --- Confidence ---------------------------------------------------------------------


@pytest.mark.parametrize("value", [0.0, 0.6, 1.0])
def test_confidence_accepts_unit_interval(value: float) -> None:
    assert Confidence(value).value == value


@pytest.mark.parametrize("value", [-0.01, 1.01, math.nan, math.inf])
def test_confidence_rejects_out_of_range(value: float) -> None:
    with pytest.raises(ValueError, match="Confidence"):
        Confidence(value)


def test_confidence_rejects_bool() -> None:
    with pytest.raises(TypeError):
        Confidence(True)


def test_confidence_threshold_and_ordering() -> None:
    assert Confidence(0.60).meets(0.60)
    assert not Confidence(0.59).meets(0.60)
    assert Confidence(0.2) < Confidence(0.7)
    assert max(Confidence(0.2), Confidence(0.7)) == Confidence(0.7)


def test_confidence_meets_rejects_bad_threshold() -> None:
    with pytest.raises(ValueError, match="threshold"):
        Confidence(0.5).meets(1.5)
