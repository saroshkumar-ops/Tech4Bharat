"""Thin FastAPI routes for gold job-work orders, OCR extraction, returns, and approvals."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.agents.vision_agent import VisionProvider
from app.agents.voice_agent import VoiceAgent
from app.api.dependencies import (
    get_actor,
    get_clock,
    get_uploads_dir,
    get_vision_provider,
    get_voice_agent,
)
from app.core.auth import Actor
from app.db.database import get_db
from app.models.schemas import (
    ApprovalRequest,
    ConfirmRequest,
    IssueCandidates,
    IssueJobRequest,
    JobLedgerOut,
    JobOut,
    JobStatus,
    MilestoneRequest,
    ReconcilePreviewRequest,
    ReturnRequest,
    ReturnWithJobOut,
    SettlementResult,
    VoiceContractOut,
)
from app.services.errors import AuthzError, DomainValidationError
from app.services.job_service import (
    advance_milestone,
    approve_settlement,
    confirm_job,
    extract_ocr_candidates_for_actor,
    get_job_for_actor,
    get_job_ledger,
    get_job_voice_contract,
    issue_job,
    list_jobs_for_actor,
    preview_reconciliation,
    submit_return,
)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.post("/ocr", response_model=IssueCandidates)
async def ocr_extract_endpoint(
    scale_image: UploadFile | None = File(default=None),
    file: UploadFile | None = File(default=None),
    chit_image: UploadFile | None = File(default=None),
    actor: Actor = Depends(get_actor),
    provider: VisionProvider = Depends(get_vision_provider),
    uploads_dir: str | None = Depends(get_uploads_dir),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> IssueCandidates:
    """Jeweller-only: validate uploaded scale/chit photos and extract candidate OCR data."""
    if actor.role != "jeweller":
        raise AuthzError("Only a jeweller can extract scale/chit OCR candidates.")

    uploaded_scale = scale_image or file
    if uploaded_scale is None:
        raise DomainValidationError("Missing required multipart image field 'scale_image'.")

    scale_bytes = await uploaded_scale.read()
    chit_bytes = await chit_image.read() if chit_image is not None else None

    return extract_ocr_candidates_for_actor(
        actor=actor,
        scale_image_bytes=scale_bytes,
        scale_mime_type=uploaded_scale.content_type,
        chit_image_bytes=chit_bytes,
        chit_mime_type=chit_image.content_type if chit_image is not None else None,
        provider=provider,
        uploads_dir=uploads_dir,
        now=clock(),
    )


@router.post("/issue", response_model=JobOut)
def issue_job_endpoint(
    req: IssueJobRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> JobOut:
    """Jeweller-only: issue a gold job order after advisory wastage policy evaluation."""
    return issue_job(db, actor, req, now=clock())


@router.post("/{job_id}/confirm", response_model=JobOut)
def confirm_job_endpoint(
    job_id: str,
    req: ConfirmRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> JobOut:
    """Karigar-only: co-sign issued gold terms to begin work (idempotent)."""
    return confirm_job(db, actor, job_id, req, now=clock())


@router.post("/{job_id}/milestone", response_model=JobOut)
def advance_milestone_endpoint(
    job_id: str,
    req: MilestoneRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> JobOut:
    """Karigar-only: advance workshop milestone strictly forward while IN_PROGRESS."""
    return advance_milestone(db, actor, job_id, req, now=clock())


@router.post("/{job_id}/return", response_model=ReturnWithJobOut)
def submit_return_endpoint(
    job_id: str,
    req: ReturnRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> ReturnWithJobOut:
    """Jeweller-only: weigh returned ornament + scrap and run zero-drift reconciliation."""
    return submit_return(db, actor, job_id, req, now=clock())


@router.post("/{job_id}/reconcile-preview", response_model=SettlementResult)
def reconcile_preview_endpoint(
    job_id: str,
    req: ReconcilePreviewRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> SettlementResult:
    """Read-only hypothetical what-if reconciliation for either party of the job."""
    return preview_reconciliation(db, actor, job_id, req)


@router.post("/{job_id}/approve", response_model=JobOut)
def approve_settlement_endpoint(
    job_id: str,
    req: ApprovalRequest,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> JobOut:
    """Record server-derived party approval on the current return_revision."""
    return approve_settlement(db, actor, job_id, req, now=clock())


@router.get("", response_model=list[JobOut])
def list_jobs_endpoint(
    status: JobStatus | None = Query(default=None),
    karigar_id: int | None = Query(default=None, ge=1),
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    """List job orders visible to the authenticated actor."""
    return list_jobs_for_actor(db, actor, status=status, karigar_id=karigar_id)


@router.get("/{job_id}", response_model=JobOut)
def get_job_endpoint(
    job_id: str,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> JobOut:
    """Fetch a single job order visible to the authenticated actor."""
    return get_job_for_actor(db, actor, job_id)


@router.get("/{job_id}/ledger", response_model=JobLedgerOut)
def get_job_ledger_endpoint(
    job_id: str,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> JobLedgerOut:
    """Fetch scoped hash-chained ledger events for a job plus chain verification."""
    return get_job_ledger(db, actor, job_id)


@router.get("/{job_id}/voice", response_model=VoiceContractOut)
async def get_job_voice_endpoint(
    job_id: str,
    lang: str | None = Query(default=None, description="kn | hi | te"),
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    voice_agent: VoiceAgent = Depends(get_voice_agent),
) -> VoiceContractOut:
    """Return deterministic vernacular contract script and cached neural TTS audio URL."""
    return await get_job_voice_contract(
        db,
        actor,
        job_id,
        lang=lang,
        voice_agent=voice_agent,
    )
