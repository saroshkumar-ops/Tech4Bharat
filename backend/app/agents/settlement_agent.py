"""Pure, deterministic settlement engine for SwarnaSetu (Task B).

Contains:
1. Zero-drift Decimal & integer-milligram return reconciliation (`reconcile`, `ghat_fairness_note`).
2. Dual-party approval state machine (`TRANSITIONS`, `transition`, `apply_approval`).
3. KariKosh trust score engine (`compute_kari_kosh_score`, `score_delta_for_settlement`).

All functions are pure and deterministic: no database I/O, network calls, or wall-clock lookups.
Python `float` is strictly rejected everywhere.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.config import settings
from app.models.schemas import (
    JobStatus,
    PctDecimal,
    SettlementResult,
    WeightDecimal,
)

_QUANTUM_3DP = Decimal("0.001")
_QUANTUM_2DP = Decimal("0.01")
_QUANTUM_INT = Decimal("1")
_MG_PER_GRAM = Decimal("1000")
_IMPOSSIBLE_RETURN_FACTOR = Decimal("1.05")

# KariKosh scoring weights and saturation constants (max positive = 100 pts)
WEIGHT_CLEAN_SETTLEMENTS: int = 50
WEIGHT_ON_TIME_DELIVERY: int = 25
WEIGHT_GOLD_VOLUME: int = 15
WEIGHT_JOB_CONSISTENCY: int = 10
WEIGHT_VOLUME_AND_CONSISTENCY: int = WEIGHT_GOLD_VOLUME + WEIGHT_JOB_CONSISTENCY
DISPUTE_PENALTY_PTS: int = 12

CLEAN_SATURATION_K = Decimal("2.5")
ON_TIME_CONFIDENCE_JOBS = Decimal("5")
GOLD_VOLUME_SATURATION_G = Decimal("150")
JOB_CONSISTENCY_SATURATION_K = Decimal("8")

LOAN_READINESS_GOOD_THRESHOLD: int = 50
LOAN_READINESS_EXCELLENT_THRESHOLD: int = 80


class SettlementInputError(ValueError):
    """Raised when reconciliation inputs are non-Decimal, negative, or physically implausible."""


class InvalidTransition(ValueError):
    """Raised when a job order state transition or approval action is illegal."""


class StaleApprovalRevision(InvalidTransition):
    """Raised when an approval targets an outdated or mismatched return_revision."""


def _require_decimal(value: Any, name: str, *, allow_zero: bool = True, quantize_3dp: bool = True) -> Decimal:
    """Strictly validate that value is a finite, non-negative Python Decimal."""
    if not isinstance(value, Decimal):
        raise SettlementInputError(
            f"{name} must be a Python Decimal, got {type(value).__name__}."
        )
    if not value.is_finite():
        raise SettlementInputError(f"{name} must be a finite Decimal.")
    if value < Decimal("0"):
        raise SettlementInputError(f"{name} must be non-negative (got {value}).")
    if not allow_zero and value <= Decimal("0"):
        raise SettlementInputError(f"{name} must be greater than zero (got {value}).")
    return value.quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN) if quantize_3dp else value


def _to_mg(grams: Decimal) -> int:
    """Convert a 3-dp Decimal gram weight to an exact integer milligram count."""
    return int((grams * _MG_PER_GRAM).to_integral_exact(rounding=ROUND_HALF_EVEN))


def reconcile(
    issued_g: Decimal,
    ornament_g: Decimal,
    scrap_g: Decimal,
    agreed_ghat_g: Decimal,
    tolerance_g: Decimal | None = None,
    gold_rate_per_g: Decimal | None = None,
) -> SettlementResult:
    """Reconcile issued gold against ornament, scrap/hawa, and agreed ghat.

    Identity: ``issued == ornament + scrap + agreed_ghat`` within ``±tolerance_g``.
    Sign convention for ``variance_g = issued - (ornament + scrap + agreed_ghat)``:
    - ``variance_g > 0``: UNACCOUNTED DEFICIT (less returned than agreed).
    - ``variance_g < 0``: SURPLUS (more returned than issued minus agreed ghat).
    - ``|variance_mg| <= tolerance_mg``: ``BALANCED``, else ``DISPUTE_FLAGGED``.
    """
    issued = _require_decimal(issued_g, "issued_g", allow_zero=False)
    ornament = _require_decimal(ornament_g, "ornament_g")
    scrap = _require_decimal(scrap_g, "scrap_g")
    agreed_ghat = _require_decimal(agreed_ghat_g, "agreed_ghat_g")
    effective_tolerance = settings.SETTLEMENT_TOLERANCE_G if tolerance_g is None else tolerance_g
    tolerance = _require_decimal(effective_tolerance, "tolerance_g")

    rate: Decimal | None = None
    if gold_rate_per_g is not None:
        rate = _require_decimal(gold_rate_per_g, "gold_rate_per_g", quantize_3dp=False)

    total_physical_return = ornament + scrap
    if total_physical_return > issued * _IMPOSSIBLE_RETURN_FACTOR:
        raise SettlementInputError(
            f"Impossible return weight: ornament + scrap ({total_physical_return}g) exceeds "
            f"issued gold ({issued}g) by more than 5%. Please re-weigh before submitting."
        )

    issued_mg = _to_mg(issued)
    ornament_mg = _to_mg(ornament)
    scrap_mg = _to_mg(scrap)
    agreed_ghat_mg = _to_mg(agreed_ghat)
    tolerance_mg = _to_mg(tolerance)

    variance_mg = issued_mg - (ornament_mg + scrap_mg + agreed_ghat_mg)
    variance_g = (Decimal(variance_mg) / _MG_PER_GRAM).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)

    if abs(variance_mg) <= tolerance_mg:
        status: Literal["BALANCED", "DISPUTE_FLAGGED"] = "BALANCED"
    else:
        status = "DISPUTE_FLAGGED"

    if variance_mg > 0:
        direction: Literal["DEFICIT", "SURPLUS", "NONE"] = "DEFICIT"
        deficit_mg = variance_mg
        surplus_mg = 0
    elif variance_mg < 0:
        direction = "SURPLUS"
        deficit_mg = 0
        surplus_mg = abs(variance_mg)
    else:
        direction = "NONE"
        deficit_mg = 0
        surplus_mg = 0

    implied_actual_loss_g = (issued - ornament - scrap).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
    loss_pct_of_issued = ((implied_actual_loss_g / issued) * Decimal("100")).quantize(
        _QUANTUM_2DP, rounding=ROUND_HALF_EVEN
    )

    if agreed_ghat > Decimal("0.000"):
        ghat_used_pct = ((implied_actual_loss_g / agreed_ghat) * Decimal("100")).quantize(
            _QUANTUM_2DP, rounding=ROUND_HALF_EVEN
        )
    elif implied_actual_loss_g == Decimal("0.000"):
        ghat_used_pct = Decimal("0.00")
    elif implied_actual_loss_g > Decimal("0.000"):
        ghat_used_pct = Decimal("100.00")
    else:
        ghat_used_pct = Decimal("-100.00")

    value_at_risk_inr: Decimal | None = None
    if rate is not None:
        value_at_risk_inr = (abs(variance_g) * rate).quantize(_QUANTUM_2DP, rounding=ROUND_HALF_EVEN)

    if status == "BALANCED":
        if variance_mg == 0:
            message = (
                f"Balanced: 0.000g variance (0 mg), within ±{tolerance}g tolerance. "
                "Ready for dual-party approval."
            )
        elif direction == "DEFICIT":
            message = (
                f"Balanced: {variance_g}g deficit ({deficit_mg} mg), within ±{tolerance}g tolerance. "
                "Ready for dual-party approval."
            )
        else:
            message = (
                f"Balanced: {abs(variance_g)}g surplus ({surplus_mg} mg), within ±{tolerance}g tolerance. "
                "Ready for dual-party approval."
            )
    else:
        if direction == "DEFICIT":
            message = (
                f"Dispute flagged: {variance_g}g unaccounted deficit ({deficit_mg} mg) "
                f"exceeds ±{tolerance}g tolerance."
            )
        else:
            message = (
                f"Dispute flagged: {abs(variance_g)}g surplus ({surplus_mg} mg) "
                f"exceeds ±{tolerance}g tolerance."
            )
        if value_at_risk_inr is not None:
            message = f"{message} Value at risk: INR {value_at_risk_inr}."

    return SettlementResult(
        issued_g=issued,
        ornament_g=ornament,
        scrap_g=scrap,
        agreed_ghat_g=agreed_ghat,
        variance_g=variance_g,
        status=status,
        deficit_mg=deficit_mg,
        surplus_mg=surplus_mg,
        direction=direction,
        implied_actual_loss_g=implied_actual_loss_g,
        loss_pct_of_issued=loss_pct_of_issued,
        ghat_used_pct=ghat_used_pct,
        value_at_risk_inr=value_at_risk_inr,
        message=message,
    )


def ghat_fairness_note(
    issued_g: Decimal,
    ornament_g: Decimal,
    scrap_g: Decimal,
    agreed_ghat_g: Decimal,
) -> str:
    """Provide neutral transparency info comparing actual gold loss against agreed ghat."""
    issued = _require_decimal(issued_g, "issued_g", allow_zero=False)
    ornament = _require_decimal(ornament_g, "ornament_g")
    scrap = _require_decimal(scrap_g, "scrap_g")
    agreed_ghat = _require_decimal(agreed_ghat_g, "agreed_ghat_g")

    actual_loss_g = (issued - ornament - scrap).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
    if actual_loss_g < agreed_ghat:
        saved_g = (agreed_ghat - actual_loss_g).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
        saved_mg = _to_mg(saved_g)
        return (
            f"Transparency note: Actual gold loss ({actual_loss_g}g) is {saved_g}g ({saved_mg} mg) "
            f"less than agreed ghat ({agreed_ghat}g); the jeweller retains this difference."
        )
    if actual_loss_g == agreed_ghat:
        return (
            f"Transparency note: Actual gold loss ({actual_loss_g}g) matches the agreed ghat "
            f"({agreed_ghat}g) exactly."
        )
    excess_g = (actual_loss_g - agreed_ghat).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
    excess_mg = _to_mg(excess_g)
    return (
        f"Transparency note: Actual gold loss ({actual_loss_g}g) exceeds agreed ghat "
        f"({agreed_ghat}g) by {excess_g}g ({excess_mg} mg)."
    )


TRANSITIONS: dict[tuple[JobStatus, str], JobStatus] = {
    (JobStatus.PENDING_KARIGAR_SIGN, "karigar_confirm"): JobStatus.IN_PROGRESS,
    (JobStatus.IN_PROGRESS, "submit_return"): JobStatus.RETURN_SUBMITTED,
    (JobStatus.RETURN_SUBMITTED, "reconcile_balanced"): JobStatus.PENDING_SETTLEMENT_APPROVAL,
    (JobStatus.RETURN_SUBMITTED, "reconcile_flagged"): JobStatus.DISPUTE_FLAGGED,
    (JobStatus.PENDING_SETTLEMENT_APPROVAL, "both_approved"): JobStatus.SETTLED,
    (JobStatus.DISPUTE_FLAGGED, "re_weigh_submitted"): JobStatus.RETURN_SUBMITTED,
    (JobStatus.DISPUTE_FLAGGED, "both_approved_with_variance"): JobStatus.SETTLED,
}


def transition(current_status: JobStatus, action: str) -> JobStatus:
    """Validate and execute a pure job status state transition."""
    if not isinstance(current_status, JobStatus):
        raise InvalidTransition(f"Invalid current_status: {current_status!r}")
    key = (current_status, action)
    if key not in TRANSITIONS:
        raise InvalidTransition(
            f"Illegal transition: cannot perform action {action!r} from status {current_status.value!r}."
        )
    return TRANSITIONS[key]


@dataclass(frozen=True)
class ReturnState:
    """Immutable result of recording or resubmitting a gold return revision."""

    status: JobStatus
    return_revision: int
    returned_ornament_g: Decimal
    returned_scrap_g: Decimal
    jeweller_approved_at: datetime | None = None
    karigar_approved_at: datetime | None = None
    settlement_hash: str | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class ApprovalState:
    """Immutable result of recording a party's approval on a job order."""

    status: JobStatus
    jeweller_approved_at: datetime | None = None
    karigar_approved_at: datetime | None = None
    both_approved: bool = False
    accepted_variance: bool = False
    return_revision: int = 0


def _read_state_attr(state: Mapping[str, Any] | Any, key: str) -> Any:
    if isinstance(state, Mapping):
        return state.get(key)
    return getattr(state, key, None)


def register_return(
    job_state: Mapping[str, Any] | Any,
    ornament_g: Decimal,
    scrap_g: Decimal,
    now: datetime,
) -> ReturnState:
    """Record or resubmit returned weights, bump return_revision, and invalidate prior approvals."""
    if not isinstance(now, datetime):
        raise TypeError("now must be a datetime instance.")
    ornament = _require_decimal(ornament_g, "ornament_g")
    scrap = _require_decimal(scrap_g, "scrap_g")

    raw_status = _read_state_attr(job_state, "status")
    current_status = raw_status if isinstance(raw_status, JobStatus) else JobStatus(raw_status)
    raw_rev = _read_state_attr(job_state, "return_revision")
    current_revision = 0 if raw_rev is None else int(raw_rev)

    if current_status == JobStatus.IN_PROGRESS:
        next_status = transition(current_status, "submit_return")
    elif current_status == JobStatus.DISPUTE_FLAGGED:
        next_status = transition(current_status, "re_weigh_submitted")
    elif current_status in (JobStatus.RETURN_SUBMITTED, JobStatus.PENDING_SETTLEMENT_APPROVAL):
        next_status = JobStatus.RETURN_SUBMITTED
    else:
        raise InvalidTransition(
            f"Cannot record return from status {current_status.value!r}."
        )

    return ReturnState(
        status=next_status,
        return_revision=current_revision + 1,
        returned_ornament_g=ornament,
        returned_scrap_g=scrap,
        jeweller_approved_at=None,
        karigar_approved_at=None,
        settlement_hash=None,
        updated_at=now,
    )


def apply_approval(
    job_state: Mapping[str, Any] | Any,
    party: Literal["jeweller", "karigar"],
    now: datetime,
    approving_revision: int | None = None,
) -> ApprovalState:
    """Record a single party's approval for the current return_revision; settle only when BOTH approve."""
    if party not in ("jeweller", "karigar"):
        raise InvalidTransition(f"Unsupported approval party: {party!r}")
    if not isinstance(now, datetime):
        raise TypeError("now must be a datetime instance.")

    raw_status = _read_state_attr(job_state, "status")
    current_status = raw_status if isinstance(raw_status, JobStatus) else JobStatus(raw_status)
    if current_status not in (JobStatus.PENDING_SETTLEMENT_APPROVAL, JobStatus.DISPUTE_FLAGGED):
        raise InvalidTransition(
            f"Approvals are only allowed in PENDING_SETTLEMENT_APPROVAL or DISPUTE_FLAGGED, "
            f"not {current_status.value!r}."
        )

    raw_rev = _read_state_attr(job_state, "return_revision")
    current_revision = 0 if raw_rev is None else int(raw_rev)
    if approving_revision is not None:
        if isinstance(approving_revision, bool) or not isinstance(approving_revision, int):
            raise StaleApprovalRevision(f"Invalid approving_revision: {approving_revision!r}.")
        if approving_revision != current_revision:
            raise StaleApprovalRevision(
                f"Stale approval revision {approving_revision}; current return_revision is {current_revision}."
            )

    jeweller_at = _read_state_attr(job_state, "jeweller_approved_at")
    karigar_at = _read_state_attr(job_state, "karigar_approved_at")

    if party == "jeweller":
        jeweller_at = jeweller_at or now
    else:
        karigar_at = karigar_at or now

    both_present = (jeweller_at is not None) and (karigar_at is not None)
    if not both_present:
        return ApprovalState(
            status=current_status,
            jeweller_approved_at=jeweller_at,
            karigar_approved_at=karigar_at,
            both_approved=False,
            accepted_variance=False,
            return_revision=current_revision,
        )

    if current_status == JobStatus.PENDING_SETTLEMENT_APPROVAL:
        next_status = transition(current_status, "both_approved")
        accepted_variance = False
    else:
        next_status = transition(current_status, "both_approved_with_variance")
        accepted_variance = True

    return ApprovalState(
        status=next_status,
        jeweller_approved_at=jeweller_at,
        karigar_approved_at=karigar_at,
        both_approved=True,
        accepted_variance=accepted_variance,
        return_revision=current_revision,
    )


class KariKoshStats(BaseModel):
    """Input metrics used to compute a karigar's KariKosh Trust Score."""

    jobs_completed: int = Field(default=0, ge=0)
    on_time_deliveries: int = Field(default=0, ge=0)
    total_gold_handled_g: WeightDecimal = Decimal("0.000")
    jobs_disputed: int = Field(default=0, ge=0)
    disputes_resolved_against_karigar: int = Field(default=0, ge=0)


class KariKoshBreakdown(BaseModel):
    """Explainable KariKosh Trust Score breakdown and loan readiness tier."""

    score: int = Field(..., ge=0, le=100)
    loan_readiness: Literal["BUILDING", "GOOD", "EXCELLENT"]
    clean_settlements_pts: int = Field(..., ge=0, le=WEIGHT_CLEAN_SETTLEMENTS)
    on_time_pts: int = Field(..., ge=0, le=WEIGHT_ON_TIME_DELIVERY)
    volume_consistency_pts: int = Field(..., ge=0, le=WEIGHT_VOLUME_AND_CONSISTENCY)
    dispute_penalty_pts: int = Field(..., ge=0)
    raw_score_unclamped: int
    on_time_rate: PctDecimal
    explanation: str


class ScoreDelta(BaseModel):
    """Preview of KariKosh score increment after settling a job."""

    previous_score: int = Field(..., ge=0, le=100)
    new_score: int = Field(..., ge=0, le=100)
    delta: int
    previous_loan_readiness: Literal["BUILDING", "GOOD", "EXCELLENT"]
    new_loan_readiness: Literal["BUILDING", "GOOD", "EXCELLENT"]
    previous_breakdown: KariKoshBreakdown
    new_breakdown: KariKoshBreakdown


def _coerce_stats(stats: KariKoshStats | Mapping[str, Any] | Any) -> KariKoshStats:
    if isinstance(stats, KariKoshStats):
        return stats
    if isinstance(stats, Mapping):
        return KariKoshStats.model_validate(stats)
    return KariKoshStats(
        jobs_completed=getattr(stats, "jobs_completed", 0),
        on_time_deliveries=getattr(stats, "on_time_deliveries", 0),
        total_gold_handled_g=getattr(stats, "total_gold_handled_g", Decimal("0.000")),
        jobs_disputed=getattr(stats, "jobs_disputed", 0),
        disputes_resolved_against_karigar=getattr(stats, "disputes_resolved_against_karigar", 0),
    )


def _loan_readiness_for_score(score: int) -> Literal["BUILDING", "GOOD", "EXCELLENT"]:
    if score >= LOAN_READINESS_EXCELLENT_THRESHOLD:
        return "EXCELLENT"
    if score >= LOAN_READINESS_GOOD_THRESHOLD:
        return "GOOD"
    return "BUILDING"


def compute_kari_kosh_score(stats: KariKoshStats | Mapping[str, Any] | Any) -> KariKoshBreakdown:
    """Compute explainable 0-100 KariKosh Trust Score using pure Decimal arithmetic.

    Fairness rule: ``jobs_disputed`` (flagged disputes) does NOT reduce the score.
    Only ``disputes_resolved_against_karigar`` applies a penalty.
    """
    coerced = _coerce_stats(stats)
    jobs = Decimal(coerced.jobs_completed)
    on_time = Decimal(min(coerced.on_time_deliveries, coerced.jobs_completed))
    gold = coerced.total_gold_handled_g
    resolved_against = coerced.disputes_resolved_against_karigar

    clean_jobs = Decimal(max(0, coerced.jobs_completed - resolved_against))
    if clean_jobs > Decimal("0"):
        clean_pts_dec = (Decimal(WEIGHT_CLEAN_SETTLEMENTS) * clean_jobs) / (clean_jobs + CLEAN_SATURATION_K)
        clean_pts = int(clean_pts_dec.quantize(_QUANTUM_INT, rounding=ROUND_HALF_EVEN))
    else:
        clean_pts = 0

    if coerced.jobs_completed > 0:
        on_time_rate = ((on_time / jobs) * Decimal("100")).quantize(_QUANTUM_2DP, rounding=ROUND_HALF_EVEN)
        confidence = min(Decimal("1"), jobs / ON_TIME_CONFIDENCE_JOBS)
        on_time_pts_dec = Decimal(WEIGHT_ON_TIME_DELIVERY) * (on_time / jobs) * confidence
        on_time_pts = int(on_time_pts_dec.quantize(_QUANTUM_INT, rounding=ROUND_HALF_EVEN))
    else:
        on_time_rate = Decimal("0.00")
        on_time_pts = 0

    gold_pts_dec = (
        (Decimal(WEIGHT_GOLD_VOLUME) * gold) / (gold + GOLD_VOLUME_SATURATION_G)
        if gold > Decimal("0")
        else Decimal("0")
    )
    consistency_pts_dec = (
        (Decimal(WEIGHT_JOB_CONSISTENCY) * jobs) / (jobs + JOB_CONSISTENCY_SATURATION_K)
        if jobs > Decimal("0")
        else Decimal("0")
    )
    volume_consistency_pts = int(
        (gold_pts_dec + consistency_pts_dec).quantize(_QUANTUM_INT, rounding=ROUND_HALF_EVEN)
    )

    dispute_penalty_pts = resolved_against * DISPUTE_PENALTY_PTS
    raw_score_unclamped = clean_pts + on_time_pts + volume_consistency_pts - dispute_penalty_pts
    score = max(0, min(100, raw_score_unclamped))
    loan_readiness = _loan_readiness_for_score(score)

    explanation = (
        f"Clean settlements: +{clean_pts}/{WEIGHT_CLEAN_SETTLEMENTS}, "
        f"On-time delivery: +{on_time_pts}/{WEIGHT_ON_TIME_DELIVERY}, "
        f"Volume & consistency: +{volume_consistency_pts}/{WEIGHT_VOLUME_AND_CONSISTENCY}, "
        f"Resolved-against disputes penalty: -{dispute_penalty_pts}."
    )

    return KariKoshBreakdown(
        score=score,
        loan_readiness=loan_readiness,
        clean_settlements_pts=clean_pts,
        on_time_pts=on_time_pts,
        volume_consistency_pts=volume_consistency_pts,
        dispute_penalty_pts=dispute_penalty_pts,
        raw_score_unclamped=raw_score_unclamped,
        on_time_rate=on_time_rate,
        explanation=explanation,
    )


def score_delta_for_settlement(
    stats: KariKoshStats | Mapping[str, Any] | Any,
    *,
    settled_gold_g: Decimal,
    on_time: bool = True,
    resolved_against_karigar: bool = False,
) -> ScoreDelta:
    """Preview the KariKosh score increment resulting from settling an order."""
    gold_delta = _require_decimal(settled_gold_g, "settled_gold_g")
    before_stats = _coerce_stats(stats)
    before = compute_kari_kosh_score(before_stats)

    after_stats = KariKoshStats(
        jobs_completed=before_stats.jobs_completed + 1,
        on_time_deliveries=before_stats.on_time_deliveries + (1 if on_time else 0),
        total_gold_handled_g=before_stats.total_gold_handled_g + gold_delta,
        jobs_disputed=before_stats.jobs_disputed + (1 if resolved_against_karigar else 0),
        disputes_resolved_against_karigar=(
            before_stats.disputes_resolved_against_karigar + (1 if resolved_against_karigar else 0)
        ),
    )
    after = compute_kari_kosh_score(after_stats)

    return ScoreDelta(
        previous_score=before.score,
        new_score=after.score,
        delta=after.score - before.score,
        previous_loan_readiness=before.loan_readiness,
        new_loan_readiness=after.loan_readiness,
        previous_breakdown=before,
        new_breakdown=after,
    )
