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
    assert demo_job.craft_type == CraftType.PLAIN_HANDCRAFTED
    assert demo_job.wastage_status == WastageStatus.GREEN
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


def test_sqlite_triggers_installed_for_preexisting_table(tmp_path: Path) -> None:
    """init_db installs SQLite immutability triggers even when ledger_events already exists."""
    db_file = tmp_path / "preexisting.db"
    test_engine = build_engine(f"sqlite:///{db_file.as_posix()}")

    # Create tables manually without triggers, simulating an older/pre-existing DB file
    with test_engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE jewellers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name VARCHAR(120) NOT NULL,
                    phone VARCHAR(20) NOT NULL UNIQUE,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE karigars (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name VARCHAR(120) NOT NULL,
                    phone VARCHAR(20) NOT NULL UNIQUE,
                    preferred_language VARCHAR(8) NOT NULL,
                    kari_kosh_score INTEGER NOT NULL,
                    jobs_completed INTEGER NOT NULL,
                    jobs_disputed INTEGER NOT NULL,
                    total_gold_handled_g VARCHAR(32) NOT NULL,
                    on_time_deliveries INTEGER NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE job_orders (
                    id VARCHAR(36) PRIMARY KEY,
                    jeweller_id INTEGER NOT NULL REFERENCES jewellers(id),
                    karigar_id INTEGER NOT NULL REFERENCES karigars(id),
                    ornament_type VARCHAR(120) NOT NULL,
                    craft_type VARCHAR(32) NOT NULL,
                    purity_karat VARCHAR(16) NOT NULL,
                    issued_weight_g VARCHAR(32) NOT NULL,
                    agreed_ghat_pct VARCHAR(32) NOT NULL,
                    agreed_ghat_g VARCHAR(32) NOT NULL,
                    wastage_status VARCHAR(16) NOT NULL,
                    wastage_note TEXT,
                    piece_rate_wage VARCHAR(32) NOT NULL,
                    due_date DATETIME NOT NULL,
                    status VARCHAR(40) NOT NULL,
                    milestone VARCHAR(24) NOT NULL,
                    issue_hash VARCHAR(64) NOT NULL,
                    scale_photo_path VARCHAR(255),
                    voice_audio_path VARCHAR(255),
                    voice_script TEXT,
                    returned_ornament_g VARCHAR(32),
                    returned_scrap_g VARCHAR(32),
                    variance_g VARCHAR(32),
                    jeweller_approved_at DATETIME,
                    karigar_approved_at DATETIME,
                    settlement_hash VARCHAR(64),
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE ledger_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id VARCHAR(36) NOT NULL REFERENCES job_orders(id),
                    event_type VARCHAR(40) NOT NULL,
                    payload_json TEXT NOT NULL,
                    prev_hash VARCHAR(64),
                    event_hash VARCHAR(64) NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text("INSERT INTO jewellers (id, name, phone, created_at) VALUES (1, 'Lakshmi', '999', '2026-12-11T00:00:00Z')")
        )
        conn.execute(
            text(
                "INSERT INTO karigars (id, name, phone, preferred_language, kari_kosh_score, jobs_completed, jobs_disputed, total_gold_handled_g, on_time_deliveries, created_at) "
                "VALUES (1, 'Ramesh', '888', 'KN', 80, 1, 0, '54.250', 1, '2026-12-11T00:00:00Z')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO job_orders (id, jeweller_id, karigar_id, ornament_type, craft_type, purity_karat, issued_weight_g, agreed_ghat_pct, agreed_ghat_g, wastage_status, piece_rate_wage, due_date, status, milestone, issue_hash, created_at, updated_at) "
                "VALUES ('job-1', 1, 1, 'Ring', 'CASTING', '22K', '10.000', '2.00', '0.200', 'GREEN', '100.00', '2026-12-15T00:00:00Z', 'IN_PROGRESS', 'ISSUED', 'abc', '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO ledger_events (id, job_id, event_type, payload_json, prev_hash, event_hash, created_at) "
                "VALUES (1, 'job-1', 'JOB_ISSUED', '{}', '0', 'h1', '2026-12-11T00:00:00Z')"
            )
        )
        triggers_before = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='ledger_events'")
        ).fetchall()
        assert triggers_before == []

    # Calling init_db on pre-existing table must install both SQLite triggers
    init_db(test_engine)

    with test_engine.connect() as conn:
        triggers_after = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='ledger_events'")
            ).fetchall()
        }
    assert {"trg_ledger_events_no_update", "trg_ledger_events_no_delete"}.issubset(triggers_after)

    with test_engine.connect() as conn:
        job_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(job_orders)")).fetchall()}
    assert "return_revision" in job_cols

    with pytest.raises(IntegrityError):
        with test_engine.begin() as conn:
            conn.execute(
                text("UPDATE ledger_events SET payload_json = :p WHERE id = 1"),
                {"p": '{"tampered":true}'},
            )

    with pytest.raises(IntegrityError):
        with test_engine.begin() as conn:
            conn.execute(text("DELETE FROM ledger_events WHERE id = 1"))

    test_engine.dispose()


def test_concurrent_ledger_appends_prevent_chain_forks(tmp_path: Path) -> None:
    """Concurrent threads appending to the same job produce a strictly linear, fork-free chain."""
    from concurrent.futures import ThreadPoolExecutor

    db_file = tmp_path / "concurrent_ledger.db"
    test_engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(test_engine)
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as setup_db:
        seed_database(setup_db)

    demo_job_id = "11111111-1111-4111-8111-111111111101"

    def _worker(idx: int) -> str:
        with TestingSession() as worker_db:
            ev = append_ledger_event(
                worker_db,
                job_id=demo_job_id,
                event_type=LedgerEventType.MILESTONE_UPDATED,
                payload={"worker": idx, "milestone": "CASTING"},
                max_retries=12,
            )
            worker_db.commit()
            return ev.event_hash

    worker_count = 6
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        hashes = list(pool.map(_worker, range(worker_count)))

    assert len(hashes) == worker_count
    assert len(set(hashes)) == worker_count

    with TestingSession() as check_db:
        events = check_db.scalars(
            select(LedgerEvent).where(LedgerEvent.job_id == demo_job_id).order_by(LedgerEvent.id)
        ).all()

    # 1 seeded JOB_ISSUED + 6 concurrent MILESTONE_UPDATED events
    assert len(events) == 1 + worker_count
    prev_hashes = [ev.prev_hash for ev in events]
    assert len(set(prev_hashes)) == len(events)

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

    test_engine.dispose()


def test_utc_datetime_preserves_timezone_on_sqlite_and_job_out(db_session) -> None:
    """UTCDateTime normalizes to UTC on bind, restores tzinfo on SQLite read, and rejects naive datetimes."""
    session, _ = db_session
    seed_database(session)

    ramesh = session.scalar(select(Karigar).where(Karigar.name == "Ramesh"))
    jeweller = session.scalar(select(Jeweller))
    assert ramesh is not None and jeweller is not None

    ist = timezone(timedelta(hours=5, minutes=30))
    ist_due = datetime(2026, 12, 15, 23, 30, 0, tzinfo=ist)
    expected_utc_due = datetime(2026, 12, 15, 18, 0, 0, tzinfo=timezone.utc)

    job = JobOrder(
        id="44444444-4444-4444-8444-444444444401",
        jeweller_id=jeweller.id,
        karigar_id=ramesh.id,
        ornament_type="UTC Bangle",
        craft_type=CraftType.CASTING,
        purity_karat="22K",
        issued_weight_g=Decimal("10.000"),
        agreed_ghat_pct=Decimal("2.00"),
        agreed_ghat_g=Decimal("0.200"),
        wastage_status=WastageStatus.GREEN,
        piece_rate_wage=Decimal("500.00"),
        due_date=ist_due,
        status=JobStatus.PENDING_KARIGAR_SIGN,
        milestone=Milestone.ISSUED,
        issue_hash="c" * 64,
    )
    session.add(job)
    session.commit()
    session.expire_all()

    reloaded = session.get(JobOrder, "44444444-4444-4444-8444-444444444401")
    assert reloaded is not None
    assert reloaded.due_date.tzinfo == timezone.utc
    assert reloaded.due_date.utcoffset() == timedelta(0)
    assert reloaded.due_date == expected_utc_due
    assert reloaded.created_at.tzinfo == timezone.utc

    job_json = json.loads(JobOut.model_validate(reloaded).model_dump_json())
    assert job_json["due_date"].endswith("Z") or job_json["due_date"].endswith("+00:00")
    assert "2026-12-15T18:00:00" in job_json["due_date"]

    # Naive datetime is rejected
    naive_job = JobOrder(
        id="44444444-4444-4444-8444-444444444402",
        jeweller_id=jeweller.id,
        karigar_id=ramesh.id,
        ornament_type="Naive Bangle",
        craft_type=CraftType.CASTING,
        purity_karat="22K",
        issued_weight_g=Decimal("10.000"),
        agreed_ghat_pct=Decimal("2.00"),
        agreed_ghat_g=Decimal("0.200"),
        wastage_status=WastageStatus.GREEN,
        piece_rate_wage=Decimal("500.00"),
        due_date=datetime(2026, 12, 15, 18, 0, 0),
        status=JobStatus.PENDING_KARIGAR_SIGN,
        milestone=Milestone.ISSUED,
        issue_hash="d" * 64,
    )
    session.add(naive_job)
    with pytest.raises(Exception):
        session.commit()
    session.rollback()


def test_validation_error_with_value_error_ctx_returns_422() -> None:
    """RequestValidationError containing raw ValueError in ctx serializes to 422 {error, detail}."""
    route_path = "/api/_test_validation_probe"

    @app.post(route_path)
    def _probe_endpoint(body: ReturnRequest) -> dict[str, str]:
        return {"ok": str(body.returned_ornament_g)}

    try:
        with TestClient(app) as client:
            res = client.post(
                route_path,
                json={"returned_ornament_g": 50.15, "returned_scrap_g": "2.200"},
            )
        assert res.status_code == 422
        data = res.json()
        assert data["error"] == "validation_error"
        assert isinstance(data["detail"], list)
        assert "Float values are not allowed" in str(data["detail"])
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != route_path]


def test_positive_weight_rejects_values_rounding_to_zero() -> None:
    """PositiveWeightDecimal rejects sub-milligram inputs that round down to 0.000 under ROUND_HALF_EVEN."""
    due = datetime.now(timezone.utc) + timedelta(days=2)

    # 0.0004 rounds to 0.000 -> must be rejected
    with pytest.raises(ValidationError):
        IssueJobRequest(
            karigar_id=1,
            ornament_type="Micro Stud",
            craft_type=CraftType.CASTING,
            purity_karat="22K",
            issued_weight_g="0.0004",  # type: ignore[arg-type]
            agreed_ghat_pct="2.00",    # type: ignore[arg-type]
            due_date=due,
        )

    with pytest.raises(ValidationError):
        OcrResult(
            weight_grams="0.0004",  # type: ignore[arg-type]
            purity_karat="22K",
            ornament_type="Micro Stud",
            confidence="0.90",      # type: ignore[arg-type]
        )

    # 0.0005 rounds half-to-even -> 0.000 -> rejected for strictly_positive
    with pytest.raises(ValidationError):
        IssueJobRequest(
            karigar_id=1,
            ornament_type="Micro Stud",
            craft_type=CraftType.CASTING,
            purity_karat="22K",
            issued_weight_g="0.0005",  # type: ignore[arg-type]
            agreed_ghat_pct="2.00",    # type: ignore[arg-type]
            due_date=due,
        )

    # Non-negative WeightDecimal rounds 0.0005 -> 0.000 and 0.0015 -> 0.002 (ROUND_HALF_EVEN)
    ret = ReturnRequest(returned_ornament_g="0.0005", returned_scrap_g="0.0015")  # type: ignore[arg-type]
    assert ret.returned_ornament_g == Decimal("0.000")
    assert ret.returned_scrap_g == Decimal("0.002")

    # 0.0006 rounds to 0.001 and 0.001 stays 0.001 -> both accepted
    ok_round_up = OcrResult(
        weight_grams="0.0006",  # type: ignore[arg-type]
        purity_karat="22K",
        ornament_type="Micro Stud",
        confidence="0.95",      # type: ignore[arg-type]
    )
    assert ok_round_up.weight_grams == Decimal("0.001")

    ok_exact = OcrResult(
        weight_grams="0.001",   # type: ignore[arg-type]
        purity_karat="22K",
        ornament_type="Micro Stud",
        confidence="0.95",      # type: ignore[arg-type]
    )
    assert ok_exact.weight_grams == Decimal("0.001")

