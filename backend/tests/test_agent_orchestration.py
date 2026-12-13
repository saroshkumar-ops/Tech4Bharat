"""Offline orchestration, safety, and endpoint tests for Phase 2 Assurance Agent (Issue #17)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.agents.agent_provider import (
    AgentProviderTimeoutError,
    FakeAgentProvider,
    RuleBasedAssuranceProvider,
)
from app.agents.agent_schemas import AgentDecision, AgentHypothesis
from app.agents.vision_agent import FakeVisionProvider
from app.api.dependencies import (
    get_agent_provider,
    get_clock,
    get_uploads_dir,
    get_vision_provider,
)
from app.core.config import settings
from app.db.database import AgentRunRecord, JobOrder, LedgerEvent, build_engine, get_db, init_db
from app.db.seed import seed_database
from app.main import app

_VALID_JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"0" * 128 + b"\xff\xd9"


class _MutableClock:
    def __init__(self, initial: datetime) -> None:
        self.now = initial

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture()
def agent_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase2_agent_test.db"
    uploads_dir = tmp_path / "uploads"
    engine = build_engine(f"sqlite:///{db_file}")
    init_db(engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    with TestingSessionLocal() as db:
        seed_database(db)

    monkeypatch.setattr(settings, "AUTH_SECRET", "test-phase2-secret-key-0123456789")
    monkeypatch.setattr(settings, "ENV", "development")

    clock = _MutableClock(datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc))
    state: dict[str, Any] = {
        "agent_provider": RuleBasedAssuranceProvider(),
        "vision_provider": FakeVisionProvider(
            [
                json.dumps(
                    {
                        "displayed_value": "50.150",
                        "unit": "g",
                        "raw_display_text": "50.150 g",
                        "ambiguity_flags": [],
                        "tare_or_net_unclear": False,
                    }
                ),
                json.dumps(
                    {
                        "displayed_value": "2.201",
                        "unit": "g",
                        "raw_display_text": "2.201 g",
                        "ambiguity_flags": [],
                        "tare_or_net_unclear": False,
                    }
                ),
            ]
        ),
    }

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_agent_provider] = lambda: state["agent_provider"]
    app.dependency_overrides[get_vision_provider] = lambda: state["vision_provider"]
    app.dependency_overrides[get_uploads_dir] = lambda: str(uploads_dir)

    with TestClient(app, raise_server_exceptions=False) as client:
        yield {
            "client": client,
            "SessionLocal": TestingSessionLocal,
            "clock": clock,
            "state": state,
            "uploads_dir": uploads_dir,
        }

    app.dependency_overrides.clear()
    engine.dispose()


def _login_headers(client: TestClient, role: str, actor_id: int) -> dict[str, str]:
    resp = client.post("/api/auth/demo-login", json={"role": role, "id": actor_id})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_disputed_demo_job(client: TestClient, clock: _MutableClock) -> tuple[str, dict[str, str], dict[str, str]]:
    j_headers = _login_headers(client, "jeweller", 1)
    k_headers = _login_headers(client, "karigar", 1)

    issue = client.post(
        "/api/jobs/issue",
        headers=j_headers,
        json={
            "karigar_id": 1,
            "ornament_type": "Temple Bangles",
            "craft_type": "PLAIN_HANDCRAFTED",
            "purity_karat": "22K",
            "issued_weight_g": "54.250",
            "agreed_ghat_pct": "3.50",
            "piece_rate_wage": "4500.00",
            "due_date": (clock.now + timedelta(days=5)).isoformat(),
        },
    ).json()
    job_id = issue["id"]
    client.post(f"/api/jobs/{job_id}/confirm", headers=k_headers, json={"method": "tap"})
    # 50.120 + 2.200 + 1.899 = 54.219 -> +0.031g (31mg) deficit
    ret = client.post(
        f"/api/jobs/{job_id}/return",
        headers=j_headers,
        json={"returned_ornament_g": "50.120", "returned_scrap_g": "2.200"},
    )
    assert ret.status_code == 200
    assert ret.json()["job"]["status"] == "DISPUTE_FLAGGED"
    return job_id, j_headers, k_headers


def test_contrasting_paths_missing_evidence_then_upload_and_stale_on_resubmit(
    agent_env: dict[str, Any],
) -> None:
    """Path B (missing photo -> WAITING_FOR_EVIDENCE) vs Path A (evidence -> OCR + simulate -> COMPLETED), then STALE."""
    client: TestClient = agent_env["client"]
    clock: _MutableClock = agent_env["clock"]
    SessionLocal = agent_env["SessionLocal"]
    job_id, j_headers, k_headers = _create_disputed_demo_job(client, clock)

    # Path B: No return evidence uploaded yet -> WAITING_FOR_EVIDENCE via request_evidence
    run1_resp = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert run1_resp.status_code == 200, run1_resp.text
    run1 = run1_resp.json()
    assert run1["status"] == "WAITING_FOR_EVIDENCE"
    assert run1["simulated_reconciliation"] is None
    assert run1["human_approval_required"] is True
    assert run1["next_action"]["type"] == "REQUEST_EVIDENCE"
    assert [step["tool_name"] for step in run1["tool_calls"]] == [
        "get_job_snapshot",
        "reconcile_return",
        "list_evidence",
        "request_evidence",
    ]

    # Idempotent repeat call without new evidence returns same run_id
    repeat_resp = client.post(f"/api/jobs/{job_id}/investigate", headers=k_headers)
    assert repeat_resp.status_code == 200
    assert repeat_resp.json()["run_id"] == run1["run_id"]

    # Upload return_scale and scrap_scale evidence
    clock.now += timedelta(minutes=5)
    ev1 = client.post(
        f"/api/jobs/{job_id}/evidence",
        headers=j_headers,
        files={"file": ("return_scale.jpg", _VALID_JPEG_BYTES, "image/jpeg")},
        data={"kind": "return_scale"},
    )
    assert ev1.status_code == 200, ev1.text
    assert ev1.json()["kind"] == "return_scale"
    assert ev1.json()["revision"] == 1
    assert ev1.json()["url"].startswith("/media/evidence/")

    ev2 = client.post(
        f"/api/jobs/{job_id}/evidence",
        headers=k_headers,
        files={"file": ("scrap_scale.jpg", _VALID_JPEG_BYTES, "image/jpeg")},
        data={"kind": "scrap_scale"},
    )
    assert ev2.status_code == 200, ev2.text

    # Path A: Re-investigate with evidence -> extract_scale_reading + simulate_reconciliation -> 0.000g
    clock.now += timedelta(minutes=1)
    run2_resp = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert run2_resp.status_code == 200, run2_resp.text
    run2 = run2_resp.json()
    assert run2["run_id"] != run1["run_id"]
    assert run2["trigger"] == "EVIDENCE_UPLOADED"
    assert run2["status"] == "COMPLETED"
    assert run2["next_action"]["type"] == "REVIEW_AND_RESUBMIT"
    assert run2["simulated_reconciliation"]["status"] == "BALANCED"
    assert run2["simulated_reconciliation"]["variance_g"] == "0.000"
    assert "extract_scale_reading" in [s["tool_name"] for s in run2["tool_calls"]]
    assert "simulate_reconciliation" in [s["tool_name"] for s in run2["tool_calls"]]
    assert len(run2["evidence_items"]) == 2

    # Ensure agent investigation did NOT mutate recorded job weights
    with SessionLocal() as db:
        job_row = db.get(JobOrder, job_id)
        assert job_row is not None
        assert str(job_row.returned_ornament_g) == "50.120"
        assert str(job_row.returned_scrap_g) == "2.200"

    # Human submits corrected return -> prior runs marked STALE
    clock.now += timedelta(minutes=5)
    resubmit = client.post(
        f"/api/jobs/{job_id}/return",
        headers=j_headers,
        json={"returned_ornament_g": "50.150", "returned_scrap_g": "2.201"},
    )
    assert resubmit.status_code == 200

    runs = client.get(f"/api/jobs/{job_id}/agent-runs", headers=k_headers).json()
    assert len(runs) == 2
    assert all(r["status"] == "STALE" for r in runs)


def test_agent_rejects_forbidden_tool_and_handles_repeated_calls_and_timeouts(
    agent_env: dict[str, Any],
) -> None:
    """Forbidden tools, repeated identical calls, and provider timeouts degrade safely to MANUAL_REVIEW."""
    client: TestClient = agent_env["client"]
    clock: _MutableClock = agent_env["clock"]
    SessionLocal = agent_env["SessionLocal"]
    job_id, j_headers, _ = _create_disputed_demo_job(client, clock)

    with SessionLocal() as db:
        events_before = db.scalar(select(func.count(LedgerEvent.id)).where(LedgerEvent.job_id == job_id))

    # 1. Forbidden tool (`approve`) rejected without touching job or ledger
    agent_env["state"]["agent_provider"] = FakeAgentProvider(
        [AgentDecision(action="call_tool", tool_name="approve", arguments={})]
    )
    forbidden_res = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert forbidden_res.status_code == 200
    assert forbidden_res.json()["status"] == "MANUAL_REVIEW"
    assert forbidden_res.json()["next_action"]["reason_code"] == "FORBIDDEN_TOOL_REJECTED"

    # 2. Repeated identical tool call stops safely within budget
    clock.now += timedelta(minutes=1)
    agent_env["state"]["agent_provider"] = FakeAgentProvider(
        [
            AgentDecision(action="call_tool", tool_name="get_job_snapshot", arguments={}),
            AgentDecision(action="call_tool", tool_name="get_job_snapshot", arguments={}),
        ]
    )
    repeat_res = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert repeat_res.status_code == 200
    assert repeat_res.json()["status"] == "MANUAL_REVIEW"
    assert repeat_res.json()["next_action"]["reason_code"] == "REPEATED_TOOL_CALL"

    # 3. Provider timeout retries once and falls back to MANUAL_REVIEW
    clock.now += timedelta(minutes=1)
    agent_env["state"]["agent_provider"] = FakeAgentProvider(
        [AgentProviderTimeoutError("t1"), AgentProviderTimeoutError("t2")]
    )
    timeout_res = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert timeout_res.status_code == 200
    assert timeout_res.json()["status"] == "MANUAL_REVIEW"
    assert timeout_res.json()["next_action"]["reason_code"] == "PROVIDER_UNAVAILABLE"

    with SessionLocal() as db:
        events_after = db.scalar(select(func.count(LedgerEvent.id)).where(LedgerEvent.job_id == job_id))
        job_row = db.get(JobOrder, job_id)
        assert events_after == events_before
        assert job_row is not None
        assert job_row.status.value == "DISPUTE_FLAGGED"
        assert db.scalar(select(func.count(AgentRunRecord.run_id)).where(AgentRunRecord.job_id == job_id)) == 3


def test_agent_and_evidence_scoping_and_validation(agent_env: dict[str, Any]) -> None:
    """Cross-tenant karigar gets 404; unauthenticated gets 401; bad evidence/kind gets 422."""
    client: TestClient = agent_env["client"]
    clock: _MutableClock = agent_env["clock"]
    job_id, j_headers, _ = _create_disputed_demo_job(client, clock)
    k2_headers = _login_headers(client, "karigar", 2)

    assert client.post(f"/api/jobs/{job_id}/investigate").status_code == 401
    assert client.post(f"/api/jobs/{job_id}/investigate", headers=k2_headers).status_code == 404
    assert client.get(f"/api/jobs/{job_id}/agent-runs", headers=k2_headers).status_code == 404
    assert (
        client.post(
            f"/api/jobs/{job_id}/evidence",
            headers=k2_headers,
            files={"file": ("s.jpg", _VALID_JPEG_BYTES, "image/jpeg")},
            data={"kind": "return_scale"},
        ).status_code
        == 404
    )

    # Invalid kind -> 422
    assert (
        client.post(
            f"/api/jobs/{job_id}/evidence",
            headers=j_headers,
            files={"file": ("s.jpg", _VALID_JPEG_BYTES, "image/jpeg")},
            data={"kind": "invalid_kind"},
        ).status_code
        == 422
    )
    # Invalid image bytes -> 422
    assert (
        client.post(
            f"/api/jobs/{job_id}/evidence",
            headers=j_headers,
            files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")},
            data={"kind": "return_scale"},
        ).status_code
        == 422
    )


def test_old_revision_evidence_excluded_by_default_and_rejected_by_ocr(
    agent_env: dict[str, Any],
) -> None:
    """P0: Old return_revision evidence must not leak into current-revision investigations."""
    client: TestClient = agent_env["client"]
    clock: _MutableClock = agent_env["clock"]
    job_id, j_headers, _ = _create_disputed_demo_job(client, clock)

    # Upload return_scale on revision 1
    ev_rev1 = client.post(
        f"/api/jobs/{job_id}/evidence",
        headers=j_headers,
        files={"file": ("rev1.jpg", _VALID_JPEG_BYTES, "image/jpeg")},
        data={"kind": "return_scale"},
    )
    assert ev_rev1.status_code == 200
    old_ev_id = ev_rev1.json()["evidence_id"]

    # Submit corrected return (increments return_revision to 2, still disputed)
    clock.now += timedelta(minutes=1)
    ret2 = client.post(
        f"/api/jobs/{job_id}/return",
        headers=j_headers,
        json={"returned_ornament_g": "23.120", "returned_scrap_g": "0.020"},
    )
    assert ret2.status_code == 200

    # Investigating rev 2 with RuleBasedAssuranceProvider should NOT treat rev 1 photo as current
    inv = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert inv.status_code == 200
    body = inv.json()
    assert body["status"] == "WAITING_FOR_EVIDENCE"
    assert all(item["evidence_id"] != old_ev_id for item in body["evidence_items"])
    assert body["execution_mode"] == "deterministic_fallback"
    assert body["model_id"] == "deterministic-assurance-v1"

    # Even if a model explicitly requests extract_scale_reading on old_ev_id, tool rejects it
    agent_env["state"]["agent_provider"] = FakeAgentProvider(
        [
            AgentDecision(
                action="call_tool",
                tool_name="extract_scale_reading",
                arguments={"evidence_id": old_ev_id},
            ),
            AgentDecision(
                action="finish",
                final_status="MANUAL_REVIEW",
                summary="Old evidence rejected.",
            ),
        ]
    )
    inv_old = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert inv_old.status_code == 200
    assert "Rejected stale return_scale evidence" in inv_old.json()["tool_calls"][0]["observation"]


def test_grounding_downgrades_fabricated_refs_and_rejects_zero_tool_completion(
    agent_env: dict[str, Any],
) -> None:
    """P1: Unsupported evidence_refs are downgraded to UNVERIFIED; 0-tool completion is rejected."""
    client: TestClient = agent_env["client"]
    clock: _MutableClock = agent_env["clock"]
    job_id, j_headers, _ = _create_disputed_demo_job(client, clock)

    # 1. Zero-tool COMPLETED -> rejected to MANUAL_REVIEW (UNGROUNDED_RECOMMENDATION)
    agent_env["state"]["agent_provider"] = FakeAgentProvider(
        [
            AgentDecision(
                action="finish",
                final_status="COMPLETED",
                summary="Claimed without tools.",
            )
        ]
    )
    zero_res = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert zero_res.status_code == 200
    assert zero_res.json()["status"] == "MANUAL_REVIEW"
    assert zero_res.json()["next_action"]["reason_code"] == "UNGROUNDED_RECOMMENDATION"
    assert zero_res.json()["execution_mode"] == "mock_simulation"

    # 2. Hypothesis citing fabricated evidence_ref -> downgraded to UNVERIFIED
    agent_env["state"]["agent_provider"] = FakeAgentProvider(
        [
            AgentDecision(action="call_tool", tool_name="get_job_snapshot", arguments={}),
            AgentDecision(
                action="finish",
                final_status="COMPLETED",
                hypotheses=[
                    AgentHypothesis(
                        code="FABRICATED_CLAIM",
                        description="Made up claim",
                        state="SUPPORTED",
                        evidence_refs=["nonexistent-ref-999"],
                    )
                ],
                summary="Finished with fabricated ref.",
            ),
        ]
    )
    fab_res = client.post(f"/api/jobs/{job_id}/investigate", headers=j_headers)
    assert fab_res.status_code == 200
    hyp = fab_res.json()["hypotheses"][0]
    assert hyp["state"] == "UNVERIFIED"
    assert hyp["evidence_refs"] == []
    assert "Downgraded" in hyp["description"]


def test_approval_requires_approving_revision_and_accept_variance_works(
    agent_env: dict[str, Any],
) -> None:
    """P1: Approve endpoint requires approving_revision and supports explicit accept_variance."""
    client: TestClient = agent_env["client"]
    clock: _MutableClock = agent_env["clock"]
    job_id, j_headers, k_headers = _create_disputed_demo_job(client, clock)

    missing_rev = client.post(f"/api/jobs/{job_id}/approve", headers=j_headers, json={})
    assert missing_rev.status_code == 409

    no_var = client.post(
        f"/api/jobs/{job_id}/approve",
        headers=j_headers,
        json={"approving_revision": 1, "accept_variance": False},
    )
    assert no_var.status_code == 409

    ok_j = client.post(
        f"/api/jobs/{job_id}/approve",
        headers=j_headers,
        json={"approving_revision": 1, "accept_variance": True},
    )
    assert ok_j.status_code == 200
    ok_k = client.post(
        f"/api/jobs/{job_id}/approve",
        headers=k_headers,
        json={"approving_revision": 1, "accept_variance": True},
    )
    assert ok_k.status_code == 200
    assert ok_k.json()["status"] == "SETTLED"
