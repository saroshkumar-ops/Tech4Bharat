"""Stateless advisory wastage policy route for live UI guardrails."""

from __future__ import annotations

from fastapi import APIRouter

from app.models.schemas import WastageCheck, WastageCheckRequest
from app.services.job_service import evaluate_wastage_policy

router = APIRouter(prefix="/api/wastage", tags=["wastage"])


@router.post("/check", response_model=WastageCheck)
def check_wastage_endpoint(req: WastageCheckRequest) -> WastageCheck:
    """Evaluate advisory ghat policy bands without touching database state."""
    return evaluate_wastage_policy(req)
