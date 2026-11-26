"""Flow A Tests: Multi-Profile Switching across FREE_OSS, BUDGET_FINOPS, PRO_ENTERPRISE, and CUSTOM_FLEX."""

from __future__ import annotations

from pathlib import Path

from local_agent.cloud_orchestrator import build_wol_magic_packet
from local_agent.config import (
    AppSettings,
    ComputeBackend,
    CustomFlexOverrides,
    DeploymentProfile,
    ExamineMode,
    LicenseMode,
    StorageBackend,
    TunnelBackend,
    VmSizeTier,
)
from local_agent.pipeline import HybridForensicPipeline


def _make_isolated_pipeline(tmp_path: Path) -> HybridForensicPipeline:
    settings = AppSettings(
        staging_dir=tmp_path / "staging",
        runtime_dir=tmp_path / "runtime",
        mock_storage_dir=tmp_path / "mock_storage",
        mock_worker_dir=tmp_path / "mock_worker",
        reports_dir=tmp_path / "reports",
        local_examine_output_dir=tmp_path / "local_examine",
    )
    settings.ensure_directories()
    return HybridForensicPipeline(settings=settings)


def test_flow_a_all_four_profiles_switch_seamlessly(tmp_path: Path) -> None:
    pipe = _make_isolated_pipeline(tmp_path)

    # 1. FREE_OSS (0.00 EUR recurring cost)
    p1 = pipe.switch_profile(DeploymentProfile.FREE_OSS, persist_to_env=False)
    assert p1.profile_id == DeploymentProfile.FREE_OSS
    assert p1.storage_backend == StorageBackend.LOCAL_MINIO
    assert p1.compute_backend == ComputeBackend.LAN_WOL_NODE
    assert p1.tunnel_backend == TunnelBackend.WIREGUARD_NATIVE
    assert p1.estimated_hourly_cost_eur == 0.0
    assert p1.estimated_egress_per_gb_eur == 0.0

    # 2. BUDGET_FINOPS (Zero-Egress R2 + Spot VM)
    p2 = pipe.switch_profile(DeploymentProfile.BUDGET_FINOPS, persist_to_env=False)
    assert p2.profile_id == DeploymentProfile.BUDGET_FINOPS
    assert p2.storage_backend == StorageBackend.CLOUDFLARE_R2
    assert p2.compute_backend == ComputeBackend.AWS_SPOT
    assert p2.estimated_egress_per_gb_eur == 0.0
    assert p2.supports_spot_eviction is True
    assert 0.0 < p2.estimated_hourly_cost_eur < 1.0

    # 3. PRO_ENTERPRISE (32 vCPU / 256 GB + WORM Object Lock + Tailscale + RemoteApp)
    p3 = pipe.switch_profile(DeploymentProfile.PRO_ENTERPRISE, persist_to_env=False)
    assert p3.profile_id == DeploymentProfile.PRO_ENTERPRISE
    assert p3.storage_backend == StorageBackend.AWS_S3
    assert p3.compute_backend == ComputeBackend.AWS_ONDEMAND
    assert p3.vcpu == 32
    assert p3.ram_gb == 256
    assert p3.immutable_worm_enabled is True
    assert p3.tunnel_backend == TunnelBackend.TAILSCALE
    assert p3.examine_mode == ExamineMode.REMOTE_RDP_STREAM

    # 4. CUSTOM_FLEX (Freely mix-and-match every single sub-component)
    overrides = CustomFlexOverrides(
        storage_backend=StorageBackend.BACKBLAZE_B2,
        compute_backend=ComputeBackend.HETZNER_DEDICATED,
        vm_size_tier=VmSizeTier.HEAVY_PRO,
        tunnel_backend=TunnelBackend.SSH_TUNNEL,
        examine_mode=ExamineMode.LOCAL_MFDB_PULL,
        license_mode=LicenseMode.USB_OVER_IP_DONGLE,
    )
    p4 = pipe.switch_profile(
        DeploymentProfile.CUSTOM_FLEX, custom_overrides=overrides, persist_to_env=False
    )
    assert p4.profile_id == DeploymentProfile.CUSTOM_FLEX
    assert p4.storage_backend == StorageBackend.BACKBLAZE_B2
    assert p4.compute_backend == ComputeBackend.HETZNER_DEDICATED
    assert p4.vm_size_tier == VmSizeTier.HEAVY_PRO
    assert p4.tunnel_backend == TunnelBackend.SSH_TUNNEL
    assert p4.examine_mode == ExamineMode.LOCAL_MFDB_PULL
    assert p4.license_mode == LicenseMode.USB_OVER_IP_DONGLE
    assert p4.vcpu == 32
    assert p4.ram_gb == 256
    assert p4.estimated_hourly_cost_eur > 0.0

    # Verify all profile switch events recorded cleanly in CoC ledger
    ok, count, _ = pipe.ledger.verify_chain()
    assert ok is True
    assert count == 4


def test_wol_magic_packet_structure() -> None:
    pkt = build_wol_magic_packet("AA:BB:CC:DD:EE:FF")
    assert len(pkt) == 102
    assert pkt[:6] == b"\xff" * 6
    assert pkt[6:] == bytes.fromhex("AABBCCDDEEFF") * 16
