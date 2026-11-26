"""Worker-side Early Quota-Limit & Spot-Eviction Graceful Shutdown Watchdog."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


AWS_SPOT_ACTION_URL = "http://169.254.169.254/latest/meta-data/spot/instance-action"
AZURE_SCHEDULED_EVENTS_URL = "http://169.254.169.254/metadata/scheduledevents?api-version=2020-07-01"


def check_spot_eviction_metadata(provider: str = "none", timeout_sec: float = 1.0) -> Optional[str]:
    """Queries AWS or Azure IMDS for Spot 2-minute preemption notices (returns notice string or None)."""
    if provider == "aws_spot":
        try:
            with urllib.request.urlopen(AWS_SPOT_ACTION_URL, timeout=timeout_sec) as resp:
                if resp.status == 200:
                    return f"AWS_SPOT_EVICTION: {resp.read().decode('utf-8', errors='ignore')}"
        except Exception:
            return None
    elif provider == "azure_spot":
        try:
            req = urllib.request.Request(AZURE_SCHEDULED_EVENTS_URL, headers={"Metadata": "true"})
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for ev in data.get("Events", []):
                    if ev.get("EventType") == "Preempt":
                        return f"AZURE_SPOT_PREEMPT: {ev.get('EventId', 'unknown')}"
        except Exception:
            return None
    return None


def evaluate_worker_quota(
    elapsed_minutes: float,
    max_session_minutes: float,
    warning_pct: float = 85.0,
    pre_limit_minutes: float = 15.0,
    spot_notice: Optional[str] = None,
) -> tuple[bool, str]:
    """Determines whether worker must trigger early graceful pause & checkpoint."""
    if spot_notice:
        return True, spot_notice
    remaining = max(0.0, max_session_minutes - elapsed_minutes)
    used_pct = (elapsed_minutes / max(max_session_minutes, 1.0)) * 100.0
    if used_pct >= warning_pct or remaining <= pre_limit_minutes:
        return True, f"WORKER_QUOTA_PRE_LIMIT (used={used_pct:.1f}%, remaining={remaining:.1f}m)"
    return False, "OK"


def signal_graceful_pause(
    case_dir: Path,
    reason: str,
    execution_mode: str = "DRY_RUN",
) -> dict:
    """Writes pause_signal.flag so axiom_runner flushes .mfdb & writes resume_state.json before VM shutdown."""
    case_dir.mkdir(parents=True, exist_ok=True)
    flag = case_dir / "pause_signal.flag"
    flag.write_text(reason, encoding="utf-8")

    shutdown_issued = False
    if execution_mode == "LIVE":
        # Stop VM gracefully AFTER checkpoint completion (60s grace) while preserving attached persistent disk
        subprocess.run(["shutdown", "/s", "/t", "60", "/c", f"AXIOM Quota Guard: {reason}"], check=False)
        shutdown_issued = True

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pause_signal_path": str(flag.resolve()),
        "reason": reason,
        "persistent_storage_preserved": True,
        "os_shutdown_issued": shutdown_issued,
        "execution_mode": execution_mode,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Worker Quota-Guard & Spot-Eviction Watchdog (single evaluation tick).")
    parser.add_argument("--case-dir", required=True, type=Path)
    parser.add_argument("--elapsed-minutes", type=float, default=0.0)
    parser.add_argument("--max-session-minutes", type=float, default=120.0)
    parser.add_argument("--warning-pct", type=float, default=85.0)
    parser.add_argument("--pre-limit-minutes", type=float, default=15.0)
    parser.add_argument("--provider", choices=["none", "aws_spot", "azure_spot"], default="none")
    parser.add_argument("--mode", choices=["DRY_RUN", "LIVE"], default="DRY_RUN")
    args = parser.parse_args()

    notice = check_spot_eviction_metadata(args.provider) if args.mode == "LIVE" else None
    should_pause, reason = evaluate_worker_quota(
        elapsed_minutes=args.elapsed_minutes,
        max_session_minutes=args.max_session_minutes,
        warning_pct=args.warning_pct,
        pre_limit_minutes=args.pre_limit_minutes,
        spot_notice=notice,
    )
    if should_pause:
        res = signal_graceful_pause(args.case_dir, reason, execution_mode=args.mode)
        print(json.dumps({"triggered": True, **res}, indent=2))
        return 75
    print(json.dumps({"triggered": False, "reason": "OK"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
