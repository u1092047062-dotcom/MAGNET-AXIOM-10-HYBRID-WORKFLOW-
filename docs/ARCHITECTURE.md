# Architecture Guide — Magnet AXIOM 10 Hybrid Orchestration Suite

## 1. Design Goals & Hardware Constraints
- **Edge Workstation (Wortmann Terra Mobile 1776P):** Intel Core i7-8750H (6c/12t), 16 GB DDR4 RAM, GTX 1050 4 GB, M.2 SSD, Windows 10/11 Pro.
  - Strictly limited to physical/logical acquisition, chunked SHA-256/MD5 hashing, encrypted upload, Chain-of-Custody ledgering, and lightweight `AXIOM Examine` review.
  - Local Python/FastAPI control plane stays under **150 MB RAM**.
- **Remote / Cloud Worker (`axiom-runner`):**
  - Runs 100% of `AxiomProcess.exe` CLI processing, carving, OCR, Magnet.AI categorization, SQLite/WAL parsing, and cloud-to-cloud acquisitions (Google Workspace/Takeout/SWR, M365, iCloud, AI artifacts).
  - Separates ephemeral high-speed NVMe scratch (`D:\AXIOM_Temp`) from persistent AES-256 case storage (`E:\AXIOM_Cases`).

## 2. Module Topology
1. **`edge-ingestor` (`local-agent/local_agent/edge_ingestor.py`)**
   - Watches `STAGING_DIR` (`.\staging_evidence`) for `.E01`, `.AFF4`, `.dd`, `.zip`, `.tar` images.
   - Read-only streaming SHA-256 & MD5 using bounded 4 MB chunks.
   - Resumable, bandwidth-throttled transfer via pluggable storage backend (`local_minio`, `cloudflare_r2`, `backblaze_b2`, `aws_s3`, `azure_blob`) with deterministic local Dry-Run mock storage.
2. **`cloud-orchestrator` & `quota-guard` (`local-agent/local_agent/cloud_orchestrator.py`, `quota_guard.py`)**
   - Multi-profile provisioner supporting `FREE_OSS`, `BUDGET_FINOPS`, `PRO_ENTERPRISE`, and `CUSTOM_FLEX`.
   - Usage-Time & Budget Quota Guard monitoring `MAX_SESSION_MINUTES`, `DAILY_QUOTA_MINUTES`, `BUDGET_CAP_EUR`, and Spot Eviction signals.
   - Triggers graceful pre-limit pause (`85%` or `15 min` remaining), flushes `.mfdb` SQLite/WAL state, writes atomic `resume_state.json`, deallocates compute while retaining persistent disks, and enables one-click resume.
   - Idle Dead-Man's Switch shuts down worker after 10 minutes of idle completion.
3. **`axiom-runner` (`cloud-worker/`)**
   - Staged `AxiomProcess.exe` wrapper (`TRIAGE_FAST` and `DEEP_FULL`) with stage-boundary checkpointing and SHA-256 re-verification before launch/resume.
4. **`examine-bridge` (`local-agent/local_agent/examine_bridge.py`)**
   - Zero-trust mesh (`wireguard_native`, `tailscale`, `ssh_tunnel`) — zero public RDP/WinRM exposure.
   - Supports **Mode A (`remote_rdp_stream`)** and **Mode B (`local_mfdb_pull`)** plus optional **USB-over-IP Dongle Bridge**.
5. **`coc-ledger` (`local-agent/local_agent/coc_ledger.py`)**
   - Append-only SQLite + JSON/Markdown audit ledger with tamper-evident SHA-256 hash chaining between entries and court-ready `.md` / `.html` Chain-of-Custody report exports.
