"""Comprehensive unit tests for zero-drift reconciliation, state machine, and KariKosh scoring."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.agents.settlement_agent import (
    ApprovalState,
    InvalidTransition,
    KariKoshStats,
    ReturnState,
    SettlementInputError,
    StaleApprovalRevision,
    TRANSITIONS,
    apply_approval,
    compute_kari_kosh_score,
    ghat_fairness_note,
    reconcile,
    register_return,
    score_delta_for_settlement,
    transition,
)
from app.db.database import JobOrder, Karigar, build_engine, init_db
from app.db.seed import seed_database
from app.models.schemas import JobStatus


def test_demo_reconciliation_exact_and_seeded_ghat_comparison(tmp_path: Path) -> None:
    """Verify the 54.250g demo case with 1.900g ghat and inspect actual seeded 1.899g ghat."""
    # Plan story case: 54.250 = 50.150 + 2.200 + 1.900
    result = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.150"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
    )
    assert result.variance_g == Decimal("0.000")
    assert result.status == "BALANCED"
    assert result.deficit_mg == 0
    assert result.surplus_mg == 0
    assert result.direction == "NONE"
    assert result.implied_actual_loss_g == Decimal("1.900")
    assert result.ghat_used_pct == Decimal("100.00")

    # JSON serialization uses strings for Decimals
    payload = json.loads(result.model_dump_json())
    assert payload["variance_g"] == "0.000"
    assert payload["issued_g"] == "54.250"

    # Compare against actual seeded demo job's agreed_ghat_g (1.899g via ROUND_HALF_EVEN)
    db_file = tmp_path / "seeded_check.db"
    eng = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    with TestingSession() as session:
        seed_database(session)
        demo_job = session.get(JobOrder, "11111111-1111-4111-8111-111111111101")
        assert demo_job is not None
        assert demo_job.agreed_ghat_g == Decimal("1.899")

        seeded_result = reconcile(
            issued_g=demo_job.issued_weight_g,
            ornament_g=Decimal("50.150"),
            scrap_g=Decimal("2.200"),
            agreed_ghat_g=demo_job.agreed_ghat_g,
        )
        # 54.250 - (50.150 + 2.200 + 1.899) = +0.001g (1 mg deficit, still BALANCED within ±0.005g)
        assert seeded_result.variance_g == Decimal("0.001")
        assert seeded_result.deficit_mg == 1
        assert seeded_result.status == "BALANCED"
    eng.dispose()


@pytest.mark.parametrize(
    ("ornament", "expected_variance", "expected_status", "expected_dir", "expected_def", "expected_sur"),
    [
        (Decimal("50.145"), Decimal("0.005"), "BALANCED", "DEFICIT", 5, 0),
        (Decimal("50.155"), Decimal("-0.005"), "BALANCED", "SURPLUS", 0, 5),
        (Decimal("50.144"), Decimal("0.006"), "DISPUTE_FLAGGED", "DEFICIT", 6, 0),
        (Decimal("50.156"), Decimal("-0.006"), "DISPUTE_FLAGGED", "SURPLUS", 0, 6),
        (Decimal("50.149"), Decimal("0.001"), "BALANCED", "DEFICIT", 1, 0),
        (Decimal("50.151"), Decimal("-0.001"), "BALANCED", "SURPLUS", 0, 1),
    ],
)
def test_reconcile_tolerance_boundaries(
    ornament: Decimal,
    expected_variance: Decimal,
    expected_status: str,
    expected_dir: str,
    expected_def: int,
    expected_sur: int,
) -> None:
    """Exact boundary checks at ±0.001g, ±0.005g (BALANCED) and ±0.006g (DISPUTE_FLAGGED)."""
    res = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=ornament,
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
    )
    assert res.variance_g == expected_variance
    assert res.status == expected_status
    assert res.direction == expected_dir
    assert res.deficit_mg == expected_def
    assert res.surplus_mg == expected_sur


def test_reconcile_deficit_with_rupee_value_and_surplus() -> None:
    """0.500g missing gives deficit_mg=500 and INR 4,000.00 at INR 8,000/g; surplus tracked neutrally."""
    deficit = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("49.650"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
        gold_rate_per_g=Decimal("8000"),
    )
    assert deficit.status == "DISPUTE_FLAGGED"
    assert deficit.direction == "DEFICIT"
    assert deficit.variance_g == Decimal("0.500")
    assert deficit.deficit_mg == 500
    assert deficit.surplus_mg == 0
    assert deficit.value_at_risk_inr == Decimal("4000.00")
    assert "500 mg" in deficit.message

    surplus = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.170"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
        gold_rate_per_g=Decimal("8000"),
    )
    assert surplus.status == "DISPUTE_FLAGGED"
    assert surplus.direction == "SURPLUS"
    assert surplus.variance_g == Decimal("-0.020")
    assert surplus.deficit_mg == 0
    assert surplus.surplus_mg == 20
    assert surplus.value_at_risk_inr == Decimal("160.00")


def test_ghat_fairness_note_transparency() -> None:
    """When actual loss < agreed ghat, ghat_fairness_note neutrally informs both parties."""
    note_less = ghat_fairness_note(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.250"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
    )
    assert "less than agreed ghat" in note_less
    assert "100 mg" in note_less
    assert "jeweller retains" in note_less

    note_equal = ghat_fairness_note(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.150"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
    )
    assert "matches the agreed ghat" in note_equal


def test_reconcile_input_validation_errors() -> None:
    """Reject impossible >5% returns, negative values, zero issued_g, and non-Decimal/float inputs."""
    # Impossible return (> 5% over issued)
    with pytest.raises(SettlementInputError, match="re-weigh"):
        reconcile(
            issued_g=Decimal("50.000"),
            ornament_g=Decimal("50.000"),
            scrap_g=Decimal("2.501"),  # 52.501 > 50 * 1.05 = 52.500
            agreed_ghat_g=Decimal("1.500"),
        )

    # Exact +5% does not trigger impossible-return error
    borderline = reconcile(
        issued_g=Decimal("50.000"),
        ornament_g=Decimal("50.000"),
        scrap_g=Decimal("2.500"),
        agreed_ghat_g=Decimal("1.500"),
    )
    assert borderline.direction == "SURPLUS"

    # Negative inputs
    with pytest.raises(SettlementInputError):
        reconcile(Decimal("10.000"), Decimal("-0.001"), Decimal("0.000"), Decimal("0.500"))
    with pytest.raises(SettlementInputError):
        reconcile(Decimal("10.000"), Decimal("9.000"), Decimal("-0.001"), Decimal("0.500"))
    with pytest.raises(SettlementInputError):
        reconcile(Decimal("10.000"), Decimal("9.000"), Decimal("0.500"), Decimal("-0.100"))
    with pytest.raises(SettlementInputError):
        reconcile(Decimal("0.000"), Decimal("0.000"), Decimal("0.000"), Decimal("0.000"))

    # Float and non-Decimal inputs rejected
    with pytest.raises(SettlementInputError):
        reconcile(54.25, Decimal("50.150"), Decimal("2.200"), Decimal("1.900"))  # type: ignore[arg-type]
    with pytest.raises(SettlementInputError):
        reconcile(Decimal("54.250"), "50.150", Decimal("2.200"), Decimal("1.900"))  # type: ignore[arg-type]
    with pytest.raises(SettlementInputError):
        reconcile(Decimal("NaN"), Decimal("50.150"), Decimal("2.200"), Decimal("1.900"))
    with pytest.raises(SettlementInputError):
        reconcile(
            Decimal("54.250"),
            Decimal("50.150"),
            Decimal("2.200"),
            Decimal("1.900"),
            gold_rate_per_g=8000.0,  # type: ignore[arg-type]
        )


def test_reconcile_randomized_1000_decimal_vs_integer_mg_agreement() -> None:
    """Across 1000 seeded random cases, integer-mg math agrees 100% with Decimal math."""
    rng = random.Random(20261211)
    tolerance_mg = 5
    tolerance_g = Decimal("0.005")

    for _ in range(1000):
        issued_mg = rng.randint(5_000, 200_000)
        ghat_mg = rng.randint(0, int(issued_mg * 0.10))
        # Generate returns around expected return so we exercise balanced, deficit, surplus, and flagged
        delta_mg = rng.randint(-50, 50)
        total_return_mg = max(0, min(int(issued_mg * 1.05), issued_mg - ghat_mg + delta_mg))
        ornament_mg = rng.randint(0, total_return_mg)
        scrap_mg = total_return_mg - ornament_mg

        issued_g = Decimal(issued_mg) / Decimal("1000")
        ornament_g = Decimal(ornament_mg) / Decimal("1000")
        scrap_g = Decimal(scrap_mg) / Decimal("1000")
        ghat_g = Decimal(ghat_mg) / Decimal("1000")

        res = reconcile(issued_g, ornament_g, scrap_g, ghat_g, tolerance_g=tolerance_g)

        expected_var_mg = issued_mg - (ornament_mg + scrap_mg + ghat_mg)
        expected_var_g = issued_g - (ornament_g + scrap_g + ghat_g)
        assert res.variance_g == expected_var_g
        assert Decimal(expected_var_mg) / Decimal("1000") == expected_var_g

        if abs(expected_var_mg) <= tolerance_mg:
            assert res.status == "BALANCED"
        else:
            assert res.status == "DISPUTE_FLAGGED"

        if expected_var_mg > 0:
            assert res.direction == "DEFICIT"
            assert res.deficit_mg == expected_var_mg
            assert res.surplus_mg == 0
        elif expected_var_mg < 0:
            assert res.direction == "SURPLUS"
            assert res.deficit_mg == 0
            assert res.surplus_mg == abs(expected_var_mg)
        else:
            assert res.direction == "NONE"
            assert res.deficit_mg == 0
            assert res.surplus_mg == 0


def test_state_machine_legal_and_illegal_transitions() -> None:
    """All 7 legal transitions succeed and illegal transitions raise InvalidTransition."""
    for (current, action), target in TRANSITIONS.items():
        assert transition(current, action) == target

    illegal_pairs = [
        (JobStatus.PENDING_KARIGAR_SIGN, "submit_return"),
        (JobStatus.PENDING_KARIGAR_SIGN, "both_approved"),
        (JobStatus.IN_PROGRESS, "karigar_confirm"),
        (JobStatus.IN_PROGRESS, "both_approved"),
        (JobStatus.RETURN_SUBMITTED, "both_approved"),
        (JobStatus.PENDING_SETTLEMENT_APPROVAL, "re_weigh_submitted"),
        (JobStatus.DISPUTE_FLAGGED, "both_approved"),
        (JobStatus.SETTLED, "re_weigh_submitted"),
        (JobStatus.SETTLED, "both_approved"),
    ]
    for status, action in illegal_pairs:
        with pytest.raises(InvalidTransition):
            transition(status, action)


def test_approval_requires_both_parties() -> None:
    """Single-party approval (even repeated) never settles; both parties settle."""
    t1 = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 11, 12, 5, tzinfo=timezone.utc)

    # Jeweller only -> stays PENDING_SETTLEMENT_APPROVAL
    state0 = ApprovalState(status=JobStatus.PENDING_SETTLEMENT_APPROVAL)
    after_jeweller = apply_approval(state0, "jeweller", t1)
    assert after_jeweller.both_approved is False
    assert after_jeweller.status == JobStatus.PENDING_SETTLEMENT_APPROVAL
    assert after_jeweller.jeweller_approved_at == t1
    assert after_jeweller.karigar_approved_at is None

    # Repeating jeweller approval still does NOT settle
    after_jeweller_twice = apply_approval(after_jeweller, "jeweller", t2)
    assert after_jeweller_twice.both_approved is False
    assert after_jeweller_twice.status == JobStatus.PENDING_SETTLEMENT_APPROVAL

    # Karigar only -> stays PENDING_SETTLEMENT_APPROVAL
    after_karigar_only = apply_approval(state0, "karigar", t1)
    assert after_karigar_only.both_approved is False
    assert after_karigar_only.status == JobStatus.PENDING_SETTLEMENT_APPROVAL

    # Both approved -> SETTLED
    settled = apply_approval(after_jeweller, "karigar", t2)
    assert settled.both_approved is True
    assert settled.status == JobStatus.SETTLED
    assert settled.accepted_variance is False
    assert settled.jeweller_approved_at == t1
    assert settled.karigar_approved_at == t2

    # Disputed job also requires BOTH approvals to settle with accepted_variance=True
    disputed = ApprovalState(status=JobStatus.DISPUTE_FLAGGED)
    disputed_k = apply_approval(disputed, "karigar", t1)
    assert disputed_k.status == JobStatus.DISPUTE_FLAGGED
    assert disputed_k.both_approved is False

    disputed_both = apply_approval(disputed_k, "jeweller", t2)
    assert disputed_both.status == JobStatus.SETTLED
    assert disputed_both.both_approved is True
    assert disputed_both.accepted_variance is True

    # Cannot approve in IN_PROGRESS or SETTLED
    with pytest.raises(InvalidTransition):
        apply_approval({"status": JobStatus.IN_PROGRESS}, "jeweller", t1)
    with pytest.raises(InvalidTransition):
        apply_approval(settled, "jeweller", t2)


def test_kari_kosh_scoring_fairness_monotonicity_and_thresholds(tmp_path: Path) -> None:
    """KariKosh is monotonic, unaffected by flagged-only disputes, drops on resolved-against, and sums cleanly."""
    # Monotonicity across clean settlements
    prev_score = -1
    gold = Decimal("0.000")
    for i in range(0, 20):
        stats = KariKoshStats(
            jobs_completed=i,
            on_time_deliveries=i,
            total_gold_handled_g=gold,
        )
        bd = compute_kari_kosh_score(stats)
        assert bd.score >= prev_score
        assert (
            bd.clean_settlements_pts + bd.on_time_pts + bd.volume_consistency_pts - bd.dispute_penalty_pts
            == bd.raw_score_unclamped
        )
        assert max(0, min(100, bd.raw_score_unclamped)) == bd.score
        prev_score = bd.score
        gold += Decimal("25.000")

    # Flagged disputes alone cause ZERO score drop
    base = KariKoshStats(
        jobs_completed=10,
        on_time_deliveries=9,
        total_gold_handled_g=Decimal("250.000"),
        jobs_disputed=0,
        disputes_resolved_against_karigar=0,
    )
    flagged_only = KariKoshStats(
        jobs_completed=10,
        on_time_deliveries=9,
        total_gold_handled_g=Decimal("250.000"),
        jobs_disputed=4,
        disputes_resolved_against_karigar=0,
    )
    bd_base = compute_kari_kosh_score(base)
    bd_flagged = compute_kari_kosh_score(flagged_only)
    assert bd_flagged.score == bd_base.score
    assert bd_flagged.dispute_penalty_pts == 0

    # Resolved-against disputes reduce score
    resolved_against = KariKoshStats(
        jobs_completed=10,
        on_time_deliveries=9,
        total_gold_handled_g=Decimal("250.000"),
        jobs_disputed=2,
        disputes_resolved_against_karigar=2,
    )
    bd_penalized = compute_kari_kosh_score(resolved_against)
    assert bd_penalized.score < bd_base.score
    assert bd_penalized.dispute_penalty_pts == 24

    # Live delta preview for clean settlement
    delta_preview = score_delta_for_settlement(
        KariKoshStats(
            jobs_completed=14,
            on_time_deliveries=13,
            total_gold_handled_g=Decimal("412.750"),
        ),
        settled_gold_g=Decimal("54.250"),
        on_time=True,
    )
    assert delta_preview.previous_score == 82
    assert delta_preview.new_score > delta_preview.previous_score
    assert delta_preview.delta == delta_preview.new_score - delta_preview.previous_score

    # Verify seeded karigars land in sensible loan readiness bands
    db_file = tmp_path / "kk_seed.db"
    eng = build_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    with TestingSession() as session:
        seed_database(session)
        ramesh = session.scalar(select(Karigar).where(Karigar.name == "Ramesh"))
        imran = session.scalar(select(Karigar).where(Karigar.name == "Imran"))
        venkat = session.scalar(select(Karigar).where(Karigar.name == "Venkat"))
        assert ramesh and imran and venkat

        r_bd = compute_kari_kosh_score(ramesh)
        i_bd = compute_kari_kosh_score(
            KariKoshStats(
                jobs_completed=imran.jobs_completed,
                on_time_deliveries=imran.on_time_deliveries,
                total_gold_handled_g=imran.total_gold_handled_g,
                jobs_disputed=imran.jobs_disputed,
                disputes_resolved_against_karigar=imran.jobs_disputed,
            )
        )
        v_bd = compute_kari_kosh_score(venkat)
        assert r_bd.loan_readiness == "EXCELLENT"
        assert i_bd.loan_readiness == "GOOD"
        assert v_bd.loan_readiness == "BUILDING"
    eng.dispose()


def test_loan_readiness_threshold_mapping() -> None:
    """Verify score thresholds <50 BUILDING, 50-79 GOOD, >=80 EXCELLENT."""
    from app.agents.settlement_agent import _loan_readiness_for_score

    assert _loan_readiness_for_score(0) == "BUILDING"
    assert _loan_readiness_for_score(49) == "BUILDING"
    assert _loan_readiness_for_score(50) == "GOOD"
    assert _loan_readiness_for_score(79) == "GOOD"
    assert _loan_readiness_for_score(80) == "EXCELLENT"
    assert _loan_readiness_for_score(100) == "EXCELLENT"


def test_return_revision_and_approval_invalidation() -> None:
    """Resubmitting a return bumps return_revision, clears prior approvals, and blocks stale-revision signoff."""
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(minutes=10)
    t2 = t0 + timedelta(minutes=20)
    t3 = t0 + timedelta(minutes=30)
    t4 = t0 + timedelta(minutes=40)

    # 1. Initial return from IN_PROGRESS -> revision 1
    initial_job = {"status": JobStatus.IN_PROGRESS, "return_revision": 0}
    ret1 = register_return(initial_job, Decimal("50.120"), Decimal("2.200"), t0)
    assert isinstance(ret1, ReturnState)
    assert ret1.status == JobStatus.RETURN_SUBMITTED
    assert ret1.return_revision == 1
    assert ret1.jeweller_approved_at is None
    assert ret1.karigar_approved_at is None
    assert ret1.settlement_hash is None

    # Suppose it moves to PENDING_SETTLEMENT_APPROVAL (or DISPUTE_FLAGGED) and jeweller approves rev 1
    rev1_pending = {
        "status": JobStatus.DISPUTE_FLAGGED,
        "return_revision": ret1.return_revision,
        "jeweller_approved_at": None,
        "karigar_approved_at": None,
        "settlement_hash": "old_hash",
    }
    rev1_j_approved = apply_approval(rev1_pending, "jeweller", t1, approving_revision=1)
    assert rev1_j_approved.jeweller_approved_at == t1
    assert rev1_j_approved.both_approved is False
    assert rev1_j_approved.return_revision == 1

    # 2. Resubmitting a corrected return clears prior jeweller approval and bumps revision to 2
    ret2 = register_return(
        {
            "status": rev1_j_approved.status,
            "return_revision": rev1_j_approved.return_revision,
            "jeweller_approved_at": rev1_j_approved.jeweller_approved_at,
            "karigar_approved_at": None,
            "settlement_hash": "stale_hash",
        },
        Decimal("50.150"),
        Decimal("2.201"),
        t2,
    )
    assert ret2.status == JobStatus.RETURN_SUBMITTED
    assert ret2.return_revision == 2
    assert ret2.returned_ornament_g == Decimal("50.150")
    assert ret2.returned_scrap_g == Decimal("2.201")
    assert ret2.jeweller_approved_at is None
    assert ret2.karigar_approved_at is None
    assert ret2.settlement_hash is None

    # After reconciliation moves rev 2 to PENDING_SETTLEMENT_APPROVAL:
    rev2_pending = ApprovalState(
        status=JobStatus.PENDING_SETTLEMENT_APPROVAL,
        jeweller_approved_at=ret2.jeweller_approved_at,
        karigar_approved_at=ret2.karigar_approved_at,
        return_revision=ret2.return_revision,
    )

    # A stale revision-1 approval MUST be rejected (cannot settle revision 2!)
    with pytest.raises(StaleApprovalRevision):
        apply_approval(rev2_pending, "karigar", t3, approving_revision=1)

    # Even if one party approves rev 2, rev 1 from the other party cannot settle it
    rev2_j = apply_approval(rev2_pending, "jeweller", t3, approving_revision=2)
    assert rev2_j.both_approved is False
    assert rev2_j.status == JobStatus.PENDING_SETTLEMENT_APPROVAL
    with pytest.raises(StaleApprovalRevision):
        apply_approval(rev2_j, "karigar", t4, approving_revision=1)

    # Both parties approving revision 2 settles cleanly
    rev2_settled = apply_approval(rev2_j, "karigar", t4, approving_revision=2)
    assert rev2_settled.both_approved is True
    assert rev2_settled.status == JobStatus.SETTLED
    assert rev2_settled.return_revision == 2

    # Cannot record a return on PENDING_KARIGAR_SIGN or SETTLED
    with pytest.raises(InvalidTransition):
        register_return({"status": JobStatus.PENDING_KARIGAR_SIGN, "return_revision": 0}, Decimal("1.000"), Decimal("0.000"), t0)
    with pytest.raises(InvalidTransition):
        register_return({"status": JobStatus.SETTLED, "return_revision": 2}, Decimal("50.150"), Decimal("2.201"), t0)


def test_reconcile_tolerance_resolved_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """reconcile() resolves default tolerance from settings at call time and honors explicit overrides."""
    from app.core.config import settings

    # 0.008g deficit: flagged under default 0.005g
    flagged = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.142"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
    )
    assert flagged.status == "DISPUTE_FLAGGED"

    # Explicit override wins over settings
    overridden = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.142"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
        tolerance_g=Decimal("0.010"),
    )
    assert overridden.status == "BALANCED"

    # Patching settings at runtime changes default reconcile() behavior
    monkeypatch.setattr(settings, "SETTLEMENT_TOLERANCE_G", Decimal("0.010"))
    patched_default = reconcile(
        issued_g=Decimal("54.250"),
        ornament_g=Decimal("50.142"),
        scrap_g=Decimal("2.200"),
        agreed_ghat_g=Decimal("1.900"),
    )
    assert patched_default.status == "BALANCED"
