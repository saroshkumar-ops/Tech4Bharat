"""Pydantic v2 schemas and domain enums for SwarnaSetu.

All weight, percentage, and monetary fields strictly use Python `Decimal`,
reject Python `float` inputs, quantize deterministically via `ROUND_HALF_EVEN`,
and serialize as strings in JSON outputs to prevent precision loss.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, model_validator


class JobStatus(str, Enum):
    """Lifecycle status of a gold job-work order."""

    PENDING_KARIGAR_SIGN = "PENDING_KARIGAR_SIGN"
    IN_PROGRESS = "IN_PROGRESS"
    RETURN_SUBMITTED = "RETURN_SUBMITTED"
    PENDING_SETTLEMENT_APPROVAL = "PENDING_SETTLEMENT_APPROVAL"
    SETTLED = "SETTLED"
    DISPUTE_FLAGGED = "DISPUTE_FLAGGED"


class Milestone(str, Enum):
    """Workshop fabrication stage for an active order."""

    ISSUED = "ISSUED"
    CASTING = "CASTING"
    SETTING = "SETTING"
    POLISHING = "POLISHING"
    READY = "READY"


class CraftType(str, Enum):
    """Jewellery craft category used for fair wastage (ghat) benchmarking."""

    CASTING = "CASTING"
    PLAIN_HANDCRAFTED = "PLAIN_HANDCRAFTED"
    FILIGREE = "FILIGREE"
    STONE_SETTING = "STONE_SETTING"


class Language(str, Enum):
    """Supported vernacular languages for voice contracts."""

    KN = "KN"
    HI = "HI"
    TE = "TE"


class WastageStatus(str, Enum):
    """Policy check status for agreed wastage (ghat) percentage."""

    GREEN = "GREEN"
    AMBER = "AMBER"
    RED = "RED"


class LedgerEventType(str, Enum):
    """Append-only event types recorded in the SHA-256 hash-chained ledger."""

    JOB_ISSUED = "JOB_ISSUED"
    KARIGAR_CONFIRMED = "KARIGAR_CONFIRMED"
    MILESTONE_UPDATED = "MILESTONE_UPDATED"
    RETURN_SUBMITTED = "RETURN_SUBMITTED"
    JEWELLER_APPROVED = "JEWELLER_APPROVED"
    KARIGAR_APPROVED = "KARIGAR_APPROVED"
    SETTLED = "SETTLED"
    DISPUTE_FLAGGED = "DISPUTE_FLAGGED"


def _parse_decimal(
    value: Any,
    *,
    places: int,
    allow_negative: bool = False,
    strictly_positive: bool = False,
    max_value: Decimal | None = None,
) -> Decimal:
    """Validate and quantize a Decimal input while rejecting floats and NaN/Inf."""
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid Decimal value.")
    if isinstance(value, float):
        raise ValueError("Float values are not allowed; provide a Decimal or string.")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (int, str)):
        raw = value.strip() if isinstance(value, str) else value
        if raw == "":
            raise ValueError("Empty string is not a valid Decimal value.")
        try:
            dec = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    else:
        raise ValueError(f"Unsupported type for Decimal field: {type(value).__name__}")

    if not dec.is_finite():
        raise ValueError("Decimal value must be finite.")
    if not allow_negative and dec < Decimal("0"):
        raise ValueError("Value must be non-negative.")
    if strictly_positive and dec <= Decimal("0"):
        raise ValueError("Value must be greater than zero.")
    if max_value is not None and dec > max_value:
        raise ValueError(f"Value must not exceed {max_value}.")

    quantum = Decimal(10) ** -places
    quantized = dec.quantize(quantum, rounding=ROUND_HALF_EVEN)
    if strictly_positive and quantized <= Decimal("0"):
        raise ValueError("Value must be greater than zero at the configured precision.")
    return quantized


def _validate_weight(value: Any) -> Decimal:
    return _parse_decimal(value, places=3, allow_negative=False)


def _validate_positive_weight(value: Any) -> Decimal:
    return _parse_decimal(value, places=3, allow_negative=False, strictly_positive=True)


def _validate_signed_weight(value: Any) -> Decimal:
    return _parse_decimal(value, places=3, allow_negative=True)


def _validate_percentage(value: Any) -> Decimal:
    return _parse_decimal(value, places=2, allow_negative=False, max_value=Decimal("100.00"))


def _validate_signed_rate(value: Any) -> Decimal:
    return _parse_decimal(value, places=2, allow_negative=True)


def _validate_money(value: Any) -> Decimal:
    return _parse_decimal(value, places=2, allow_negative=False)


def _validate_confidence(value: Any) -> Decimal:
    return _parse_decimal(value, places=2, allow_negative=False, max_value=Decimal("1.00"))


def _serialize_decimal(value: Decimal) -> str:
    return format(value, "f")


WeightDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_weight),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]

PositiveWeightDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_positive_weight),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]

SignedWeightDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_signed_weight),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]

PctDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_percentage),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]

SignedRateDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_signed_rate),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]

MoneyDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_money),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]

ConfidenceDecimal = Annotated[
    Decimal,
    BeforeValidator(_validate_confidence),
    PlainSerializer(_serialize_decimal, return_type=str, when_used="json"),
]


class OcrResult(BaseModel):
    """Structured extraction returned by Vision OCR (candidate values requiring human confirmation)."""

    weight_grams: PositiveWeightDecimal
    purity_karat: str = Field(..., min_length=1, max_length=16)
    ornament_type: str = Field(..., min_length=1, max_length=120)
    notes: str | None = None
    confidence: ConfidenceDecimal
    suggested_craft_type: CraftType | None = None
    requires_human_confirmation: bool = True
    prompt_version: str | None = None


VisionFailureCode = Literal[
    "TIMEOUT",
    "PROVIDER_ERROR",
    "MALFORMED_OUTPUT",
    "INVALID_IMAGE",
    "UNSUPPORTED_MIME",
    "IMAGE_TOO_LARGE",
]

VisionIssueCode = Literal[
    "SCALE_UNREADABLE",
    "UNKNOWN_UNIT",
    "UNIT_CONVERTED",
    "PURITY_MISSING",
    "PURITY_NOT_STANDARD",
    "WEIGHT_CONFLICT_BETWEEN_IMAGES",
    "LOW_PRECISION",
    "AMBIGUOUS_DISPLAY",
    "INVALID_DUE_DATE",
    "MODEL_UNAVAILABLE",
]


class ExtractionIssue(BaseModel):
    """Typed non-fatal warning or ambiguity recorded during Vision OCR."""

    code: VisionIssueCode
    field: str | None = None
    message: str


class EvidenceRef(BaseModel):
    """Provenance reference for a validated, content-addressed uploaded image."""

    digest: str = Field(..., min_length=64, max_length=64)
    path: str
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: int = Field(..., ge=1)
    saved_at: datetime


class ScaleReadingResult(BaseModel):
    """Candidate digital scale extraction (never authoritative until human confirms)."""

    status: Literal["OK", "PARTIAL", "FAILED"]
    failure_code: VisionFailureCode | None = None
    message: str
    prompt_version: str
    evidence_digest: str | None = None
    weight_grams: WeightDecimal | None = None
    raw_value: str | None = None
    unit_as_shown: str | None = None
    raw_display_text: str | None = None
    ambiguity_flags: list[str] = Field(default_factory=list)
    precision_warning: bool = False
    issues: list[ExtractionIssue] = Field(default_factory=list)
    requires_human_confirmation: bool = True


class ChitReadingResult(BaseModel):
    """Candidate handwritten/printed order chit extraction (untrusted text data)."""

    status: Literal["OK", "PARTIAL", "FAILED"]
    failure_code: VisionFailureCode | None = None
    message: str
    prompt_version: str
    evidence_digest: str | None = None
    purity_karat: str | None = None
    ornament_type: str | None = None
    weight_grams: WeightDecimal | None = None
    requested_ghat_pct: PctDecimal | None = None
    piece_rate_wage: MoneyDecimal | None = None
    due_date: date | None = None
    karigar_name: str | None = None
    notes: str | None = None
    field_sources: dict[str, Literal["chit"]] = Field(default_factory=dict)
    issues: list[ExtractionIssue] = Field(default_factory=list)
    requires_human_confirmation: bool = True


class IssueCandidates(BaseModel):
    """Combined candidate extraction from scale and optional chit images."""

    status: Literal["OK", "PARTIAL", "FAILED"]
    failure_code: VisionFailureCode | None = None
    message: str
    prompt_version: str
    evidence_digests: dict[str, str] = Field(default_factory=dict)
    weight_grams: WeightDecimal | None = None
    purity_karat: str | None = None
    ornament_type: str | None = None
    notes: str | None = None
    requested_ghat_pct: PctDecimal | None = None
    piece_rate_wage: MoneyDecimal | None = None
    due_date: date | None = None
    karigar_name: str | None = None
    ocr_result: OcrResult | None = None
    scale_reading: ScaleReadingResult | None = None
    chit_reading: ChitReadingResult | None = None
    field_status: dict[str, Literal["CANDIDATE", "MISSING", "CONFLICT"]] = Field(default_factory=dict)
    issues: list[ExtractionIssue] = Field(default_factory=list)
    suggested_craft_type: CraftType | None = None
    requires_human_confirmation: bool = True


class IssueJobRequest(BaseModel):
    """Payload to issue a new gold job-work order to a karigar."""

    jeweller_id: int = Field(default=1, ge=1)
    karigar_id: int = Field(..., ge=1)
    ornament_type: str = Field(..., min_length=1, max_length=120)
    craft_type: CraftType
    purity_karat: str = Field(..., min_length=1, max_length=16)
    issued_weight_g: PositiveWeightDecimal
    agreed_ghat_pct: PctDecimal
    piece_rate_wage: MoneyDecimal = Decimal("0.00")
    due_date: datetime
    scale_photo_path: str | None = None
    scale_evidence_digest: str | None = Field(default=None, min_length=64, max_length=64)
    chit_evidence_digest: str | None = Field(default=None, min_length=64, max_length=64)
    notes: str | None = None
    wastage_acknowledged: bool = False


class WastageCheck(BaseModel):
    """Advisory wastage (ghat) policy evaluation for both jeweller and karigar."""

    policy_version: str = "2026.12.1-indicative"
    status: WastageStatus
    direction: Literal["WITHIN", "ABOVE", "BELOW"]
    craft_type: CraftType
    band_min_pct: PctDecimal
    band_max_pct: PctDecimal
    ghat_pct: PctDecimal
    allowed_ghat_g: WeightDecimal
    agreed_ghat_g: WeightDecimal | None = None
    band_min_g: WeightDecimal
    band_max_g: WeightDecimal
    excess_g: WeightDecimal
    shortfall_g: WeightDecimal
    excess_value_inr: MoneyDecimal | None = None
    party_at_risk: Literal["NONE", "JEWELLER", "KARIGAR"]
    message: str
    requires_acknowledgement: bool
    message_key: str
    params: dict[str, str]

    @model_validator(mode="after")
    def _populate_agreed_ghat_alias(self) -> WastageCheck:
        """Keep `agreed_ghat_g` aligned with `allowed_ghat_g` for frontend PolicyCheck."""
        if self.agreed_ghat_g is None:
            self.agreed_ghat_g = self.allowed_ghat_g
        return self


class WastageCheckRequest(BaseModel):
    """Stateless advisory wastage policy check request (accepts wastage_pct or ghat_pct)."""

    craft_type: CraftType
    issued_weight_g: PositiveWeightDecimal
    wastage_pct: PctDecimal | None = None
    ghat_pct: PctDecimal | None = None
    gold_rate_per_g: MoneyDecimal | None = None
    purity_karat: int | None = Field(default=None, ge=1, le=24)

    @model_validator(mode="after")
    def _require_pct(self) -> WastageCheckRequest:
        if self.wastage_pct is None and self.ghat_pct is None:
            raise ValueError("Either 'wastage_pct' or 'ghat_pct' must be provided.")
        return self

    @property
    def resolved_ghat_pct(self) -> Decimal:
        """Return the caller-supplied wastage percentage."""
        if self.wastage_pct is not None:
            return self.wastage_pct
        assert self.ghat_pct is not None
        return self.ghat_pct


class VoiceContractOut(BaseModel):
    """Deterministic vernacular voice contract response."""

    language: Literal["kn", "hi", "te"]
    script: str
    audio_url: str | None = None
    engine: Literal["EDGE_TTS", "BROWSER_TTS"]
    script_sha256: str


class JobOut(BaseModel):
    """Serialized job-work order returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    jeweller_id: int
    karigar_id: int
    ornament_type: str
    craft_type: CraftType
    purity_karat: str
    issued_weight_g: WeightDecimal
    agreed_ghat_pct: PctDecimal
    agreed_ghat_g: WeightDecimal
    wastage_status: WastageStatus
    wastage_note: str | None = None
    wastage: WastageCheck | None = None
    piece_rate_wage: MoneyDecimal
    due_date: datetime
    status: JobStatus
    milestone: Milestone
    issue_hash: str
    scale_photo_path: str | None = None
    voice_audio_path: str | None = None
    voice_audio_url: str | None = None
    voice_script: str | None = None
    returned_ornament_g: WeightDecimal | None = None
    returned_scrap_g: WeightDecimal | None = None
    variance_g: SignedWeightDecimal | None = None
    return_revision: int = 0
    jeweller_approved_at: datetime | None = None
    karigar_approved_at: datetime | None = None
    settlement_hash: str | None = None
    wage_cleared_at: datetime | None = None
    wage_clearance_note: str | None = None
    created_at: datetime
    updated_at: datetime


class ConfirmRequest(BaseModel):
    """Karigar co-sign confirmation request."""

    method: Literal["tap", "voice"]
    voice_transcript: str | None = None


class MilestoneRequest(BaseModel):
    """Workshop milestone progression update."""

    milestone: Milestone
    note: str | None = None


class ReturnRequest(BaseModel):
    """Returned gold weights submitted for zero-drift reconciliation."""

    returned_ornament_g: WeightDecimal
    returned_scrap_g: WeightDecimal
    return_evidence_digest: str | None = Field(default=None, min_length=64, max_length=64)


class SettlementResult(BaseModel):
    """Deterministic Decimal reconciliation output for a job return."""

    issued_g: WeightDecimal
    ornament_g: WeightDecimal
    scrap_g: WeightDecimal
    agreed_ghat_g: WeightDecimal
    variance_g: SignedWeightDecimal
    status: Literal["BALANCED", "DISPUTE_FLAGGED"]
    deficit_mg: int
    surplus_mg: int = 0
    direction: Literal["DEFICIT", "SURPLUS", "NONE"] = "NONE"
    implied_actual_loss_g: SignedWeightDecimal = Decimal("0.000")
    loss_pct_of_issued: SignedRateDecimal = Decimal("0.00")
    ghat_used_pct: SignedRateDecimal = Decimal("0.00")
    value_at_risk_inr: MoneyDecimal | None = None
    message: str


class ApprovalRequest(BaseModel):
    """Dual-party settlement sign-off request.

    Actor identity is derived from the server-verified Bearer token; `party` is
    optional/deprecated and rejected if it contradicts the authenticated role.
    """

    approving_revision: int | None = Field(default=None, ge=0)
    accept_variance: bool = False
    party: Literal["jeweller", "karigar"] | None = None


class KarigarOut(BaseModel):
    """Karigar account summary."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    preferred_language: Language
    kari_kosh_score: int
    jobs_completed: int
    jobs_disputed: int
    total_gold_handled_g: WeightDecimal
    on_time_deliveries: int


class KariKoshOut(BaseModel):
    """KariKosh trust passport and credit-readiness profile for a karigar."""

    score: int = Field(..., ge=0, le=100)
    jobs_completed: int = Field(..., ge=0)
    jobs_disputed: int = Field(..., ge=0)
    on_time_rate: PctDecimal
    total_gold_handled_g: WeightDecimal
    loan_readiness: Literal["BUILDING", "GOOD", "EXCELLENT"]
    clean_settlements_pts: int = 0
    on_time_pts: int = 0
    volume_consistency_pts: int = 0
    dispute_penalty_pts: int = 0
    explanation: str | None = None
    recent_jobs: list[JobOut]


class LedgerEventOut(BaseModel):
    """Hash-chained immutable ledger event record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: str
    event_type: LedgerEventType
    payload_json: str
    prev_hash: str | None = None
    event_hash: str
    created_at: datetime


class HealthResponse(BaseModel):
    """Service health response."""

    status: str
    db: str
    version: str


class ErrorResponse(BaseModel):
    """Uniform API error payload."""

    error: str
    detail: Any


class DemoLoginRequest(BaseModel):
    """Demo-only role authentication request."""

    role: Literal["jeweller", "karigar"]
    id: int = Field(..., ge=1)


class DemoLoginResponse(BaseModel):
    """Signed demo session token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    role: Literal["jeweller", "karigar"]
    id: int
    name: str
    expires_at: datetime
    demo_only: bool = True
    notice: str = "Demo authentication only (no password/OTP). Not for production security."


class ReconcilePreviewRequest(BaseModel):
    """Read-only hypothetical reconciliation input."""

    ornament_g: WeightDecimal
    scrap_g: WeightDecimal


class ChainVerificationOut(BaseModel):
    """Hash-chain verification status attached to ledger listings."""

    valid: bool
    length: int
    first_broken_index: int | None = None
    reason: str | None = None


class JobLedgerOut(BaseModel):
    """Scoped job ledger events with live SHA-256 chain verification."""

    job_id: str
    events: list[LedgerEventOut]
    chain_verification: ChainVerificationOut


class ReturnWithJobOut(BaseModel):
    """Combined return reconciliation result and updated job snapshot."""

    settlement: SettlementResult
    job: JobOut


class KarigarDetailOut(BaseModel):
    """Scoped karigar profile, KariKosh trust passport, and visible job history."""

    karigar: KarigarOut
    kari_kosh: KariKoshOut
    jobs: list[JobOut]
