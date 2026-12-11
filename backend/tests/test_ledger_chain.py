"""Unit tests for SHA-256 canonical hashing, issue/settlement receipts, and ledger chain verification."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.security import (
    GENESIS_HASH,
    append_event,
    canonical_json,
    compute_event_hash,
    compute_issue_hash,
    compute_settlement_hash,
    demo_tamper_check,
    sha256_hex,
    verify_chain,
)
from app.db.database import JobOrder, LedgerEvent, build_engine, init_db
from app.db.seed import seed_database
from app.models.schemas import LedgerEventOut


def _sample_chain() -> list[dict]:
    t0 = datetime(2026, 12, 11, 9, 0, 0, tzinfo=timezone.utc)
    job_id = "11111111-1111-4111-8111-111111111101"

    ev0 = append_event(
        None,
        "JOB_ISSUED",
        {"issued_weight_g": Decimal("54.250"), "agreed_ghat_g": Decimal("1.899")},
        t0,
        job_id=job_id,
    )
    ev1 = append_event(
        ev0,
        "KARIGAR_CONFIRMED",
        {"karigar_id": 1, "method": "voice"},
        t0 + timedelta(minutes=10),
    )
    ev2 = append_event(
        ev1,
        "MILESTONE_UPDATED",
        {"milestone": "CASTING"},
        t0 + timedelta(hours=3),
    )
    ev3 = append_event(
        ev2,
        "RETURN_SUBMITTED",
        {"returned_ornament_g": Decimal("50.150"), "returned_scrap_g": Decimal("2.201")},
        t0 + timedelta(hours=8),
    )
    return [ev0, ev1, ev2, ev3]


def test_valid_and_empty_chain_verify() -> None:
    """Empty and valid 4-event chains verify cleanly."""
    empty_res = verify_chain([])
    assert empty_res.valid is True
    assert empty_res.length == 0
    assert empty_res.first_broken_index is None

    chain = _sample_chain()
    assert chain[0]["prev_hash"] == GENESIS_HASH
    res = verify_chain(chain)
    assert res.valid is True
    assert res.length == 4
    assert res.first_broken_index is None
    assert res.reason is None


def test_tamper_payload_weight_detected_at_exact_index() -> None:
    """Editing a weight in any event breaks verification at that exact index."""
    for target_idx in (0, 3):
        tampered = copy.deepcopy(_sample_chain())
        if target_idx == 0:
            tampered[0]["payload"]["issued_weight_g"] = "54.150"
        else:
            tampered[3]["payload"]["returned_ornament_g"] = "50.000"

        res = verify_chain(tampered)
        assert res.valid is False
        assert res.first_broken_index == target_idx
        assert res.reason is not None


def test_reorder_events_detected() -> None:
    """Swapping two adjacent events is detected at the first swapped index."""
    chain = copy.deepcopy(_sample_chain())
    chain[1], chain[2] = chain[2], chain[1]

    res = verify_chain(chain)
    assert res.valid is False
    assert res.first_broken_index == 1


def test_delete_middle_event_detected() -> None:
    """Deleting a middle event breaks chain linkage at the following event's new index."""
    chain = copy.deepcopy(_sample_chain())
    del chain[1]  # [ev0, ev2, ev3]

    res = verify_chain(chain)
    assert res.valid is False
    assert res.first_broken_index == 1


def test_insert_forged_event_detected() -> None:
    """Inserting a forged event (even with a self-consistent hash) breaks downstream linkage."""
    chain = copy.deepcopy(_sample_chain())
    forged_time = datetime(2026, 12, 11, 10, 30, 0, tzinfo=timezone.utc)

    # Case A: Forger points to ev0 and computes valid forged hash, then splices at index 1
    forged_event = append_event(
        chain[0],
        "MILESTONE_UPDATED",
        {"milestone": "SETTING", "note": "forged"},
        forged_time,
    )
    spliced = [chain[0], forged_event, chain[1], chain[2], chain[3]]
    res = verify_chain(spliced)
    assert res.valid is False
    # Forged event itself passes link with ev0, so break is detected at index 2 (ev1's prev_hash != forged)
    assert res.first_broken_index == 2

    # Case B: Forged event has wrong prev_hash directly at index 1
    bad_prev_forged = dict(forged_event, prev_hash="f" * 64)
    spliced_bad = [chain[0], bad_prev_forged, chain[1]]
    res_bad = verify_chain(spliced_bad)
    assert res_bad.valid is False
    assert res_bad.first_broken_index == 1


def test_hash_determinism_key_order_timezone_and_no_float() -> None:
    """Same inputs produce identical hashes across 100 runs regardless of dict key order or TZ."""
    ist = timezone(timedelta(hours=5, minutes=30))
    dt_utc = datetime(2026, 12, 11, 12, 30, 0, tzinfo=timezone.utc)
    dt_ist = datetime(2026, 12, 11, 18, 0, 0, tzinfo=ist)  # exact same instant

    payload_a = {"b": Decimal("54.25"), "a": Decimal("1.900"), "ts": dt_utc}
    payload_b = {"ts": dt_ist, "a": Decimal("1.9"), "b": Decimal("54.250")}

    expected_json = canonical_json(payload_a)
    assert expected_json == canonical_json(payload_b)
    assert " " not in expected_json
    assert '"a":"1.900"' in expected_json
    assert '"b":"54.250"' in expected_json
    assert '"ts":"2026-12-11T12:30:00Z"' in expected_json

    first_hash = compute_event_hash(GENESIS_HASH, "JOB_ISSUED", payload_a, dt_utc)
    for _ in range(100):
        assert compute_event_hash(GENESIS_HASH, "JOB_ISSUED", payload_b, dt_ist) == first_hash
        assert sha256_hex(canonical_json(payload_b)) == sha256_hex(expected_json)

    # Reject float in canonical_json
    with pytest.raises(TypeError):
        canonical_json({"weight": 54.25})


def test_issue_and_settlement_hashes() -> None:
    """Issue and settlement hashes are deterministic and sensitive to any field change."""
    created = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    due = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)

    terms_1 = {
        "job_id": "11111111-1111-4111-8111-111111111101",
        "jeweller_id": 1,
        "karigar_id": 1,
        "issued_weight_g": Decimal("54.250"),
        "purity_karat": "22K",
        "craft_type": "CASTING",
        "agreed_ghat_pct": Decimal("3.50"),
        "agreed_ghat_g": Decimal("1.899"),
        "due_date": due,
        "created_at": created,
    }
    # Reordered keys & Decimal scale variation produce identical hash
    terms_2 = {
        "created_at": created,
        "due_date": due,
        "agreed_ghat_g": "1.899",
        "agreed_ghat_pct": "3.5",
        "craft_type": "CASTING",
        "purity_karat": "22K",
        "issued_weight_g": "54.25",
        "karigar_id": 1,
        "jeweller_id": 1,
        "job_id": "11111111-1111-4111-8111-111111111101",
    }
    h1 = compute_issue_hash(terms_1)
    h2 = compute_issue_hash(terms_2)
    assert h1 == h2
    assert len(h1) == 64

    terms_modified = dict(terms_1, issued_weight_g=Decimal("54.251"))
    assert compute_issue_hash(terms_modified) != h1

    chain = _sample_chain()
    j_app = datetime(2026, 12, 11, 19, 0, tzinfo=timezone.utc)
    k_app = datetime(2026, 12, 11, 19, 5, tzinfo=timezone.utc)
    s1 = compute_settlement_hash(
        job_id="11111111-1111-4111-8111-111111111101",
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.150"),
        scrap_g=Decimal("2.201"),
        agreed_ghat_g=Decimal("1.899"),
        variance_g=Decimal("0.000"),
        status="BALANCED",
        jeweller_approved_at=j_app,
        karigar_approved_at=k_app,
        last_event_hash=chain[-1]["event_hash"],
    )
    assert len(s1) == 64
    s2 = compute_settlement_hash(
        job_id="11111111-1111-4111-8111-111111111101",
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.150"),
        scrap_g=Decimal("2.201"),
        agreed_ghat_g=Decimal("1.899"),
        variance_g=Decimal("0.000"),
        status="BALANCED",
        jeweller_approved_at=j_app,
        karigar_approved_at=k_app + timedelta(seconds=1),
        last_event_hash=chain[-1]["event_hash"],
    )
    assert s1 != s2

    # Settlement hash binds to return_revision and differs across revisions
    s_rev1 = compute_settlement_hash(
        job_id="11111111-1111-4111-8111-111111111101",
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.150"),
        scrap_g=Decimal("2.201"),
        agreed_ghat_g=Decimal("1.899"),
        variance_g=Decimal("0.000"),
        status="BALANCED",
        jeweller_approved_at=j_app,
        karigar_approved_at=k_app,
        last_event_hash=chain[-1]["event_hash"],
        return_revision=1,
    )
    s_rev2 = compute_settlement_hash(
        job_id="11111111-1111-4111-8111-111111111101",
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.150"),
        scrap_g=Decimal("2.201"),
        agreed_ghat_g=Decimal("1.899"),
        variance_g=Decimal("0.000"),
        status="BALANCED",
        jeweller_approved_at=j_app,
        karigar_approved_at=k_app,
        last_event_hash=chain[-1]["event_hash"],
        return_revision=2,
    )
    assert s_rev1 != s_rev2


def test_demo_tamper_check_runs_and_catches_index_zero() -> None:
    """demo_tamper_check() verifies original chain passes and tampered chain fails at index 0."""
    before, after = demo_tamper_check()
    assert before.valid is True
    assert before.length == 4
    assert after.valid is False
    assert after.first_broken_index == 0


def test_verify_chain_persisted_db_ledger_events(tmp_path: Path) -> None:
    """Persisted LedgerEvent ORM rows from seed_database verify cleanly with verify_chain()."""
    db_file = tmp_path / "verify_db_chain.db"
    eng = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    with TestingSession() as session:
        seed_database(session)
        jobs = session.scalars(select(JobOrder)).all()
        assert len(jobs) == 8
        for job in jobs:
            events = session.scalars(
                select(LedgerEvent).where(LedgerEvent.job_id == job.id).order_by(LedgerEvent.id)
            ).all()
            res = verify_chain(events)
            assert res.valid is True
            assert res.length == len(events)

        # Tampering with a serialized LedgerEventOut breaks verification at the exact index
        settled_events = session.scalars(
            select(LedgerEvent)
            .where(LedgerEvent.job_id == "11111111-1111-4111-8111-111111111104")
            .order_by(LedgerEvent.id)
        ).all()
        exported = [LedgerEventOut.model_validate(ev).model_dump() for ev in settled_events]
        assert verify_chain(exported).valid is True
        exported[2]["payload_json"] = '{"tampered":true}'
        tampered_res = verify_chain(exported)
        assert tampered_res.valid is False
        assert tampered_res.first_broken_index == 2
    eng.dispose()


def test_verify_chain_rejects_job_id_tampering() -> None:
    """Changing job_id on any event fails verification (hash mismatch or job association mismatch)."""
    chain_a = _sample_chain()

    tampered_0 = copy.deepcopy(chain_a)
    tampered_0[0]["job_id"] = "99999999-9999-4999-8999-999999999999"
    res_0 = verify_chain(tampered_0)
    assert res_0.valid is False
    assert res_0.first_broken_index == 0

    tampered_1 = copy.deepcopy(chain_a)
    tampered_1[1]["job_id"] = "99999999-9999-4999-8999-999999999999"
    res_1 = verify_chain(tampered_1)
    assert res_1.valid is False
    assert res_1.first_broken_index == 1


def test_verify_chain_requires_exact_genesis_hash_and_valid_hash_types() -> None:
    """Index 0 rejects empty/None genesis prev_hash; non-string hashes fail without TypeError."""
    for bad_genesis in ("", None, 123, "a" * 64):
        tampered = copy.deepcopy(_sample_chain())
        tampered[0]["prev_hash"] = bad_genesis
        res = verify_chain(tampered)
        assert res.valid is False
        assert res.first_broken_index == 0
        assert res.reason is not None

    # Non-string event_hash and prev_hash at index 1 fail gracefully without TypeError
    for bad_hash in (None, 12345):
        tampered_ev_hash = copy.deepcopy(_sample_chain())
        tampered_ev_hash[1]["event_hash"] = bad_hash
        res_ev = verify_chain(tampered_ev_hash)
        assert res_ev.valid is False
        assert res_ev.first_broken_index == 1

        tampered_prev = copy.deepcopy(_sample_chain())
        tampered_prev[1]["prev_hash"] = bad_hash
        res_prev = verify_chain(tampered_prev)
        assert res_prev.valid is False
        assert res_prev.first_broken_index == 1
