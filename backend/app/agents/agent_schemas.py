"""Pydantic schemas for the Phase 2 Assurance Agent, evidence provenance, and tool loop."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.schemas import PctDecimal, SettlementResult, WeightDecimal

AgentRunStatus = Literal[
    "COMPLETED",
    "WAITING_FOR_EVIDENCE",
    "MANUAL_REVIEW",
    "FAILED",
    "STALE",
]

AgentTrigger = Literal[
    "RETURN_DISCREPANCY",
    "EVIDENCE_UPLOADED",
    "MANUAL_INVESTIGATE",
]

ExecutionMode = Literal["gemini", "deterministic_fallback", "mock_simulation"]

EvidenceKind = Literal["issue_scale", "return_scale", "scrap_scale"]


class AgentFact(BaseModel):
    """Grounded factual observation sourced directly from a typed tool output."""

    code: str = Field(..., min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=160)
    value: str = Field(..., max_length=256)
    unit: str | None = Field(default=None, max_length=32)
    source_ref: str = Field(..., min_length=1, max_length=64)
    verified: bool = True


class AgentHypothesis(BaseModel):
    """Non-binding explanatory hypothesis citing evidence references."""

    code: str = Field(..., min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=300)
    state: Literal["UNVERIFIED", "SUPPORTED", "REJECTED"]
    evidence_refs: list[str] = Field(default_factory=list)


class AgentToolStep(BaseModel):
    """Recorded allowlisted tool execution step inside an investigation run."""

    step: int = Field(..., ge=1)
    tool_name: str = Field(..., min_length=1, max_length=64)
    observation: str = Field(..., max_length=500)
    recorded_at: datetime


class AgentNextAction(BaseModel):
    """Recommended human next step (strictly advisory; never settles or alters custody)."""

    type: Literal[
        "REQUEST_EVIDENCE",
        "REVIEW_AND_RESUBMIT",
        "JOINT_REWEIGH",
        "NO_ACTION",
    ]
    recipient_role: Literal["jeweller", "karigar", "both"]
    reason_code: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=400)


class EvidenceItem(BaseModel):
    """Provenance record for an uploaded photo scoped to a job order."""

    evidence_id: str
    kind: EvidenceKind
    url: str | None = None
    digest: str = Field(..., min_length=64, max_length=64)
    uploader_role: Literal["jeweller", "karigar"]
    revision: int = Field(..., ge=0)
    uploaded_at: datetime


class AgentRun(BaseModel):
    """Complete structured output of an Assurance Agent investigation run."""

    run_id: str
    job_id: str
    snapshot_version: int = Field(..., ge=0)
    trigger: AgentTrigger
    status: AgentRunStatus
    execution_mode: ExecutionMode = "deterministic_fallback"
    model_id: str = "rule-based-v1"
    is_mock_simulation: bool = False
    facts: list[AgentFact] = Field(default_factory=list)
    hypotheses: list[AgentHypothesis] = Field(default_factory=list)
    tool_calls: list[AgentToolStep] = Field(default_factory=list)
    simulated_reconciliation: SettlementResult | None = None
    next_action: AgentNextAction
    human_approval_required: Literal[True] = True
    summary: str = Field(..., min_length=1, max_length=600)
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    created_at: datetime


class AgentDecision(BaseModel):
    """Single step decision returned by an AgentProvider inside the bounded loop."""

    action: Literal["call_tool", "finish"]
    tool_name: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    final_status: Literal["COMPLETED", "WAITING_FOR_EVIDENCE", "MANUAL_REVIEW"] | None = None
    hypotheses: list[AgentHypothesis] = Field(default_factory=list)
    next_action: AgentNextAction | None = None
    summary: str | None = None
    simulated_ornament_g: WeightDecimal | None = None
    simulated_scrap_g: WeightDecimal | None = None
    wastage_pct_note: PctDecimal | None = None


class ToolExecutionResult(BaseModel):
    """Typed observation returned by an allowlisted tool adapter."""

    tool_name: str
    source_ref: str
    observation_summary: str
    data: dict[str, Any] = Field(default_factory=dict)
    facts: list[AgentFact] = Field(default_factory=list)
    simulated_reconciliation: SettlementResult | None = None
    requires_human_input: bool = False
    next_action: AgentNextAction | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    is_error: bool = False
