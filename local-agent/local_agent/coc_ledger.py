"""Module 5: Forensic Chain-of-Custody Ledger (append-only SQLite + JSONL + Court-Ready Reports)."""

from __future__ import annotations

import hashlib
import html
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field


class CustodyEvent(BaseModel):
    id: Optional[int] = None
    timestamp_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    case_id: str
    examiner: str
    active_profile: str
    event_type: str
    evidence_filename: str = ""
    local_sha256: str = ""
    local_md5: str = ""
    remote_sha256: str = ""
    transfer_started_at: str = ""
    transfer_completed_at: str = ""
    worker_instance_id: str = ""
    axiom_cli_flags: str = ""
    pause_resume_event: str = ""
    exit_code: Optional[int] = None
    compute_cost_eur: float = 0.0
    details: dict[str, Any] = Field(default_factory=dict)
    prev_entry_hash: str = ""
    entry_hash: str = ""


class ChainOfCustodyLedger:
    """Append-only tamper-evident forensic audit ledger."""

    GENESIS_HASH = "0" * 64

    def __init__(self, runtime_dir: Path, reports_dir: Path) -> None:
        self.runtime_dir = runtime_dir
        self.reports_dir = reports_dir
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.runtime_dir / "coc_ledger.sqlite3"
        self.jsonl_path = self.runtime_dir / "coc_ledger.jsonl"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS coc_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    case_id TEXT NOT NULL,
                    examiner TEXT NOT NULL,
                    active_profile TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    evidence_filename TEXT NOT NULL,
                    local_sha256 TEXT NOT NULL,
                    local_md5 TEXT NOT NULL,
                    remote_sha256 TEXT NOT NULL,
                    transfer_started_at TEXT NOT NULL,
                    transfer_completed_at TEXT NOT NULL,
                    worker_instance_id TEXT NOT NULL,
                    axiom_cli_flags TEXT NOT NULL,
                    pause_resume_event TEXT NOT NULL,
                    exit_code INTEGER,
                    compute_cost_eur REAL NOT NULL,
                    details_json TEXT NOT NULL,
                    prev_entry_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                )
                """
            )
            # Prevent updates/deletes at SQLite trigger level for append-only immutability
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS coc_prevent_update
                BEFORE UPDATE ON coc_entries
                BEGIN
                    SELECT RAISE(ABORT, 'Chain-of-Custody ledger is append-only: UPDATE forbidden');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS coc_prevent_delete
                BEFORE DELETE ON coc_entries
                BEGIN
                    SELECT RAISE(ABORT, 'Chain-of-Custody ledger is append-only: DELETE forbidden');
                END;
                """
            )

    @staticmethod
    def _compute_entry_hash(payload: dict[str, Any], prev_hash: str) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(f"{prev_hash}|{canonical}".encode("utf-8")).hexdigest()

    def _last_hash(self, conn: sqlite3.Connection) -> str:
        row = conn.execute(
            "SELECT entry_hash FROM coc_entries ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row["entry_hash"] if row else self.GENESIS_HASH

    def record(self, event: CustodyEvent) -> CustodyEvent:
        details_json = json.dumps(event.details, sort_keys=True)
        with self._connect() as conn:
            prev_hash = self._last_hash(conn)
            hash_payload = {
                "timestamp_utc": event.timestamp_utc,
                "case_id": event.case_id,
                "examiner": event.examiner,
                "active_profile": event.active_profile,
                "event_type": event.event_type,
                "evidence_filename": event.evidence_filename,
                "local_sha256": event.local_sha256,
                "local_md5": event.local_md5,
                "remote_sha256": event.remote_sha256,
                "transfer_started_at": event.transfer_started_at,
                "transfer_completed_at": event.transfer_completed_at,
                "worker_instance_id": event.worker_instance_id,
                "axiom_cli_flags": event.axiom_cli_flags,
                "pause_resume_event": event.pause_resume_event,
                "exit_code": event.exit_code,
                "compute_cost_eur": round(float(event.compute_cost_eur), 4),
                "details_json": details_json,
            }
            entry_hash = self._compute_entry_hash(hash_payload, prev_hash)
            cursor = conn.execute(
                """
                INSERT INTO coc_entries (
                    timestamp_utc, case_id, examiner, active_profile, event_type,
                    evidence_filename, local_sha256, local_md5, remote_sha256,
                    transfer_started_at, transfer_completed_at, worker_instance_id,
                    axiom_cli_flags, pause_resume_event, exit_code, compute_cost_eur,
                    details_json, prev_entry_hash, entry_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.timestamp_utc,
                    event.case_id,
                    event.examiner,
                    event.active_profile,
                    event.event_type,
                    event.evidence_filename,
                    event.local_sha256,
                    event.local_md5,
                    event.remote_sha256,
                    event.transfer_started_at,
                    event.transfer_completed_at,
                    event.worker_instance_id,
                    event.axiom_cli_flags,
                    event.pause_resume_event,
                    event.exit_code,
                    round(float(event.compute_cost_eur), 4),
                    details_json,
                    prev_hash,
                    entry_hash,
                ),
            )
            event.id = cursor.lastrowid
            event.prev_entry_hash = prev_hash
            event.entry_hash = entry_hash

        # Append JSONL mirror
        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(event.model_dump_json() + "\n")

        return event

    def list_events(self, case_id: Optional[str] = None, limit: int = 200) -> list[CustodyEvent]:
        with self._connect() as conn:
            if case_id:
                rows = conn.execute(
                    "SELECT * FROM coc_entries WHERE case_id = ? ORDER BY id ASC LIMIT ?",
                    (case_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM coc_entries ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()

        events: list[CustodyEvent] = []
        for row in rows:
            events.append(
                CustodyEvent(
                    id=row["id"],
                    timestamp_utc=row["timestamp_utc"],
                    case_id=row["case_id"],
                    examiner=row["examiner"],
                    active_profile=row["active_profile"],
                    event_type=row["event_type"],
                    evidence_filename=row["evidence_filename"],
                    local_sha256=row["local_sha256"],
                    local_md5=row["local_md5"],
                    remote_sha256=row["remote_sha256"],
                    transfer_started_at=row["transfer_started_at"],
                    transfer_completed_at=row["transfer_completed_at"],
                    worker_instance_id=row["worker_instance_id"],
                    axiom_cli_flags=row["axiom_cli_flags"],
                    pause_resume_event=row["pause_resume_event"],
                    exit_code=row["exit_code"],
                    compute_cost_eur=row["compute_cost_eur"],
                    details=json.loads(row["details_json"]),
                    prev_entry_hash=row["prev_entry_hash"],
                    entry_hash=row["entry_hash"],
                )
            )
        return events

    def verify_chain(self) -> tuple[bool, int, str]:
        """Re-computes the entire hash chain to prove zero tampering."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM coc_entries ORDER BY id ASC").fetchall()

        prev_hash = self.GENESIS_HASH
        for row in rows:
            if row["prev_entry_hash"] != prev_hash:
                return (
                    False,
                    len(rows),
                    f"Chain broken at entry #{row['id']}: prev_entry_hash mismatch",
                )
            payload = {
                "timestamp_utc": row["timestamp_utc"],
                "case_id": row["case_id"],
                "examiner": row["examiner"],
                "active_profile": row["active_profile"],
                "event_type": row["event_type"],
                "evidence_filename": row["evidence_filename"],
                "local_sha256": row["local_sha256"],
                "local_md5": row["local_md5"],
                "remote_sha256": row["remote_sha256"],
                "transfer_started_at": row["transfer_started_at"],
                "transfer_completed_at": row["transfer_completed_at"],
                "worker_instance_id": row["worker_instance_id"],
                "axiom_cli_flags": row["axiom_cli_flags"],
                "pause_resume_event": row["pause_resume_event"],
                "exit_code": row["exit_code"],
                "compute_cost_eur": round(float(row["compute_cost_eur"]), 4),
                "details_json": row["details_json"],
            }
            expected = self._compute_entry_hash(payload, prev_hash)
            if row["entry_hash"] != expected:
                return (
                    False,
                    len(rows),
                    f"Integrity failure at entry #{row['id']}: entry_hash mismatch",
                )
            prev_hash = expected

        return True, len(rows), "OK — Cryptographic hash chain verified intact."

    def generate_case_report(self, case_id: str) -> dict[str, Path]:
        """Generates court-ready Markdown and HTML Chain-of-Custody & Processing Integrity Reports."""
        events = self.list_events(case_id=case_id, limit=5000)
        chain_ok, total_entries, chain_msg = self.verify_chain()
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        total_cost = round(sum(e.compute_cost_eur for e in events), 4)
        profiles_used = sorted({e.active_profile for e in events})
        evidence_files = sorted({e.evidence_filename for e in events if e.evidence_filename})
        examiner = events[0].examiner if events else "Unknown"

        md_lines = [
            f"# Forensic Chain-of-Custody & Processing Integrity Report",
            "",
            f"- **Case ID:** `{case_id}`",
            f"- **Examiner:** {examiner}",
            f"- **Generated (UTC):** `{generated_at}`",
            f"- **Active Profile(s):** {', '.join(f'`{p}`' for p in profiles_used) or '`N/A`'}",
            f"- **Evidence Container(s):** {', '.join(f'`{f}`' for f in evidence_files) or '`N/A`'}",
            f"- **Total Estimated Compute Cost:** `{total_cost:.4f} EUR`",
            f"- **Ledger Integrity Verification:** `{'VERIFIED' if chain_ok else 'FAILED'}` ({chain_msg}, {total_entries} ledger rows)",
            "",
            "## Chronological Audit Trail",
            "",
            "| # | Timestamp (UTC) | Event | Profile | Evidence | Local SHA-256 | Remote SHA-256 | Worker | Pause/Resume | Exit | Cost (EUR) | Entry Hash (prefix) |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]

        for ev in events:
            md_lines.append(
                "| {id} | `{ts}` | `{ev_type}` | `{prof}` | `{fname}` | `{lsha}` | `{rsha}` | `{worker}` | `{pr}` | `{code}` | `{cost:.4f}` | `{ehash}` |".format(
                    id=ev.id,
                    ts=ev.timestamp_utc,
                    ev_type=ev.event_type,
                    prof=ev.active_profile,
                    fname=ev.evidence_filename or "-",
                    lsha=(ev.local_sha256[:16] + "…") if ev.local_sha256 else "-",
                    rsha=(ev.remote_sha256[:16] + "…") if ev.remote_sha256 else "-",
                    worker=ev.worker_instance_id or "-",
                    pr=ev.pause_resume_event or "-",
                    code="-" if ev.exit_code is None else ev.exit_code,
                    cost=ev.compute_cost_eur,
                    ehash=ev.entry_hash[:16],
                )
            )

        md_lines.extend(["", "## Full Cryptographic Hash & CLI Details", ""])
        for ev in events:
            md_lines.append(f"### Entry #{ev.id} — `{ev.event_type}` ({ev.timestamp_utc})")
            if ev.local_sha256:
                md_lines.append(f"- **Local SHA-256:** `{ev.local_sha256}`")
            if ev.local_md5:
                md_lines.append(f"- **Local MD5:** `{ev.local_md5}`")
            if ev.remote_sha256:
                match_str = "MATCH" if ev.remote_sha256 == ev.local_sha256 else "CHECK"
                md_lines.append(f"- **Remote SHA-256:** `{ev.remote_sha256}` (`{match_str}`)")
            if ev.axiom_cli_flags:
                md_lines.append(f"- **AxiomProcess CLI:** `{ev.axiom_cli_flags}`")
            if ev.pause_resume_event:
                md_lines.append(f"- **Quota/Pause-Resume Event:** `{ev.pause_resume_event}`")
            md_lines.append(f"- **Entry SHA-256 Chain Hash:** `{ev.entry_hash}`")
            md_lines.append("")

        md_path = self.reports_dir / f"CoC_Report_{case_id}.md"
        md_path.write_text("\n".join(md_lines), encoding="utf-8")

        # Court-ready standalone HTML report
        rows_html = []
        for ev in events:
            rows_html.append(
                "<tr>"
                f"<td>{ev.id}</td>"
                f"<td><code>{html.escape(ev.timestamp_utc)}</code></td>"
                f"<td><strong>{html.escape(ev.event_type)}</strong></td>"
                f"<td>{html.escape(ev.active_profile)}</td>"
                f"<td>{html.escape(ev.evidence_filename or '-')}</td>"
                f"<td><code>{html.escape(ev.local_sha256[:20] + '…' if ev.local_sha256 else '-')}</code></td>"
                f"<td><code>{html.escape(ev.remote_sha256[:20] + '…' if ev.remote_sha256 else '-')}</code></td>"
                f"<td>{html.escape(ev.worker_instance_id or '-')}</td>"
                f"<td>{html.escape(ev.pause_resume_event or '-')}</td>"
                f"<td>{'-' if ev.exit_code is None else ev.exit_code}</td>"
                f"<td>{ev.compute_cost_eur:.4f}</td>"
                f"<td><code>{html.escape(ev.entry_hash[:16])}</code></td>"
                "</tr>"
            )

        badge_cls = "ok" if chain_ok else "fail"
        html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Chain-of-Custody Report — {html.escape(case_id)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 2rem; color: #0f172a; background: #f8fafc; }}
  h1 {{ margin-bottom: 0.25rem; }}
  .meta {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 1rem 1.25rem; margin: 1rem 0 1.5rem; display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.75rem; }}
  .badge {{ display: inline-block; padding: 0.2rem 0.6rem; border-radius: 999px; font-weight: 600; font-size: 0.85rem; }}
  .badge.ok {{ background: #dcfce7; color: #166534; }}
  .badge.fail {{ background: #fee2e2; color: #991b1b; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; font-size: 0.85rem; border: 1px solid #cbd5e1; }}
  th, td {{ padding: 0.55rem 0.6rem; border-bottom: 1px solid #e2e8f0; text-align: left; vertical-align: top; }}
  th {{ background: #1e293b; color: #f8fafc; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; }}
</style>
</head>
<body>
  <h1>Forensic Chain-of-Custody &amp; Processing Integrity Report</h1>
  <p>Magnet AXIOM 10 Hybrid Orchestration Suite — Generated UTC: <code>{html.escape(generated_at)}</code></p>
  <div class="meta">
    <div><strong>Case ID:</strong><br/><code>{html.escape(case_id)}</code></div>
    <div><strong>Examiner:</strong><br/>{html.escape(examiner)}</div>
    <div><strong>Profile(s):</strong><br/>{html.escape(', '.join(profiles_used) or 'N/A')}</div>
    <div><strong>Total Compute Cost:</strong><br/>{total_cost:.4f} EUR</div>
    <div><strong>Hash Chain Status:</strong><br/><span class="badge {badge_cls}">{'VERIFIED' if chain_ok else 'FAILED'}</span></div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th><th>Timestamp (UTC)</th><th>Event</th><th>Profile</th><th>Evidence</th>
        <th>Local SHA-256</th><th>Remote SHA-256</th><th>Worker</th><th>Pause/Resume</th>
        <th>Exit</th><th>Cost (EUR)</th><th>Chain Hash</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>
</body>
</html>
"""
        html_path = self.reports_dir / f"CoC_Report_{case_id}.html"
        html_path.write_text(html_doc, encoding="utf-8")

        return {"markdown": md_path, "html": html_path}
