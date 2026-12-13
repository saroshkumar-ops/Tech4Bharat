"""Thin FastAPI routes for Phase 2 Assurance Agent investigation and job evidence."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.agents.agent_provider import AgentProvider
from app.agents.agent_schemas import AgentRun, EvidenceItem
from app.agents.vision_agent import VisionProvider
from app.api.dependencies import (
    get_actor,
    get_agent_provider,
    get_clock,
    get_uploads_dir,
    get_vision_provider,
)
from app.core.auth import Actor
from app.db.database import get_db
from app.services.job_service import (
    investigate_job_for_actor,
    list_job_agent_runs,
    upload_job_evidence,
)

router = APIRouter(prefix="/api/jobs", tags=["agents"])


@router.post("/{job_id}/investigate", response_model=AgentRun)
def investigate_job_endpoint(
    job_id: str,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    agent_provider: AgentProvider = Depends(get_agent_provider),
    vision_provider: VisionProvider = Depends(get_vision_provider),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> AgentRun:
    """Run (or return idempotent active) Phase 2 Assurance Agent investigation for a job."""
    return investigate_job_for_actor(
        db,
        actor,
        job_id,
        agent_provider=agent_provider,
        vision_provider=vision_provider,
        now=clock(),
    )


@router.get("/{job_id}/agent-runs", response_model=list[AgentRun])
def list_agent_runs_endpoint(
    job_id: str,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[AgentRun]:
    """List persisted Assurance Agent investigation runs for an authorized job."""
    return list_job_agent_runs(db, actor, job_id)


@router.post("/{job_id}/evidence", response_model=EvidenceItem)
async def upload_job_evidence_endpoint(
    job_id: str,
    file: UploadFile = File(...),
    kind: str = Form(...),
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    uploads_dir: str | None = Depends(get_uploads_dir),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> EvidenceItem:
    """Upload return/scrap scale photo evidence scoped to the current return_revision."""
    image_bytes = await file.read()
    return upload_job_evidence(
        db,
        actor,
        job_id,
        image_bytes=image_bytes,
        mime_type=file.content_type,
        kind=kind,
        uploads_dir=uploads_dir,
        now=clock(),
    )
