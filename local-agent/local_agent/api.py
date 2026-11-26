"""FastAPI Local Control Plane & Web Dashboard Server (http://127.0.0.1:8740)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import (
    CustomFlexOverrides,
    DeploymentProfile,
    ProcessingProfile,
)
from .pipeline import HybridForensicPipeline


class SwitchProfileRequest(BaseModel):
    profile_id: DeploymentProfile
    custom_flex: Optional[CustomFlexOverrides] = None


class StartCaseRequest(BaseModel):
    case_id: str = "CASE-2026-001"
    evidence_filename: Optional[str] = None
    processing_profile: ProcessingProfile = ProcessingProfile.TRIAGE_FAST
    simulate_quota_trigger: bool = False
    simulate_spot_eviction: bool = False


class ResumeCaseRequest(BaseModel):
    case_id: str
    reset_session_quota: bool = True


class SampleEvidenceRequest(BaseModel):
    filename: str = "CASE-2026-001_DiskImage.E01"
    size_kb: int = 256


class ExamineRequest(BaseModel):
    case_id: str


def create_app(pipeline: Optional[HybridForensicPipeline] = None) -> FastAPI:
    pipe = pipeline or HybridForensicPipeline()
    app = FastAPI(
        title="Magnet AXIOM 10 Hybrid Forensic Orchestration Suite",
        version="1.0.0",
    )
    app.state.pipeline = pipe

    web_dir = pipe.settings.project_root / "web-dashboard"
    if web_dir.exists():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def serve_dashboard() -> HTMLResponse:
        index_path = web_dir / "index.html"
        if not index_path.exists():
            return HTMLResponse("<h1>Web Dashboard Missing</h1>", status_code=404)
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "execution_mode": pipe.settings.execution_mode.value,
            "active_profile": pipe.get_active_profile().profile_id.value,
        }

    @app.get("/api/state")
    def get_state() -> dict:
        return pipe.get_dashboard_state()

    @app.post("/api/profile/switch")
    def switch_profile(req: SwitchProfileRequest) -> dict:
        resolved = pipe.switch_profile(req.profile_id, custom_overrides=req.custom_flex)
        return {
            "active_profile": resolved.model_dump(mode="json"),
            "state": pipe.get_dashboard_state(),
        }

    @app.post("/api/staging/sample")
    def create_sample_evidence(req: SampleEvidenceRequest) -> dict:
        created = pipe.create_sample_evidence(filename=req.filename, size_kb=req.size_kb)
        return {
            "filename": created.name,
            "path": str(created.resolve()),
            "size_bytes": created.stat().st_size,
            "staging_files": pipe.ingestor.scan_staging_directory(),
        }

    @app.post("/api/jobs/start")
    def start_job(req: StartCaseRequest) -> dict:
        staging_files = pipe.ingestor.scan_staging_directory()
        target_path: Optional[Path] = None
        if req.evidence_filename:
            candidate = pipe.settings.staging_dir / req.evidence_filename
            if candidate.exists():
                target_path = candidate
        elif staging_files:
            target_path = Path(staging_files[0]["path"])
        else:
            target_path = pipe.create_sample_evidence(f"{req.case_id}_DiskImage.E01")

        if not target_path or not target_path.exists():
            raise HTTPException(status_code=404, detail="Evidence file not found in staging directory.")

        # If user asks to simulate pre-limit quota guard, advance runtime near threshold first
        stage_minutes_override = None
        if req.simulate_quota_trigger:
            pipe.quota_guard.reset_session_quota()
            stage_minutes_override = max(pipe.settings.max_session_minutes * 0.45, 50.0)

        spot_stage = 2 if req.simulate_spot_eviction else None

        result = pipe.run_case(
            evidence_file=target_path,
            case_id=req.case_id,
            processing_profile=req.processing_profile,
            simulated_stage_minutes=stage_minutes_override,
            inject_spot_eviction_after_stage=spot_stage,
        )
        result["state"] = pipe.get_dashboard_state()
        return result

    @app.post("/api/jobs/pause")
    def pause_job() -> dict:
        res = pipe.pause_active_job(reason="MANUAL_PAUSE_FROM_DASHBOARD")
        res["state"] = pipe.get_dashboard_state()
        return res

    @app.post("/api/jobs/resume")
    def resume_job(req: ResumeCaseRequest) -> dict:
        try:
            res = pipe.resume_paused_job(
                case_id=req.case_id,
                reset_session_quota=req.reset_session_quota,
            )
            res["state"] = pipe.get_dashboard_state()
            return res
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/quota/reset")
    def reset_quota() -> dict:
        snap = pipe.quota_guard.reset_all_quotas()
        return {"quota": snap.model_dump(mode="json"), "state": pipe.get_dashboard_state()}

    @app.post("/api/examine/open")
    def open_examine(req: ExamineRequest) -> dict:
        plan = pipe.open_examine(req.case_id)
        return {
            "plan": plan.model_dump(mode="json"),
            "state": pipe.get_dashboard_state(),
        }

    @app.get("/api/coc/report/{case_id}")
    def export_coc_report(case_id: str, fmt: str = "html"):
        reports = pipe.ledger.generate_case_report(case_id)
        if fmt == "md":
            return FileResponse(reports["markdown"], media_type="text/markdown", filename=reports["markdown"].name)
        return FileResponse(reports["html"], media_type="text/html", filename=reports["html"].name)

    return app


app = create_app()
