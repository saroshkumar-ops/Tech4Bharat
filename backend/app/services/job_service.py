"""HTTP-free domain service layer for gold job-work workflows and ledger queries.

All functions accept explicit `(db, actor, ...)` parameters so both FastAPI
routes and future Phase-2 agent tool adapters share the exact same authorization,
validation, and transactional semantics.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.agents.agent_provider import AgentProvider
from app.agents.agent_schemas import AgentRun, EvidenceItem
from app.agents.assurance_agent import (
    list_agent_runs_for_job,
    mark_prior_runs_stale,
    run_assurance_investigation,
)
from app.agents.settlement_agent import (
    ApprovalState,
    InvalidTransition,
    KariKoshStats,
    SettlementInputError,
    StaleApprovalRevision,
    apply_approval,
    compute_kari_kosh_score,
    reconcile,
    register_return,
    transition,
)
from app.agents.vision_agent import (
    VisionProvider,
    extract_issue_candidates,
    save_evidence_file,
)
from app.agents.voice_agent import ContractTerms, VoiceAgent, normalize_language
from app.agents.wastage_agent import WastageInputError, check_wastage
from app.core.auth import Actor
from app.core.config import settings
from app.core.security import (
    compute_issue_hash,
    compute_settlement_hash,
    verify_chain,
)
from app.db.database import (
    EvidenceRecord,
    Jeweller,
    JobOrder,
    Karigar,
    LedgerEvent,
    append_ledger_event,
)
from app.models.schemas import (
    ApprovalRequest,
    ChainVerificationOut,
    ConfirmRequest,
    IssueCandidates,
    IssueJobRequest,
    JobLedgerOut,
    JobOut,
    JobStatus,
    LedgerEventOut,
    Milestone,
    MilestoneRequest,
    ReconcilePreviewRequest,
    ReturnRequest,
    ReturnWithJobOut,
    SettlementResult,
    VoiceContractOut,
    WastageCheck,
    WastageCheckRequest,
    WastageStatus,
)
from app.services.errors import (
    AuthzError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)

_QUANTUM_3DP = Decimal("0.001")

_MILESTONE_RANK: dict[Milestone, int] = {
    Milestone.ISSUED: 0,
    Milestone.CASTING: 1,
    Milestone.SETTING: 2,
    Milestone.POLISHING: 3,
    Milestone.READY: 4,
}


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_job_out(job: JobOrder, *, wastage: WastageCheck | None = None) -> JobOut:
    """Convert an ORM `JobOrder` into a `JobOut` schema with derived policy/wage metadata."""
    resolved_wastage = wastage
    if resolved_wastage is None:
        resolved_wastage = check_wastage(
            job.craft_type,
            job.agreed_ghat_pct,
            job.issued_weight_g,
        )

    clearance_note: str | None = None
    if job.wage_cleared_at is not None:
        clearance_note = (
            f"Wage INR {format(job.piece_rate_wage, 'f')} marked cleared upon dual approval "
            "(demo ledger status only; no live payment integration executed)."
        )

    out = JobOut.model_validate(job)
    return out.model_copy(
        update={
            "wastage": resolved_wastage,
            "voice_audio_url": None,
            "wage_clearance_note": clearance_note,
        }
    )


def _is_actor_authorized_for_job(actor: Actor, job: JobOrder) -> bool:
    if actor.role == "jeweller":
        return job.jeweller_id == actor.id
    return job.karigar_id == actor.id


def _get_scoped_job_orm(
    db: Session,
    actor: Actor,
    job_id: str,
    *,
    for_update: bool = False,
) -> JobOrder:
    """Fetch a job order visible to `actor`, raising NotFoundError otherwise."""
    stmt = select(JobOrder).where(JobOrder.id == job_id)
    if for_update:
        dialect_name = db.bind.dialect.name if db.bind is not None else ""
        if dialect_name == "postgresql":
            stmt = stmt.with_for_update()

    job = db.execute(stmt).scalar_one_or_none()
    if job is None or not _is_actor_authorized_for_job(actor, job):
        # Consistently return 404 for cross-tenant job access so existence is never leaked.
        raise NotFoundError(f"Job order {job_id!r} not found.")
    return job


def _lock_job_row_for_mutation(
    db: Session,
    actor: Actor,
    job_id: str,
    ts: datetime,
    *,
    max_busy_retries: int = 8,
) -> JobOrder:
    """Acquire a write lock on the target job row before reading mutable approval state.

    On PostgreSQL this uses `SELECT ... FOR UPDATE`. On SQLite executing an
    unconditional row UPDATE on `updated_at` as the first statement of the
    transaction upgrades cleanly to a write lock under `busy_timeout`, ensuring two
    concurrent approval transactions serialize rather than reading stale NULLs.
    """
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        return _get_scoped_job_orm(db, actor, job_id, for_update=True)

    for attempt in range(max_busy_retries):
        try:
            res = db.execute(
                update(JobOrder)
                .where(JobOrder.id == job_id)
                .values(updated_at=ts)
            )
            if res.rowcount == 0:
                raise NotFoundError(f"Job order {job_id!r} not found.")
            db.expire_all()
            return _get_scoped_job_orm(db, actor, job_id)
        except OperationalError as exc:
            db.rollback()
            if "locked" in str(exc).lower() and attempt < max_busy_retries - 1:
                continue
            raise
    raise ConflictError("Concurrent update contention on job order; please retry.")


def _require_role(actor: Actor, expected_role: str, action_desc: str) -> None:
    if actor.role != expected_role:
        raise AuthzError(f"Only a {expected_role} can {action_desc}.")


# ---------------------------------------------------------------------------
# Read-only service functions (safe for agent tools)
# ---------------------------------------------------------------------------


def get_job_for_actor(db: Session, actor: Actor, job_id: str) -> JobOut:
    """Read-only: return a single job order scoped to the authenticated actor."""
    job = _get_scoped_job_orm(db, actor, job_id)
    return build_job_out(job)


def get_job_snapshot(db: Session, actor: Actor, job_id: str) -> JobOut:
    """Read-only: alias for `get_job_for_actor` matching the agent tool contract."""
    return get_job_for_actor(db, actor, job_id)


def list_jobs_for_actor(
    db: Session,
    actor: Actor,
    *,
    status: JobStatus | None = None,
    karigar_id: int | None = None,
) -> list[JobOut]:
    """Read-only: list job orders visible to the actor, optionally filtered."""
    stmt = select(JobOrder)
    if actor.role == "jeweller":
        stmt = stmt.where(JobOrder.jeweller_id == actor.id)
    else:
        stmt = stmt.where(JobOrder.karigar_id == actor.id)

    if status is not None:
        stmt = stmt.where(JobOrder.status == status)
    if karigar_id is not None:
        stmt = stmt.where(JobOrder.karigar_id == karigar_id)

    stmt = stmt.order_by(JobOrder.created_at.desc(), JobOrder.id.asc())
    jobs = list(db.execute(stmt).scalars().all())
    return [build_job_out(job) for job in jobs]


def get_job_ledger(db: Session, actor: Actor, job_id: str) -> JobLedgerOut:
    """Read-only: return ordered ledger events and live SHA-256 chain verification."""
    job = _get_scoped_job_orm(db, actor, job_id)
    rows = list(
        db.execute(
            select(LedgerEvent)
            .where(LedgerEvent.job_id == job.id)
            .order_by(LedgerEvent.id.asc())
        )
        .scalars()
        .all()
    )
    events_out = [LedgerEventOut.model_validate(row) for row in rows]
    verification = verify_chain(events_out)
    return JobLedgerOut(
        job_id=job.id,
        events=events_out,
        chain_verification=ChainVerificationOut(
            valid=verification.valid,
            length=verification.length,
            first_broken_index=verification.first_broken_index,
            reason=verification.reason,
        ),
    )


def preview_reconciliation(
    db: Session,
    actor: Actor,
    job_id: str,
    req: ReconcilePreviewRequest,
    *,
    gold_rate_per_g: Decimal | None = None,
) -> SettlementResult:
    """Read-only what-if reconciliation against contracted job terms; mutates nothing."""
    job = _get_scoped_job_orm(db, actor, job_id)
    try:
        return reconcile(
            issued_g=job.issued_weight_g,
            ornament_g=req.ornament_g,
            scrap_g=req.scrap_g,
            agreed_ghat_g=job.agreed_ghat_g,
            gold_rate_per_g=gold_rate_per_g,
        )
    except SettlementInputError as exc:
        raise DomainValidationError(str(exc)) from exc


def evaluate_wastage_policy(req: WastageCheckRequest) -> WastageCheck:
    """Read-only stateless wastage policy evaluation for live UI guardrails."""
    try:
        return check_wastage(
            req.craft_type,
            req.resolved_ghat_pct,
            req.issued_weight_g,
            gold_rate_per_g=req.gold_rate_per_g,
            purity_karat=req.purity_karat,
        )
    except WastageInputError as exc:
        raise DomainValidationError(str(exc)) from exc


async def get_job_voice_contract(
    db: Session,
    actor: Actor,
    job_id: str,
    *,
    lang: str | None = None,
    voice_agent: VoiceAgent | None = None,
) -> VoiceContractOut:
    """Read-only: build deterministic vernacular script and optional cached TTS audio URL."""
    job = _get_scoped_job_orm(db, actor, job_id)
    jeweller = db.get(Jeweller, job.jeweller_id)
    karigar = db.get(Karigar, job.karigar_id)

    raw_lang = lang if lang is not None and lang.strip() else (
        karigar.preferred_language.value if karigar is not None else "kn"
    )
    try:
        resolved_lang = normalize_language(raw_lang)
    except ValueError as exc:
        raise DomainValidationError(
            f"Unsupported voice language {raw_lang!r}; expected one of kn, hi, te."
        ) from exc

    terms = ContractTerms(
        issued_weight_g=job.issued_weight_g,
        purity_karat=job.purity_karat,
        wastage_pct=job.agreed_ghat_pct,
        agreed_ghat_g=job.agreed_ghat_g,
        ornament_type=job.ornament_type,
        jeweller_name=jeweller.name if jeweller is not None else "Jeweller",
    )
    agent = voice_agent if voice_agent is not None else VoiceAgent(media_dir=settings.media_dir)
    contract = await agent.contract_for(terms, resolved_lang)
    return VoiceContractOut(
        language=contract.language.value,  # type: ignore[arg-type]
        script=contract.script,
        audio_url=contract.audio_url,
        engine=contract.engine.value,  # type: ignore[arg-type]
        script_sha256=contract.script_sha256,
    )


# ---------------------------------------------------------------------------
# Vision OCR helper (stateless extraction + local content-addressed evidence)
# ---------------------------------------------------------------------------


def extract_ocr_candidates_for_actor(
    *,
    actor: Actor,
    scale_image_bytes: bytes,
    scale_mime_type: str | None = None,
    chit_image_bytes: bytes | None = None,
    chit_mime_type: str | None = None,
    provider: VisionProvider | None = None,
    uploads_dir: str | None = None,
    now: datetime | None = None,
) -> IssueCandidates:
    """Validate uploaded evidence, persist by SHA-256 digest, and extract OCR candidates.

    Never creates a job order. Invalid/empty/unsupported images raise
    `DomainValidationError` (HTTP 422), whereas Vision provider timeouts or errors
    return an `IssueCandidates` object with `status="FAILED"` (HTTP 200).
    """
    _require_role(actor, "jeweller", "extract scale/chit OCR candidates")
    ts = _utc_now(now)

    try:
        scale_ref = save_evidence_file(
            scale_image_bytes,
            scale_mime_type,
            uploads_dir=uploads_dir,
            now=ts,
        )
        if chit_image_bytes is not None:
            chit_ref = save_evidence_file(
                chit_image_bytes,
                chit_mime_type,
                uploads_dir=uploads_dir,
                now=ts,
            )
            chit_arg: tuple[bytes, str] | None = (chit_image_bytes, chit_ref.mime_type)
        else:
            chit_arg = None
    except ValueError as exc:
        raise DomainValidationError(str(exc)) from exc

    return extract_issue_candidates(
        (scale_image_bytes, scale_ref.mime_type),
        chit_arg,
        scale_mime_type=scale_ref.mime_type,
        chit_mime_type=chit_arg[1] if chit_arg is not None else None,
        provider=provider,
    )


# ---------------------------------------------------------------------------
# Mutating transactional service functions
# ---------------------------------------------------------------------------


def issue_job(
    db: Session,
    actor: Actor,
    req: IssueJobRequest,
    *,
    now: datetime | None = None,
) -> JobOut:
    """Issue a new gold job-work order with advisory wastage check and genesis event."""
    _require_role(actor, "jeweller", "issue a new job order")
    if "jeweller_id" in req.model_fields_set and req.jeweller_id != actor.id:
        raise AuthzError("Cannot issue a job order on behalf of another jeweller.")

    ts = _utc_now(now)
    due_dt = _ensure_utc(req.due_date)

    jeweller = db.get(Jeweller, actor.id)
    if jeweller is None:
        raise NotFoundError(f"Jeweller {actor.id} not found.")

    karigar = db.get(Karigar, req.karigar_id)
    if karigar is None:
        raise NotFoundError(f"Karigar {req.karigar_id} not found.")

    agreed_ghat_g = (
        req.issued_weight_g * req.agreed_ghat_pct / Decimal("100")
    ).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)

    try:
        wastage = check_wastage(
            req.craft_type,
            req.agreed_ghat_pct,
            req.issued_weight_g,
        )
    except WastageInputError as exc:
        raise DomainValidationError(str(exc)) from exc

    if wastage.status == WastageStatus.RED and not req.wastage_acknowledged:
        raise ConflictError(
            wastage.message,
            error_code="wastage_acknowledgement_required",
            detail=wastage.model_dump(mode="json"),
        )

    job_id = str(uuid.uuid4())
    issue_hash = compute_issue_hash(
        {
            "job_id": job_id,
            "jeweller_id": jeweller.id,
            "karigar_id": karigar.id,
            "issued_weight_g": req.issued_weight_g,
            "purity_karat": req.purity_karat,
            "craft_type": req.craft_type,
            "agreed_ghat_pct": req.agreed_ghat_pct,
            "agreed_ghat_g": agreed_ghat_g,
            "due_date": due_dt,
            "created_at": ts,
        }
    )

    scale_ref_value = req.scale_photo_path
    if scale_ref_value is None and req.scale_evidence_digest is not None:
        scale_ref_value = f"evidence:{req.scale_evidence_digest}"

    job = JobOrder(
        id=job_id,
        jeweller_id=jeweller.id,
        karigar_id=karigar.id,
        ornament_type=req.ornament_type,
        craft_type=req.craft_type,
        purity_karat=req.purity_karat,
        issued_weight_g=req.issued_weight_g,
        agreed_ghat_pct=req.agreed_ghat_pct,
        agreed_ghat_g=agreed_ghat_g,
        wastage_status=wastage.status,
        wastage_note=wastage.message,
        piece_rate_wage=req.piece_rate_wage,
        due_date=due_dt,
        status=JobStatus.PENDING_KARIGAR_SIGN,
        milestone=Milestone.ISSUED,
        issue_hash=issue_hash,
        scale_photo_path=scale_ref_value,
        voice_audio_path=None,
        voice_script=None,
        return_revision=0,
        created_at=ts,
        updated_at=ts,
    )

    payload: dict[str, Any] = {
        "jeweller_id": jeweller.id,
        "karigar_id": karigar.id,
        "ornament_type": req.ornament_type,
        "craft_type": req.craft_type.value,
        "purity_karat": req.purity_karat,
        "issued_weight_g": req.issued_weight_g,
        "agreed_ghat_pct": req.agreed_ghat_pct,
        "agreed_ghat_g": agreed_ghat_g,
        "piece_rate_wage": req.piece_rate_wage,
        "wastage_status": wastage.status.value,
        "wastage_policy_version": wastage.policy_version,
        "wastage_acknowledged": req.wastage_acknowledged,
        "issue_hash": issue_hash,
    }
    if req.scale_evidence_digest is not None:
        payload["scale_evidence_digest"] = req.scale_evidence_digest
    if req.chit_evidence_digest is not None:
        payload["chit_evidence_digest"] = req.chit_evidence_digest
    if req.notes:
        payload["notes"] = req.notes

    try:
        db.add(job)
        db.flush()
        append_ledger_event(
            db,
            job_id=job.id,
            event_type=job_ledger_event_type_issued(),
            payload=payload,
            created_at=ts,
        )
        db.commit()
        db.refresh(job)
    except Exception:
        db.rollback()
        raise

    return build_job_out(job, wastage=wastage)


def job_ledger_event_type_issued():
    """Return LedgerEventType.JOB_ISSUED (helper keeps imports explicit)."""
    from app.models.schemas import LedgerEventType

    return LedgerEventType.JOB_ISSUED


def confirm_job(
    db: Session,
    actor: Actor,
    job_id: str,
    req: ConfirmRequest,
    *,
    now: datetime | None = None,
) -> JobOut:
    """Karigar co-sign of issued gold terms; idempotent after confirmation."""
    from app.models.schemas import LedgerEventType

    _require_role(actor, "karigar", "confirm a job order")
    ts = _utc_now(now)

    try:
        job = _lock_job_row_for_mutation(db, actor, job_id, ts)
        if job.status in (
            JobStatus.IN_PROGRESS,
            JobStatus.RETURN_SUBMITTED,
            JobStatus.PENDING_SETTLEMENT_APPROVAL,
            JobStatus.SETTLED,
            JobStatus.DISPUTE_FLAGGED,
        ):
            db.rollback()
            return build_job_out(job)

        new_status = transition(job.status, "karigar_confirm")
        job.status = new_status
        job.updated_at = ts
        db.flush()

        payload: dict[str, Any] = {
            "karigar_id": actor.id,
            "method": req.method,
        }
        if req.voice_transcript is not None:
            payload["voice_transcript"] = req.voice_transcript

        append_ledger_event(
            db,
            job_id=job.id,
            event_type=LedgerEventType.KARIGAR_CONFIRMED,
            payload=payload,
            created_at=ts,
        )
        db.commit()
        db.refresh(job)
    except InvalidTransition as exc:
        db.rollback()
        raise ConflictError(str(exc), error_code="invalid_transition") from exc
    except Exception:
        db.rollback()
        raise

    return build_job_out(job)


def upload_job_evidence(
    db: Session,
    actor: Actor,
    job_id: str,
    *,
    image_bytes: bytes,
    mime_type: str | None = None,
    kind: str,
    uploads_dir: str | None = None,
    now: datetime | None = None,
) -> EvidenceItem:
    """Validate and persist photo evidence scoped to a job and its current return_revision."""
    if kind not in ("return_scale", "scrap_scale"):
        raise DomainValidationError(
            f"Unsupported evidence kind {kind!r}; expected 'return_scale' or 'scrap_scale'."
        )

    ts = _utc_now(now)
    job = _get_scoped_job_orm(db, actor, job_id)

    target_dir = (
        Path(uploads_dir) / "evidence"
        if uploads_dir is not None
        else settings.media_dir / "evidence"
    )
    try:
        ref = save_evidence_file(
            image_bytes,
            mime_type,
            uploads_dir=str(target_dir),
            now=ts,
        )
    except ValueError as exc:
        raise DomainValidationError(str(exc)) from exc

    ev_id = str(uuid.uuid4())
    url = f"/media/evidence/{Path(ref.path).name}"
    rec = EvidenceRecord(
        id=ev_id,
        job_id=job.id,
        kind=kind,
        file_path=ref.path,
        url=url,
        digest=ref.digest,
        mime_type=ref.mime_type,
        size_bytes=ref.size_bytes,
        uploader_role=actor.role,
        uploader_id=actor.id,
        revision=job.return_revision,
        uploaded_at=ts,
    )
    try:
        db.add(rec)
        db.commit()
        db.refresh(rec)
    except Exception:
        db.rollback()
        raise

    return EvidenceItem(
        evidence_id=rec.id,
        kind=rec.kind,  # type: ignore[arg-type]
        url=rec.url,
        digest=rec.digest,
        uploader_role=rec.uploader_role,  # type: ignore[arg-type]
        revision=rec.revision,
        uploaded_at=rec.uploaded_at,
    )


def investigate_job_for_actor(
    db: Session,
    actor: Actor,
    job_id: str,
    *,
    agent_provider: AgentProvider | None = None,
    vision_provider: VisionProvider | None = None,
    now: datetime | None = None,
) -> AgentRun:
    """Run (or return idempotent active) Phase 2 Assurance Agent investigation."""
    job = _get_scoped_job_orm(db, actor, job_id)
    return run_assurance_investigation(
        db,
        job,
        actor,
        agent_provider=agent_provider,
        vision_provider=vision_provider,
        now=now,
    )


def list_job_agent_runs(db: Session, actor: Actor, job_id: str) -> list[AgentRun]:
    """Read-only: return persisted Assurance Agent runs for an authorized job."""
    job = _get_scoped_job_orm(db, actor, job_id)
    return list_agent_runs_for_job(db, job.id)


def advance_milestone(
    db: Session,
    actor: Actor,
    job_id: str,
    req: MilestoneRequest,
    *,
    now: datetime | None = None,
) -> JobOut:
    """Advance workshop progress forward while job is IN_PROGRESS."""
    from app.models.schemas import LedgerEventType

    _require_role(actor, "karigar", "update job milestones")
    ts = _utc_now(now)

    try:
        job = _lock_job_row_for_mutation(db, actor, job_id, ts)
        if job.status != JobStatus.IN_PROGRESS:
            raise ConflictError(
                f"Cannot update milestone when job status is {job.status.value}.",
                error_code="invalid_status_for_milestone",
            )

        current_rank = _MILESTONE_RANK[job.milestone]
        target_rank = _MILESTONE_RANK[req.milestone]
        if target_rank < current_rank:
            raise ConflictError(
                f"Milestone cannot regress from {job.milestone.value} to {req.milestone.value}.",
                error_code="milestone_regression",
            )
        if target_rank == current_rank:
            raise ConflictError(
                f"Job is already at milestone {job.milestone.value}; milestone must move forward.",
                error_code="milestone_not_advanced",
            )

        previous = job.milestone
        job.milestone = req.milestone
        job.updated_at = ts
        db.flush()

        payload: dict[str, Any] = {
            "karigar_id": actor.id,
            "previous_milestone": previous.value,
            "milestone": req.milestone.value,
        }
        if req.note is not None:
            payload["note"] = req.note

        append_ledger_event(
            db,
            job_id=job.id,
            event_type=LedgerEventType.MILESTONE_UPDATED,
            payload=payload,
            created_at=ts,
        )
        db.commit()
        db.refresh(job)
    except Exception:
        db.rollback()
        raise

    return build_job_out(job)


def submit_return(
    db: Session,
    actor: Actor,
    job_id: str,
    req: ReturnRequest,
    *,
    now: datetime | None = None,
    gold_rate_per_g: Decimal | None = None,
) -> ReturnWithJobOut:
    """Record or resubmit returned ornament + scrap weights and run reconciliation."""
    from app.models.schemas import LedgerEventType

    _require_role(actor, "jeweller", "submit a job return weighing")
    ts = _utc_now(now)

    try:
        job = _lock_job_row_for_mutation(db, actor, job_id, ts)
        if job.status not in (JobStatus.IN_PROGRESS, JobStatus.DISPUTE_FLAGGED):
            raise InvalidTransition(
                f"Return submission is allowed only from IN_PROGRESS or DISPUTE_FLAGGED, "
                f"not {job.status.value!r}."
            )

        settlement = reconcile(
            issued_g=job.issued_weight_g,
            ornament_g=req.returned_ornament_g,
            scrap_g=req.returned_scrap_g,
            agreed_ghat_g=job.agreed_ghat_g,
            gold_rate_per_g=gold_rate_per_g,
        )
        ret_state = register_return(
            job,
            req.returned_ornament_g,
            req.returned_scrap_g,
            ts,
        )
        reconcile_action = (
            "reconcile_balanced" if settlement.status == "BALANCED" else "reconcile_flagged"
        )
        final_status = transition(ret_state.status, reconcile_action)

        job.returned_ornament_g = ret_state.returned_ornament_g
        job.returned_scrap_g = ret_state.returned_scrap_g
        job.variance_g = settlement.variance_g
        job.return_revision = ret_state.return_revision
        job.jeweller_approved_at = None
        job.karigar_approved_at = None
        job.settlement_hash = None
        job.status = final_status
        job.updated_at = ts
        mark_prior_runs_stale(db, job.id, now=ts)
        db.flush()

        payload: dict[str, Any] = {
            "jeweller_id": actor.id,
            "return_revision": ret_state.return_revision,
            "returned_ornament_g": ret_state.returned_ornament_g,
            "returned_scrap_g": ret_state.returned_scrap_g,
            "agreed_ghat_g": job.agreed_ghat_g,
            "variance_g": settlement.variance_g,
            "reconcile_status": settlement.status,
            "direction": settlement.direction,
            "deficit_mg": settlement.deficit_mg,
            "surplus_mg": settlement.surplus_mg,
        }
        if req.return_evidence_digest is not None:
            payload["return_evidence_digest"] = req.return_evidence_digest

        append_ledger_event(
            db,
            job_id=job.id,
            event_type=LedgerEventType.RETURN_SUBMITTED,
            payload=payload,
            created_at=ts,
        )
        if final_status == JobStatus.DISPUTE_FLAGGED:
            append_ledger_event(
                db,
                job_id=job.id,
                event_type=LedgerEventType.DISPUTE_FLAGGED,
                payload={
                    "return_revision": ret_state.return_revision,
                    "variance_g": settlement.variance_g,
                    "direction": settlement.direction,
                    "deficit_mg": settlement.deficit_mg,
                    "surplus_mg": settlement.surplus_mg,
                    "message": settlement.message,
                },
                created_at=ts,
            )

        db.commit()
        db.refresh(job)
    except SettlementInputError as exc:
        db.rollback()
        raise DomainValidationError(str(exc)) from exc
    except InvalidTransition as exc:
        db.rollback()
        raise ConflictError(str(exc), error_code="invalid_transition") from exc
    except Exception:
        db.rollback()
        raise

    return ReturnWithJobOut(settlement=settlement, job=build_job_out(job))


def approve_settlement(
    db: Session,
    actor: Actor,
    job_id: str,
    req: ApprovalRequest,
    *,
    now: datetime | None = None,
) -> JobOut:
    """Record server-derived party approval; settle only once BOTH parties approve current revision."""
    from app.models.schemas import LedgerEventType

    if req.party is not None and req.party != actor.role:
        raise AuthzError(
            f"Client party {req.party!r} does not match authenticated actor role {actor.role!r}."
        )

    ts = _utc_now(now)
    party = actor.role

    try:
        job = _lock_job_row_for_mutation(db, actor, job_id, ts)

        if req.approving_revision is None:
            raise StaleApprovalRevision(
                f"approving_revision is required; current return_revision is {job.return_revision}."
            )

        if req.approving_revision != job.return_revision:
            raise StaleApprovalRevision(
                f"Stale approval revision {req.approving_revision}; current return_revision is {job.return_revision}."
            )

        # Idempotent no-op when already SETTLED on the same revision
        if job.status == JobStatus.SETTLED:
            db.rollback()
            return build_job_out(job)

        if job.status == JobStatus.DISPUTE_FLAGGED and not req.accept_variance:
            raise ConflictError(
                "Job has a flagged weight variance; set accept_variance=true to approve settlement with variance.",
                error_code="variance_acceptance_required",
            )

        if job.status not in (
            JobStatus.PENDING_SETTLEMENT_APPROVAL,
            JobStatus.DISPUTE_FLAGGED,
        ):
            raise InvalidTransition(
                f"Approvals are only allowed in PENDING_SETTLEMENT_APPROVAL or DISPUTE_FLAGGED, not {job.status.value!r}."
            )

        # Idempotent repeat call by the same party before both parties have approved
        already_recorded = (
            (party == "jeweller" and job.jeweller_approved_at is not None)
            or (party == "karigar" and job.karigar_approved_at is not None)
        )
        if already_recorded:
            db.rollback()
            return build_job_out(job)

        app_state: ApprovalState = apply_approval(
            job,
            party,
            ts,
            approving_revision=req.approving_revision,
        )

        job.jeweller_approved_at = app_state.jeweller_approved_at
        job.karigar_approved_at = app_state.karigar_approved_at
        job.updated_at = ts
        db.flush()

        approval_event_type = (
            LedgerEventType.JEWELLER_APPROVED
            if party == "jeweller"
            else LedgerEventType.KARIGAR_APPROVED
        )
        approval_event = append_ledger_event(
            db,
            job_id=job.id,
            event_type=approval_event_type,
            payload={
                "party": party,
                "actor_id": actor.id,
                "return_revision": job.return_revision,
                "accept_variance": req.accept_variance,
            },
            created_at=ts,
        )

        if app_state.both_approved:
            assert job.jeweller_approved_at is not None
            assert job.karigar_approved_at is not None
            settlement_hash = compute_settlement_hash(
                job_id=job.id,
                issued_g=job.issued_weight_g,
                ornament_g=job.returned_ornament_g or Decimal("0.000"),
                scrap_g=job.returned_scrap_g or Decimal("0.000"),
                agreed_ghat_g=job.agreed_ghat_g,
                variance_g=job.variance_g or Decimal("0.000"),
                status=app_state.status.value,
                jeweller_approved_at=job.jeweller_approved_at,
                karigar_approved_at=job.karigar_approved_at,
                last_event_hash=approval_event.event_hash,
                return_revision=job.return_revision,
            )
            job.status = app_state.status
            job.settlement_hash = settlement_hash
            job.wage_cleared_at = ts

            karigar = db.get(Karigar, job.karigar_id)
            if karigar is None:
                raise NotFoundError(f"Karigar {job.karigar_id} not found.")

            karigar.jobs_completed += 1
            karigar.total_gold_handled_g = (
                karigar.total_gold_handled_g + job.issued_weight_g
            ).quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
            if ts <= _ensure_utc(job.due_date):
                karigar.on_time_deliveries += 1
            if app_state.accepted_variance:
                karigar.jobs_disputed += 1

            breakdown = compute_kari_kosh_score(
                KariKoshStats(
                    jobs_completed=karigar.jobs_completed,
                    on_time_deliveries=karigar.on_time_deliveries,
                    total_gold_handled_g=karigar.total_gold_handled_g,
                    jobs_disputed=karigar.jobs_disputed,
                    disputes_resolved_against_karigar=0,
                )
            )
            karigar.kari_kosh_score = breakdown.score
            db.flush()

            append_ledger_event(
                db,
                job_id=job.id,
                event_type=LedgerEventType.SETTLED,
                payload={
                    "return_revision": job.return_revision,
                    "settlement_hash": settlement_hash,
                    "accepted_variance": app_state.accepted_variance,
                    "wage_cleared_at": ts,
                    "wage_amount": job.piece_rate_wage,
                    "kari_kosh_score": karigar.kari_kosh_score,
                },
                created_at=ts,
            )

        db.commit()
        db.refresh(job)
    except StaleApprovalRevision as exc:
        db.rollback()
        raise ConflictError(str(exc), error_code="stale_approval_revision") from exc
    except InvalidTransition as exc:
        db.rollback()
        raise ConflictError(str(exc), error_code="invalid_transition") from exc
    except Exception:
        db.rollback()
        raise

    return build_job_out(job)


def upload_job_evidence(
    db: Session,
    actor: Actor,
    job_id: str,
    *,
    image_bytes: bytes,
    mime_type: str | None = None,
    kind: str,
    uploads_dir: str | None = None,
    now: datetime | None = None,
) -> EvidenceItem:
    """Validate and persist photo evidence scoped to a job and its current return_revision."""
    if kind not in ("return_scale", "scrap_scale"):
        raise DomainValidationError(
            f"Unsupported evidence kind {kind!r}; expected 'return_scale' or 'scrap_scale'."
        )

    ts = _utc_now(now)
    job = _get_scoped_job_orm(db, actor, job_id)

    target_dir = (
        Path(uploads_dir) / "evidence"
        if uploads_dir is not None
        else settings.media_dir / "evidence"
    )
    try:
        ref = save_evidence_file(
            image_bytes,
            mime_type,
            uploads_dir=str(target_dir),
            now=ts,
        )
    except ValueError as exc:
        raise DomainValidationError(str(exc)) from exc

    ev_id = str(uuid.uuid4())
    url = f"/media/evidence/{Path(ref.path).name}"
    rec = EvidenceRecord(
        id=ev_id,
        job_id=job.id,
        kind=kind,
        file_path=ref.path,
        url=url,
        digest=ref.digest,
        mime_type=ref.mime_type,
        size_bytes=ref.size_bytes,
        uploader_role=actor.role,
        uploader_id=actor.id,
        revision=job.return_revision,
        uploaded_at=ts,
    )
    try:
        db.add(rec)
        db.commit()
        db.refresh(rec)
    except Exception:
        db.rollback()
        raise

    return EvidenceItem(
        evidence_id=rec.id,
        kind=rec.kind,  # type: ignore[arg-type]
        url=rec.url,
        digest=rec.digest,
        uploader_role=rec.uploader_role,  # type: ignore[arg-type]
        revision=rec.revision,
        uploaded_at=rec.uploaded_at,
    )


def investigate_job_for_actor(
    db: Session,
    actor: Actor,
    job_id: str,
    *,
    agent_provider: AgentProvider | None = None,
    vision_provider: VisionProvider | None = None,
    now: datetime | None = None,
) -> AgentRun:
    """Run (or return idempotent active) Phase 2 Assurance Agent investigation."""
    job = _get_scoped_job_orm(db, actor, job_id)
    return run_assurance_investigation(
        db,
        job,
        actor,
        agent_provider=agent_provider,
        vision_provider=vision_provider,
        now=now,
    )


def list_job_agent_runs(db: Session, actor: Actor, job_id: str) -> list[AgentRun]:
    """Read-only: return persisted Assurance Agent runs for an authorized job."""
    job = _get_scoped_job_orm(db, actor, job_id)
    return list_agent_runs_for_job(db, job.id)
