"""Unit and property tests for SwarnaSetu Wastage (Ghat) Policy Engine (Task D)."""

from __future__ import annotations

import json
import random
from decimal import Decimal

import pytest

from app.agents.wastage_agent import (
    DEFAULT_WASTAGE_BANDS,
    WastageInputError,
    _amber_margin_for_edge,
    check_wastage,
    suggest_craft_type,
)
from app.models.schemas import CraftType, WastageStatus


def test_demo_plain_handcrafted_green() -> None:
    """Demo order: 3.50% PLAIN_HANDCRAFTED on 54.250g -> GREEN, 1.899g (ROUND_HALF_EVEN)."""
    res = check_wastage(
        craft_type=CraftType.PLAIN_HANDCRAFTED,
        ghat_pct=Decimal("3.50"),
        issued_weight_g=Decimal("54.250"),
        purity_karat=22,
    )
    assert res.status == WastageStatus.GREEN
    assert res.direction == "WITHIN"
    assert res.party_at_risk == "NONE"
    assert res.requires_acknowledgement is False
    assert res.band_min_pct == Decimal("3.00")
    assert res.band_max_pct == Decimal("4.00")
    assert res.allowed_ghat_g == Decimal("1.899")
    assert res.band_min_g == Decimal("1.628")
    assert res.band_max_g == Decimal("2.170")
    assert res.excess_g == Decimal("0.000")
    assert res.shortfall_g == Decimal("0.000")
    assert res.excess_value_inr is None
    assert res.message_key == "wastage.within_band"
    assert res.params["purity_karat"] == "22K"


def test_demo_guardrail_12pct_casting_red() -> None:
    """12.00% on CASTING (54.250g) -> RED, ABOVE, JEWELLER at risk, requires_acknowledgement True."""
    res = check_wastage(
        craft_type=CraftType.CASTING,
        ghat_pct=Decimal("12.00"),
        issued_weight_g=Decimal("54.250"),
    )
    assert res.status == WastageStatus.RED
    assert res.direction == "ABOVE"
    assert res.party_at_risk == "JEWELLER"
    assert res.requires_acknowledgement is True
    assert res.allowed_ghat_g == Decimal("6.510")
    assert res.band_min_g == Decimal("0.814")
    assert res.band_max_g == Decimal("1.356")
    assert res.excess_g == Decimal("5.154")
    assert res.shortfall_g == Decimal("0.000")
    assert res.message_key == "wastage.above_band"
    assert "12.00%" in res.message
    assert "1.50-2.50%" in res.message
    assert "54.250g" in res.message


@pytest.mark.parametrize("craft", list(CraftType))
def test_all_craft_types_band_edges_green_amber_red(craft: CraftType) -> None:
    """Exact edges are GREEN, 0.01% outside is AMBER, beyond AMBER margin is RED for every craft."""
    band_min, band_max = DEFAULT_WASTAGE_BANDS[craft]
    issued = Decimal("50.000")

    # Exact min and max -> GREEN
    assert check_wastage(craft, band_min, issued).status == WastageStatus.GREEN
    assert check_wastage(craft, band_max, issued).status == WastageStatus.GREEN

    # Hair outside -> AMBER
    below_hair = check_wastage(craft, band_min - Decimal("0.01"), issued)
    assert below_hair.status == WastageStatus.AMBER
    assert below_hair.direction == "BELOW"
    assert below_hair.party_at_risk == "KARIGAR"
    assert below_hair.requires_acknowledgement is False

    above_hair = check_wastage(craft, band_max + Decimal("0.01"), issued)
    assert above_hair.status == WastageStatus.AMBER
    assert above_hair.direction == "ABOVE"
    assert above_hair.party_at_risk == "JEWELLER"
    assert above_hair.requires_acknowledgement is False

    # Beyond upper AMBER margin -> RED
    upper_margin = _amber_margin_for_edge(band_max)
    assert check_wastage(craft, band_max + upper_margin, issued).status == WastageStatus.AMBER
    above_far = check_wastage(craft, band_max + upper_margin + Decimal("0.01"), issued)
    assert above_far.status == WastageStatus.RED
    assert above_far.requires_acknowledgement is True

    # Below lower AMBER margin (or 0.00%) -> RED
    lower_margin = _amber_margin_for_edge(band_min)
    low_red_pct = max(Decimal("0.00"), band_min - lower_margin - Decimal("0.01"))
    below_far = check_wastage(craft, low_red_pct, issued)
    assert below_far.status == WastageStatus.RED
    assert below_far.party_at_risk == "KARIGAR"
    assert below_far.requires_acknowledgement is True


@pytest.mark.parametrize("craft", list(CraftType))
def test_zero_ghat_flagged_red_for_karigar_protection(craft: CraftType) -> None:
    """0% ghat is allowed (not rejected) but always RED with party_at_risk=KARIGAR."""
    res = check_wastage(craft, Decimal("0.00"), Decimal("54.250"))
    assert res.status == WastageStatus.RED
    assert res.direction == "BELOW"
    assert res.party_at_risk == "KARIGAR"
    assert res.requires_acknowledgement is True
    assert res.allowed_ghat_g == Decimal("0.000")
    assert res.shortfall_g == res.band_min_g
    assert res.message_key == "wastage.zero_ghat"


def test_below_band_karigar_risk_and_custom_bands_override() -> None:
    """1.0% on PLAIN_HANDCRAFTED flags KARIGAR risk; custom band overrides work."""
    low = check_wastage(CraftType.PLAIN_HANDCRAFTED, Decimal("1.00"), Decimal("54.250"))
    assert low.status == WastageStatus.RED
    assert low.direction == "BELOW"
    assert low.party_at_risk == "KARIGAR"
    assert low.shortfall_g == Decimal("1.086")  # 1.628 - 0.542 (ROUND_HALF_EVEN on 0.5425)
    assert low.excess_g == Decimal("0.000")

    custom = {CraftType.CASTING: (Decimal("4.00"), Decimal("5.00"))}
    overridden = check_wastage(CraftType.CASTING, Decimal("4.50"), Decimal("20.000"), bands=custom)
    assert overridden.status == WastageStatus.GREEN
    assert overridden.band_min_pct == Decimal("4.00")
    assert overridden.band_max_pct == Decimal("5.00")


def test_excess_value_inr_with_and_without_rate() -> None:
    """excess_value_inr computes exact rupee value when rate is passed, None otherwise."""
    # CASTING band max = 2.50% -> on 40.000g, band_max_g = 1.000g.
    # At 13.50%, allowed_ghat_g = 5.400g -> excess_g = 4.400g. At INR 8,000/g -> INR 35,200.00.
    with_rate = check_wastage(
        CraftType.CASTING,
        Decimal("13.50"),
        Decimal("40.000"),
        gold_rate_per_g=Decimal("8000"),
    )
    assert with_rate.excess_g == Decimal("4.400")
    assert with_rate.excess_value_inr == Decimal("35200.00")

    without_rate = check_wastage(
        CraftType.CASTING,
        Decimal("13.50"),
        Decimal("40.000"),
    )
    assert without_rate.excess_g == Decimal("4.400")
    assert without_rate.excess_value_inr is None


def test_wastage_input_validation_errors() -> None:
    """Invalid decimals, floats, negative/over-100 ghat, zero weight, and unknown craft raise WastageInputError."""
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, Decimal("-0.01"), Decimal("50.000"))
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, Decimal("100.01"), Decimal("50.000"))
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, Decimal("2.00"), Decimal("0.000"))
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, Decimal("2.00"), Decimal("-10.000"))
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, 2.0, Decimal("50.000"))  # type: ignore[arg-type]
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, Decimal("2.00"), 50.0)  # type: ignore[arg-type]
    with pytest.raises(WastageInputError):
        check_wastage("LASER_WELDING", Decimal("2.00"), Decimal("50.000"))
    with pytest.raises(WastageInputError):
        check_wastage(CraftType.CASTING, Decimal("2.00"), Decimal("50.000"), purity_karat=99)


@pytest.mark.parametrize(
    ("ornament_name", "expected_craft"),
    [
        ("Temple Bangles", CraftType.PLAIN_HANDCRAFTED),
        ("Gold Kada", CraftType.PLAIN_HANDCRAFTED),
        ("22K Rope Chain", CraftType.PLAIN_HANDCRAFTED),
        ("Antique Lakshmi Haar", CraftType.PLAIN_HANDCRAFTED),
        ("Kangan Pair", CraftType.PLAIN_HANDCRAFTED),
        ("Mangalsutra", CraftType.PLAIN_HANDCRAFTED),
        ("Plain Wedding Band", CraftType.PLAIN_HANDCRAFTED),
        ("Filigree Necklace", CraftType.FILIGREE),
        ("Cuttack Tarkashi Pendant", CraftType.FILIGREE),
        ("Jaali Bangle", CraftType.FILIGREE),
        ("Guttapusalu Choker", CraftType.FILIGREE),
        ("Temple Jhumka", CraftType.FILIGREE),
        ("Kundan Jhumka Pair", CraftType.STONE_SETTING),
        ("Jadau Bridal Set", CraftType.STONE_SETTING),
        ("Stone Setting Ring", CraftType.STONE_SETTING),
        ("Die-Cast Ganesh Pendant", CraftType.CASTING),
        ("Casting Ring Batch", CraftType.CASTING),
        ("Sancha Nose Pin", CraftType.CASTING),
        ("Silver Trophy Cup", None),
        ("Custom Mystery Artifact", None),
        ("", None),
        ("   ", None),
    ],
)
def test_suggest_craft_type_cases(ornament_name: str, expected_craft: CraftType | None) -> None:
    """suggest_craft_type maps known English/Hindi/Kannada terms and returns None when unsure."""
    assert suggest_craft_type(ornament_name) == expected_craft


def test_wastage_monotonic_property_500_cases() -> None:
    """Across 500 seeded random pairs, status is monotonic with distance and direction matches band side."""
    rng = random.Random(20261211)
    rank = {WastageStatus.GREEN: 0, WastageStatus.AMBER: 1, WastageStatus.RED: 2}
    crafts = list(CraftType)

    for _ in range(500):
        craft = rng.choice(crafts)
        band_min, band_max = DEFAULT_WASTAGE_BANDS[craft]
        issued = Decimal(rng.randint(1000, 100000)) / Decimal("1000")
        pct_a = Decimal(rng.randint(0, 2500)) / Decimal("100")
        pct_b = Decimal(rng.randint(0, 2500)) / Decimal("100")

        res_a = check_wastage(craft, pct_a, issued)
        res_b = check_wastage(craft, pct_b, issued)

        for pct, res in ((pct_a, res_a), (pct_b, res_b)):
            if band_min <= pct <= band_max:
                assert res.direction == "WITHIN"
                assert res.status == WastageStatus.GREEN
                assert res.party_at_risk == "NONE"
            elif pct > band_max:
                assert res.direction == "ABOVE"
                assert res.party_at_risk == "JEWELLER"
            else:
                assert res.direction == "BELOW"
                assert res.party_at_risk == "KARIGAR"

        # If both are on the same side of the band, larger distance cannot yield a milder status
        def _dist(pct: Decimal) -> Decimal:
            if pct < band_min:
                return band_min - pct
            if pct > band_max:
                return pct - band_max
            return Decimal("0.00")

        if res_a.direction == res_b.direction:
            if _dist(pct_a) <= _dist(pct_b):
                assert rank[res_a.status] <= rank[res_b.status]
            else:
                assert rank[res_b.status] <= rank[res_a.status]


def test_wastage_check_json_serializes_decimals_as_strings() -> None:
    """All weight, percentage, and money fields serialize as JSON strings."""
    res = check_wastage(
        CraftType.CASTING,
        Decimal("12.00"),
        Decimal("54.250"),
        gold_rate_per_g=Decimal("8000"),
    )
    dumped = json.loads(res.model_dump_json())
    for key in (
        "band_min_pct",
        "band_max_pct",
        "ghat_pct",
        "allowed_ghat_g",
        "band_min_g",
        "band_max_g",
        "excess_g",
        "shortfall_g",
        "excess_value_inr",
    ):
        assert isinstance(dumped[key], str), f"Expected {key} to serialize as str, got {type(dumped[key])}"
    assert dumped["allowed_ghat_g"] == "6.510"
    assert dumped["ghat_pct"] == "12.00"
    assert dumped["excess_value_inr"] == "41232.00"


def test_wastage_policy_version_populated_and_tracks_constant(monkeypatch: pytest.MonkeyPatch) -> None:
    """WastageCheck and params expose policy_version and reflect POLICY_VERSION updates."""
    import app.agents.wastage_agent as wa

    res = check_wastage(CraftType.PLAIN_HANDCRAFTED, Decimal("3.50"), Decimal("54.250"))
    assert res.policy_version == wa.POLICY_VERSION
    assert res.params["policy_version"] == wa.POLICY_VERSION
    dumped = json.loads(res.model_dump_json())
    assert dumped["policy_version"] == "2026.12.1-indicative"

    monkeypatch.setattr(wa, "POLICY_VERSION", "2026.12.2-field")
    updated = check_wastage(CraftType.PLAIN_HANDCRAFTED, Decimal("3.50"), Decimal("54.250"))
    assert updated.policy_version == "2026.12.2-field"
    assert updated.params["policy_version"] == "2026.12.2-field"
