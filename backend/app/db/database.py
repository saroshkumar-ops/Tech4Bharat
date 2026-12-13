"""SQLAlchemy 2.0 database engine, DecimalStr TypeDecorator, ORM models, and append-only ledger helper."""

from __future__ import annotations

import random
import time
import uuid
from collections.abc import Generator, Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from typing import Any

from sqlalchemy import (
    DDL,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    create_engine,
    event,
    select,
    text,
)
from sqlalchemy.engine import Dialect, Engine
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from app.core.config import settings
from app.core.security import GENESIS_HASH, canonical_json, compute_ledger_event_hash
from app.models.schemas import (
    CraftType,
    JobStatus,
    Language,
    LedgerEventType,
    Milestone,
    WastageStatus,
)


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class DecimalStr(TypeDecorator[Decimal]):
    """Store Decimal values as canonical fixed-scale strings to prevent SQLite float drift."""

    impl = String(32)
    cache_ok = True

    def __init__(self, places: int = 3) -> None:
        super().__init__()
        self.places = places
        self._quantum = Decimal(10) ** -places

    def process_bind_param(self, value: Any, dialect: Dialect) -> str | None:
        """Convert Decimal (or int/str) to a canonical fixed-decimal string before DB write."""
        if value is None:
            return None
        if isinstance(value, bool):
            raise TypeError("Boolean cannot be stored in DecimalStr.")
        if isinstance(value, float):
            raise TypeError("float is forbidden in DecimalStr; use Decimal or str.")
        if isinstance(value, Decimal):
            dec = value
        elif isinstance(value, (int, str)):
            try:
                dec = Decimal(str(value).strip())
            except InvalidOperation as exc:
                raise ValueError(f"Invalid Decimal value for DecimalStr: {value!r}") from exc
        else:
            raise TypeError(f"Unsupported type for DecimalStr: {type(value).__name__}")

        if not dec.is_finite():
            raise ValueError("Non-finite Decimal cannot be stored in DecimalStr.")

        quantized = dec.quantize(self._quantum, rounding=ROUND_HALF_EVEN)
        return format(quantized, "f")

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        """Restore exact Decimal from stored canonical string on DB read."""
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))


class UTCDateTime(TypeDecorator[datetime]):
    """Normalize aware datetimes to UTC on bind and re-attach timezone.utc on read."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> datetime | None:
        """Reject naive datetimes and convert aware datetimes to UTC before DB write."""
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError(f"Expected datetime for UTCDateTime, got {type(value).__name__}.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Naive datetime is not permitted in UTCDateTime; provide a timezone-aware datetime.")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Any, dialect: Dialect) -> datetime | None:
        """Re-attach UTC tzinfo when backends like SQLite strip timezone metadata."""
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for all SwarnaSetu ORM models."""


class Jeweller(Base):
    """Jeweller (gold issuer) master table."""

    __tablename__ = "jewellers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)

    jobs: Mapped[list[JobOrder]] = relationship(back_populates="jeweller")


class Karigar(Base):
    """Artisan goldsmith (karigar) account and KariKosh trust metrics."""

    __tablename__ = "karigars"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    preferred_language: Mapped[Language] = mapped_column(
        SAEnum(Language, native_enum=False, length=8),
        nullable=False,
        default=Language.KN,
    )
    kari_kosh_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jobs_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jobs_disputed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_gold_handled_g: Mapped[Decimal] = mapped_column(
        DecimalStr(places=3),
        nullable=False,
        default=Decimal("0.000"),
    )
    on_time_deliveries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)

    jobs: Mapped[list[JobOrder]] = relationship(back_populates="karigar")


class JobOrder(Base):
    """Gold job-work custody order linking a jeweller and karigar."""

    __tablename__ = "job_orders"
    __table_args__ = (
        Index("ix_job_orders_karigar_status", "karigar_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    jeweller_id: Mapped[int] = mapped_column(ForeignKey("jewellers.id"), nullable=False)
    karigar_id: Mapped[int] = mapped_column(ForeignKey("karigars.id"), nullable=False)
    ornament_type: Mapped[str] = mapped_column(String(120), nullable=False)
    craft_type: Mapped[CraftType] = mapped_column(
        SAEnum(CraftType, native_enum=False, length=32),
        nullable=False,
    )
    purity_karat: Mapped[str] = mapped_column(String(16), nullable=False)
    issued_weight_g: Mapped[Decimal] = mapped_column(DecimalStr(places=3), nullable=False)
    agreed_ghat_pct: Mapped[Decimal] = mapped_column(DecimalStr(places=2), nullable=False)
    agreed_ghat_g: Mapped[Decimal] = mapped_column(DecimalStr(places=3), nullable=False)
    wastage_status: Mapped[WastageStatus] = mapped_column(
        SAEnum(WastageStatus, native_enum=False, length=16),
        nullable=False,
        default=WastageStatus.GREEN,
    )
    wastage_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    piece_rate_wage: Mapped[Decimal] = mapped_column(
        DecimalStr(places=2),
        nullable=False,
        default=Decimal("0.00"),
    )
    due_date: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        SAEnum(JobStatus, native_enum=False, length=40),
        nullable=False,
        default=JobStatus.PENDING_KARIGAR_SIGN,
    )
    milestone: Mapped[Milestone] = mapped_column(
        SAEnum(Milestone, native_enum=False, length=24),
        nullable=False,
        default=Milestone.ISSUED,
    )
    issue_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scale_photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    voice_audio_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    voice_script: Mapped[str | None] = mapped_column(Text, nullable=True)
    returned_ornament_g: Mapped[Decimal | None] = mapped_column(DecimalStr(places=3), nullable=True)
    returned_scrap_g: Mapped[Decimal | None] = mapped_column(DecimalStr(places=3), nullable=True)
    variance_g: Mapped[Decimal | None] = mapped_column(DecimalStr(places=3), nullable=True)
    return_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jeweller_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    karigar_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    settlement_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    wage_cleared_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    jeweller: Mapped[Jeweller] = relationship(back_populates="jobs")
    karigar: Mapped[Karigar] = relationship(back_populates="jobs")
    ledger_events: Mapped[list[LedgerEvent]] = relationship(
        back_populates="job",
        order_by="LedgerEvent.id",
    )


class LedgerEvent(Base):
    """Append-only, SHA-256 hash-chained audit trail per job order."""

    __tablename__ = "ledger_events"
    __table_args__ = (
        Index("ix_ledger_events_job_id", "job_id"),
        UniqueConstraint("job_id", "prev_hash", name="uq_ledger_events_job_prev_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("job_orders.id"), nullable=False)
    event_type: Mapped[LedgerEventType] = mapped_column(
        SAEnum(LedgerEventType, native_enum=False, length=40),
        nullable=False,
    )
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)

    job: Mapped[JobOrder] = relationship(back_populates="ledger_events")


class EvidenceRecord(Base):
    """Persisted photo evidence metadata scoped to a job order and return revision."""

    __tablename__ = "evidence_records"
    __table_args__ = (Index("ix_evidence_records_job_id", "job_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(ForeignKey("job_orders.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploader_role: Mapped[str] = mapped_column(String(16), nullable=False)
    uploader_id: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class AgentRunRecord(Base):
    """Persisted Phase 2 Assurance Agent investigation run and safe tool trace."""

    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_agent_runs_job_id", "job_id"),)

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(ForeignKey("job_orders.id"), nullable=False)
    snapshot_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trigger: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now)


@event.listens_for(LedgerEvent, "before_update", propagate=True)
def _prevent_ledger_update(mapper: Any, connection: Any, target: LedgerEvent) -> None:
    """Block ORM-level updates on append-only ledger events."""
    raise ValueError("LedgerEvent is append-only and cannot be updated.")


@event.listens_for(LedgerEvent, "before_delete", propagate=True)
def _prevent_ledger_delete(mapper: Any, connection: Any, target: LedgerEvent) -> None:
    """Block ORM-level deletes on append-only ledger events."""
    raise ValueError("LedgerEvent is append-only and cannot be deleted.")


_SQLITE_IMMUTABLE_UPDATE_TRIGGER = DDL(
    """
    CREATE TRIGGER IF NOT EXISTS trg_ledger_events_no_update
    BEFORE UPDATE ON ledger_events
    BEGIN
        SELECT RAISE(ABORT, 'ledger_events is append-only and cannot be updated');
    END;
    """
)
_SQLITE_IMMUTABLE_DELETE_TRIGGER = DDL(
    """
    CREATE TRIGGER IF NOT EXISTS trg_ledger_events_no_delete
    BEFORE DELETE ON ledger_events
    BEGIN
        SELECT RAISE(ABORT, 'ledger_events is append-only and cannot be deleted');
    END;
    """
)

event.listen(
    LedgerEvent.__table__,
    "after_create",
    _SQLITE_IMMUTABLE_UPDATE_TRIGGER.execute_if(dialect="sqlite"),
)
event.listen(
    LedgerEvent.__table__,
    "after_create",
    _SQLITE_IMMUTABLE_DELETE_TRIGGER.execute_if(dialect="sqlite"),
)

_PG_IMMUTABLE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION prevent_ledger_events_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'ledger_events is append-only and cannot be %', TG_OP;
END;
$$ LANGUAGE plpgsql;
"""

_PG_DROP_IMMUTABLE_TRIGGER_SQL = """
DROP TRIGGER IF EXISTS trg_ledger_events_no_update_delete ON ledger_events;
"""

_PG_CREATE_IMMUTABLE_TRIGGER_SQL = """
CREATE TRIGGER trg_ledger_events_no_update_delete
BEFORE UPDATE OR DELETE ON ledger_events
FOR EACH ROW EXECUTE FUNCTION prevent_ledger_events_mutation();
"""


def build_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or Postgres."""
    url = database_url or settings.DATABASE_URL
    if url.startswith("sqlite"):
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 15},
            future=True,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

        return eng

    return create_engine(url, pool_pre_ping=True, future=True)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables and append-only triggers if they do not exist."""
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    if eng.dialect.name == "sqlite":
        with eng.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(job_orders)")).fetchall()}
            if "return_revision" not in cols:
                conn.execute(
                    text("ALTER TABLE job_orders ADD COLUMN return_revision INTEGER NOT NULL DEFAULT 0")
                )
            if "wage_cleared_at" not in cols:
                conn.execute(
                    text("ALTER TABLE job_orders ADD COLUMN wage_cleared_at DATETIME")
                )
            conn.execute(text(_SQLITE_IMMUTABLE_UPDATE_TRIGGER.statement))
            conn.execute(text(_SQLITE_IMMUTABLE_DELETE_TRIGGER.statement))
    elif eng.dialect.name == "postgresql":
        with eng.begin() as conn:
            conn.execute(text(_PG_IMMUTABLE_FUNCTION_SQL))
            conn.execute(text(_PG_DROP_IMMUTABLE_TRIGGER_SQL))
            conn.execute(text(_PG_CREATE_IMMUTABLE_TRIGGER_SQL))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def append_ledger_event(
    db: Session,
    *,
    job_id: str,
    event_type: LedgerEventType,
    payload: Mapping[str, Any],
    created_at: datetime | None = None,
    max_retries: int = 8,
) -> LedgerEvent:
    """Append a hash-chained event to `ledger_events` for the specified job.

    Serializes concurrent appends per job using row-level locking on PostgreSQL
    (`SELECT ... FOR UPDATE`), `UNIQUE(job_id, prev_hash)` enforcement, and bounded
    optimistic retries on `IntegrityError` or SQLite lock contention.
    """
    payload_str = canonical_json(payload)
    event_ts = created_at or utc_now()
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    has_caller_pending = bool(db.new or db.dirty or db.deleted)

    for attempt in range(max_retries):
        try:
            if dialect_name == "postgresql":
                db.execute(
                    select(JobOrder.id).where(JobOrder.id == job_id).with_for_update()
                ).one_or_none()

            latest_hash = db.scalar(
                select(LedgerEvent.event_hash)
                .where(LedgerEvent.job_id == job_id)
                .order_by(LedgerEvent.id.desc())
                .limit(1)
            )
            prev_hash = latest_hash if latest_hash is not None else GENESIS_HASH
            event_hash = compute_ledger_event_hash(
                job_id=job_id,
                event_type=event_type,
                payload=payload_str,
                prev_hash=prev_hash,
            )
            record = LedgerEvent(
                job_id=job_id,
                event_type=event_type,
                payload_json=payload_str,
                prev_hash=prev_hash,
                event_hash=event_hash,
                created_at=event_ts,
            )
            with db.begin_nested():
                db.add(record)
                db.flush()
            return record
        except OperationalError as exc:
            if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                raise
            if not has_caller_pending:
                db.rollback()
            if attempt == max_retries - 1:
                raise RuntimeError(
                    f"Failed to append ledger event for job {job_id!r} after {max_retries} attempts due to lock contention."
                ) from exc
            time.sleep(0.01 * (attempt + 1) + random.uniform(0.002, 0.01))
        except IntegrityError as exc:
            if not has_caller_pending:
                db.rollback()
            if attempt == max_retries - 1:
                raise RuntimeError(
                    f"Failed to append ledger event for job {job_id!r} after {max_retries} attempts due to concurrent chain update."
                ) from exc
            time.sleep(0.005 * (attempt + 1) + random.uniform(0.001, 0.008))

    raise RuntimeError(f"Exhausted retries appending ledger event for job {job_id!r}.")
