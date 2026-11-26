"""Module 4: Examine Bridge & Zero-Trust Mesh Connectivity (WireGuard/Tailscale, Mode A RDP & Mode B Selective Pull)."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from .config import AppSettings, ExamineMode, ExecutionMode, LicenseMode, TunnelBackend
from .profiles import ResolvedProfileConfig


class ExamineLaunchPlan(BaseModel):
    case_id: str
    examine_mode: str
    tunnel_backend: str
    license_mode: str
    worker_mesh_ip: str
    public_rdp_exposed: bool = False
    tunnel_command: str
    license_hook_command: str
    launch_command: str
    local_mfdb_path: str = ""
    pulled_files: list[str] = []
    status: str = "READY"
    executed_at_utc: str = ""


class ExamineBridge:
    """Connects Terra 1776P to AXIOM Examine via Zero-Trust RemoteApp/RDP or Selective .mfdb Pull."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings

    def build_tunnel_command(self, profile: ResolvedProfileConfig) -> str:
        if profile.tunnel_backend == TunnelBackend.WIREGUARD_NATIVE:
            return f"wireguard.exe /installtunnelservice C:\\WireGuard\\{self.settings.wireguard_interface}.conf"
        if profile.tunnel_backend == TunnelBackend.TAILSCALE:
            return f"tailscale up --accept-routes --hostname terra-1776p-edge && tailscale ping {profile.worker_mesh_ip}"
        return (
            f"ssh -N -L 13389:127.0.0.1:3389 axiom-admin@{profile.worker_mesh_ip} "
            "-o StrictHostKeyChecking=accept-new"
        )

    def build_license_hook_command(self, profile: ResolvedProfileConfig) -> str:
        if profile.license_mode == LicenseMode.USB_OVER_IP_DONGLE:
            return (
                f"{self.settings.usb_over_ip_tool}-client.exe -t "
                f"\"USE,{profile.worker_mesh_ip}:{self.settings.usb_over_ip_port},AXIOM_DONGLE\""
            )
        cls_url = self.settings.magnet_cls_server_url or "https://cls.magnetforensics.example:7070"
        return f"AxiomLicenseConfig.exe --cls-url {cls_url} --verify"

    def prepare_and_launch_examine(
        self,
        case_id: str,
        profile: ResolvedProfileConfig,
        case_db_path: Optional[str] = None,
    ) -> ExamineLaunchPlan:
        tunnel_cmd = self.build_tunnel_command(profile)
        license_cmd = self.build_license_hook_command(profile)
        now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if profile.examine_mode == ExamineMode.REMOTE_RDP_STREAM:
            # Mode A: RemoteApp / Low-latency RDP strictly over zero-trust mesh IP (never public 0.0.0.0/0)
            rdp_file = self.settings.runtime_dir / f"AXIOM_Examine_{case_id}.rdp"
            rdp_content = "\n".join(
                [
                    f"full address:s:{profile.worker_mesh_ip}:3389",
                    "prompt for credentials:i:1",
                    "remoteapplicationmode:i:1",
                    "remoteapplicationprogram:s:||AxiomExamine",
                    f'remoteapplicationcmdline:s:"E:\\AXIOM_Cases\\{case_id}\\{case_id}.mfdb"',
                    "compression:i:1",
                    "authentication level:i:2",
                    "enablecredsspsupport:i:1",
                ]
            )
            rdp_file.write_text(rdp_content, encoding="utf-8")
            launch_cmd = f'mstsc.exe "{rdp_file}"'
            return ExamineLaunchPlan(
                case_id=case_id,
                examine_mode=profile.examine_mode.value,
                tunnel_backend=profile.tunnel_backend.value,
                license_mode=profile.license_mode.value,
                worker_mesh_ip=profile.worker_mesh_ip,
                public_rdp_exposed=False,
                tunnel_command=tunnel_cmd,
                license_hook_command=license_cmd,
                launch_command=launch_cmd,
                local_mfdb_path=case_db_path or "",
                status="REMOTE_RDP_READY" if self.settings.execution_mode == ExecutionMode.DRY_RUN else "LAUNCHED",
                executed_at_utc=now_utc,
            )

        # Mode B: Selective Case Pull (sync ONLY .mfdb, logs, exports — exclude raw evidence images!)
        local_case_dir = self.settings.local_examine_output_dir / case_id
        local_case_dir.mkdir(parents=True, exist_ok=True)

        pulled_files: list[str] = []
        local_mfdb = local_case_dir / f"{case_id}.mfdb"

        if self.settings.execution_mode == ExecutionMode.DRY_RUN:
            src_processed = (
                self.settings.mock_storage_dir
                / profile.storage_backend.value
                / profile.target_bucket
                / "cases"
                / case_id
                / "processed"
            )
            if src_processed.exists():
                for item in sorted(src_processed.iterdir()):
                    if item.is_file() and item.suffix.lower() not in {".e01", ".aff4", ".dd", ".raw", ".img"}:
                        shutil.copy2(item, local_case_dir / item.name)
                        pulled_files.append(item.name)
            elif case_db_path and Path(case_db_path).exists():
                src = Path(case_db_path)
                shutil.copy2(src, local_case_dir / src.name)
                pulled_files.append(src.name)

        rclone_pull_cmd = (
            f"rclone sync {profile.storage_backend.value}:{profile.target_bucket}/cases/{case_id}/processed "
            f'"{local_case_dir}" --exclude "*.E01" --exclude "*.AFF4" --exclude "*.dd" --exclude "*.raw" '
            f'&& "{self.settings.axiom_examine_exe}" "{local_mfdb}"'
        )
        return ExamineLaunchPlan(
            case_id=case_id,
            examine_mode=profile.examine_mode.value,
            tunnel_backend=profile.tunnel_backend.value,
            license_mode=profile.license_mode.value,
            worker_mesh_ip=profile.worker_mesh_ip,
            public_rdp_exposed=False,
            tunnel_command=tunnel_cmd,
            license_hook_command=license_cmd,
            launch_command=rclone_pull_cmd,
            local_mfdb_path=str(local_mfdb.resolve()),
            pulled_files=pulled_files,
            status="LOCAL_MFDB_PULLED" if pulled_files else "PULL_COMMAND_READY",
            executed_at_utc=now_utc,
        )
