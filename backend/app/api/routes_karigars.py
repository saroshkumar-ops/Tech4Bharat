"""Thin FastAPI routes for karigar accounts, KariKosh trust scores, and ledgers."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_actor
from app.core.auth import Actor
from app.db.database import get_db
from app.models.schemas import (
    KarigarDetailOut,
    KarigarOut,
    KariKoshOut,
    LedgerEventOut,
)
from app.services.karigar_service import (
    get_karigar_ledger,
    get_karigar_profile,
    get_karikosh_breakdown,
    list_karigars_for_actor,
)

router = APIRouter(prefix="/api/karigars", tags=["karigars"])


@router.get("", response_model=list[KarigarOut])
def list_karigars_endpoint(
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[KarigarOut]:
    """Jeweller-only: list karigars sharing at least one job order with the actor."""
    return list_karigars_for_actor(db, actor)


@router.get("/{karigar_id}", response_model=KarigarDetailOut)
def get_karigar_profile_endpoint(
    karigar_id: int,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> KarigarDetailOut:
    """Fetch a karigar account summary with jobs scoped strictly to the actor."""
    return get_karigar_profile(db, actor, karigar_id)


@router.get("/{karigar_id}/karikosh", response_model=KariKoshOut)
def get_karikosh_endpoint(
    karigar_id: int,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> KariKoshOut:
    """Compute KariKosh Trust Score breakdown with scoped recent jobs."""
    return get_karikosh_breakdown(db, actor, karigar_id)


@router.get("/{karigar_id}/ledger", response_model=list[LedgerEventOut])
def get_karigar_ledger_endpoint(
    karigar_id: int,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[LedgerEventOut]:
    """Fetch hash-chained ledger events for a karigar (scoped to actor's jobs)."""
    return get_karigar_ledger(db, actor, karigar_id)
