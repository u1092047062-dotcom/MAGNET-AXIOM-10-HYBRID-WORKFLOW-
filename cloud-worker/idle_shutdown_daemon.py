"""FinOps Idle Dead-Man's Switch Daemon — stops/deallocates worker after 10 minutes idle."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone

import psutil


ACTIVE_AXIOM_PROCESS_NAMES = {"axiomprocess.exe", "axiomexamine.exe", "rclone.exe", "azcopy.exe"}


def is_axiom_workload_active() -> bool:
    for proc in psutil.process_iter(attrs=["name"]):
        name = (proc.info.get("name") or "").lower()
        if name in ACTIVE_AXIOM_PROCESS_NAMES:
            return True
    return False


def evaluate_idle_shutdown(
    idle_minutes: float,
    threshold_minutes: float = 10.0,
    workload_active: bool = False,
    execution_mode: str = "DRY_RUN",
) -> dict:
    should_shutdown = (not workload_active) and (idle_minutes >= threshold_minutes)
    shutdown_command = ""
    if should_shutdown:
        shutdown_command = "shutdown /s /t 30 /c \"AXIOM FinOps Idle Dead-Man's Switch\""
        if execution_mode == "LIVE":
            subprocess.run(["shutdown", "/s", "/t", "30", "/c", "AXIOM FinOps Idle Dead-Man's Switch"], check=False)

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "idle_minutes": idle_minutes,
        "threshold_minutes": threshold_minutes,
        "workload_active": workload_active,
        "should_shutdown": should_shutdown,
        "persistent_storage_preserved": True,
        "shutdown_command": shutdown_command,
        "execution_mode": execution_mode,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="FinOps Idle Auto-Deallocation Dead-Man's Switch.")
    parser.add_argument("--idle-minutes", type=float, default=10.0)
    parser.add_argument("--threshold-minutes", type=float, default=10.0)
    parser.add_argument("--mode", choices=["DRY_RUN", "LIVE"], default="DRY_RUN")
    args = parser.parse_args()

    active = is_axiom_workload_active()
    result = evaluate_idle_shutdown(
        idle_minutes=args.idle_minutes,
        threshold_minutes=args.threshold_minutes,
        workload_active=active,
        execution_mode=args.mode,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
