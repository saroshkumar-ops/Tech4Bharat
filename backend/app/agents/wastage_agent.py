"""Pure, deterministic Wastage (Ghat) Policy Engine for SwarnaSetu (Task D).

Advisory only: informs both jeweller and karigar without blocking issuance or
settling disputes. Checks both directions—abnormally high ghat risks the jeweller's
gold, while abnormally low ghat forces the karigar (the weaker party) to absorb
real fabrication loss out of pocket.

IMPORTANT: The default craft bands below are indicative benchmarks from the
problem brief and MUST be validated with working karigars and jewellers in the
field. Never present them as legal or industry standards in user-facing text.

No float is permitted anywhere; all arithmetic uses Python Decimal.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any, Literal

from app.models.schemas import CraftType, WastageCheck, WastageStatus

_QUANTUM_3DP = Decimal("0.001")
_QUANTUM_2DP = Decimal("0.01")
_HUNDRED = Decimal("100")

POLICY_VERSION: str = "2026.12.1-indicative"

# AMBER tolerance margin rule:
# Outside the indicative fair band, a ghat percentage is AMBER if its distance from
# the nearest band edge is within max(1.50 percentage points, 25% of that band edge).
# Beyond that margin (or at exactly 0.00%), the status is RED.
AMBER_MIN_MARGIN_PCT = Decimal("1.50")
AMBER_EDGE_RATIO = Decimal("0.25")

# Indicative fair ghat bands (% of issued weight) from the PS 2.2 brief.
# Must be field-validated with working karigars and jewellers; advisory only.
DEFAULT_WASTAGE_BANDS: dict[CraftType, tuple[Decimal, Decimal]] = {
    CraftType.CASTING: (Decimal("1.50"), Decimal("2.50")),
    CraftType.PLAIN_HANDCRAFTED: (Decimal("3.00"), Decimal("4.00")),
    CraftType.FILIGREE: (Decimal("6.00"), Decimal("9.00")),
    CraftType.STONE_SETTING: (Decimal("6.00"), Decimal("9.00")),
}

_CRAFT_LABELS: dict[CraftType, str] = {
    CraftType.CASTING: "casting",
    CraftType.PLAIN_HANDCRAFTED: "plain handcrafted",
    CraftType.FILIGREE: "filigree",
    CraftType.STONE_SETTING: "stone setting",
}

# Ordered most-specific first so e.g. "kundan jhumka" resolves to STONE_SETTING
# and "temple bangles" resolves to PLAIN_HANDCRAFTED.
_CRAFT_KEYWORDS: tuple[tuple[str, CraftType], ...] = (
    ("stone setting", CraftType.STONE_SETTING),
    ("stone-setting", CraftType.STONE_SETTING),
    ("kundan", CraftType.STONE_SETTING),
    ("jadau", CraftType.STONE_SETTING),
    ("polki", CraftType.STONE_SETTING),
    ("navratna", CraftType.STONE_SETTING),
    ("meenakari", CraftType.STONE_SETTING),
    ("pachchikam", CraftType.STONE_SETTING),
    ("gemstone", CraftType.STONE_SETTING),
    ("tarkashi", CraftType.FILIGREE),
    ("filigree", CraftType.FILIGREE),
    ("guttapusalu", CraftType.FILIGREE),
    ("jaali", CraftType.FILIGREE),
    ("jali", CraftType.FILIGREE),
    ("nakshi", CraftType.FILIGREE),
    ("jhumka", CraftType.FILIGREE),
    ("jhumki", CraftType.FILIGREE),
    ("jumka", CraftType.FILIGREE),
    ("die-cast", CraftType.CASTING),
    ("die cast", CraftType.CASTING),
    ("diecast", CraftType.CASTING),
    ("casting", CraftType.CASTING),
    ("sancha", CraftType.CASTING),
    ("wax cast", CraftType.CASTING),
    ("temple bangles", CraftType.PLAIN_HANDCRAFTED),
    ("temple bangle", CraftType.PLAIN_HANDCRAFTED),
    ("plain handcrafted", CraftType.PLAIN_HANDCRAFTED),
    ("handcrafted", CraftType.PLAIN_HANDCRAFTED),
    ("mangalsutra", CraftType.PLAIN_HANDCRAFTED),
    ("wedding band", CraftType.PLAIN_HANDCRAFTED),
    ("bangles", CraftType.PLAIN_HANDCRAFTED),
    ("bangle", CraftType.PLAIN_HANDCRAFTED),
    ("kangan", CraftType.PLAIN_HANDCRAFTED),
    ("kada", CraftType.PLAIN_HANDCRAFTED),
    ("chain", CraftType.PLAIN_HANDCRAFTED),
    ("haar", CraftType.PLAIN_HANDCRAFTED),
    ("thali", CraftType.PLAIN_HANDCRAFTED),
    ("mangalya", CraftType.PLAIN_HANDCRAFTED),
    ("bali", CraftType.PLAIN_HANDCRAFTED),
    ("plain", CraftType.PLAIN_HANDCRAFTED),
)


class WastageInputError(ValueError):
    """Raised when wastage check inputs are invalid, non-Decimal, or out of domain range."""


def _require_decimal(
    value: Any,
    name: str,
    *,
    places: int,
    allow_zero: bool = True,
    max_value: Decimal | None = None,
) -> Decimal:
    """Validate finite non-negative Python Decimal and quantize with ROUND_HALF_EVEN."""
    if not isinstance(value, Decimal):
        raise WastageInputError(f"{name} must be a Python Decimal, got {type(value).__name__}.")
    if not value.is_finite():
        raise WastageInputError(f"{name} must be a finite Decimal.")
    if value < Decimal("0"):
        raise WastageInputError(f"{name} must be non-negative (got {value}).")
    if not allow_zero and value <= Decimal("0"):
        raise WastageInputError(f"{name} must be greater than zero (got {value}).")
    if max_value is not None and value > max_value:
        raise WastageInputError(f"{name} must not exceed {max_value} (got {value}).")
    quantum = Decimal(10) ** -places
    quantized = value.quantize(quantum, rounding=ROUND_HALF_EVEN)
    if not allow_zero and quantized <= Decimal("0"):
        raise WastageInputError(f"{name} rounds to zero at {places} decimal places.")
    return quantized


def _require_craft_type(craft_type: CraftType | str) -> CraftType:
    """Validate and coerce craft_type into a CraftType enum member."""
    if isinstance(craft_type, CraftType):
        return craft_type
    if isinstance(craft_type, str):
        try:
            return CraftType(craft_type)
        except ValueError as exc:
            raise WastageInputError(f"Unknown craft_type: {craft_type!r}.") from exc
    raise WastageInputError(f"Unknown craft_type: {craft_type!r}.")


def _amber_margin_for_edge(edge_pct: Decimal) -> Decimal:
    """Return max(1.50 percentage points, 25% of edge_pct)."""
    return max(AMBER_MIN_MARGIN_PCT, (edge_pct * AMBER_EDGE_RATIO).quantize(_QUANTUM_2DP, rounding=ROUND_HALF_EVEN))


def check_wastage(
    craft_type: CraftType | str,
    ghat_pct: Decimal,
    issued_weight_g: Decimal,
    gold_rate_per_g: Decimal | None = None,
    purity_karat: int | None = None,
    bands: Mapping[CraftType, tuple[Decimal, Decimal]] | None = None,
) -> WastageCheck:
    """Evaluate agreed wastage (ghat) percentage against indicative fair craft bands.

    Returns an advisory ``WastageCheck`` flagging both high ghat (jeweller risk)
    and low/zero ghat (karigar risk), with exact gram/INR figures and a
    localized ``message_key`` + ``params`` for vernacular voice rendering.
    """
    craft = _require_craft_type(craft_type)
    ghat = _require_decimal(ghat_pct, "ghat_pct", places=2, allow_zero=True, max_value=_HUNDRED)
    issued = _require_decimal(issued_weight_g, "issued_weight_g", places=3, allow_zero=False)

    rate: Decimal | None = None
    if gold_rate_per_g is not None:
        rate = _require_decimal(gold_rate_per_g, "gold_rate_per_g", places=2, allow_zero=False)

    if purity_karat is not None:
        if isinstance(purity_karat, bool) or not isinstance(purity_karat, int) or not (1 <= purity_karat <= 24):
            raise WastageInputError(f"purity_karat must be an integer between 1 and 24 (got {purity_karat!r}).")

    active_bands = bands if bands is not None else DEFAULT_WASTAGE_BANDS
    if craft not in active_bands:
        raise WastageInputError(f"No wastage band configured for craft_type {craft.value!r}.")

    raw_min, raw_max = active_bands[craft]
    band_min = _require_decimal(raw_min, "band_min_pct", places=2, allow_zero=True, max_value=_HUNDRED)
    band_max = _require_decimal(raw_max, "band_max_pct", places=2, allow_zero=True, max_value=_HUNDRED)
    if band_min > band_max:
        raise WastageInputError(f"Invalid wastage band for {craft.value}: min {band_min} > max {band_max}.")

    allowed_ghat_g = ((issued * ghat) / _HUNDRED).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
    band_min_g = ((issued * band_min) / _HUNDRED).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
    band_max_g = ((issued * band_max) / _HUNDRED).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)

    excess_g = max(Decimal("0.000"), allowed_ghat_g - band_max_g).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
    shortfall_g = max(Decimal("0.000"), band_min_g - allowed_ghat_g).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)

    excess_value_inr: Decimal | None = None
    if rate is not None:
        excess_value_inr = (excess_g * rate).quantize(_QUANTUM_2DP, rounding=ROUND_HALF_EVEN)

    craft_label = _CRAFT_LABELS[craft]

    if band_min <= ghat <= band_max:
        status = WastageStatus.GREEN
        direction: Literal["WITHIN", "ABOVE", "BELOW"] = "WITHIN"
        party_at_risk: Literal["NONE", "JEWELLER", "KARIGAR"] = "NONE"
        requires_ack = False
        message_key = "wastage.within_band"
        message = (
            f"{ghat}% ghat is within the usual {band_min}-{band_max}% for {craft_label} work "
            f"({allowed_ghat_g}g vs usual {band_min_g}-{band_max_g}g on {issued}g)."
        )
    elif ghat > band_max:
        direction = "ABOVE"
        party_at_risk = "JEWELLER"
        margin = _amber_margin_for_edge(band_max)
        distance = ghat - band_max
        status = WastageStatus.AMBER if distance <= margin else WastageStatus.RED
        requires_ack = status == WastageStatus.RED
        message_key = "wastage.above_band"
        if status == WastageStatus.RED:
            message = (
                f"{ghat}% ghat is well above the usual {band_min}-{band_max}% for {craft_label}. "
                f"On {issued}g this allows {allowed_ghat_g}g of loss, {excess_g}g more than the band maximum. "
                "Please review before issuing."
            )
        else:
            message = (
                f"{ghat}% ghat is slightly above the usual {band_min}-{band_max}% for {craft_label} "
                f"({allowed_ghat_g}g vs {band_min_g}-{band_max_g}g on {issued}g). "
                "Please review before issuing."
            )
    else:
        direction = "BELOW"
        party_at_risk = "KARIGAR"
        if ghat == Decimal("0.00"):
            status = WastageStatus.RED
            requires_ack = True
            message_key = "wastage.zero_ghat"
            message = (
                f"0.00% ghat allows 0.000g loss, below the usual {band_min}-{band_max}% for {craft_label} work. "
                "The karigar bears any real loss out of pocket. Please confirm this is intended."
            )
        else:
            margin = _amber_margin_for_edge(band_min)
            distance = band_min - ghat
            status = WastageStatus.AMBER if distance <= margin else WastageStatus.RED
            requires_ack = status == WastageStatus.RED
            message_key = "wastage.below_band"
            qualifier = "well below" if status == WastageStatus.RED else "below"
            message = (
                f"{ghat}% is {qualifier} the usual {band_min}-{band_max}% for {craft_label} work. "
                f"If the real loss is higher, the karigar bears the difference ({shortfall_g}g below band minimum). "
                "Please confirm this is intended."
            )

    params: dict[str, str] = {
        "policy_version": POLICY_VERSION,
        "status": status.value,
        "direction": direction,
        "craft_type": craft.value,
        "craft_label": craft_label,
        "ghat_pct": format(ghat, "f"),
        "band_min_pct": format(band_min, "f"),
        "band_max_pct": format(band_max, "f"),
        "issued_weight_g": format(issued, "f"),
        "allowed_ghat_g": format(allowed_ghat_g, "f"),
        "band_min_g": format(band_min_g, "f"),
        "band_max_g": format(band_max_g, "f"),
        "excess_g": format(excess_g, "f"),
        "shortfall_g": format(shortfall_g, "f"),
        "party_at_risk": party_at_risk,
    }
    if excess_value_inr is not None:
        params["excess_value_inr"] = format(excess_value_inr, "f")
    if purity_karat is not None:
        params["purity_karat"] = f"{purity_karat}K"

    return WastageCheck(
        policy_version=POLICY_VERSION,
        status=status,
        direction=direction,
        craft_type=craft,
        band_min_pct=band_min,
        band_max_pct=band_max,
        ghat_pct=ghat,
        allowed_ghat_g=allowed_ghat_g,
        band_min_g=band_min_g,
        band_max_g=band_max_g,
        excess_g=excess_g,
        shortfall_g=shortfall_g,
        excess_value_inr=excess_value_inr,
        party_at_risk=party_at_risk,
        message=message,
        requires_acknowledgement=requires_ack,
        message_key=message_key,
        params=params,
    )


def suggest_craft_type(ornament_type: str) -> CraftType | None:
    """Suggest a CraftType from an ornament description using curated keywords.

    Handles English terms plus common Hindi/Kannada jewellery transliterations.
    Returns ``None`` when unsure rather than guessing blindly.
    """
    if not isinstance(ornament_type, str):
        return None
    normalized = " ".join(ornament_type.strip().lower().split())
    if not normalized:
        return None

    for keyword, craft in _CRAFT_KEYWORDS:
        pattern = rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])"
        if re.search(pattern, normalized):
            return craft
    return None
