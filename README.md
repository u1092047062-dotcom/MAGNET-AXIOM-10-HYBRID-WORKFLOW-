# Local-Cloud Hybrid Forensic Orchestration Suite (Magnet AXIOM 10)

Production-ready hybrid forensic orchestration suite designed to offload 100% of compute-, RAM-, and I/O-intensive **Magnet AXIOM 10** (`AxiomProcess.exe`) workloads from a local **Wortmann Terra Mobile 1776P** (i7-8750H, 16 GB RAM) to a remote/cloud worker node, while keeping evidence acquisition, SHA-256 chain-of-custody verification, and `AXIOM Examine` case review tightly integrated locally.

## Key Capabilities

- **4 Ready-to-Switch Deployment Tiers** (pre-configured in `config/profiles.json` and `.env`, switchable live in Web UI or CLI):
  1. `FREE_OSS` — Zero recurring cost (OpenTofu, WireGuard, self-hosted MinIO, `rclone`, LAN WoL workstation / Free Tier).
  2. `BUDGET_FINOPS` — Zero-egress object storage (Cloudflare R2 / Backblaze B2) + Spot VMs (AWS/Azure) with 2-minute eviction checkpointing.
  3. `PRO_ENTERPRISE` — Dedicated 32 vCPU / 256 GB RAM VMs with NVMe scratch, WORM Object Lock / Immutable Blob, Tailscale mesh, Magnet CLS.
  4. `CUSTOM_FLEX` — Independent mix-and-match matrix for Storage, Compute, VM Tier, Tunnel, Examine Mode, and Licensing.
- **Usage-Time Quota Guard & Safe Pause/Resume:** Monitors session runtime, daily quota, budget cap, and Spot eviction notices. Triggers an early graceful pause (`85%` / `15 min` before limit), flushes SQLite/WAL buffers of `.mfdb` cleanly, writes an atomic `resume_state.json`, deallocates compute while preserving persistent storage, and enables one-click resume.
- **Forensic Chain-of-Custody Ledger (`coc-ledger`):** Append-only SQLite + JSON/Markdown audit trail and court-ready `.md`/`.html` integrity reports.
- **Local Dry-Run Simulation (`EXECUTION_MODE=DRY_RUN`):** Fully runnable and testable on any workstation with zero cloud credentials required.

## Repository Layout

```text
├── config/                    # Pre-configured multi-profile matrix (all 4 tiers ready)
├── local-agent/               # FastAPI daemon, Typer CLI, edge-ingestor, orchestrator, quota-guard, examine-bridge, coc-ledger
├── cloud-worker/              # Windows worker bootstrap, staged AxiomProcess.exe wrapper, watchdogs & hash verifier
├── infra-iac/
│   ├── free-oss-minio-wol/    # OpenTofu + Docker Compose MinIO + WoL setup
│   ├── budget-spot-r2/        # OpenTofu for AWS/Azure Spot + Cloudflare R2 / Backblaze B2
│   ├── pro-enterprise-worm/   # OpenTofu for Dedicated On-Demand + WORM Object Lock + Tailscale
│   └── custom-flex/           # Modular mix-and-match OpenTofu blueprint
├── web-dashboard/             # Lightweight local Web UI (http://127.0.0.1:8740)
├── scripts/                   # Cross-platform utility scripts
├── docs/                      # Architecture, Forensic SOP & Profile Switching guides
├── tests/                     # Automated unit & E2E Dry-Run tests (Flows A, B, C)
├── setup_and_verify.bat       # One-click Windows environment setup & self-test
├── start_hybrid_suite.bat     # One-click Windows Web Dashboard launcher
├── BUILD_STATE.md             # Phase-by-phase build & verification checkpoint log
└── MANUAL_SETUP_TODO.md       # Deferred external registrations, keys & Magnet AXIOM licensing
```

## Quick Start (Dry-Run Simulation)

- **Windows (One-Click):** Double-click `setup_and_verify.bat`, then `start_hybrid_suite.bat`.
- **CLI / Linux / Dev:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  pytest
  uvicorn local_agent.api:app --host 127.0.0.1 --port 8740
  ```
- Open **http://127.0.0.1:8740** to switch between all 4 pre-configured profiles, run simulated forensic cases, test Quota Guard Pause/Resume, and export Chain-of-Custody reports.
