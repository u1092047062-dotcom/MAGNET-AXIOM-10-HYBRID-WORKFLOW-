"""Core configuration and environment management for the AXIOM 10 Hybrid Suite."""

from __future__ import annotations

import json
import os
import re
from enum import Enum
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ExecutionMode(str, Enum):
    DRY_RUN = "DRY_RUN"
    LIVE = "LIVE"


class DeploymentProfile(str, Enum):
    FREE_OSS = "FREE_OSS"
    BUDGET_FINOPS = "BUDGET_FINOPS"
    PRO_ENTERPRISE = "PRO_ENTERPRISE"
    CUSTOM_FLEX = "CUSTOM_FLEX"


class StorageBackend(str, Enum):
    LOCAL_MINIO = "local_minio"
    CLOUDFLARE_R2 = "cloudflare_r2"
    BACKBLAZE_B2 = "backblaze_b2"
    AWS_S3 = "aws_s3"
    AZURE_BLOB = "azure_blob"


class ComputeBackend(str, Enum):
    LAN_WOL_NODE = "lan_wol_node"
    AWS_SPOT = "aws_spot"
    AWS_ONDEMAND = "aws_ondemand"
    AZURE_SPOT = "azure_spot"
    AZURE_ONDEMAND = "azure_ondemand"
    HETZNER_DEDICATED = "hetzner_dedicated"


class VmSizeTier(str, Enum):
    TRIAGE_SMALL = "triage_small"
    STANDARD_MEDIUM = "standard_medium"
    HEAVY_PRO = "heavy_pro"


class TunnelBackend(str, Enum):
    WIREGUARD_NATIVE = "wireguard_native"
    TAILSCALE = "tailscale"
    SSH_TUNNEL = "ssh_tunnel"


class ExamineMode(str, Enum):
    REMOTE_RDP_STREAM = "remote_rdp_stream"
    LOCAL_MFDB_PULL = "local_mfdb_pull"


class LicenseMode(str, Enum):
    CLOUD_LICENSE_SERVER = "cloud_license_server"
    USB_OVER_IP_DONGLE = "usb_over_ip_dongle"


class ProcessingProfile(str, Enum):
    TRIAGE_FAST = "TRIAGE_FAST"
    DEEP_FULL = "DEEP_FULL"


class CustomFlexOverrides(BaseModel):
    storage_backend: StorageBackend = StorageBackend.CLOUDFLARE_R2
    compute_backend: ComputeBackend = ComputeBackend.HETZNER_DEDICATED
    vm_size_tier: VmSizeTier = VmSizeTier.STANDARD_MEDIUM
    tunnel_backend: TunnelBackend = TunnelBackend.WIREGUARD_NATIVE
    examine_mode: ExamineMode = ExamineMode.REMOTE_RDP_STREAM
    license_mode: LicenseMode = LicenseMode.CLOUD_LICENSE_SERVER


class AppSettings(BaseModel):
    # General / Repository
    project_root: Path = Field(default=PROJECT_ROOT)
    execution_mode: ExecutionMode = ExecutionMode.DRY_RUN
    deployment_profile: DeploymentProfile = DeploymentProfile.FREE_OSS
    examiner_name: str = "Forensic Examiner"
    github_repo_url: str = (
        "https://github.com/u1092047062-dotcom/MAGNET-AXIOM-10-HYBRID-WORKFLOW-.git"
    )
    github_deploy_token: str = ""

    # Web Dashboard
    dashboard_host: str = "127.0.0.1"
    dashboard_port: int = 8740

    # Local Paths (Terra 1776P)
    staging_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "staging_evidence")
    runtime_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "runtime_state")
    mock_storage_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "mock_cloud_storage")
    mock_worker_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "mock_worker_cases")
    reports_dir: Path = Field(default_factory=lambda: PROJECT_ROOT / "reports_output")
    local_examine_output_dir: Path = Field(
        default_factory=lambda: PROJECT_ROOT / "runtime_state" / "local_examine_cases"
    )
    axiom_examine_exe: str = r"C:\Program Files\Magnet Forensics\Magnet AXIOM\AXIOM Examine\AxiomExamine.exe"

    # Transfer & Hashing Controls
    hash_chunk_size_bytes: int = 4 * 1024 * 1024  # 4 MB bounded buffer for 16 GB RAM node
    max_upload_mbps: int = 250
    upload_concurrency: int = 4

    # Quota Guard & FinOps Controls
    max_session_minutes: float = 120.0
    daily_quota_minutes: float = 360.0
    budget_cap_eur: float = 25.0
    quota_warning_threshold_pct: float = 85.0
    quota_pre_limit_minutes: float = 15.0
    idle_shutdown_minutes: float = 10.0

    # Custom Flex Component Overrides
    custom_flex: CustomFlexOverrides = Field(default_factory=CustomFlexOverrides)

    # Tier 1: FREE_OSS Settings
    free_oss_minio_endpoint: str = "http://127.0.0.1:9000"
    free_oss_minio_bucket: str = "axiom-forensic-evidence"
    free_oss_minio_access_key: str = ""
    free_oss_minio_secret_key: str = ""
    free_oss_wol_mac: str = "00:11:22:33:44:55"
    free_oss_wol_broadcast: str = "192.168.1.255"
    free_oss_worker_mesh_ip: str = "10.66.0.10"

    # Tier 2: BUDGET_FINOPS Settings
    budget_r2_endpoint: str = ""
    budget_r2_bucket: str = "axiom-budget-cases"
    budget_b2_bucket: str = "axiom-budget-b2"
    budget_aws_region: str = "eu-central-1"
    budget_aws_spot_instance_type: str = "r6i.2xlarge"
    budget_azure_region: str = "germanywestcentral"
    budget_azure_spot_vm_size: str = "Standard_E8ds_v5"
    budget_worker_mesh_ip: str = "10.66.0.20"

    # Tier 3: PRO_ENTERPRISE Settings
    pro_aws_region: str = "eu-central-1"
    pro_aws_ondemand_instance_type: str = "r6i.8xlarge"
    pro_aws_s3_worm_bucket: str = "axiom-pro-worm-evidence"
    pro_azure_immutable_container: str = "axiom-pro-immutable"
    pro_tailscale_worker_ip: str = "100.64.10.30"

    # Tier 4: CUSTOM_FLEX & Licensing / Mesh
    hetzner_worker_ip: str = "10.66.0.40"
    wireguard_interface: str = "wg-axiom0"
    tailscale_hostname: str = "axiom-worker-01"
    magnet_cls_server_url: str = ""
    usb_over_ip_tool: str = "virtualhere"
    usb_over_ip_port: int = 7575

    def ensure_directories(self) -> None:
        for path in (
            self.staging_dir,
            self.runtime_dir,
            self.mock_storage_dir,
            self.mock_worker_dir,
            self.reports_dir,
            self.local_examine_output_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def _resolve_path(raw: Optional[str], default: Path, base: Path) -> Path:
    if not raw:
        return default
    candidate = Path(raw)
    return candidate if candidate.is_absolute() else (base / candidate).resolve()


def load_settings(project_root: Optional[Path] = None, env_file: Optional[Path] = None) -> AppSettings:
    root = (project_root or PROJECT_ROOT).resolve()
    target_env = env_file or (root / ".env")
    if target_env.exists():
        load_dotenv(target_env, override=False)

    def _env(key: str, default: str = "") -> str:
        return os.environ.get(key, default)

    def _float(key: str, default: float) -> float:
        raw = os.environ.get(key)
        try:
            return float(raw) if raw not in (None, "") else default
        except ValueError:
            return default

    def _int(key: str, default: int) -> int:
        raw = os.environ.get(key)
        try:
            return int(raw) if raw not in (None, "") else default
        except ValueError:
            return default

    # Check persisted active profile override in runtime_state if present
    runtime_dir = _resolve_path(_env("RUNTIME_DIR"), root / "runtime_state", root)
    persisted_profile_file = runtime_dir / "active_profile.json"
    persisted_data: dict = {}
    if persisted_profile_file.exists():
        try:
            persisted_data = json.loads(persisted_profile_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            persisted_data = {}

    profile_str = persisted_data.get("deployment_profile") or _env("DEPLOYMENT_PROFILE", "FREE_OSS")
    try:
        deployment_profile = DeploymentProfile(profile_str)
    except ValueError:
        deployment_profile = DeploymentProfile.FREE_OSS

    mode_str = _env("EXECUTION_MODE", "DRY_RUN")
    try:
        execution_mode = ExecutionMode(mode_str)
    except ValueError:
        execution_mode = ExecutionMode.DRY_RUN

    custom_raw = persisted_data.get("custom_flex", {})
    custom_flex = CustomFlexOverrides(
        storage_backend=StorageBackend(
            custom_raw.get("storage_backend") or _env("STORAGE_BACKEND", "cloudflare_r2")
        ),
        compute_backend=ComputeBackend(
            custom_raw.get("compute_backend") or _env("COMPUTE_BACKEND", "hetzner_dedicated")
        ),
        vm_size_tier=VmSizeTier(
            custom_raw.get("vm_size_tier") or _env("VM_SIZE_TIER", "standard_medium")
        ),
        tunnel_backend=TunnelBackend(
            custom_raw.get("tunnel_backend") or _env("TUNNEL_BACKEND", "wireguard_native")
        ),
        examine_mode=ExamineMode(
            custom_raw.get("examine_mode") or _env("EXAMINE_MODE", "remote_rdp_stream")
        ),
        license_mode=LicenseMode(
            custom_raw.get("license_mode") or _env("LICENSE_MODE", "cloud_license_server")
        ),
    )

    settings = AppSettings(
        project_root=root,
        execution_mode=execution_mode,
        deployment_profile=deployment_profile,
        examiner_name=_env("EXAMINER_NAME", "Forensic Examiner"),
        github_repo_url=_env(
            "GITHUB_REPO_URL",
            "https://github.com/u1092047062-dotcom/MAGNET-AXIOM-10-HYBRID-WORKFLOW-.git",
        ),
        github_deploy_token=_env("GITHUB_DEPLOY_TOKEN", ""),
        dashboard_host=_env("DASHBOARD_HOST", "127.0.0.1"),
        dashboard_port=_int("DASHBOARD_PORT", 8740),
        staging_dir=_resolve_path(_env("STAGING_DIR"), root / "staging_evidence", root),
        runtime_dir=runtime_dir,
        mock_storage_dir=_resolve_path(_env("MOCK_STORAGE_DIR"), root / "mock_cloud_storage", root),
        mock_worker_dir=_resolve_path(_env("MOCK_WORKER_DIR"), root / "mock_worker_cases", root),
        reports_dir=_resolve_path(_env("REPORTS_DIR"), root / "reports_output", root),
        local_examine_output_dir=_resolve_path(
            _env("LOCAL_EXAMINE_OUTPUT_DIR"), runtime_dir / "local_examine_cases", root
        ),
        axiom_examine_exe=_env(
            "AXIOM_EXAMINE_EXE",
            r"C:\Program Files\Magnet Forensics\Magnet AXIOM\AXIOM Examine\AxiomExamine.exe",
        ),
        hash_chunk_size_bytes=_int("HASH_CHUNK_SIZE_BYTES", 4 * 1024 * 1024),
        max_upload_mbps=_int("MAX_UPLOAD_MBPS", 250),
        upload_concurrency=_int("UPLOAD_CONCURRENCY", 4),
        max_session_minutes=_float("MAX_SESSION_MINUTES", 120.0),
        daily_quota_minutes=_float("DAILY_QUOTA_MINUTES", 360.0),
        budget_cap_eur=_float("BUDGET_CAP_EUR", 25.0),
        quota_warning_threshold_pct=_float("QUOTA_WARNING_THRESHOLD_PCT", 85.0),
        quota_pre_limit_minutes=_float("QUOTA_PRE_LIMIT_MINUTES", 15.0),
        idle_shutdown_minutes=_float("IDLE_SHUTDOWN_MINUTES", 10.0),
        custom_flex=custom_flex,
        free_oss_minio_endpoint=_env("FREE_OSS_MINIO_ENDPOINT", "http://127.0.0.1:9000"),
        free_oss_minio_bucket=_env("FREE_OSS_MINIO_BUCKET", "axiom-forensic-evidence"),
        free_oss_minio_access_key=_env("FREE_OSS_MINIO_ACCESS_KEY", ""),
        free_oss_minio_secret_key=_env("FREE_OSS_MINIO_SECRET_KEY", ""),
        free_oss_wol_mac=_env("FREE_OSS_WOL_MAC", "00:11:22:33:44:55"),
        free_oss_wol_broadcast=_env("FREE_OSS_WOL_BROADCAST", "192.168.1.255"),
        free_oss_worker_mesh_ip=_env("FREE_OSS_WORKER_MESH_IP", "10.66.0.10"),
        budget_r2_endpoint=_env("BUDGET_R2_ENDPOINT", ""),
        budget_r2_bucket=_env("BUDGET_R2_BUCKET", "axiom-budget-cases"),
        budget_b2_bucket=_env("BUDGET_B2_BUCKET", "axiom-budget-b2"),
        budget_aws_region=_env("BUDGET_AWS_REGION", "eu-central-1"),
        budget_aws_spot_instance_type=_env("BUDGET_AWS_SPOT_INSTANCE_TYPE", "r6i.2xlarge"),
        budget_azure_region=_env("BUDGET_AZURE_REGION", "germanywestcentral"),
        budget_azure_spot_vm_size=_env("BUDGET_AZURE_SPOT_VM_SIZE", "Standard_E8ds_v5"),
        budget_worker_mesh_ip=_env("BUDGET_WORKER_MESH_IP", "10.66.0.20"),
        pro_aws_region=_env("PRO_AWS_REGION", "eu-central-1"),
        pro_aws_ondemand_instance_type=_env("PRO_AWS_ONDEMAND_INSTANCE_TYPE", "r6i.8xlarge"),
        pro_aws_s3_worm_bucket=_env("PRO_AWS_S3_WORM_BUCKET", "axiom-pro-worm-evidence"),
        pro_azure_immutable_container=_env("PRO_AZURE_IMMUTABLE_CONTAINER", "axiom-pro-immutable"),
        pro_tailscale_worker_ip=_env("PRO_TAILSCALE_WORKER_IP", "100.64.10.30"),
        hetzner_worker_ip=_env("HETZNER_WORKER_IP", "10.66.0.40"),
        wireguard_interface=_env("WIREGUARD_INTERFACE", "wg-axiom0"),
        tailscale_hostname=_env("TAILSCALE_HOSTNAME", "axiom-worker-01"),
        magnet_cls_server_url=_env("MAGNET_CLS_SERVER_URL", ""),
        usb_over_ip_tool=_env("USB_OVER_IP_TOOL", "virtualhere"),
        usb_over_ip_port=_int("USB_OVER_IP_PORT", 7575),
    )
    settings.ensure_directories()
    return settings


def persist_env_updates(env_path: Path, updates: dict[str, str]) -> None:
    """Safely update specific keys in .env while preserving all comments and pre-configured profile sections."""
    if not env_path.exists():
        lines = [f"{k}={v}\n" for k, v in updates.items()]
        env_path.write_text("".join(lines), encoding="utf-8")
        return

    content = env_path.read_text(encoding="utf-8")
    for key, value in updates.items():
        pattern = re.compile(rf"^{re.escape(key)}=.*$", flags=re.MULTILINE)
        replacement = f"{key}={value}"
        if pattern.search(content):
            content = pattern.sub(replacement, content, count=1)
        else:
            if content and not content.endswith("\n"):
                content += "\n"
            content += f"{replacement}\n"
    env_path.write_text(content, encoding="utf-8")
