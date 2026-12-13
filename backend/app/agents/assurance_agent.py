"""Bounded Phase 2 Assurance Agent orchestrator and persistence helpers."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent_provider import (
    AgentProvider,
    AgentProviderError,
    AgentProviderTimeoutError,
    AgentProviderTransientError,
    RuleBasedAssuranceProvider,
    build_default_agent_provider,
)
from app.agents.agent_schemas import (
    AgentDecision,
    AgentFact,
    AgentHypothesis,
    AgentNextAction,
    AgentRun,
    AgentToolStep,
    AgentTrigger,
    EvidenceItem,
    ExecutionMode,
)
from app.agents.agent_tools import (
    ALLOWED_TOOLS,
    AgentToolContext,
    AgentToolRegistry,
    ForbiddenToolError,
)
from app.agents.vision_agent import VisionProvider
from app.core.auth import Actor
from app.core.security import canonical_json
from app.db.database import AgentRunRecord, EvidenceRecord, JobOrder

MAX_TOOL_STEPS = 8
MAX_TRANSIENT_RETRIES = 1
DEFAULT_AGENT_TIMEOUT_S = 20.0


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _list_job_evidence_items(
    db: Session,
    job_id: str,
    *,
    current_revision: int | None = None,
) -> list[EvidenceItem]:
    rows = list(
        db.execute(
            select(EvidenceRecord)
            .where(EvidenceRecord.job_id == job_id)
            .order_by(EvidenceRecord.uploaded_at.desc())
        )
        .scalars()
        .all()
    )
    items = [
        EvidenceItem(
            evidence_id=r.id,
            kind=r.kind,  # type: ignore[arg-type]
            url=r.url,
            digest=r.digest,
            uploader_role=r.uploader_role,  # type: ignore[arg-type]
            revision=r.revision,
            uploaded_at=r.uploaded_at,
        )
        for r in rows
    ]
    if current_revision is None:
        return items
    return [
        item
        for item in items
        if item.kind == "issue_scale" or item.revision == current_revision
    ]


def mark_prior_runs_stale(db: Session, job_id: str, *, now: datetime) -> int:
    """Mark all non-stale agent runs for `job_id` as STALE when a new return revision arrives."""
    rows = list(
        db.execute(
            select(AgentRunRecord).where(
                AgentRunRecord.job_id == job_id,
                AgentRunRecord.status != "STALE",
            )
        )
        .scalars()
        .all()
    )
    updated = 0
    for row in rows:
        row.status = "STALE"
        row.updated_at = now
        try:
            parsed = json.loads(row.result_json)
            if isinstance(parsed, dict):
                parsed["status"] = "STALE"
                row.result_json = json.dumps(parsed)
        except Exception:
            pass
        updated += 1
    return updated


def list_agent_runs_for_job(db: Session, job_id: str) -> list[AgentRun]:
    """Read-only: load persisted `AgentRun` records for a job ordered newest first."""
    rows = list(
        db.execute(
            select(AgentRunRecord)
            .where(AgentRunRecord.job_id == job_id)
            .order_by(AgentRunRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [AgentRun.model_validate_json(row.result_json) for row in rows]


def _persist_run(
    db: Session,
    run: AgentRun,
    *,
    model_id: str,
    now: datetime,
) -> AgentRun:
    rec = AgentRunRecord(
        run_id=run.run_id,
        job_id=run.job_id,
        snapshot_version=run.snapshot_version,
        trigger=run.trigger,
        status=run.status,
        model_id=model_id,
        result_json=run.model_dump_json(),
        created_at=now,
        updated_at=now,
    )
    db.add(rec)
    db.commit()
    return run


def run_assurance_investigation(
    db: Session,
    job: JobOrder,
    actor: Actor,
    *,
    trigger: AgentTrigger | None = None,
    agent_provider: AgentProvider | None = None,
    vision_provider: VisionProvider | None = None,
    now: datetime | None = None,
    max_steps: int = MAX_TOOL_STEPS,
    timeout_s: float = DEFAULT_AGENT_TIMEOUT_S,
    force_rerun: bool = False,
) -> AgentRun:
    """Execute the bounded observation-driven Phase 2 Assurance Agent loop."""
    ts = _utc_now(now)
    evidence_items = _list_job_evidence_items(
        db,
        job.id,
        current_revision=job.return_revision,
    )

    # Idempotency: return existing COMPLETED / WAITING_FOR_EVIDENCE run if same revision
    # and no newer evidence uploaded (never cache MANUAL_REVIEW/FAILED or FakeAgentProvider runs)
    existing_rows = list(
        db.execute(
            select(AgentRunRecord)
            .where(
                AgentRunRecord.job_id == job.id,
                AgentRunRecord.snapshot_version == job.return_revision,
                AgentRunRecord.status.in_(("COMPLETED", "WAITING_FOR_EVIDENCE")),
            )
            .order_by(AgentRunRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    if existing_rows and not force_rerun and not getattr(agent_provider, "model_id", "").startswith("fake"):
        latest_run_rec = existing_rows[0]
        latest_ev_ts = evidence_items[0].uploaded_at if evidence_items else None
        if latest_ev_ts is None or latest_ev_ts <= latest_run_rec.created_at:
            return AgentRun.model_validate_json(latest_run_rec.result_json)

    resolved_trigger: AgentTrigger = trigger or (
        "EVIDENCE_UPLOADED"
        if evidence_items
        else ("RETURN_DISCREPANCY" if job.status.value == "DISPUTE_FLAGGED" else "MANUAL_INVESTIGATE")
    )
    provider = agent_provider or build_default_agent_provider()
    registry = AgentToolRegistry()
    ctx = AgentToolContext(
        db=db,
        job=job,
        actor=actor,
        vision_provider=vision_provider,
    )

    run_id = str(uuid.uuid4())
    observations: list[dict[str, Any]] = [
        {
            "context": {
                "job_id": job.id,
                "status": job.status.value,
                "return_revision": job.return_revision,
                "trigger": resolved_trigger,
            }
        }
    ]
    tool_steps: list[AgentToolStep] = []
    facts: list[AgentFact] = []
    simulated_reconciliation = None
    seen_calls: set[str] = set()
    valid_refs: set[str] = {item.evidence_id for item in evidence_items}
    allowed_list = sorted(ALLOWED_TOOLS)
    model_id = getattr(provider, "model_id", "unknown")
    is_mock = not isinstance(provider, RuleBasedAssuranceProvider) and model_id.startswith("fake")
    execution_mode: ExecutionMode = (
        "mock_simulation"
        if is_mock
        else ("deterministic_fallback" if isinstance(provider, RuleBasedAssuranceProvider) else "gemini")
    )
    deadline = time.monotonic() + max(0.1, timeout_s)

    def _safe_manual_review(reason_code: str, message: str, status: str = "MANUAL_REVIEW") -> AgentRun:
        safe_msg = message[:397] + "..." if len(message) > 400 else message
        safe_summary = message[:597] + "..." if len(message) > 600 else message
        run = AgentRun(
            run_id=run_id,
            job_id=job.id,
            snapshot_version=job.return_revision,
            trigger=resolved_trigger,
            status=status,  # type: ignore[arg-type]
            execution_mode=execution_mode,
            model_id=model_id,
            is_mock_simulation=is_mock,
            facts=facts,
            hypotheses=[],
            tool_calls=tool_steps,
            simulated_reconciliation=simulated_reconciliation,
            next_action=AgentNextAction(
                type="JOINT_REWEIGH",
                recipient_role="both",
                reason_code=reason_code,
                message=safe_msg,
            ),
            human_approval_required=True,
            summary=safe_summary,
            evidence_items=evidence_items,
            created_at=ts,
        )
        return _persist_run(db, run, model_id=model_id, now=ts)

    for step in range(1, max_steps + 1):
        decision: AgentDecision | None = None
        last_exc: Exception | None = None
        for attempt in range(MAX_TRANSIENT_RETRIES + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return _safe_manual_review(
                    "INVESTIGATION_TIMEOUT",
                    f"Investigation exceeded overall {timeout_s:.1f}s deadline; manual review recommended.",
                )
            try:
                decision = provider.choose_action(
                    observations,
                    allowed_list,
                    step=step,
                    timeout_s=remaining,
                )
                break
            except (AgentProviderTimeoutError, AgentProviderTransientError) as exc:
                last_exc = exc
                if attempt < MAX_TRANSIENT_RETRIES and (deadline - time.monotonic()) > 0:
                    continue
            except AgentProviderError as exc:
                return _safe_manual_review(
                    "PROVIDER_ERROR",
                    f"Assurance provider could not complete analysis ({exc}). Manual review recommended.",
                )

        if decision is None:
            return _safe_manual_review(
                "PROVIDER_UNAVAILABLE",
                f"Assurance provider timed out or was unavailable ({last_exc}). Manual review recommended.",
            )

        if decision.action == "finish":
            if (decision.final_status or "COMPLETED") == "COMPLETED" and not tool_steps:
                return _safe_manual_review(
                    "UNGROUNDED_RECOMMENDATION",
                    "Agent attempted to finish without running verification tools; manual review recommended.",
                )

            grounded_hypotheses: list[AgentHypothesis] = []
            for hyp in decision.hypotheses:
                verified_refs = [ref for ref in hyp.evidence_refs if ref in valid_refs]
                if hyp.state == "SUPPORTED" and not verified_refs:
                    base_desc = (hyp.description or "").strip()
                    note = "(Downgraded: cited evidence was not verified in tool observations.)"
                    grounded_hypotheses.append(
                        AgentHypothesis(
                            code=hyp.code,
                            description=f"{base_desc} {note}".strip(),
                            state="UNVERIFIED",
                            evidence_refs=[],
                        )
                    )
                else:
                    grounded_hypotheses.append(
                        AgentHypothesis(
                            code=hyp.code,
                            description=hyp.description,
                            state=hyp.state,
                            evidence_refs=verified_refs,
                        )
                    )

            next_action = decision.next_action or AgentNextAction(
                type="JOINT_REWEIGH",
                recipient_role="both",
                reason_code="MANUAL_REVIEW_REQUIRED",
                message="Review recorded weights and evidence before bilateral approval.",
            )
            run = AgentRun(
                run_id=run_id,
                job_id=job.id,
                snapshot_version=job.return_revision,
                trigger=resolved_trigger,
                status=decision.final_status or "COMPLETED",
                execution_mode=execution_mode,
                model_id=model_id,
                is_mock_simulation=is_mock,
                facts=facts,
                hypotheses=grounded_hypotheses,
                tool_calls=tool_steps,
                simulated_reconciliation=simulated_reconciliation,
                next_action=next_action,
                human_approval_required=True,
                summary=decision.summary or next_action.message,
                evidence_items=evidence_items,
                created_at=ts,
            )
            return _persist_run(db, run, model_id=model_id, now=ts)

        tool_name = decision.tool_name or ""
        call_sig = f"{tool_name}:{canonical_json(decision.arguments)}"
        if call_sig in seen_calls:
            return _safe_manual_review(
                "REPEATED_TOOL_CALL",
                "Stopped investigation after repeated identical tool request; manual review recommended.",
            )
        seen_calls.add(call_sig)

        try:
            tool_res = registry.execute(
                tool_name,
                decision.arguments,
                ctx,
                step_index=step,
            )
        except ForbiddenToolError as exc:
            return _safe_manual_review(
                "FORBIDDEN_TOOL_REJECTED",
                f"Rejected unsafe tool request ({exc}). Custody state unchanged; manual review recommended.",
            )

        tool_steps.append(
            AgentToolStep(
                step=step,
                tool_name=tool_res.tool_name,
                observation=tool_res.observation_summary,
                recorded_at=ts,
            )
        )
        facts.extend(tool_res.facts)
        valid_refs.add(tool_res.source_ref)
        valid_refs.update(tool_res.evidence_refs)
        for fact in tool_res.facts:
            valid_refs.add(fact.source_ref)
        if tool_res.simulated_reconciliation is not None:
            simulated_reconciliation = tool_res.simulated_reconciliation

        observations.append(
            {
                "tool_name": tool_res.tool_name,
                "source_ref": tool_res.source_ref,
                "observation": tool_res.observation_summary,
                "data": tool_res.data,
                "is_error": tool_res.is_error,
            }
        )

        if tool_res.requires_human_input and tool_res.next_action is not None:
            run = AgentRun(
                run_id=run_id,
                job_id=job.id,
                snapshot_version=job.return_revision,
                trigger=resolved_trigger,
                status="WAITING_FOR_EVIDENCE",
                execution_mode=execution_mode,
                model_id=model_id,
                is_mock_simulation=is_mock,
                facts=facts,
                hypotheses=[
                    AgentHypothesis(
                        code="MEASUREMENT_NEEDS_VERIFICATION",
                        description="Return measurement evidence is missing or needs clarification.",
                        state="UNVERIFIED",
                        evidence_refs=[],
                    )
                ],
                tool_calls=tool_steps,
                simulated_reconciliation=None,
                next_action=tool_res.next_action,
                human_approval_required=True,
                summary=tool_res.next_action.message,
                evidence_items=evidence_items,
                created_at=ts,
            )
            return _persist_run(db, run, model_id=model_id, now=ts)

    return _safe_manual_review(
        "STEP_BUDGET_EXHAUSTED",
        "Investigation reached step budget without final recommendation; manual review recommended.",
    )
