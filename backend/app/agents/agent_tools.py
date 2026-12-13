"""Allowlisted read-only and advisory tools for the Phase 2 Assurance Agent.

Every tool is strictly scoped to a server-verified `(job_id, actor)` context.
Binding custody/financial actions (`approve`, `settle`, `update_wage`, `change_ghat`,
`update_trust_score`) are explicitly forbidden and never exposed.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent_schemas import (
    AgentFact,
    AgentNextAction,
    EvidenceItem,
    ToolExecutionResult,
)
from app.agents.settlement_agent import SettlementInputError, reconcile
from app.agents.vision_agent import VisionProvider, read_scale
from app.agents.wastage_agent import check_wastage
from app.core.auth import Actor
from app.db.database import EvidenceRecord, JobOrder, LedgerEvent
from app.models.schemas import LedgerEventType, SettlementResult

ALLOWED_TOOLS: frozenset[str] = frozenset(
    {
        "get_job_snapshot",
        "list_evidence",
        "extract_scale_reading",
        "reconcile_return",
        "simulate_reconciliation",
        "check_wastage_policy",
        "get_milestone_history",
        "request_evidence",
    }
)

TOOL_CONTRACTS: dict[str, dict[str, Any]] = {
    "get_job_snapshot": {
        "description": "Load authoritative issued weight, agreed ghat, return_revision, and recorded return weights.",
        "arguments": {},
    },
    "list_evidence": {
        "description": "List evidence photos for the job (filters return/scrap photos to current return_revision by default).",
        "arguments": {
            "kind": "optional string: 'all' | 'return' | 'issue' | 'issue_scale' | 'return_scale' | 'scrap_scale'",
            "include_historical": "optional boolean (default false)",
        },
    },
    "extract_scale_reading": {
        "description": "Run OCR on a current-revision scale/chit evidence photo to obtain an unconfirmed candidate weight.",
        "arguments": {
            "evidence_id": "required string (from list_evidence)",
            "region": "optional string: 'scale' | 'chit' (default 'scale')",
        },
    },
    "reconcile_return": {
        "description": "Run deterministic Decimal reconciliation on the job's currently recorded return weights.",
        "arguments": {},
    },
    "simulate_reconciliation": {
        "description": "Run a non-binding hypothetical what-if reconciliation for candidate ornament/scrap weights.",
        "arguments": {
            "ornament_g": "required decimal string (e.g. '23.188')",
            "scrap_g": "optional decimal string (default '0.000')",
        },
    },
    "check_wastage_policy": {
        "description": "Evaluate whether the agreed ghat percentage falls within craft wastage policy bounds.",
        "arguments": {},
    },
    "get_milestone_history": {
        "description": "Fetch the immutable ledger and milestone history for this job.",
        "arguments": {},
    },
    "request_evidence": {
        "description": "Pause investigation (WAITING_FOR_EVIDENCE) and ask jeweller/karigar to upload a missing photo.",
        "arguments": {
            "kind": "optional string: 'return_scale' | 'scrap_scale'",
            "recipient_role": "optional string: 'jeweller' | 'karigar' | 'both'",
            "message": "required string explaining what evidence is needed",
        },
    },
}

FORBIDDEN_TOOLS: frozenset[str] = frozenset(
    {
        "approve",
        "settle",
        "update_wage",
        "change_ghat",
        "update_trust_score",
        "execute_sql",
        "shell",
    }
)


class ForbiddenToolError(ValueError):
    """Raised when a model or caller requests a non-allowlisted or forbidden tool."""


@dataclass(frozen=True)
class AgentToolContext:
    """Server-controlled execution context for allowlisted agent tools."""

    db: Session
    job: JobOrder
    actor: Actor
    vision_provider: VisionProvider | None = None


def _parse_decimal_strict(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{field_name} must be a Decimal or numeric string, not {type(value).__name__}.")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (int, str)):
        try:
            dec = Decimal(str(value).strip())
        except InvalidOperation as exc:
            raise ValueError(f"Invalid Decimal for {field_name}: {value!r}") from exc
    else:
        raise ValueError(f"Invalid type for {field_name}: {type(value).__name__}")
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{field_name} must be finite and non-negative.")
    return dec


def _evidence_orm_to_item(rec: EvidenceRecord) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=rec.id,
        kind=rec.kind,  # type: ignore[arg-type]
        url=rec.url,
        digest=rec.digest,
        uploader_role=rec.uploader_role,  # type: ignore[arg-type]
        revision=rec.revision,
        uploaded_at=rec.uploaded_at,
    )


class AgentToolRegistry:
    """Typed dispatcher for allowlisted Phase 2 Assurance Agent tools."""

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        ctx: AgentToolContext,
        *,
        step_index: int,
    ) -> ToolExecutionResult:
        """Execute an allowlisted tool and return a typed observation."""
        if tool_name in FORBIDDEN_TOOLS or tool_name not in ALLOWED_TOOLS:
            raise ForbiddenToolError(
                f"Tool {tool_name!r} is not allowlisted for the Assurance Agent."
            )

        source_ref = f"tool-result-{step_index}"
        if tool_name == "get_job_snapshot":
            return self._get_job_snapshot(ctx, source_ref)
        if tool_name == "list_evidence":
            return self._list_evidence(ctx, arguments, source_ref)
        if tool_name == "extract_scale_reading":
            return self._extract_scale_reading(ctx, arguments, source_ref)
        if tool_name == "reconcile_return":
            return self._reconcile_return(ctx, source_ref)
        if tool_name == "simulate_reconciliation":
            return self._simulate_reconciliation(ctx, arguments, source_ref)
        if tool_name == "check_wastage_policy":
            return self._check_wastage_policy(ctx, source_ref)
        if tool_name == "get_milestone_history":
            return self._get_milestone_history(ctx, source_ref)
        if tool_name == "request_evidence":
            return self._request_evidence(arguments, source_ref)

        raise ForbiddenToolError(f"Unhandled tool {tool_name!r}.")

    def _get_job_snapshot(self, ctx: AgentToolContext, source_ref: str) -> ToolExecutionResult:
        job = ctx.job
        facts = [
            AgentFact(
                code="ISSUED_WEIGHT",
                label="Issued gold weight",
                value=format(job.issued_weight_g, "f"),
                unit="g",
                source_ref=source_ref,
                verified=True,
            ),
            AgentFact(
                code="AGREED_GHAT",
                label="Agreed wastage allowance",
                value=format(job.agreed_ghat_g, "f"),
                unit="g",
                source_ref=source_ref,
                verified=True,
            ),
        ]
        if job.returned_ornament_g is not None:
            facts.append(
                AgentFact(
                    code="RECORDED_ORNAMENT",
                    label="Recorded returned ornament",
                    value=format(job.returned_ornament_g, "f"),
                    unit="g",
                    source_ref=source_ref,
                    verified=True,
                )
            )
        if job.returned_scrap_g is not None:
            facts.append(
                AgentFact(
                    code="RECORDED_SCRAP",
                    label="Recorded returned scrap",
                    value=format(job.returned_scrap_g, "f"),
                    unit="g",
                    source_ref=source_ref,
                    verified=True,
                )
            )
        return ToolExecutionResult(
            tool_name="get_job_snapshot",
            source_ref=source_ref,
            observation_summary=(
                f"Loaded job {job.id} ({job.status.value}, rev={job.return_revision}, "
                f"issued={format(job.issued_weight_g, 'f')}g, ghat={format(job.agreed_ghat_g, 'f')}g)."
            ),
            data={
                "job_id": job.id,
                "status": job.status.value,
                "return_revision": job.return_revision,
                "issued_weight_g": format(job.issued_weight_g, "f"),
                "agreed_ghat_g": format(job.agreed_ghat_g, "f"),
                "returned_ornament_g": (
                    format(job.returned_ornament_g, "f") if job.returned_ornament_g is not None else None
                ),
                "returned_scrap_g": (
                    format(job.returned_scrap_g, "f") if job.returned_scrap_g is not None else None
                ),
            },
            facts=facts,
        )

    def _list_evidence(
        self,
        ctx: AgentToolContext,
        arguments: dict[str, Any],
        source_ref: str,
    ) -> ToolExecutionResult:
        kind_filter = str(arguments.get("kind", "all")).strip().lower()
        include_historical = bool(arguments.get("include_historical", False))
        rows = list(
            ctx.db.execute(
                select(EvidenceRecord)
                .where(EvidenceRecord.job_id == ctx.job.id)
                .order_by(EvidenceRecord.uploaded_at.desc())
            )
            .scalars()
            .all()
        )
        all_items = [_evidence_orm_to_item(r) for r in rows]
        if include_historical:
            items = all_items
        else:
            # Keep issue_scale (revision 0) and only current-revision return/scrap evidence.
            items = [
                i
                for i in all_items
                if i.kind == "issue_scale" or i.revision == ctx.job.return_revision
            ]
        if kind_filter == "return":
            items = [i for i in items if i.kind in ("return_scale", "scrap_scale")]
        elif kind_filter == "issue":
            items = [i for i in items if i.kind == "issue_scale"]
        elif kind_filter in ("issue_scale", "return_scale", "scrap_scale"):
            items = [i for i in items if i.kind == kind_filter]

        historical_count = sum(
            1
            for i in all_items
            if i.kind in ("return_scale", "scrap_scale") and i.revision != ctx.job.return_revision
        )
        return ToolExecutionResult(
            tool_name="list_evidence",
            source_ref=source_ref,
            observation_summary=(
                f"Found {len(items)} evidence item(s) for filter={kind_filter}, "
                f"revision={ctx.job.return_revision} (historical_excluded={0 if include_historical else historical_count})."
            ),
            data={
                "items": [item.model_dump(mode="json") for item in items],
                "current_revision": ctx.job.return_revision,
                "include_historical": include_historical,
                "historical_excluded": 0 if include_historical else historical_count,
            },
            evidence_refs=[item.evidence_id for item in items],
        )

    def _extract_scale_reading(
        self,
        ctx: AgentToolContext,
        arguments: dict[str, Any],
        source_ref: str,
    ) -> ToolExecutionResult:
        evidence_id = str(arguments.get("evidence_id") or "").strip()
        if not evidence_id:
            return ToolExecutionResult(
                tool_name="extract_scale_reading",
                source_ref=source_ref,
                observation_summary="No evidence_id supplied for scale reading.",
                is_error=True,
            )

        rec = ctx.db.execute(
            select(EvidenceRecord).where(
                EvidenceRecord.id == evidence_id,
                EvidenceRecord.job_id == ctx.job.id,
            )
        ).scalar_one_or_none()
        if rec is None:
            return ToolExecutionResult(
                tool_name="extract_scale_reading",
                source_ref=source_ref,
                observation_summary=f"Evidence {evidence_id!r} not found for this job.",
                is_error=True,
            )

        if rec.kind in ("return_scale", "scrap_scale") and rec.revision != ctx.job.return_revision:
            return ToolExecutionResult(
                tool_name="extract_scale_reading",
                source_ref=source_ref,
                observation_summary=(
                    f"Rejected stale {rec.kind} evidence {evidence_id!r} from revision {rec.revision} "
                    f"(current revision is {ctx.job.return_revision})."
                ),
                is_error=True,
            )

        path = Path(rec.file_path)
        if not path.is_file():
            return ToolExecutionResult(
                tool_name="extract_scale_reading",
                source_ref=source_ref,
                observation_summary=f"Evidence file missing on disk for {evidence_id}.",
                is_error=True,
            )

        reading = read_scale(
            path.read_bytes(),
            rec.mime_type,
            provider=ctx.vision_provider,
            region=str(arguments.get("region", "scale")),
        )
        facts: list[AgentFact] = []
        if reading.weight_grams is not None:
            facts.append(
                AgentFact(
                    code=f"CANDIDATE_{rec.kind.upper()}_WEIGHT",
                    label=f"Candidate {rec.kind} reading (unconfirmed)",
                    value=format(reading.weight_grams, "f"),
                    unit="g",
                    source_ref=source_ref,
                    verified=False,
                )
            )
        return ToolExecutionResult(
            tool_name="extract_scale_reading",
            source_ref=source_ref,
            observation_summary=(
                f"OCR candidate on {rec.kind} ({evidence_id}): status={reading.status}, "
                f"weight={format(reading.weight_grams, 'f') if reading.weight_grams is not None else 'None'}g."
            ),
            data={
                "evidence_id": rec.id,
                "kind": rec.kind,
                "status": reading.status,
                "weight_grams": format(reading.weight_grams, "f") if reading.weight_grams is not None else None,
                "ambiguity_flags": reading.ambiguity_flags,
                "message": reading.message,
                "requires_human_confirmation": True,
            },
            facts=facts,
            evidence_refs=[rec.id],
            is_error=(reading.status == "FAILED"),
        )

    def _reconcile_return(self, ctx: AgentToolContext, source_ref: str) -> ToolExecutionResult:
        job = ctx.job
        if job.returned_ornament_g is None or job.returned_scrap_g is None:
            return ToolExecutionResult(
                tool_name="reconcile_return",
                source_ref=source_ref,
                observation_summary="No return weights recorded yet on this job.",
                is_error=True,
            )

        res: SettlementResult = reconcile(
            issued_g=job.issued_weight_g,
            ornament_g=job.returned_ornament_g,
            scrap_g=job.returned_scrap_g,
            agreed_ghat_g=job.agreed_ghat_g,
        )
        fact_code = "DEFICIT" if res.direction == "DEFICIT" else ("SURPLUS" if res.direction == "SURPLUS" else "VARIANCE")
        facts = [
            AgentFact(
                code=fact_code,
                label=f"Recorded return {res.direction.lower()}",
                value=format(res.variance_g, "f"),
                unit="g",
                source_ref=source_ref,
                verified=True,
            )
        ]
        return ToolExecutionResult(
            tool_name="reconcile_return",
            source_ref=source_ref,
            observation_summary=res.message,
            data=res.model_dump(mode="json"),
            facts=facts,
        )

    def _simulate_reconciliation(
        self,
        ctx: AgentToolContext,
        arguments: dict[str, Any],
        source_ref: str,
    ) -> ToolExecutionResult:
        try:
            ornament_g = _parse_decimal_strict(arguments.get("ornament_g"), "ornament_g")
            scrap_g = _parse_decimal_strict(arguments.get("scrap_g"), "scrap_g")
            sim: SettlementResult = reconcile(
                issued_g=ctx.job.issued_weight_g,
                ornament_g=ornament_g,
                scrap_g=scrap_g,
                agreed_ghat_g=ctx.job.agreed_ghat_g,
            )
        except (ValueError, SettlementInputError) as exc:
            return ToolExecutionResult(
                tool_name="simulate_reconciliation",
                source_ref=source_ref,
                observation_summary=f"Simulation input rejected: {exc}",
                is_error=True,
            )

        facts = [
            AgentFact(
                code="SIMULATED_VARIANCE",
                label="What-if variance with candidate weights",
                value=format(sim.variance_g, "f"),
                unit="g",
                source_ref=source_ref,
                verified=False,
            )
        ]
        return ToolExecutionResult(
            tool_name="simulate_reconciliation",
            source_ref=source_ref,
            observation_summary=f"What-if simulation ({format(ornament_g, 'f')}g + {format(scrap_g, 'f')}g): {sim.message}",
            data=sim.model_dump(mode="json"),
            facts=facts,
            simulated_reconciliation=sim,
        )

    def _check_wastage_policy(self, ctx: AgentToolContext, source_ref: str) -> ToolExecutionResult:
        res = check_wastage(
            ctx.job.craft_type,
            ctx.job.agreed_ghat_pct,
            ctx.job.issued_weight_g,
        )
        return ToolExecutionResult(
            tool_name="check_wastage_policy",
            source_ref=source_ref,
            observation_summary=f"Wastage policy ({res.policy_version}): {res.status.value} — {res.message}",
            data=res.model_dump(mode="json"),
        )

    def _get_milestone_history(self, ctx: AgentToolContext, source_ref: str) -> ToolExecutionResult:
        events = list(
            ctx.db.execute(
                select(LedgerEvent)
                .where(
                    LedgerEvent.job_id == ctx.job.id,
                    LedgerEvent.event_type.in_(
                        [
                            LedgerEventType.JOB_ISSUED,
                            LedgerEventType.KARIGAR_CONFIRMED,
                            LedgerEventType.MILESTONE_UPDATED,
                        ]
                    ),
                )
                .order_by(LedgerEvent.id.asc())
            )
            .scalars()
            .all()
        )
        return ToolExecutionResult(
            tool_name="get_milestone_history",
            source_ref=source_ref,
            observation_summary=f"Observed {len(events)} lifecycle/milestone event(s); current milestone={ctx.job.milestone.value}.",
            data={
                "current_milestone": ctx.job.milestone.value,
                "event_count": len(events),
            },
        )

    def _request_evidence(
        self,
        arguments: dict[str, Any],
        source_ref: str,
    ) -> ToolExecutionResult:
        reason_code = str(arguments.get("reason_code") or "RETURN_PHOTO_MISSING")
        recipient = str(arguments.get("recipient_role") or "both")
        if recipient not in ("jeweller", "karigar", "both"):
            recipient = "both"
        message = str(
            arguments.get("message")
            or "Please upload clear return ornament and scrap scale photos for joint review."
        )
        next_action = AgentNextAction(
            type="REQUEST_EVIDENCE",
            recipient_role=recipient,  # type: ignore[arg-type]
            reason_code=reason_code,
            message=message,
        )
        return ToolExecutionResult(
            tool_name="request_evidence",
            source_ref=source_ref,
            observation_summary=f"Paused investigation awaiting human evidence ({reason_code}).",
            data=next_action.model_dump(mode="json"),
            requires_human_input=True,
            next_action=next_action,
        )
