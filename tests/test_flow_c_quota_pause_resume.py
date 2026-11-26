"""Flow C Tests: Usage-Time Quota Guard Early Pause, Spot Eviction Checkpoint & Seamless Resume."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from axiom_runner import run_worker_case
from hash_verifier import compute_hashes
from idle_shutdown_daemon import evaluate_idle_shutdown
from quota_watchdog import evaluate_worker_quota, signal_graceful_pause

from local_agent.config import AppSettings, DeploymentProfile, ProcessingProfile
from local_agent.pipeline import HybridForensicPipeline


def _make_isolated_pipeline(tmp_path: Path) -> HybridForensicPipeline:
    settings = AppSettings(
        staging_dir=tmp_path / "staging",
        runtime_dir=tmp_path / "runtime",
        mock_storage_dir=tmp_path / "mock_storage",
        mock_worker_dir=tmp_path / "mock_worker",
        reports_dir=tmp_path / "reports",
        local_examine_output_dir=tmp_path / "local_examine",
        max_session_minutes=100.0,
        daily_quota_minutes=300.0,
        quota_warning_threshold_pct=85.0,
        quota_pre_limit_minutes=15.0,
    )
    settings.ensure_directories()
    return HybridForensicPipeline(settings=settings)


def test_flow_c_quota_pre_limit_pause_and_seamless_resume(tmp_path: Path) -> None:
    pipe = _make_isolated_pipeline(tmp_path)
    pipe.switch_profile(DeploymentProfile.PRO_ENTERPRISE, persist_to_env=False)
    ev_file = pipe.create_sample_evidence("CASE-QUOTA-01_MultiTB.E01", size_kb=128)

    # DEEP_FULL has 6 stages. With 45 min/stage on a 100-min session (85% threshold = 85m),
    # after 2 stages (90 min >= 85 min), Quota Guard MUST trigger early graceful pause!
    first_run = pipe.run_case(
        evidence_file=ev_file,
        case_id="CASE-QUOTA-01",
        processing_profile=ProcessingProfile.DEEP_FULL,
        simulated_stage_minutes=45.0,
    )

    out1 = first_run["outcome"]
    assert out1["status"] == "PAUSED_QUOTA_GUARD"
    assert out1["exit_code"] == 75
    assert out1["sqlite_integrity_check"] == "ok"
    assert len(out1["completed_stages"]) == 2
    assert len(out1["remaining_stages"]) == 4

    # Verify atomic resume_state.json exists and worker deallocated while preserving persistent volume
    cp_path = Path(out1["resume_state_path"])
    assert cp_path.exists()
    cp_data = json.loads(cp_path.read_text(encoding="utf-8"))
    assert cp_data["case_id"] == "CASE-QUOTA-01"
    assert cp_data["sqlite_wal_flushed"] is True
    assert cp_data["mfdb_integrity_check"] == "ok"
    assert pipe.orchestrator.current_worker.state == "PAUSED_QUOTA_GUARD"
    assert pipe.orchestrator.current_worker.persistent_storage_preserved is True

    # Verify .mfdb SQLite database is clean and readable right after pause
    with sqlite3.connect(out1["case_db_path"]) as conn:
        assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
        stage_count = conn.execute("SELECT COUNT(*) FROM axiom_stages").fetchone()[0]
        assert stage_count == 2

    # Now user clicks "Resume Paused Job" with fresh session time quota!
    resumed = pipe.resume_paused_job(
        case_id="CASE-QUOTA-01",
        reset_session_quota=True,
        simulated_stage_minutes=10.0,
    )
    out2 = resumed["outcome"]
    assert out2["status"] == "COMPLETED"
    assert out2["exit_code"] == 0
    assert out2["persistent_volume_id"] == out1["persistent_volume_id"]
    assert len(out2["completed_stages"]) == 6
    assert out2["remaining_stages"] == []
    assert out2["sqlite_integrity_check"] == "ok"
    assert not cp_path.exists()  # Cleared cleanly after full completion

    # All 6 stages present in preserved .mfdb without duplication or corruption
    with sqlite3.connect(out2["case_db_path"]) as conn:
        assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
        stage_count = conn.execute("SELECT COUNT(*) FROM axiom_stages").fetchone()[0]
        assert stage_count == 6

    # CoC ledger integrity verified and contains both PAUSED_QUOTA_GUARD and JOB_RESUMED_FROM_CHECKPOINT
    ok, _, _ = pipe.ledger.verify_chain()
    assert ok is True
    event_types = [e.event_type for e in pipe.ledger.list_events(case_id="CASE-QUOTA-01")]
    assert "PAUSED_QUOTA_GUARD" in event_types
    assert "JOB_RESUMED_FROM_CHECKPOINT" in event_types
    assert "AXIOM_PROCESSING_COMPLETED" in event_types


def test_flow_c_budget_spot_eviction_checkpoint_and_resume(tmp_path: Path) -> None:
    pipe = _make_isolated_pipeline(tmp_path)
    pipe.switch_profile(DeploymentProfile.BUDGET_FINOPS, persist_to_env=False)
    ev_file = pipe.create_sample_evidence("CASE-SPOT-01_Image.E01", size_kb=64)

    # Inject Spot eviction warning right before stage index 2
    paused_run = pipe.run_case(
        evidence_file=ev_file,
        case_id="CASE-SPOT-01",
        processing_profile=ProcessingProfile.TRIAGE_FAST,
        simulated_stage_minutes=5.0,
        inject_spot_eviction_after_stage=2,
    )
    assert paused_run["outcome"]["status"] == "PAUSED_QUOTA_GUARD"
    assert "SPOT_EVICTION" in paused_run["outcome"]["pause_reason"]
    assert len(paused_run["outcome"]["completed_stages"]) == 2

    resumed_run = pipe.resume_paused_job("CASE-SPOT-01", reset_session_quota=True, simulated_stage_minutes=5.0)
    assert resumed_run["outcome"]["status"] == "COMPLETED"
    assert len(resumed_run["outcome"]["completed_stages"]) == 4


def test_standalone_cloud_worker_modules(tmp_path: Path) -> None:
    ev = tmp_path / "disk.E01"
    ev.write_bytes(b"WORKER_EVIDENCE_PAYLOAD" * 100)
    hashes = compute_hashes(ev)

    cases_root = tmp_path / "cases"
    temp_root = tmp_path / "temp"
    case_dir = cases_root / "WK-001"

    # Trigger worker watchdog pre-limit pause signal
    should_pause, reason = evaluate_worker_quota(elapsed_minutes=106.0, max_session_minutes=120.0)
    assert should_pause is True
    sig = signal_graceful_pause(case_dir, reason, execution_mode="DRY_RUN")
    assert Path(sig["pause_signal_path"]).exists()

    # Worker runner must respect pause_signal.flag before executing stages
    res_paused = run_worker_case(
        case_id="WK-001",
        evidence_path=ev,
        expected_sha256=str(hashes["sha256"]),
        cases_root=cases_root,
        temp_root=temp_root,
        processing_profile="TRIAGE_FAST",
        execution_mode="DRY_RUN",
    )
    assert res_paused["status"] == "PAUSED_QUOTA_GUARD"
    assert res_paused["sqlite_integrity_check"] == "ok"

    # Clear signal and resume to completion
    Path(sig["pause_signal_path"]).unlink()
    res_done = run_worker_case(
        case_id="WK-001",
        evidence_path=ev,
        expected_sha256=str(hashes["sha256"]),
        cases_root=cases_root,
        temp_root=temp_root,
        processing_profile="TRIAGE_FAST",
        execution_mode="DRY_RUN",
    )
    assert res_done["status"] == "COMPLETED"
    assert len(res_done["completed_stages"]) == 4

    # Verify Idle Dead-Man's Switch triggers after 10 minutes of zero activity
    idle_res = evaluate_idle_shutdown(idle_minutes=10.5, threshold_minutes=10.0, workload_active=False)
    assert idle_res["should_shutdown"] is True
    assert idle_res["persistent_storage_preserved"] is True
