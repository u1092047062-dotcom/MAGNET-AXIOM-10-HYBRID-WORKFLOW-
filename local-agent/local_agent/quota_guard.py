"""Module 2 (Part A): Usage-Time Quota Guard & Atomic Resume-State Checkpoint Manager."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from .config import AppSettings


class ResumeState(BaseModel):
    schema_version: str = "1.0"
    case_id: str
    deployment_profile: str
    processing_profile: str
    evidence_filename: str
    evidence_sha256: str
    remote_evidence_path: str
    persistent_volume_id: str
    worker_instance_id: str
    case_db_path: str
    completed_stages: list[str] = Field(default_factory=list)
    remaining_stages: list[str] = Field(default_factory=list)
    elapsed_runtime_minutes: float = 0.0
    accumulated_cost_eur: float = 0.0
    pause_reason: str = ""
    paused_at_utc: str = ""
    sqlite_wal_flushed: bool = True
    mfdb_integrity_check: str = "ok"


class QuotaSnapshot(BaseModel):
    max_session_minutes: float
    daily_quota_minutes: float
    budget_cap_eur: float
    warning_threshold_pct: float
    pre_limit_minutes: float
    session_elapsed_minutes: float
    daily_elapsed_minutes: float
    spent_budget_eur: float
    spot_eviction_active: bool
    remaining_session_minutes: float
    remaining_daily_minutes: float
    remaining_budget_eur: float
    utilization_pct: float
    should_pause: bool
    pause_reason: str
    status: str  # OK | WARNING | TRIGGER_PAUSE


class QuotaGuard:
    """Monitors session time, daily quota, FinOps budget cap, and Spot eviction signals."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self.session_elapsed_minutes: float = 0.0
        self.daily_elapsed_minutes: float = 0.0
        self.spent_budget_eur: float = 0.0
        self.spot_eviction_active: bool = False
        self.manual_pause_requested: bool = False
        self._state_path = self.settings.runtime_dir / "quota_state.json"
        self._load_state()

    def _load_state(self) -> None:
        if not self._state_path.exists():
            return
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            self.session_elapsed_minutes = float(data.get("session_elapsed_minutes", 0.0))
            self.daily_elapsed_minutes = float(data.get("daily_elapsed_minutes", 0.0))
            self.spent_budget_eur = float(data.get("spent_budget_eur", 0.0))
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    def _save_state(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._state_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "session_elapsed_minutes": round(self.session_elapsed_minutes, 3),
                    "daily_elapsed_minutes": round(self.daily_elapsed_minutes, 3),
                    "spent_budget_eur": round(self.spent_budget_eur, 4),
                    "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        os.replace(tmp, self._state_path)

    def record_runtime(self, delta_minutes: float, hourly_cost_eur: float) -> QuotaSnapshot:
        """Adds elapsed compute minutes and computes FinOps cost increment."""
        if delta_minutes < 0:
            delta_minutes = 0.0
        self.session_elapsed_minutes += delta_minutes
        self.daily_elapsed_minutes += delta_minutes
        self.spent_budget_eur += (delta_minutes / 60.0) * max(hourly_cost_eur, 0.0)
        self._save_state()
        return self.evaluate()

    def reset_session_quota(self, grant_extra_daily_minutes: float = 0.0) -> QuotaSnapshot:
        """Resets session window (e.g., when user resumes with fresh time quota)."""
        self.session_elapsed_minutes = 0.0
        self.spot_eviction_active = False
        self.manual_pause_requested = False
        if grant_extra_daily_minutes > 0:
            self.daily_elapsed_minutes = max(0.0, self.daily_elapsed_minutes - grant_extra_daily_minutes)
        self._save_state()
        return self.evaluate()

    def reset_all_quotas(self) -> QuotaSnapshot:
        """Full quota reset for a new workday or fresh test cycle."""
        self.session_elapsed_minutes = 0.0
        self.daily_elapsed_minutes = 0.0
        self.spent_budget_eur = 0.0
        self.spot_eviction_active = False
        self.manual_pause_requested = False
        self._save_state()
        return self.evaluate()

    def signal_spot_eviction(self) -> QuotaSnapshot:
        self.spot_eviction_active = True
        return self.evaluate()

    def request_manual_pause(self) -> QuotaSnapshot:
        self.manual_pause_requested = True
        return self.evaluate()

    def evaluate(self) -> QuotaSnapshot:
        max_sess = max(self.settings.max_session_minutes, 1.0)
        max_daily = max(self.settings.daily_quota_minutes, 1.0)
        budget_cap = max(self.settings.budget_cap_eur, 0.01)
        warn_pct = self.settings.quota_warning_threshold_pct
        pre_limit = self.settings.quota_pre_limit_minutes

        rem_sess = max(0.0, max_sess - self.session_elapsed_minutes)
        rem_daily = max(0.0, max_daily - self.daily_elapsed_minutes)
        rem_budget = max(0.0, budget_cap - self.spent_budget_eur)

        sess_pct = (self.session_elapsed_minutes / max_sess) * 100.0
        daily_pct = (self.daily_elapsed_minutes / max_daily) * 100.0
        budget_pct = (self.spent_budget_eur / budget_cap) * 100.0 if self.spent_budget_eur > 0 else 0.0
        utilization = round(min(100.0, max(sess_pct, daily_pct, budget_pct)), 1)

        should_pause = False
        reason = ""

        if self.manual_pause_requested:
            should_pause = True
            reason = "MANUAL_PAUSE_REQUESTED"
        elif self.spot_eviction_active:
            should_pause = True
            reason = "SPOT_EVICTION_2MIN_WARNING"
        elif sess_pct >= warn_pct or rem_sess <= pre_limit:
            should_pause = True
            reason = f"SESSION_QUOTA_PRE_LIMIT ({sess_pct:.1f}% used, {rem_sess:.1f}m remaining)"
        elif daily_pct >= warn_pct or rem_daily <= pre_limit:
            should_pause = True
            reason = f"DAILY_QUOTA_PRE_LIMIT ({daily_pct:.1f}% used, {rem_daily:.1f}m remaining)"
        elif budget_pct >= warn_pct:
            should_pause = True
            reason = f"BUDGET_CAP_PRE_LIMIT ({self.spent_budget_eur:.2f}/{budget_cap:.2f} EUR)"

        if should_pause:
            status = "TRIGGER_PAUSE"
        elif utilization >= max(warn_pct - 15.0, 60.0):
            status = "WARNING"
        else:
            status = "OK"

        return QuotaSnapshot(
            max_session_minutes=max_sess,
            daily_quota_minutes=max_daily,
            budget_cap_eur=budget_cap,
            warning_threshold_pct=warn_pct,
            pre_limit_minutes=pre_limit,
            session_elapsed_minutes=round(self.session_elapsed_minutes, 2),
            daily_elapsed_minutes=round(self.daily_elapsed_minutes, 2),
            spent_budget_eur=round(self.spent_budget_eur, 4),
            spot_eviction_active=self.spot_eviction_active,
            remaining_session_minutes=round(rem_sess, 2),
            remaining_daily_minutes=round(rem_daily, 2),
            remaining_budget_eur=round(rem_budget, 4),
            utilization_pct=utilization,
            should_pause=should_pause,
            pause_reason=reason,
            status=status,
        )

    def resume_state_path(self, case_id: str) -> Path:
        return self.settings.runtime_dir / "checkpoints" / case_id / "resume_state.json"

    def write_resume_state_atomic(self, state: ResumeState) -> Path:
        """Atomically writes resume_state.json locally (and returns its path)."""
        target = self.resume_state_path(state.case_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, target)
        return target

    def load_resume_state(self, case_id: str) -> Optional[ResumeState]:
        target = self.resume_state_path(case_id)
        if not target.exists():
            return None
        return ResumeState.model_validate_json(target.read_text(encoding="utf-8"))

    def clear_resume_state(self, case_id: str) -> None:
        target = self.resume_state_path(case_id)
        if target.exists():
            target.unlink()

    def list_paused_cases(self) -> list[ResumeState]:
        cp_root = self.settings.runtime_dir / "checkpoints"
        if not cp_root.exists():
            return []
        paused: list[ResumeState] = []
        for path in sorted(cp_root.glob("*/resume_state.json")):
            try:
                paused.append(ResumeState.model_validate_json(path.read_text(encoding="utf-8")))
            except Exception:
                continue
        return paused
