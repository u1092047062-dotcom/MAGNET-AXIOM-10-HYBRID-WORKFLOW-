"""Module 3: Worker-Side Staged Magnet AXIOM 10 Runner with Checkpoint/Resume & SQLite WAL Integrity."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from hash_verifier import verify_evidence_hash


WORKER_STAGES: dict[str, list[dict]] = {
    "TRIAGE_FAST": [
        {"id": "stage_1_verify_mount", "axiom_module": "VerifyAndMountReadOnly"},
        {"id": "stage_2_os_mobile_triage", "axiom_module": "OS,Mobile,Registry,EventLogs"},
        {"id": "stage_3_cloud_chat_browser", "axiom_module": "Cloud,Chat,Web,AIArtifacts"},
        {"id": "stage_4_mfdb_finalize", "axiom_module": "PostProcessingIndex"},
    ],
    "DEEP_FULL": [
        {"id": "stage_1_verify_mount", "axiom_module": "VerifyAndMountReadOnly"},
        {"id": "stage_2_filesystem_parse", "axiom_module": "FileSystem,SQLiteWAL"},
        {"id": "stage_3_deep_carving", "axiom_module": "Carving,Unallocated"},
        {"id": "stage_4_ocr_hash_matching", "axiom_module": "OCR,HashSets"},
        {"id": "stage_5_magnet_ai_media", "axiom_module": "MagnetAI,MediaCategorization"},
        {"id": "stage_6_mfdb_finalize", "axiom_module": "FinalIndexFlush"},
    ],
}


def flush_sqlite_mfdb(mfdb_path: Path) -> str:
    """Flushes SQLite WAL journal cleanly and verifies DB integrity before pause or shutdown."""
    conn = sqlite3.connect(mfdb_path)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        row = conn.execute("PRAGMA integrity_check;").fetchone()
        return str(row[0]) if row else "unknown"
    finally:
        conn.close()


def write_resume_checkpoint_atomic(case_dir: Path, payload: dict) -> Path:
    target = case_dir / "resume_state.json"
    tmp = case_dir / "resume_state.json.tmp"
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return target


def run_worker_case(
    case_id: str,
    evidence_path: Path,
    expected_sha256: str,
    cases_root: Path,
    temp_root: Path,
    processing_profile: str = "TRIAGE_FAST",
    execution_mode: str = "DRY_RUN",
    axiom_process_exe: str = r"C:\Program Files\Magnet Forensics\Magnet AXIOM\AXIOM Process\AxiomProcess.exe",
    pause_signal_file: Optional[Path] = None,
    persistent_volume_id: str = "vol-persistent-worker",
) -> dict:
    """Executes Magnet AXIOM 10 stages with hash verification, WAL flush, and atomic pause checkpointing."""
    matched, hash_info = verify_evidence_hash(evidence_path, expected_sha256)
    if not matched:
        raise RuntimeError(
            f"Refusing to run AxiomProcess: SHA-256 mismatch! "
            f"Expected={expected_sha256}, Actual={hash_info['sha256']}"
        )

    case_dir = cases_root / case_id
    scratch_dir = temp_root / case_id
    case_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir.mkdir(parents=True, exist_ok=True)

    mfdb_path = case_dir / f"{case_id}.mfdb"
    conn = sqlite3.connect(mfdb_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS worker_stages (
                stage_id TEXT PRIMARY KEY,
                axiom_module TEXT NOT NULL,
                completed_at_utc TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    cp_file = case_dir / "resume_state.json"
    completed_stages: list[str] = []
    if cp_file.exists():
        prev = json.loads(cp_file.read_text(encoding="utf-8"))
        completed_stages = list(prev.get("completed_stages", []))

    stages = WORKER_STAGES[processing_profile]
    signal_path = pause_signal_file or (case_dir / "pause_signal.flag")

    for stage in stages:
        if stage["id"] in completed_stages:
            continue

        # Check graceful pause signal BEFORE launching the next stage
        if signal_path.exists():
            reason = signal_path.read_text(encoding="utf-8").strip() or "QUOTA_GUARD_SIGNAL"
            integrity = flush_sqlite_mfdb(mfdb_path)
            remaining = [s["id"] for s in stages if s["id"] not in completed_stages]
            cp_payload = {
                "schema_version": "1.0",
                "case_id": case_id,
                "processing_profile": processing_profile,
                "evidence_filename": evidence_path.name,
                "evidence_sha256": hash_info["sha256"],
                "persistent_volume_id": persistent_volume_id,
                "case_db_path": str(mfdb_path.resolve()),
                "completed_stages": completed_stages,
                "remaining_stages": remaining,
                "pause_reason": reason,
                "paused_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "sqlite_wal_flushed": True,
                "mfdb_integrity_check": integrity,
            }
            cp_path = write_resume_checkpoint_atomic(case_dir, cp_payload)
            return {
                "status": "PAUSED_QUOTA_GUARD",
                "exit_code": 75,
                "resume_state_path": str(cp_path),
                "completed_stages": completed_stages,
                "remaining_stages": remaining,
                "sqlite_integrity_check": integrity,
            }

        if execution_mode == "LIVE":
            cmd = [
                axiom_process_exe,
                "--case",
                str(case_dir),
                "--temp",
                str(scratch_dir),
                "--evidence",
                str(evidence_path),
                "--readonly",
                "--artifacts",
                stage["axiom_module"],
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                flush_sqlite_mfdb(mfdb_path)
                raise RuntimeError(f"AxiomProcess failed on {stage['id']}: {proc.stderr.strip()}")

        conn = sqlite3.connect(mfdb_path)
        try:
            conn.execute(
                "INSERT OR REPLACE INTO worker_stages (stage_id, axiom_module, completed_at_utc) VALUES (?, ?, ?)",
                (stage["id"], stage["axiom_module"], datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
            conn.commit()
        finally:
            conn.close()
        completed_stages.append(stage["id"])

    integrity = flush_sqlite_mfdb(mfdb_path)
    if cp_file.exists():
        cp_file.unlink()
    if signal_path.exists():
        signal_path.unlink()

    return {
        "status": "COMPLETED",
        "exit_code": 0,
        "case_db_path": str(mfdb_path.resolve()),
        "completed_stages": completed_stages,
        "remaining_stages": [],
        "sqlite_integrity_check": integrity,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Worker-side Magnet AXIOM 10 staged runner.")
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--cases-root", type=Path, default=Path("E:/AXIOM_Cases"))
    parser.add_argument("--temp-root", type=Path, default=Path("D:/AXIOM_Temp"))
    parser.add_argument("--profile", choices=["TRIAGE_FAST", "DEEP_FULL"], default="TRIAGE_FAST")
    parser.add_argument("--mode", choices=["DRY_RUN", "LIVE"], default="DRY_RUN")
    args = parser.parse_args()

    result = run_worker_case(
        case_id=args.case_id,
        evidence_path=args.evidence,
        expected_sha256=args.expected_sha256,
        cases_root=args.cases_root,
        temp_root=args.temp_root,
        processing_profile=args.profile,
        execution_mode=args.mode,
    )
    print(json.dumps(result, indent=2))
    return int(result["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
