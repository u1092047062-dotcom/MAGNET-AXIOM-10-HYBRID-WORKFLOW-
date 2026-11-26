"""API & Edge Resource Discipline Tests for the Local Web Dashboard (http://127.0.0.1:8740)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from local_agent.api import create_app
from local_agent.config import AppSettings
from local_agent.pipeline import HybridForensicPipeline


def test_dashboard_api_flows_and_ram_budget(tmp_path: Path) -> None:
    settings = AppSettings(
        staging_dir=tmp_path / "staging",
        runtime_dir=tmp_path / "runtime",
        mock_storage_dir=tmp_path / "mock_storage",
        mock_worker_dir=tmp_path / "mock_worker",
        reports_dir=tmp_path / "reports",
        local_examine_output_dir=tmp_path / "local_examine",
    )
    settings.ensure_directories()
    pipe = HybridForensicPipeline(settings=settings)
    app = create_app(pipeline=pipe)
    client = TestClient(app)

    # 1. Dashboard UI HTML & health check
    r_ui = client.get("/")
    assert r_ui.status_code == 200
    assert "Magnet AXIOM 10 Hybrid Orchestration Suite" in r_ui.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["execution_mode"] == "DRY_RUN"

    # 2. Switch profile via API across all 4 tiers
    for pid in ("BUDGET_FINOPS", "PRO_ENTERPRISE", "CUSTOM_FLEX", "FREE_OSS"):
        res = client.post("/api/profile/switch", json={"profile_id": pid})
        assert res.status_code == 200
        assert res.json()["active_profile"]["profile_id"] == pid

    # 3. Create sample evidence -> trigger Quota Guard Pause -> Resume via API
    r_sample = client.post("/api/staging/sample", json={"filename": "API-CASE-01.E01", "size_kb": 64})
    assert r_sample.status_code == 200

    r_start = client.post(
        "/api/jobs/start",
        json={
            "case_id": "API-CASE-01",
            "evidence_filename": "API-CASE-01.E01",
            "processing_profile": "DEEP_FULL",
            "simulate_quota_trigger": True,
        },
    )
    assert r_start.status_code == 200
    assert r_start.json()["outcome"]["status"] == "PAUSED_QUOTA_GUARD"

    r_resume = client.post(
        "/api/jobs/resume",
        json={"case_id": "API-CASE-01", "reset_session_quota": True},
    )
    assert r_resume.status_code == 200
    assert r_resume.json()["outcome"]["status"] == "COMPLETED"

    # 4. Examine Bridge & CoC Report download endpoints
    r_exam = client.post("/api/examine/open", json={"case_id": "API-CASE-01"})
    assert r_exam.status_code == 200
    assert r_exam.json()["plan"]["public_rdp_exposed"] is False

    r_rep = client.get("/api/coc/report/API-CASE-01?fmt=html")
    assert r_rep.status_code == 200
    assert "API-CASE-01" in r_rep.text

    # 5. Edge Resource Discipline: local daemon memory must stay < 150 MB RAM
    st = client.get("/api/state").json()
    assert st["host_metrics"]["local_daemon_ram_mb"] < 150.0
    assert st["host_metrics"]["ram_within_budget"] is True
