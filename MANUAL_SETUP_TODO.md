# MANUAL_SETUP_TODO.md — Deferred External Registrations, Keys & Licensing

The entire **Magnet AXIOM 10 Hybrid Forensic Orchestration Suite** is built, pre-configured for all 4 deployment tiers (`FREE_OSS`, `BUDGET_FINOPS`, `PRO_ENTERPRISE`, `CUSTOM_FLEX`), and verified locally in `EXECUTION_MODE=DRY_RUN`.

Complete **only** the section(s) matching the profile(s) you plan to run in `LIVE` mode. All configuration slots are already pre-wired in `.env` (copied from `.env.example`) so switching profiles takes one click in the Web Dashboard (`http://127.0.0.1:8740`) or CLI.

---

## 1. GitHub Repository & Worker Deploy Token
- [ ] **Verify/Push Remote Branch:** If `git push -u origin main` did not already succeed automatically from this environment, authenticate GitHub (Git Credential Manager, SSH key, or PAT) on your Terra 1776P and run:
  ```bash
  git push -u origin main
  ```
- [ ] **(Optional) Worker Read-Only Deploy Token:** If you want remote Windows workers to pull `/cloud-worker` directly via `bootstrap_worker.ps1`, create a **fine-grained GitHub Personal Access Token** scoped *read-only* (`Contents: Read`) to `u1092047062-dotcom/MAGNET-AXIOM-10-HYBRID-WORKFLOW-` and paste it into `.env`:
  - `GITHUB_DEPLOY_TOKEN=<your_readonly_token>`

---

## 2. FREE_OSS Setup (0,00 EUR Recurring Cloud Cost)
- [ ] **Self-Hosted MinIO Object Storage:**
  1. Set strong credentials in `.env`:
     - `FREE_OSS_MINIO_ACCESS_KEY=<your_admin_user>`
     - `FREE_OSS_MINIO_SECRET_KEY=<your_32char_password>`
  2. Start MinIO locally (bound strictly to `127.0.0.1` / WireGuard interface):
     ```bash
     docker compose -f infra-iac/free-oss-minio-wol/docker-compose.yml up -d
     ```
  3. Create bucket `axiom-forensic-evidence` and configure an `rclone` remote named `minio`.
- [ ] **Secondary High-RAM Workstation (Wake-on-LAN) OR Free Cloud Tier:**
  1. Enable **Wake-on-LAN** in BIOS/UEFI & Windows NIC settings on your secondary high-RAM workstation.
  2. Set its MAC address, broadcast IP, and WireGuard IP in `.env`:
     - `FREE_OSS_WOL_MAC=<XX:XX:XX:XX:XX:XX>`
     - `FREE_OSS_WOL_BROADCAST=<192.168.x.255>`
     - `FREE_OSS_WORKER_MESH_IP=<10.66.0.10>`
- [ ] **Native WireGuard Tunnel:** Generate local/worker WireGuard keypairs, place `wg-axiom0.conf` in `C:\WireGuard\` (never commit to Git), and verify ping to `FREE_OSS_WORKER_MESH_IP`.

---

## 3. BUDGET_FINOPS Setup (Zero-Egress R2/B2 + Spot VMs)
- [ ] **Zero-Egress Object Storage (Cloudflare R2 or Backblaze B2):**
  1. Create a private bucket (`axiom-budget-cases` on Cloudflare R2 or `axiom-budget-b2` on Backblaze B2) and generate scoped S3 API credentials.
  2. Populate in `.env`:
     - `BUDGET_R2_ENDPOINT`, `BUDGET_R2_ACCESS_KEY_ID`, `BUDGET_R2_SECRET_ACCESS_KEY` *(or `BUDGET_B2_KEY_ID`, `BUDGET_B2_APP_KEY`)*
  3. Configure `rclone` remote `r2` (or `b2`).
- [ ] **Cloud Spot Compute (AWS EC2 Spot or Azure Spot):**
  1. Create a least-privilege IAM user/role (AWS) or Service Principal (Azure) and populate credentials in `.env`.
  2. Set `windows_axiom_ami_id` and `wireguard_allowed_cidr` in `infra-iac/budget-spot-r2/main.tf` (via `terraform.tfvars`, gitignored).
  3. Deploy via OpenTofu:
     ```bash
     tofu -chdir=infra-iac/budget-spot-r2 init
     tofu -chdir=infra-iac/budget-spot-r2 apply
     ```

---

## 4. PRO_ENTERPRISE Setup (32 vCPU / 256 GB + WORM Object Lock + Tailscale)
- [ ] **AWS / Azure Production Credentials:** Populate `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (or Azure SP variables) in `.env`.
- [ ] **Immutable WORM Forensic Storage:**
  1. Set a globally unique `worm_bucket_name` and retention policy in `infra-iac/pro-enterprise-worm/main.tf`.
  2. Deploy via OpenTofu:
     ```bash
     tofu -chdir=infra-iac/pro-enterprise-worm init
     tofu -chdir=infra-iac/pro-enterprise-worm apply
     ```
- [ ] **Zero-Trust Tailscale Mesh:**
  1. Create an ephemeral/tagged auth key in the Tailscale Admin Console and set `TAILSCALE_AUTH_KEY` + `PRO_TAILSCALE_WORKER_IP` in `.env`.
  2. Verify zero public inbound RDP ports (`3389`) exist in your cloud security group.

---

## 5. CUSTOM_FLEX Setup (Mix-and-Match Matrix)
- [ ] If using **Hetzner Dedicated / Cloud**, add `HETZNER_API_TOKEN` and `HETZNER_WORKER_IP` in `.env`.
- [ ] Open `http://127.0.0.1:8740`, click **`CUSTOM_FLEX`**, choose any combination across the 6 dropdowns (`Storage`, `Compute`, `VM Tier`, `Tunnel`, `Examine Mode`, `License Mode`), and click **Apply**.

---

## 6. Magnet AXIOM 10 Licensing & Switching to LIVE Mode
- [ ] **Worker Golden Image:** Install **Magnet AXIOM 10** (`AXIOM Process` + `AXIOM Examine`), Python 3.12, PowerShell 7, and `rclone` on your Windows worker node, then run `cloud-worker/bootstrap_worker.ps1 -ExecutionMode LIVE`.
- [ ] **Option A — Magnet Cloud License Server (CLS):**
  - Enter `MAGNET_CLS_SERVER_URL` and `MAGNET_CLS_LICENSE_TOKEN` in `.env` and select `LICENSE_MODE=cloud_license_server`.
- [ ] **Option B — Physical AXIOM USB Dongle on Terra 1776P (USB-over-IP):**
  - Install VirtualHere (or USB Network Gate) Server on the Terra 1776P and Client on the worker node over WireGuard/Tailscale (`USB_OVER_IP_PORT=7575`), and select `LICENSE_MODE=usb_over_ip_dongle`.
- [ ] **Activate LIVE Mode:** Once your chosen tier's credentials and AXIOM license are in place, change a single line in `.env`:
  ```ini
  EXECUTION_MODE=LIVE
  ```
  Restart `start_hybrid_suite.bat` and verify the top-right badge switches to `EXECUTION: LIVE`.
