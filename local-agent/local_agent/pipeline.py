"""Unified Hybrid Forensic Orchestration Pipeline coordinating all 5 modules."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import psutil
from pydantic import BaseModel, Field

from .cloud_orchestrator import CloudOrchestrator, ProcessingOutcome
from .coc_ledger import ChainOfCustodyLedger, CustodyEvent
from .config import (
    AppSettings,
    CustomFlexOverrides,
    DeploymentProfile,
    ProcessingProfile,
    load_settings,
)
from .edge_ingestor import EdgeIngestor, UploadTransferResult
from .examine_bridge import ExamineBridge, ExamineLaunchPlan
from .profiles import ProfileManager, ResolvedProfileConfig
from .quota_guard import QuotaGuard, QuotaSnapshot, ResumeState


class CaseRunState(BaseModel):
    case_id: str
    evidence_filename: str
    evidence_path: str
    processing_profile: str
    deployment_profile: str
    status: str  # STAGED | UPLOADING | VERIFIED | PROCESSING | PAUSED_QUOTA_GUARD | COMPLETED | FAILED
    upload_progress_pct: float = 0.0
    local_sha256: str = ""
    remote_sha256: str = ""
    sha256_verified: bool = False
    worker_instance_id: str = ""
    persistent_volume_id: str = ""
    completed_stages: list[str] = Field(default_factory=list)
    remaining_stages: list[str] = Field(default_factory=list)
    case_db_path: str = ""
    pause_reason: str = ""
    compute_cost_eur: float = 0.0
    updated_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


class HybridForensicPipeline:
    """High-level facade used by both the FastAPI Local Web Dashboard and Typer CLI."""

    def __init__(self, settings: Optional[AppSettings] = None) -> None:
        self.settings = settings or load_settings()
        self.profiles = ProfileManager(self.settings)
        self.ledger = ChainOfCustodyLedger(self.settings.runtime_dir, self.settings.reports_dir)
        self.ingestor = EdgeIngestor(self.settings)
        self.quota_guard = QuotaGuard(self.settings)
        self.orchestrator = CloudOrchestrator(self.settings, self.quota_guard)
        self.examine_bridge = ExamineBridge(self.settings)
        self.cases: dict[str, CaseRunState] = {}
        self.active_case_id: Optional[str] = None
        self._hydrate_paused_cases()

    def _hydrate_paused_cases(self) -> None:
        for cp in self.quota_guard.list_paused_cases():
            self.cases[cp.case_id] = CaseRunState(
                case_id=cp.case_id,
                evidence_filename=cp.evidence_filename,
                evidence_path=cp.remote_evidence_path,
                processing_profile=cp.processing_profile,
                deployment_profile=cp.deployment_profile,
                status="PAUSED_QUOTA_GUARD",
                upload_progress_pct=100.0,
                local_sha256=cp.evidence_sha256,
                remote_sha256=cp.evidence_sha256,
                sha256_verified=True,
                worker_instance_id=cp.worker_instance_id,
                persistent_volume_id=cp.persistent_volume_id,
                completed_stages=cp.completed_stages,
                remaining_stages=cp.remaining_stages,
                case_db_path=cp.case_db_path,
                pause_reason=cp.pause_reason,
                compute_cost_eur=cp.accumulated_cost_eur,
                updated_at_utc=cp.paused_at_utc,
            )
            self.active_case_id = cp.case_id

    def get_active_profile(self) -> ResolvedProfileConfig:
        return self.profiles.get_active_profile()

    def switch_profile(
        self,
        profile_id: DeploymentProfile,
        custom_overrides: Optional[CustomFlexOverrides] = None,
        persist_to_env: bool = True,
    ) -> ResolvedProfileConfig:
        resolved = self.profiles.switch_profile(
            profile_id, custom_overrides=custom_overrides, persist_to_env=persist_to_env
        )
        self.ledger.record(
            CustodyEvent(
                case_id=self.active_case_id or "SYSTEM",
                examiner=self.settings.examiner_name,
                active_profile=resolved.profile_id.value,
                event_type="PROFILE_SWITCHED",
                details={
                    "storage_backend": resolved.storage_backend.value,
                    "compute_backend": resolved.compute_backend.value,
                    "vm_size_tier": resolved.vm_size_tier.value,
                    "tunnel_backend": resolved.tunnel_backend.value,
                    "examine_mode": resolved.examine_mode.value,
                    "license_mode": resolved.license_mode.value,
                    "estimated_hourly_cost_eur": resolved.estimated_hourly_cost_eur,
                },
            )
        )
        return resolved

    def create_sample_evidence(self, filename: str = "CASE-2026-001_DiskImage.E01", size_kb: int = 256) -> Path:
        """Creates a deterministic sample forensic container in staging_evidence for local Dry-Run demos."""
        self.settings.staging_dir.mkdir(parents=True, exist_ok=True)
        target = self.settings.staging_dir / filename
        header = b"EVF\x09\x0d\x0a\xff\x00MAGNET_AXIOM10_DRY_RUN_EVIDENCE_CONTAINER\n"
        payload = (header + (b"FORENSIC_BLOCK_DATA_0123456789ABCDEF" * 32))
        repeats = max(1, (size_kb * 1024) // len(payload))
        target.write_bytes(payload * repeats)
        return target

    def run_case(
        self,
        evidence_file: Path,
        case_id: str,
        processing_profile: ProcessingProfile = ProcessingProfile.TRIAGE_FAST,
        simulated_stage_minutes: Optional[float] = None,
        inject_spot_eviction_after_stage: Optional[int] = None,
    ) -> dict[str, Any]:
        """Executes end-to-end Ingest -> SHA-256 -> Upload -> Provision -> Staged AXIOM Processing -> CoC."""
        profile = self.get_active_profile()
        self.active_case_id = case_id

        case_state = CaseRunState(
            case_id=case_id,
            evidence_filename=evidence_file.name,
            evidence_path=str(evidence_file.resolve()),
            processing_profile=processing_profile.value,
            deployment_profile=profile.profile_id.value,
            status="UPLOADING",
        )
        self.cases[case_id] = case_state

        def _cb(phase: str, pct: float) -> None:
            case_state.upload_progress_pct = pct
            case_state.status = "UPLOADING" if phase != "verified" else "VERIFIED"

        upload_res: UploadTransferResult = self.ingestor.ingest_and_upload(
            local_file=evidence_file,
            case_id=case_id,
            profile=profile,
            progress_callback=_cb,
        )
        case_state.local_sha256 = upload_res.local_sha256
        case_state.remote_sha256 = upload_res.remote_sha256
        case_state.sha256_verified = upload_res.verified_match
        case_state.upload_progress_pct = 100.0

        self.ledger.record(
            CustodyEvent(
                case_id=case_id,
                examiner=self.settings.examiner_name,
                active_profile=profile.profile_id.value,
                event_type="EVIDENCE_UPLOADED_AND_VERIFIED",
                evidence_filename=upload_res.filename,
                local_sha256=upload_res.local_sha256,
                local_md5=upload_res.local_md5,
                remote_sha256=upload_res.remote_sha256,
                transfer_started_at=upload_res.transfer_started_at,
                transfer_completed_at=upload_res.transfer_completed_at,
                exit_code=0 if upload_res.verified_match else 1,
                details={
                    "storage_backend": upload_res.storage_backend,
                    "remote_uri": upload_res.remote_uri,
                    "size_bytes": upload_res.size_bytes,
                    "worm_object_lock": profile.immutable_worm_enabled,
                },
            )
        )

        if not upload_res.verified_match:
            case_state.status = "FAILED"
            raise RuntimeError("SHA-256 verification mismatch between local evidence and remote upload.")

        case_state.status = "PROCESSING"
        outcome: ProcessingOutcome = self.orchestrator.execute_staged_processing(
            case_id=case_id,
            evidence_filename=upload_res.filename,
            expected_sha256=upload_res.local_sha256,
            remote_evidence_path=upload_res.remote_path,
            profile=profile,
            processing_profile=processing_profile,
            simulated_stage_minutes_override=simulated_stage_minutes,
            inject_spot_eviction_after_stage=inject_spot_eviction_after_stage,
        )

        self._apply_outcome(case_state, outcome, upload_res.local_sha256, upload_res.local_md5)
        reports = self.ledger.generate_case_report(case_id)

        return {
            "case": case_state.model_dump(mode="json"),
            "upload": upload_res.model_dump(mode="json"),
            "outcome": outcome.model_dump(mode="json"),
            "quota": self.quota_guard.evaluate().model_dump(mode="json"),
            "reports": {k: str(v) for k, v in reports.items()},
        }

    def pause_active_job(self, reason: str = "MANUAL_PAUSE_REQUESTED") -> dict[str, Any]:
        """Requests graceful pause via QuotaGuard (flushes checkpoint on next/active boundary)."""
        snap = self.quota_guard.request_manual_pause()
        worker = self.orchestrator.deallocate_worker(reason=reason, preserve_storage=True)
        case_id = self.active_case_id or "SYSTEM"
        if case_id in self.cases and self.cases[case_id].status == "PROCESSING":
            self.cases[case_id].status = "PAUSED_QUOTA_GUARD"
            self.cases[case_id].pause_reason = reason
        self.ledger.record(
            CustodyEvent(
                case_id=case_id,
                examiner=self.settings.examiner_name,
                active_profile=self.get_active_profile().profile_id.value,
                event_type="MANUAL_PAUSE_SIGNALED",
                worker_instance_id=worker.instance_id if worker else "",
                pause_resume_event=reason,
                exit_code=75,
            )
        )
        return {
            "quota": snap.model_dump(mode="json"),
            "worker": worker.model_dump(mode="json") if worker else None,
        }

    def resume_paused_job(
        self,
        case_id: str,
        reset_session_quota: bool = True,
        simulated_stage_minutes: Optional[float] = None,
    ) -> dict[str, Any]:
        """Resumes a paused case seamlessly from its atomic resume_state.json checkpoint."""
        checkpoint: Optional[ResumeState] = self.quota_guard.load_resume_state(case_id)
        if not checkpoint:
            raise FileNotFoundError(f"No paused checkpoint (resume_state.json) found for case '{case_id}'.")

        if reset_session_quota:
            self.quota_guard.reset_session_quota(grant_extra_daily_minutes=120.0)

        profile = self.get_active_profile()
        self.active_case_id = case_id

        self.ledger.record(
            CustodyEvent(
                case_id=case_id,
                examiner=self.settings.examiner_name,
                active_profile=profile.profile_id.value,
                event_type="JOB_RESUMED_FROM_CHECKPOINT",
                evidence_filename=checkpoint.evidence_filename,
                local_sha256=checkpoint.evidence_sha256,
                worker_instance_id=checkpoint.worker_instance_id,
                pause_resume_event=f"RESUMED (completed={len(checkpoint.completed_stages)}, remaining={len(checkpoint.remaining_stages)})",
                details={
                    "persistent_volume_id": checkpoint.persistent_volume_id,
                    "completed_stages": checkpoint.completed_stages,
                    "remaining_stages": checkpoint.remaining_stages,
                },
            )
        )

        outcome = self.orchestrator.execute_staged_processing(
            case_id=case_id,
            evidence_filename=checkpoint.evidence_filename,
            expected_sha256=checkpoint.evidence_sha256,
            remote_evidence_path=checkpoint.remote_evidence_path,
            profile=profile,
            processing_profile=ProcessingProfile(checkpoint.processing_profile),
            resume_state=checkpoint,
            simulated_stage_minutes_override=simulated_stage_minutes,
        )

        case_state = self.cases.get(case_id) or CaseRunState(
            case_id=case_id,
            evidence_filename=checkpoint.evidence_filename,
            evidence_path=checkpoint.remote_evidence_path,
            processing_profile=checkpoint.processing_profile,
            deployment_profile=profile.profile_id.value,
            status="PROCESSING",
            upload_progress_pct=100.0,
            local_sha256=checkpoint.evidence_sha256,
            remote_sha256=checkpoint.evidence_sha256,
            sha256_verified=True,
        )
        self.cases[case_id] = case_state
        self._apply_outcome(case_state, outcome, checkpoint.evidence_sha256, "")
        reports = self.ledger.generate_case_report(case_id)

        return {
            "case": case_state.model_dump(mode="json"),
            "outcome": outcome.model_dump(mode="json"),
            "quota": self.quota_guard.evaluate().model_dump(mode="json"),
            "reports": {k: str(v) for k, v in reports.items()},
        }

    def _apply_outcome(
        self,
        case_state: CaseRunState,
        outcome: ProcessingOutcome,
        local_sha256: str,
        local_md5: str,
    ) -> None:
        profile = self.get_active_profile()
        case_state.status = outcome.status
        case_state.worker_instance_id = outcome.worker_instance_id
        case_state.persistent_volume_id = outcome.persistent_volume_id
        case_state.completed_stages = outcome.completed_stages
        case_state.remaining_stages = outcome.remaining_stages
        case_state.case_db_path = outcome.case_db_path
        case_state.pause_reason = outcome.pause_reason
        case_state.compute_cost_eur = round(case_state.compute_cost_eur + outcome.compute_cost_eur, 4)
        case_state.updated_at_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if outcome.status == "PAUSED_QUOTA_GUARD":
            event_type = "PAUSED_QUOTA_GUARD"
            pr_note = f"PAUSED: {outcome.pause_reason} (WAL flushed, integrity={outcome.sqlite_integrity_check})"
        elif outcome.status == "COMPLETED":
            event_type = "AXIOM_PROCESSING_COMPLETED"
            pr_note = "COMPLETED_AND_IDLE_SHUTDOWN"
        else:
            event_type = "AXIOM_PROCESSING_FAILED"
            pr_note = outcome.pause_reason

        self.ledger.record(
            CustodyEvent(
                case_id=case_state.case_id,
                examiner=self.settings.examiner_name,
                active_profile=profile.profile_id.value,
                event_type=event_type,
                evidence_filename=case_state.evidence_filename,
                local_sha256=local_sha256,
                local_md5=local_md5,
                remote_sha256=outcome.remote_sha256,
                worker_instance_id=outcome.worker_instance_id,
                axiom_cli_flags=outcome.axiom_cli_flags,
                pause_resume_event=pr_note,
                exit_code=outcome.exit_code,
                compute_cost_eur=outcome.compute_cost_eur,
                details={
                    "persistent_volume_id": outcome.persistent_volume_id,
                    "completed_stages": outcome.completed_stages,
                    "remaining_stages": outcome.remaining_stages,
                    "sqlite_integrity_check": outcome.sqlite_integrity_check,
                    "resume_state_path": outcome.resume_state_path,
                    "idle_shutdown_scheduled": outcome.idle_shutdown_scheduled,
                },
            )
        )

    def open_examine(self, case_id: str) -> ExamineLaunchPlan:
        profile = self.get_active_profile()
        case_state = self.cases.get(case_id)
        db_path = case_state.case_db_path if case_state else None
        plan = self.examine_bridge.prepare_and_launch_examine(case_id, profile, case_db_path=db_path)
        self.ledger.record(
            CustodyEvent(
                case_id=case_id,
                examiner=self.settings.examiner_name,
                active_profile=profile.profile_id.value,
                event_type="EXAMINE_BRIDGE_PREPARED",
                details=plan.model_dump(mode="json"),
            )
        )
        return plan

    def get_dashboard_state(self) -> dict[str, Any]:
        """Builds full real-time state snapshot for the Local Web Dashboard."""
        proc = psutil.Process(os.getpid())
        mem_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
        chain_ok, total_entries, chain_msg = self.ledger.verify_chain()
        active_profile = self.get_active_profile()
        quota: QuotaSnapshot = self.quota_guard.evaluate()

        return {
            "execution_mode": self.settings.execution_mode.value,
            "examiner_name": self.settings.examiner_name,
            "active_profile": active_profile.model_dump(mode="json"),
            "all_profiles": [p.model_dump(mode="json") for p in self.profiles.list_profiles()],
            "component_catalog": self.profiles.component_catalog,
            "custom_flex": self.settings.custom_flex.model_dump(mode="json"),
            "worker": (
                self.orchestrator.current_worker.model_dump(mode="json")
                if self.orchestrator.current_worker
                else {
                    "instance_id": "none",
                    "state": "STOPPED",
                    "compute_backend": active_profile.compute_backend.value,
                    "mesh_ip": active_profile.worker_mesh_ip,
                    "vcpu": active_profile.vcpu,
                    "ram_gb": active_profile.ram_gb,
                    "hourly_cost_eur": active_profile.estimated_hourly_cost_eur,
                    "persistent_storage_preserved": True,
                }
            ),
            "quota": quota.model_dump(mode="json"),
            "staging_files": self.ingestor.scan_staging_directory(),
            "staging_dir": str(self.settings.staging_dir),
            "cases": [c.model_dump(mode="json") for c in self.cases.values()],
            "paused_cases": [p.model_dump(mode="json") for p in self.quota_guard.list_paused_cases()],
            "active_case_id": self.active_case_id,
            "coc_summary": {
                "verified": chain_ok,
                "total_entries": total_entries,
                "message": chain_msg,
                "recent_events": [e.model_dump(mode="json") for e in self.ledger.list_events(limit=25)],
            },
            "host_metrics": {
                "local_daemon_ram_mb": mem_mb,
                "ram_budget_mb": 150.0,
                "ram_within_budget": mem_mb < 150.0,
                "edge_workstation": "Wortmann Terra Mobile 1776P (16 GB RAM Edge Policy)",
            },
        }
