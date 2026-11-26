"""Multi-profile adapter matrix supporting instant switching across all 4 deployment tiers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from .config import (
    AppSettings,
    ComputeBackend,
    CustomFlexOverrides,
    DeploymentProfile,
    ExamineMode,
    LicenseMode,
    StorageBackend,
    TunnelBackend,
    VmSizeTier,
    persist_env_updates,
)


class ResolvedProfileConfig(BaseModel):
    profile_id: DeploymentProfile
    display_name: str
    short_label: str
    description: str
    storage_backend: StorageBackend
    compute_backend: ComputeBackend
    vm_size_tier: VmSizeTier
    tunnel_backend: TunnelBackend
    examine_mode: ExamineMode
    license_mode: LicenseMode
    estimated_hourly_cost_eur: float
    estimated_egress_per_gb_eur: float
    supports_spot_eviction: bool
    immutable_worm_enabled: bool
    iac_path: str
    worker_mesh_ip: str
    target_bucket: str
    vcpu: int
    ram_gb: int


class ProfileManager:
    """Loads pre-configured 4-tier profiles and manages live switching + CUSTOM_FLEX matrix."""

    def __init__(self, settings: AppSettings, profiles_path: Optional[Path] = None) -> None:
        self.settings = settings
        self.profiles_path = profiles_path or (settings.project_root / "config" / "profiles.json")
        self._raw_config = self._load_profiles_file()

    def _load_profiles_file(self) -> dict[str, Any]:
        if not self.profiles_path.exists():
            raise FileNotFoundError(f"Profile catalog missing at {self.profiles_path}")
        return json.loads(self.profiles_path.read_text(encoding="utf-8"))

    @property
    def active_profile_id(self) -> DeploymentProfile:
        return self.settings.deployment_profile

    @property
    def component_catalog(self) -> dict[str, list[dict[str, Any]]]:
        return self._raw_config.get("component_catalog", {})

    def list_profiles(self) -> list[ResolvedProfileConfig]:
        return [self.resolve_profile(DeploymentProfile(pid)) for pid in DeploymentProfile]

    def get_active_profile(self) -> ResolvedProfileConfig:
        return self.resolve_profile(self.settings.deployment_profile)

    def resolve_profile(
        self,
        profile_id: DeploymentProfile,
        custom_overrides: Optional[CustomFlexOverrides] = None,
    ) -> ResolvedProfileConfig:
        spec = self._raw_config["profiles"][profile_id.value]
        catalog = self.component_catalog

        if profile_id == DeploymentProfile.CUSTOM_FLEX:
            ov = custom_overrides or self.settings.custom_flex
            storage = ov.storage_backend
            compute = ov.compute_backend
            vm_tier = ov.vm_size_tier
            tunnel = ov.tunnel_backend
            examine = ov.examine_mode
            lic = ov.license_mode
        else:
            storage = StorageBackend(spec["storage_backend"])
            compute = ComputeBackend(spec["compute_backend"])
            vm_tier = VmSizeTier(spec["vm_size_tier"])
            tunnel = TunnelBackend(spec["tunnel_backend"])
            examine = ExamineMode(spec["examine_mode"])
            lic = LicenseMode(spec["license_mode"])

        tier_meta = next(
            (t for t in catalog.get("vm_size_tier", []) if t["id"] == vm_tier.value),
            {"vcpu": 16, "ram_gb": 64, "base_hourly_eur": 1.38},
        )
        compute_meta = next(
            (c for c in catalog.get("compute_backend", []) if c["id"] == compute.value),
            {"hourly_multiplier": 1.0, "spot": False},
        )
        storage_meta = next(
            (s for s in catalog.get("storage_backend", []) if s["id"] == storage.value),
            {"egress_eur_per_gb": 0.0, "worm": False},
        )

        if profile_id == DeploymentProfile.FREE_OSS or compute == ComputeBackend.LAN_WOL_NODE:
            hourly_cost = 0.0
        elif profile_id == DeploymentProfile.CUSTOM_FLEX:
            hourly_cost = round(
                float(tier_meta["base_hourly_eur"]) * float(compute_meta["hourly_multiplier"]), 2
            )
        else:
            hourly_cost = float(spec["estimated_hourly_cost_eur"])

        egress_cost = float(storage_meta.get("egress_eur_per_gb", 0.0))
        supports_spot = bool(compute_meta.get("spot", False))
        worm_enabled = bool(storage_meta.get("worm", False)) and (
            profile_id == DeploymentProfile.PRO_ENTERPRISE or storage in (StorageBackend.AWS_S3, StorageBackend.AZURE_BLOB)
        )

        worker_mesh_ip = self._resolve_worker_ip(profile_id, compute, tunnel)
        target_bucket = self._resolve_bucket(storage)

        return ResolvedProfileConfig(
            profile_id=profile_id,
            display_name=spec["display_name"],
            short_label=spec["short_label"],
            description=spec["description"],
            storage_backend=storage,
            compute_backend=compute,
            vm_size_tier=vm_tier,
            tunnel_backend=tunnel,
            examine_mode=examine,
            license_mode=lic,
            estimated_hourly_cost_eur=hourly_cost,
            estimated_egress_per_gb_eur=egress_cost,
            supports_spot_eviction=supports_spot,
            immutable_worm_enabled=worm_enabled,
            iac_path=spec["iac_path"],
            worker_mesh_ip=worker_mesh_ip,
            target_bucket=target_bucket,
            vcpu=int(tier_meta["vcpu"]),
            ram_gb=int(tier_meta["ram_gb"]),
        )

    def _resolve_worker_ip(
        self,
        profile_id: DeploymentProfile,
        compute: ComputeBackend,
        tunnel: TunnelBackend,
    ) -> str:
        if tunnel == TunnelBackend.TAILSCALE or profile_id == DeploymentProfile.PRO_ENTERPRISE:
            return self.settings.pro_tailscale_worker_ip
        if compute == ComputeBackend.LAN_WOL_NODE:
            return self.settings.free_oss_worker_mesh_ip
        if compute == ComputeBackend.HETZNER_DEDICATED:
            return self.settings.hetzner_worker_ip
        return self.settings.budget_worker_mesh_ip

    def _resolve_bucket(self, storage: StorageBackend) -> str:
        mapping = {
            StorageBackend.LOCAL_MINIO: self.settings.free_oss_minio_bucket,
            StorageBackend.CLOUDFLARE_R2: self.settings.budget_r2_bucket,
            StorageBackend.BACKBLAZE_B2: self.settings.budget_b2_bucket,
            StorageBackend.AWS_S3: self.settings.pro_aws_s3_worm_bucket,
            StorageBackend.AZURE_BLOB: self.settings.pro_azure_immutable_container,
        }
        return mapping[storage]

    def switch_profile(
        self,
        profile_id: DeploymentProfile,
        custom_overrides: Optional[CustomFlexOverrides] = None,
        persist_to_env: bool = True,
    ) -> ResolvedProfileConfig:
        """Switch active deployment profile immediately and persist selection."""
        self.settings.deployment_profile = profile_id
        if custom_overrides is not None:
            self.settings.custom_flex = custom_overrides

        resolved = self.get_active_profile()

        # Persist active state in runtime_state/active_profile.json
        state_file = self.settings.runtime_dir / "active_profile.json"
        state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "deployment_profile": profile_id.value,
            "custom_flex": self.settings.custom_flex.model_dump(mode="json"),
        }
        state_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        if persist_to_env:
            env_path = self.settings.project_root / ".env"
            if env_path.exists():
                updates = {
                    "DEPLOYMENT_PROFILE": profile_id.value,
                    "STORAGE_BACKEND": resolved.storage_backend.value,
                    "COMPUTE_BACKEND": resolved.compute_backend.value,
                    "VM_SIZE_TIER": resolved.vm_size_tier.value,
                    "TUNNEL_BACKEND": resolved.tunnel_backend.value,
                    "EXAMINE_MODE": resolved.examine_mode.value,
                    "LICENSE_MODE": resolved.license_mode.value,
                }
                persist_env_updates(env_path, updates)

        return resolved
