"""Flow B Tests: Full Forensic Image Drop -> SHA-256 -> Upload -> Worker -> AXIOM -> Examine -> CoC Report."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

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
    )
    settings.ensure_directories()
    return HybridForensicPipeline(settings=settings)


def test_flow_b_full_e2e_forensic_pipeline_and_coc_immutability(tmp_path: Path) -> None:
    pipe = _make_isolated_pipeline(tmp_path)
    pipe.switch_profile(DeploymentProfile.FREE_OSS, persist_to_env=False)

    # Drop forensic image container in staging directory
    ev_file = pipe.create_sample_evidence("CASE-FLOW-B_Workstation.E01", size_kb=128)
    original_bytes = ev_file.read_bytes()

    # Execute full TRIAGE_FAST pipeline
    result = pipe.run_case(
        evidence_file=ev_file,
        case_id="CASE-FLOW-B",
        processing_profile=ProcessingProfile.TRIAGE_FAST,
    )

    # 1. Source evidence immutability check
    assert ev_file.read_bytes() == original_bytes

    # 2. Cryptographic SHA-256 upload verification
    assert result["upload"]["verified_match"] is True
    assert result["upload"]["local_sha256"] == result["upload"]["remote_sha256"]

    # 3. Worker completion, .mfdb integrity & Idle Dead-Man's Switch deallocation
    outcome = result["outcome"]
    assert outcome["status"] == "COMPLETED"
    assert outcome["exit_code"] == 0
    assert outcome["sqlite_integrity_check"] == "ok"
    assert outcome["idle_shutdown_scheduled"] is True
    assert outcome["compute_cost_eur"] == 0.0  # FREE_OSS = 0.00 EUR
    assert Path(outcome["case_db_path"]).exists()
    assert pipe.orchestrator.current_worker is not None
    assert pipe.orchestrator.current_worker.state == "DEALLOCATED"
    assert pipe.orchestrator.current_worker.persistent_storage_preserved is True

    # 4. Examine Bridge Mode B (Selective .mfdb Pull excluding raw images)
    plan_b = pipe.open_examine("CASE-FLOW-B")
    assert plan_b.public_rdp_exposed is False
    assert plan_b.examine_mode == "local_mfdb_pull"
    assert "CASE-FLOW-B.mfdb" in plan_b.pulled_files
    assert all(not f.endswith(".E01") for f in plan_b.pulled_files)

    # 5. Examine Bridge Mode A (PRO_ENTERPRISE RemoteApp RDP strictly over Tailscale mesh)
    pipe.switch_profile(DeploymentProfile.PRO_ENTERPRISE, persist_to_env=False)
    plan_a = pipe.open_examine("CASE-FLOW-B")
    assert plan_a.public_rdp_exposed is False
    assert plan_a.examine_mode == "remote_rdp_stream"
    assert plan_a.tunnel_backend == "tailscale"
    assert "mstsc.exe" in plan_a.launch_command

    # 6. Court-ready Markdown & HTML Chain-of-Custody reports
    md_report = Path(result["reports"]["markdown"])
    html_report = Path(result["reports"]["html"])
    assert md_report.exists()
    assert html_report.exists()
    assert "CASE-FLOW-B" in md_report.read_text(encoding="utf-8")
    assert "VERIFIED" in html_report.read_text(encoding="utf-8")

    # 7. Chain-of-Custody append-only immutability enforcement (SQLite trigger blocks UPDATE/DELETE)
    ok, count, _ = pipe.ledger.verify_chain()
    assert ok is True
    assert count >= 4

    with sqlite3.connect(pipe.ledger.db_path) as conn:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("UPDATE coc_entries SET examiner = 'Tamper' WHERE id = 1")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM coc_entries WHERE id = 1")
