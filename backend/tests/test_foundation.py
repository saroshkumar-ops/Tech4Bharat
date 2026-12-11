"""Foundation tests for SwarnaSetu (DecimalStr safety, schemas, seed idempotency, ledger immutability, health)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.security import GENESIS_HASH, compute_ledger_event_hash
from app.db.database import (
    Base,
    Jeweller,
    JobOrder,
    Karigar,
    LedgerEvent,
    append_ledger_event,
    build_engine,
    init_db,
)
from app.db.seed import seed_database
from app.main import app
from app.models.schemas import (
    ApprovalRequest,
    ConfirmRequest,
    CraftType,
    IssueJobRequest,
    JobOut,
    JobStatus,
    KariKoshOut,
    KarigarOut,
    Language,
    LedgerEventOut,
    LedgerEventType,
    Milestone,
    MilestoneRequest,
    OcrResult,
    ReturnRequest,
    SettlementResult,
    WastageStatus,
)


@pytest.fixture()
def db_session(tmp_path: Path):
    """Provide an isolated SQLite file DB session for each test."""
    db_file = tmp_path / "test_swarnasetu.db"
    test_engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(test_engine)
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as session:
        yield session, test_engine
    test_engine.dispose()


def test_decimal_str_round_trip_no_drift(db_session) -> None:
    """DecimalStr stores exact canonical strings and restores Decimal with zero drift."""
    session, test_engine = db_session
    seed_database(session)

    # Insert a job with edge-case weights 54.250 and 0.001
    ramesh = session.scalar(select(Karigar).where(Karigar.name == "Ramesh"))
    jeweller = session.scalar(select(Jeweller))
    assert ramesh is not None and jeweller is not None

    edge_job = JobOrder(
        id="22222222-2222-4222-8222-222222222201",
        jeweller_id=jeweller.id,
        karigar_id=ramesh.id,
        ornament_type="Micro Stud",
        craft_type=CraftType.PLAIN_HANDCRAFTED,
        purity_karat="22K",
        issued_weight_g=Decimal("54.250"),
        agreed_ghat_pct=Decimal("3.50"),
        agreed_ghat_g=Decimal("1.899"),
        wastage_status=WastageStatus.GREEN,
        piece_rate_wage=Decimal("500.00"),
        due_date=datetime.now(timezone.utc) + timedelta(days=2),
        status=JobStatus.RETURN_SUBMITTED,
        milestone=Milestone.READY,
        issue_hash="a" * 64,
        returned_ornament_g=Decimal("52.350"),
        returned_scrap_g=Decimal("0.001"),
        variance_g=Decimal("0.000"),
    )
    session.add(edge_job)
    session.commit()
    session.expire_all()

    reloaded = session.get(JobOrder, "22222222-2222-4222-8222-222222222201")
    assert reloaded is not None
    assert isinstance(reloaded.issued_weight_g, Decimal)
    assert isinstance(reloaded.returned_scrap_g, Decimal)
    assert reloaded.issued_weight_g == Decimal("54.250")
    assert str(reloaded.issued_weight_g) == "54.250"
    assert reloaded.returned_scrap_g == Decimal("0.001")
    assert str(reloaded.returned_scrap_g) == "0.001"

    # Verify raw column value in SQLite is canonical text, not float
    with test_engine.connect() as conn:
        raw_row = conn.execute(
            text("SELECT issued_weight_g, returned_scrap_g FROM job_orders WHERE id = :id"),
            {"id": "22222222-2222-4222-8222-222222222201"},
        ).one()
    assert raw_row[0] == "54.250"
    assert raw_row[1] == "0.001"


def test_decimal_str_rejects_float(db_session) -> None:
    """DecimalStr raises TypeError if a Python float is ever passed to the DB layer."""
    session, _ = db_session
    seed_database(session)
    ramesh = session.scalar(select(Karigar).where(Karigar.name == "Ramesh"))
    jeweller = session.scalar(select(Jeweller))
    assert ramesh is not None and jeweller is not None

    bad_job = JobOrder(
        id="33333333-3333-4333-8333-333333333301",
        jeweller_id=jeweller.id,
        karigar_id=ramesh.id,
        ornament_type="Bad Float",
        craft_type=CraftType.CASTING,
        purity_karat="22K",
        issued_weight_g=54.25,  # type: ignore[arg-type]
        agreed_ghat_pct=Decimal("3.50"),
        agreed_ghat_g=Decimal("1.899"),
        wastage_status=WastageStatus.GREEN,
        piece_rate_wage=Decimal("100.00"),
        due_date=datetime.now(timezone.utc) + timedelta(days=1),
        status=JobStatus.PENDING_KARIGAR_SIGN,
        milestone=Milestone.ISSUED,
        issue_hash="b" * 64,
    )
    session.add(bad_job)
    with pytest.raises(Exception):
        session.commit()
    session.rollback()


def test_health_endpoint_200() -> None:
    """GET /api/health returns 200 with ok status and connected db."""
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db"] == "connected"
    assert "version" in body


def test_seed_idempotency_and_demo_job(db_session) -> None:
    """Running seed_database twice keeps exact row counts and preserves exact demo numbers."""
    session, _ = db_session

    first_counts = seed_database(session)
    assert first_counts == {"jewellers": 1, "karigars": 3, "job_orders": 8}

    snapshot_1 = (
        session.scalar(select(func.count()).select_from(Jeweller)),
        session.scalar(select(func.count()).select_from(Karigar)),
        session.scalar(select(func.count()).select_from(JobOrder)),
        session.scalar(select(func.count()).select_from(LedgerEvent)),
    )

    second_counts = seed_database(session)
    assert second_counts == {"jewellers": 0, "karigars": 0, "job_orders": 0}

    snapshot_2 = (
        session.scalar(select(func.count()).select_from(Jeweller)),
        session.scalar(select(func.count()).select_from(Karigar)),
        session.scalar(select(func.count()).select_from(JobOrder)),
        session.scalar(select(func.count()).select_from(LedgerEvent)),
    )
    assert snapshot_1 == snapshot_2 == (1, 3, 8, snapshot_1[3])

    # Verify demo job exact numbers and hash chain
    demo_job = session.get(JobOrder, "11111111-1111-4111-8111-111111111101")
    assert demo_job is not None
    assert demo_job.ornament_type == "Temple Bangles"
    assert demo_job.craft_type == CraftType.CASTING
    assert demo_job.purity_karat == "22K"
    assert demo_job.issued_weight_g == Decimal("54.250")
    assert demo_job.agreed_ghat_pct == Decimal("3.50")
    assert demo_job.agreed_ghat_g == Decimal("1.899")
    assert demo_job.status == JobStatus.PENDING_KARIGAR_SIGN
    assert demo_job.karigar.name == "Ramesh"
    assert demo_job.karigar.preferred_language == Language.KN


def test_ledger_events_append_only_and_hash_chain(db_session) -> None:
    """ledger_events rejects updates/deletes and maintains valid per-job SHA-256 chains."""
    session, _ = db_session
    seed_database(session)

    # Validate every seeded job's hash chain
    jobs = session.scalars(select(JobOrder)).all()
    assert len(jobs) == 8
    for job in jobs:
        events = session.scalars(
            select(LedgerEvent).where(LedgerEvent.job_id == job.id).order_by(LedgerEvent.id)
        ).all()
        assert len(events) >= 1
        expected_prev = GENESIS_HASH
        for ev in events:
            assert ev.prev_hash == expected_prev
            recomputed = compute_ledger_event_hash(
                job_id=ev.job_id,
                event_type=ev.event_type,
                payload=ev.payload_json,
                prev_hash=ev.prev_hash,
            )
            assert ev.event_hash == recomputed
            expected_prev = ev.event_hash

    first_event = session.scalars(select(LedgerEvent).order_by(LedgerEvent.id).limit(1)).one()

    # ORM update blocked
    first_event.payload_json = "{}"
    with pytest.raises(ValueError, match="append-only"):
        session.flush()
    session.rollback()

    # ORM delete blocked
    first_event = session.scalars(select(LedgerEvent).order_by(LedgerEvent.id).limit(1)).one()
    session.delete(first_event)
    with pytest.raises(ValueError, match="append-only"):
        session.flush()
    session.rollback()

    # SQLite trigger blocks core SQL UPDATE/DELETE too
    with pytest.raises(IntegrityError):
        session.execute(
            update(LedgerEvent).where(LedgerEvent.id == first_event.id).values(payload_json="{}")
        )
    session.rollback()

    with pytest.raises(IntegrityError):
        session.execute(delete(LedgerEvent).where(LedgerEvent.id == first_event.id))
    session.rollback()


def test_schemas_reject_negative_and_float_weights_and_serialize_strings() -> None:
    """Schemas reject floats/negatives, apply ROUND_HALF_EVEN to 3 dp, and output strings in JSON."""
    due = datetime.now(timezone.utc) + timedelta(days=3)

    # Reject float weights
    with pytest.raises(ValidationError):
        IssueJobRequest(
            karigar_id=1,
            ornament_type="Temple Bangles",
            craft_type=CraftType.CASTING,
            purity_karat="22K",
            issued_weight_g=54.25,  # type: ignore[arg-type]
            agreed_ghat_pct="3.50",  # type: ignore[arg-type]
            due_date=due,
        )

    # Reject float-imprecise JSON payload
    with pytest.raises(ValidationError):
        ReturnRequest.model_validate_json('{"returned_ornament_g": 50.15, "returned_scrap_g": "2.200"}')

    # Reject negative weights
    with pytest.raises(ValidationError):
        ReturnRequest(
            returned_ornament_g=Decimal("-0.001"),
            returned_scrap_g=Decimal("2.200"),
        )

    with pytest.raises(ValidationError):
        IssueJobRequest(
            karigar_id=1,
            ornament_type="Ring",
            craft_type=CraftType.CASTING,
            purity_karat="22K",
            issued_weight_g=Decimal("0.000"),
            agreed_ghat_pct=Decimal("2.00"),
            due_date=due,
        )

    # ROUND_HALF_EVEN quantization to 3 dp
    req = ReturnRequest(
        returned_ornament_g="50.1505",  # rounds half to even -> 50.150
        returned_scrap_g="2.2015",      # rounds half to even -> 2.202
    )
    assert req.returned_ornament_g == Decimal("50.150")
    assert req.returned_scrap_g == Decimal("2.202")

    # JSON serialization produces strings for all Decimals
    dumped = json.loads(req.model_dump_json())
    assert dumped["returned_ornament_g"] == "50.150"
    assert dumped["returned_scrap_g"] == "2.202"
    assert isinstance(dumped["returned_ornament_g"], str)
    assert isinstance(dumped["returned_scrap_g"], str)

    # Smoke-test remaining schema models
    ocr = OcrResult(
        weight_grams="54.250",
        purity_karat="22K",
        ornament_type="Temple Bangles",
        notes="Scale photo",
        confidence="0.98",
    )
    assert json.loads(ocr.model_dump_json())["weight_grams"] == "54.250"

    confirm = ConfirmRequest(method="voice", voice_transcript="Haudu")
    assert confirm.method == "voice"

    milestone = MilestoneRequest(milestone=Milestone.CASTING)
    assert milestone.milestone == Milestone.CASTING

    settlement = SettlementResult(
        issued_g="54.250",
        ornament_g="50.150",
        scrap_g="2.201",
        agreed_ghat_g="1.899",
        variance_g="0.000",
        status="BALANCED",
        deficit_mg=0,
        message="Balanced",
    )
    assert json.loads(settlement.model_dump_json())["variance_g"] == "0.000"

    approval = ApprovalRequest(party="karigar")
    assert approval.party == "karigar"


def test_orm_to_schema_serialization(db_session) -> None:
    """ORM objects map cleanly to JobOut, KarigarOut, KariKoshOut, and LedgerEventOut."""
    session, _ = db_session
    seed_database(session)

    ramesh = session.scalar(select(Karigar).where(Karigar.name == "Ramesh"))
    assert ramesh is not None
    karigar_out = KarigarOut.model_validate(ramesh)
    assert json.loads(karigar_out.model_dump_json())["total_gold_handled_g"] == "412.750"

    jobs = session.scalars(select(JobOrder).where(JobOrder.karigar_id == ramesh.id)).all()
    job_outs = [JobOut.model_validate(j) for j in jobs]
    karikosh = KariKoshOut(
        score=ramesh.kari_kosh_score,
        jobs_completed=ramesh.jobs_completed,
        jobs_disputed=ramesh.jobs_disputed,
        on_time_rate=Decimal("92.86"),
        total_gold_handled_g=ramesh.total_gold_handled_g,
        loan_readiness="EXCELLENT",
        recent_jobs=job_outs,
    )
    kk_json = json.loads(karikosh.model_dump_json())
    assert kk_json["on_time_rate"] == "92.86"
    assert kk_json["recent_jobs"][0]["issued_weight_g"]

    events = session.scalars(select(LedgerEvent).limit(3)).all()
    event_outs = [LedgerEventOut.model_validate(ev) for ev in events]
    assert len(event_outs) == 3


def test_global_exception_handlers_return_error_and_detail() -> None:
    """HTTP errors return uniform {error, detail} JSON payloads."""
    with TestClient(app) as client:
        response = client.get("/api/nonexistent-endpoint")
    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "http_error"
    assert "detail" in body


def test_auto_seed_defaults_off_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """AUTO_SEED defaults to False when ENV=production unless explicitly set."""
    from app.core.config import Settings

    monkeypatch.delenv("AUTO_SEED", raising=False)
    monkeypatch.delenv("ENV", raising=False)

    assert Settings(_env_file=None).AUTO_SEED is True
    assert Settings(_env_file=None, ENV="production").AUTO_SEED is False
    assert Settings(_env_file=None, ENV="PRODUCTION").AUTO_SEED is False
    assert Settings(_env_file=None, ENV="production", AUTO_SEED=True).AUTO_SEED is True
    assert Settings(_env_file=None, ENV="development", AUTO_SEED=False).AUTO_SEED is False

    monkeypatch.setenv("ENV", "production")
    assert Settings(_env_file=None).AUTO_SEED is False
    monkeypatch.setenv("AUTO_SEED", "true")
    assert Settings(_env_file=None).AUTO_SEED is True


def test_postgres_immutability_triggers_emitted_in_init_db(monkeypatch: pytest.MonkeyPatch) -> None:
    """init_db installs idempotent PostgreSQL append-only triggers when dialect is postgresql."""
    executed_sql: list[str] = []

    class _FakeConn:
        def execute(self, stmt, *args, **kwargs) -> None:
            executed_sql.append(str(stmt))

    class _FakeBegin:
        def __enter__(self) -> _FakeConn:
            return _FakeConn()

        def __exit__(self, *args) -> None:
            return None

    class _FakeDialect:
        name = "postgresql"

    class _FakePgEngine:
        dialect = _FakeDialect()

        def begin(self) -> _FakeBegin:
            return _FakeBegin()

    monkeypatch.setattr(Base.metadata, "create_all", lambda bind=None: None)
    init_db(_FakePgEngine())  # type: ignore[arg-type]

    assert len(executed_sql) == 3
    assert "CREATE OR REPLACE FUNCTION prevent_ledger_events_mutation()" in executed_sql[0]
    assert "RAISE EXCEPTION" in executed_sql[0]
    assert "DROP TRIGGER IF EXISTS trg_ledger_events_no_update_delete ON ledger_events" in executed_sql[1]
    assert "CREATE TRIGGER trg_ledger_events_no_update_delete" in executed_sql[2]
    assert "BEFORE UPDATE OR DELETE ON ledger_events" in executed_sql[2]

