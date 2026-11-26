# Multi-Profile Switching Guide (All 4 Tiers Pre-Configured)

All four deployment tiers are **fully pre-configured** in `config/profiles.json` and `.env.example` / `.env` so you can switch immediately without re-engineering the workflow.

## Available Profiles

| Profile ID | Storage | Compute | VM Tier | Tunnel | Examine Mode | License | Est. Cost |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `FREE_OSS` | `local_minio` | `lan_wol_node` | `standard_medium` | `wireguard_native` | `local_mfdb_pull` | `usb_over_ip_dongle` | **0.00 EUR/h** |
| `BUDGET_FINOPS` | `cloudflare_r2` | `aws_spot` | `standard_medium` | `wireguard_native` | `local_mfdb_pull` | `cloud_license_server` | **~0.42 EUR/h** (0 EUR egress) |
| `PRO_ENTERPRISE` | `aws_s3` (WORM) | `aws_ondemand` | `heavy_pro` | `tailscale` | `remote_rdp_stream` | `cloud_license_server` | **~2.85 EUR/h** |
| `CUSTOM_FLEX` | Any (configurable) | Any (configurable) | Any (configurable) | Any (configurable) | Any (configurable) | Any (configurable) | Dynamic |

## How to Switch Profiles

### Option 1: Live in the Local Web Dashboard (`http://127.0.0.1:8740`)
1. Click any of the four profile cards at the top (`FREE_OSS`, `BUDGET_FINOPS`, `PRO_ENTERPRISE`, `CUSTOM_FLEX`).
2. When `CUSTOM_FLEX` is active, adjust any of the 6 dropdowns in the **Architecture & Provider Matrix** and click **Apply Custom Matrix**.
3. The selection updates live in memory and persists to `.env` (and `runtime_state/active_profile.json`).

### Option 2: Via CLI
```bash
python -m local_agent.cli profile list
python -m local_agent.cli profile use BUDGET_FINOPS
python -m local_agent.cli profile use CUSTOM_FLEX --storage backblaze_b2 --compute hetzner_dedicated --vm-tier heavy_pro
```

### Option 3: Edit `.env` Directly
Change a single line in `.env`:
```ini
DEPLOYMENT_PROFILE=BUDGET_FINOPS
```
All profile-specific variables (`FREE_OSS_*`, `BUDGET_*`, `PRO_*`, `CUSTOM_*`) remain stored side by side in `.env` so switching back and forth never loses your settings.
