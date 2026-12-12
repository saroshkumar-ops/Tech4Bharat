"""HTTP-free domain service layer for karigar profiles, KariKosh trust scores, and ledgers."""

from __future__ import annotations

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.agents.settlement_agent import KariKoshStats, compute_kari_kosh_score
from app.core.auth import Actor
from app.db.database import JobOrder, Karigar, LedgerEvent
from app.models.schemas import (
    KarigarDetailOut,
    KarigarOut,
    KariKoshOut,
    LedgerEventOut,
)
from app.services.errors import AuthzError, NotFoundError
from app.services.job_service import build_job_out


def _get_visible_karigar_and_jobs(
    db: Session,
    actor: Actor,
    karigar_id: int,
) -> tuple[Karigar, list[JobOrder]]:
    """Enforce karigar scoping rules for profiles, KariKosh breakdowns, and ledgers.

    - A karigar can read only his own full account (`actor.id == karigar_id`).
    - A jeweller can read a karigar only if they share at least one job order, and
      the returned jobs are strictly scoped to that jeweller (never leaking other
      jewellers' work).
    """
    if actor.role == "karigar":
        if actor.id != karigar_id:
            raise NotFoundError(f"Karigar {karigar_id} not found.")
        karigar = db.get(Karigar, karigar_id)
        if karigar is None:
            raise NotFoundError(f"Karigar {karigar_id} not found.")
        jobs = list(
            db.execute(
                select(JobOrder)
                .where(JobOrder.karigar_id == karigar_id)
                .order_by(JobOrder.created_at.desc(), JobOrder.id.asc())
            )
            .scalars()
            .all()
        )
        return karigar, jobs

    karigar = db.get(Karigar, karigar_id)
    if karigar is None:
        raise NotFoundError(f"Karigar {karigar_id} not found.")

    scoped_jobs = list(
        db.execute(
            select(JobOrder)
            .where(
                JobOrder.karigar_id == karigar_id,
                JobOrder.jeweller_id == actor.id,
            )
            .order_by(JobOrder.created_at.desc(), JobOrder.id.asc())
        )
        .scalars()
        .all()
    )
    if not scoped_jobs:
        # Cross-tenant isolation: pretend karigar is not accessible to unrelated jeweller.
        raise NotFoundError(f"Karigar {karigar_id} not found.")
    return karigar, scoped_jobs


def list_karigars_for_actor(db: Session, actor: Actor) -> list[KarigarOut]:
    """Read-only: list karigars that the authenticated jeweller has job relationships with."""
    if actor.role != "jeweller":
        raise AuthzError("Only jewellers can list karigars.")

    stmt = (
        select(Karigar)
        .where(
            exists(
                select(JobOrder.id).where(
                    JobOrder.karigar_id == Karigar.id,
                    JobOrder.jeweller_id == actor.id,
                )
            )
        )
        .order_by(Karigar.id.asc())
    )
    rows = list(db.execute(stmt).scalars().all())
    return [KarigarOut.model_validate(row) for row in rows]


def _build_kari_kosh_out(karigar: Karigar, visible_jobs: list[JobOrder]) -> KariKoshOut:
    breakdown = compute_kari_kosh_score(
        KariKoshStats(
            jobs_completed=karigar.jobs_completed,
            on_time_deliveries=karigar.on_time_deliveries,
            total_gold_handled_g=karigar.total_gold_handled_g,
            jobs_disputed=karigar.jobs_disputed,
            disputes_resolved_against_karigar=0,
        )
    )
    return KariKoshOut(
        score=breakdown.score,
        jobs_completed=karigar.jobs_completed,
        jobs_disputed=karigar.jobs_disputed,
        on_time_rate=breakdown.on_time_rate,
        total_gold_handled_g=karigar.total_gold_handled_g,
        loan_readiness=breakdown.loan_readiness,
        clean_settlements_pts=breakdown.clean_settlements_pts,
        on_time_pts=breakdown.on_time_pts,
        volume_consistency_pts=breakdown.volume_consistency_pts,
        dispute_penalty_pts=breakdown.dispute_penalty_pts,
        explanation=breakdown.explanation,
        recent_jobs=[build_job_out(job) for job in visible_jobs[:5]],
    )


def get_karigar_profile(db: Session, actor: Actor, karigar_id: int) -> KarigarDetailOut:
    """Read-only: return a karigar account summary paired with actor-visible jobs."""
    karigar, jobs = _get_visible_karigar_and_jobs(db, actor, karigar_id)
    return KarigarDetailOut(
        karigar=KarigarOut.model_validate(karigar),
        kari_kosh=_build_kari_kosh_out(karigar, jobs),
        jobs=[build_job_out(job) for job in jobs],
    )


def get_karikosh_breakdown(db: Session, actor: Actor, karigar_id: int) -> KariKoshOut:
    """Read-only: compute KariKosh Trust Score breakdown + scoped recent jobs."""
    karigar, jobs = _get_visible_karigar_and_jobs(db, actor, karigar_id)
    return _build_kari_kosh_out(karigar, jobs)


def get_karigar_ledger(db: Session, actor: Actor, karigar_id: int) -> list[LedgerEventOut]:
    """Read-only: return full ledger event history for a karigar, scoped to actor."""
    _, jobs = _get_visible_karigar_and_jobs(db, actor, karigar_id)
    job_ids = [job.id for job in jobs]
    if not job_ids:
        return []
    events = list(
        db.execute(
            select(LedgerEvent)
            .where(LedgerEvent.job_id.in_(job_ids))
            .order_by(LedgerEvent.created_at.desc(), LedgerEvent.id.desc())
        )
        .scalars()
        .all()
    )
    return [LedgerEventOut.model_validate(evt) for evt in events]
