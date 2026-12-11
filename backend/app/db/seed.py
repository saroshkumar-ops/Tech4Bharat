"""Idempotent database seed script for SwarnaSetu.

Runnable directly via:
    python -m app.db.seed
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.wastage_agent import check_wastage
from app.core.security import GENESIS_HASH, compute_ledger_event_hash
from app.db.database import (
    Jeweller,
    JobOrder,
    Karigar,
    SessionLocal,
    append_ledger_event,
    init_db,
)
from app.models.schemas import (
    CraftType,
    JobStatus,
    Language,
    LedgerEventType,
    Milestone,
    WastageStatus,
)


def compute_agreed_ghat_g(issued_weight_g: Decimal, agreed_ghat_pct: Decimal) -> Decimal:
    """Compute allowed wastage weight in grams using ROUND_HALF_EVEN to 3 decimal places."""
    raw = (issued_weight_g * agreed_ghat_pct) / Decimal("100")
    return raw.quantize(Decimal("0.001"), rounding=ROUND_HALF_EVEN)


def _utc_offset(days: int = 0, hours: int = 0) -> datetime:
    """Return a deterministic UTC timestamp relative to a fixed anchor or current time."""
    return datetime.now(timezone.utc) + timedelta(days=days, hours=hours)


def _get_or_create_jeweller(db: Session, *, name: str, phone: str) -> tuple[Jeweller, bool]:
    existing = db.scalar(select(Jeweller).where(Jeweller.phone == phone))
    if existing is not None:
        return existing, False
    jeweller = Jeweller(name=name, phone=phone)
    db.add(jeweller)
    db.flush()
    return jeweller, True


def _get_or_create_karigar(
    db: Session,
    *,
    name: str,
    phone: str,
    preferred_language: Language,
    kari_kosh_score: int,
    jobs_completed: int,
    jobs_disputed: int,
    total_gold_handled_g: Decimal,
    on_time_deliveries: int,
) -> tuple[Karigar, bool]:
    existing = db.scalar(select(Karigar).where(Karigar.phone == phone))
    if existing is not None:
        return existing, False
    karigar = Karigar(
        name=name,
        phone=phone,
        preferred_language=preferred_language,
        kari_kosh_score=kari_kosh_score,
        jobs_completed=jobs_completed,
        jobs_disputed=jobs_disputed,
        total_gold_handled_g=total_gold_handled_g,
        on_time_deliveries=on_time_deliveries,
    )
    db.add(karigar)
    db.flush()
    return karigar, True


def _seed_job_with_events(
    db: Session,
    *,
    job_id: str,
    jeweller_id: int,
    karigar_id: int,
    ornament_type: str,
    craft_type: CraftType,
    purity_karat: str,
    issued_weight_g: Decimal,
    agreed_ghat_pct: Decimal,
    wastage_status: WastageStatus,
    wastage_note: str | None,
    piece_rate_wage: Decimal,
    due_date: datetime,
    status: JobStatus,
    milestone: Milestone,
    scale_photo_path: str | None = None,
    voice_audio_path: str | None = None,
    voice_script: str | None = None,
    returned_ornament_g: Decimal | None = None,
    returned_scrap_g: Decimal | None = None,
    variance_g: Decimal | None = None,
    return_revision: int = 0,
    jeweller_approved_at: datetime | None = None,
    karigar_approved_at: datetime | None = None,
    events: list[tuple[LedgerEventType, dict[str, Any], datetime]],
) -> bool:
    """Insert a job order and its hash-chained ledger events if not already present."""
    existing = db.get(JobOrder, job_id)
    if existing is not None:
        return False

    agreed_ghat_g = compute_agreed_ghat_g(issued_weight_g, agreed_ghat_pct)
    first_event_type, first_payload, first_ts = events[0]
    issue_hash = compute_ledger_event_hash(
        job_id=job_id,
        event_type=first_event_type,
        payload=first_payload,
        prev_hash=GENESIS_HASH,
    )

    job = JobOrder(
        id=job_id,
        jeweller_id=jeweller_id,
        karigar_id=karigar_id,
        ornament_type=ornament_type,
        craft_type=craft_type,
        purity_karat=purity_karat,
        issued_weight_g=issued_weight_g,
        agreed_ghat_pct=agreed_ghat_pct,
        agreed_ghat_g=agreed_ghat_g,
        wastage_status=wastage_status,
        wastage_note=wastage_note,
        piece_rate_wage=piece_rate_wage,
        due_date=due_date,
        status=status,
        milestone=milestone,
        issue_hash=issue_hash,
        scale_photo_path=scale_photo_path,
        voice_audio_path=voice_audio_path,
        voice_script=voice_script,
        returned_ornament_g=returned_ornament_g,
        returned_scrap_g=returned_scrap_g,
        variance_g=variance_g,
        return_revision=return_revision,
        jeweller_approved_at=jeweller_approved_at,
        karigar_approved_at=karigar_approved_at,
        created_at=first_ts,
        updated_at=events[-1][2],
    )
    db.add(job)
    db.flush()

    last_event_hash: str | None = None
    for event_type, payload, ts in events:
        ledger_rec = append_ledger_event(
            db,
            job_id=job_id,
            event_type=event_type,
            payload=payload,
            created_at=ts,
        )
        last_event_hash = ledger_rec.event_hash

    if status == JobStatus.SETTLED and last_event_hash is not None:
        job.settlement_hash = last_event_hash
        db.flush()

    return True


def seed_database(db: Session) -> dict[str, int]:
    """Populate initial demo jeweller, karigars, jobs, and hash-chained ledger events idempotently."""
    created_counts = {"jewellers": 0, "karigars": 0, "job_orders": 0}

    jeweller, created = _get_or_create_jeweller(
        db,
        name="Lakshmi Jewellers",
        phone="+919845000001",
    )
    if created:
        created_counts["jewellers"] += 1

    ramesh, created = _get_or_create_karigar(
        db,
        name="Ramesh",
        phone="+919845010001",
        preferred_language=Language.KN,
        kari_kosh_score=82,
        jobs_completed=14,
        jobs_disputed=0,
        total_gold_handled_g=Decimal("412.750"),
        on_time_deliveries=13,
    )
    if created:
        created_counts["karigars"] += 1

    imran, created = _get_or_create_karigar(
        db,
        name="Imran",
        phone="+919845010002",
        preferred_language=Language.HI,
        kari_kosh_score=55,
        jobs_completed=6,
        jobs_disputed=1,
        total_gold_handled_g=Decimal("148.500"),
        on_time_deliveries=5,
    )
    if created:
        created_counts["karigars"] += 1

    venkat, created = _get_or_create_karigar(
        db,
        name="Venkat",
        phone="+919845010003",
        preferred_language=Language.TE,
        kari_kosh_score=10,
        jobs_completed=1,
        jobs_disputed=0,
        total_gold_handled_g=Decimal("12.400"),
        on_time_deliveries=1,
    )
    if created:
        created_counts["karigars"] += 1

    now = datetime.now(timezone.utc)

    # 1. Primary Demo Job: EXACT numbers (54.250g, 22K, Temple Bangles, PLAIN_HANDCRAFTED, 3.5% -> 1.899g)
    demo_issued = Decimal("54.250")
    demo_pct = Decimal("3.50")
    demo_ghat = compute_agreed_ghat_g(demo_issued, demo_pct)  # Decimal("1.899")
    demo_wastage = check_wastage(CraftType.PLAIN_HANDCRAFTED, demo_pct, demo_issued)
    if _seed_job_with_events(
        db,
        job_id="11111111-1111-4111-8111-111111111101",
        jeweller_id=jeweller.id,
        karigar_id=ramesh.id,
        ornament_type="Temple Bangles",
        craft_type=CraftType.PLAIN_HANDCRAFTED,
        purity_karat="22K",
        issued_weight_g=demo_issued,
        agreed_ghat_pct=demo_pct,
        wastage_status=demo_wastage.status,
        wastage_note=demo_wastage.message,
        piece_rate_wage=Decimal("4500.00"),
        due_date=now + timedelta(days=4),
        status=JobStatus.PENDING_KARIGAR_SIGN,
        milestone=Milestone.ISSUED,
        voice_script=(
            "Lakshmi Jewellers has issued 54.250g of 22K gold for Temple Bangles "
            "with 3.50% agreed ghat (1.899g). Please confirm to begin work."
        ),
        events=[
            (
                LedgerEventType.JOB_ISSUED,
                {
                    "jeweller": "Lakshmi Jewellers",
                    "karigar_id": ramesh.id,
                    "ornament_type": "Temple Bangles",
                    "craft_type": CraftType.PLAIN_HANDCRAFTED.value,
                    "purity_karat": "22K",
                    "issued_weight_g": demo_issued,
                    "agreed_ghat_pct": demo_pct,
                    "agreed_ghat_g": demo_ghat,
                    "piece_rate_wage": Decimal("4500.00"),
                },
                now - timedelta(hours=2),
            ),
        ],
    ):
        created_counts["job_orders"] += 1

    # 2. IN_PROGRESS Job (near wedding deadline - due in 1 day)
    haram_issued = Decimal("68.400")
    haram_pct = Decimal("7.00")
    haram_ghat = compute_agreed_ghat_g(haram_issued, haram_pct)
    if _seed_job_with_events(
        db,
        job_id="11111111-1111-4111-8111-111111111102",
        jeweller_id=jeweller.id,
        karigar_id=ramesh.id,
        ornament_type="Bridal Haram Necklace",
        craft_type=CraftType.FILIGREE,
        purity_karat="22K",
        issued_weight_g=haram_issued,
        agreed_ghat_pct=haram_pct,
        wastage_status=WastageStatus.GREEN,
        wastage_note="Within standard Filigree band (6-9%). Wedding order priority.",
        piece_rate_wage=Decimal("8200.00"),
        due_date=now + timedelta(days=1),
        status=JobStatus.IN_PROGRESS,
        milestone=Milestone.POLISHING,
        events=[
            (
                LedgerEventType.JOB_ISSUED,
                {
                    "ornament_type": "Bridal Haram Necklace",
                    "issued_weight_g": haram_issued,
                    "agreed_ghat_pct": haram_pct,
                    "agreed_ghat_g": haram_ghat,
                },
                now - timedelta(days=5),
            ),
            (
                LedgerEventType.KARIGAR_CONFIRMED,
                {"karigar_id": ramesh.id, "method": "voice"},
                now - timedelta(days=5, hours=-1),
            ),
            (
                LedgerEventType.MILESTONE_UPDATED,
                {"milestone": Milestone.POLISHING.value, "note": "Wedding deadline tomorrow"},
                now - timedelta(hours=6),
            ),
        ],
    ):
        created_counts["job_orders"] += 1

    # 3. IN_PROGRESS Job (Imran)
    jhumka_issued = Decimal("24.800")
    jhumka_pct = Decimal("6.50")
    jhumka_ghat = compute_agreed_ghat_g(jhumka_issued, jhumka_pct)
    if _seed_job_with_events(
        db,
        job_id="11111111-1111-4111-8111-111111111103",
        jeweller_id=jeweller.id,
        karigar_id=imran.id,
        ornament_type="Kundan Jhumka Pair",
        craft_type=CraftType.STONE_SETTING,
        purity_karat="22K",
        issued_weight_g=jhumka_issued,
        agreed_ghat_pct=jhumka_pct,
        wastage_status=WastageStatus.GREEN,
        wastage_note="Within Stone Setting band (6-9%).",
        piece_rate_wage=Decimal("3200.00"),
        due_date=now + timedelta(days=5),
        status=JobStatus.IN_PROGRESS,
        milestone=Milestone.SETTING,
        events=[
            (
                LedgerEventType.JOB_ISSUED,
                {
                    "ornament_type": "Kundan Jhumka Pair",
                    "issued_weight_g": jhumka_issued,
                    "agreed_ghat_pct": jhumka_pct,
                    "agreed_ghat_g": jhumka_ghat,
                },
                now - timedelta(days=2),
            ),
            (
                LedgerEventType.KARIGAR_CONFIRMED,
                {"karigar_id": imran.id, "method": "tap"},
                now - timedelta(days=2, hours=-1),
            ),
            (
                LedgerEventType.MILESTONE_UPDATED,
                {"milestone": Milestone.SETTING.value},
                now - timedelta(days=1),
            ),
        ],
    ):
        created_counts["job_orders"] += 1

    # 4-8. Five SETTLED historical jobs so KariKosh cards have real verified history
    settled_specs = [
        {
            "job_id": "11111111-1111-4111-8111-111111111104",
            "karigar_id": ramesh.id,
            "ornament_type": "Antique Lakshmi Haar",
            "craft_type": CraftType.PLAIN_HANDCRAFTED,
            "purity_karat": "22K",
            "issued": Decimal("42.000"),
            "pct": Decimal("3.50"),
            "ornament_ret": Decimal("39.100"),
            "scrap_ret": Decimal("1.430"),
            "wage": Decimal("3800.00"),
            "days_ago": 28,
        },
        {
            "job_id": "11111111-1111-4111-8111-111111111105",
            "karigar_id": ramesh.id,
            "ornament_type": "Gold Mangalsutra Chain",
            "craft_type": CraftType.PLAIN_HANDCRAFTED,
            "purity_karat": "22K",
            "issued": Decimal("28.500"),
            "pct": Decimal("3.20"),
            "ornament_ret": Decimal("26.400"),
            "scrap_ret": Decimal("1.188"),
            "wage": Decimal("2600.00"),
            "days_ago": 20,
        },
        {
            "job_id": "11111111-1111-4111-8111-111111111106",
            "karigar_id": ramesh.id,
            "ornament_type": "Guttapusalu Choker",
            "craft_type": CraftType.FILIGREE,
            "purity_karat": "22K",
            "issued": Decimal("36.125"),
            "pct": Decimal("7.50"),
            "ornament_ret": Decimal("32.100"),
            "scrap_ret": Decimal("1.314"),
            "wage": Decimal("5100.00"),
            "days_ago": 12,
        },
        {
            "job_id": "11111111-1111-4111-8111-111111111107",
            "karigar_id": imran.id,
            "ornament_type": "Meenakari Kada",
            "craft_type": CraftType.CASTING,
            "purity_karat": "22K",
            "issued": Decimal("31.600"),
            "pct": Decimal("2.00"),
            "ornament_ret": Decimal("29.900"),
            "scrap_ret": Decimal("1.068"),
            "wage": Decimal("2900.00"),
            "days_ago": 15,
        },
        {
            "job_id": "11111111-1111-4111-8111-111111111108",
            "karigar_id": venkat.id,
            "ornament_type": "Plain Wedding Band",
            "craft_type": CraftType.PLAIN_HANDCRAFTED,
            "purity_karat": "22K",
            "issued": Decimal("12.400"),
            "pct": Decimal("3.00"),
            "ornament_ret": Decimal("11.550"),
            "scrap_ret": Decimal("0.478"),
            "wage": Decimal("1200.00"),
            "days_ago": 9,
        },
    ]

    for spec in settled_specs:
        issued = spec["issued"]
        pct = spec["pct"]
        ghat = compute_agreed_ghat_g(issued, pct)
        ornament_ret = spec["ornament_ret"]
        scrap_ret = spec["scrap_ret"]
        variance = issued - (ornament_ret + scrap_ret + ghat)
        days_ago = int(spec["days_ago"])
        t_issue = now - timedelta(days=days_ago + 4)
        t_confirm = now - timedelta(days=days_ago + 3)
        t_return = now - timedelta(days=days_ago + 1)
        t_j_app = now - timedelta(days=days_ago, hours=4)
        t_k_app = now - timedelta(days=days_ago, hours=2)
        t_settled = now - timedelta(days=days_ago)

        if _seed_job_with_events(
            db,
            job_id=str(spec["job_id"]),
            jeweller_id=jeweller.id,
            karigar_id=int(spec["karigar_id"]),
            ornament_type=str(spec["ornament_type"]),
            craft_type=spec["craft_type"],
            purity_karat=str(spec["purity_karat"]),
            issued_weight_g=issued,
            agreed_ghat_pct=pct,
            wastage_status=WastageStatus.GREEN,
            wastage_note="Balanced within +/-0.005g tolerance.",
            piece_rate_wage=spec["wage"],
            due_date=t_settled + timedelta(days=1),
            status=JobStatus.SETTLED,
            milestone=Milestone.READY,
            returned_ornament_g=ornament_ret,
            returned_scrap_g=scrap_ret,
            variance_g=variance,
            return_revision=1,
            jeweller_approved_at=t_j_app,
            karigar_approved_at=t_k_app,
            events=[
                (
                    LedgerEventType.JOB_ISSUED,
                    {
                        "ornament_type": spec["ornament_type"],
                        "issued_weight_g": issued,
                        "agreed_ghat_pct": pct,
                        "agreed_ghat_g": ghat,
                    },
                    t_issue,
                ),
                (
                    LedgerEventType.KARIGAR_CONFIRMED,
                    {"karigar_id": spec["karigar_id"], "method": "tap"},
                    t_confirm,
                ),
                (
                    LedgerEventType.RETURN_SUBMITTED,
                    {
                        "return_revision": 1,
                        "returned_ornament_g": ornament_ret,
                        "returned_scrap_g": scrap_ret,
                        "variance_g": variance,
                    },
                    t_return,
                ),
                (
                    LedgerEventType.JEWELLER_APPROVED,
                    {"party": "jeweller", "approved_at": t_j_app},
                    t_j_app,
                ),
                (
                    LedgerEventType.KARIGAR_APPROVED,
                    {"party": "karigar", "approved_at": t_k_app},
                    t_k_app,
                ),
                (
                    LedgerEventType.SETTLED,
                    {
                        "variance_g": variance,
                        "piece_rate_wage": spec["wage"],
                        "status": "BALANCED",
                    },
                    t_settled,
                ),
            ],
        ):
            created_counts["job_orders"] += 1

    db.commit()
    return created_counts


def seed_if_empty(db: Session | None = None) -> bool:
    """Seed the database only if no job orders exist yet. Returns True if seeded."""
    own_session = db is None
    session = db or SessionLocal()
    try:
        has_jobs = session.scalar(select(JobOrder.id).limit(1)) is not None
        if has_jobs:
            return False
        seed_database(session)
        return True
    finally:
        if own_session:
            session.close()


def main() -> None:
    """CLI entry point for `python -m app.db.seed`."""
    init_db()
    with SessionLocal() as db:
        counts = seed_database(db)
    print(f"SwarnaSetu seed complete: {counts}")


if __name__ == "__main__":
    main()
