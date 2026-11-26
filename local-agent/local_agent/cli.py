"""Typer CLI for Magnet AXIOM 10 Hybrid Forensic Orchestration Suite."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from .config import (
    ComputeBackend,
    CustomFlexOverrides,
    DeploymentProfile,
    ExamineMode,
    LicenseMode,
    ProcessingProfile,
    StorageBackend,
    TunnelBackend,
    VmSizeTier,
)
from .pipeline import HybridForensicPipeline

app = typer.Typer(
    name="axiom-hybrid",
    help="Magnet AXIOM 10 Local-Cloud Hybrid Forensic Orchestration Suite CLI",
    no_args_is_help=True,
)
profile_app = typer.Typer(help="Inspect and switch pre-configured deployment profiles.")
coc_app = typer.Typer(help="Forensic Chain-of-Custody ledger operations.")
app.add_typer(profile_app, name="profile")
app.add_typer(coc_app, name="coc")

console = Console()


@app.command("serve")
def serve(
    host: str = typer.Option("127.0.0.1", help="Bind host (keep 127.0.0.1 for local Terra 1776P security)"),
    port: int = typer.Option(8740, help="Local Web Dashboard port"),
) -> None:
    """Launch the local FastAPI Web Dashboard & Control Plane."""
    console.print(f"[bold cyan]Starting Magnet AXIOM 10 Hybrid Suite[/] at http://{host}:{port}")
    uvicorn.run("local_agent.api:app", host=host, port=port, reload=False)


@profile_app.command("list")
def profile_list() -> None:
    """List all 4 pre-configured deployment profiles."""
    pipe = HybridForensicPipeline()
    active_id = pipe.get_active_profile().profile_id
    table = Table(title="Pre-Configured Deployment Profiles (Ready to Switch)")
    table.add_column("Active")
    table.add_column("Profile ID", style="cyan")
    table.add_column("Storage")
    table.add_column("Compute")
    table.add_column("VM Tier")
    table.add_column("Tunnel")
    table.add_column("Examine")
    table.add_column("License")
    table.add_column("Est. EUR/h", justify="right")

    for p in pipe.profiles.list_profiles():
        marker = "[bold green]*[/]" if p.profile_id == active_id else ""
        table.add_row(
            marker,
            p.profile_id.value,
            p.storage_backend.value,
            p.compute_backend.value,
            f"{p.vcpu}c/{p.ram_gb}GB",
            p.tunnel_backend.value,
            p.examine_mode.value,
            p.license_mode.value,
            f"{p.estimated_hourly_cost_eur:.2f}",
        )
    console.print(table)


@profile_app.command("use")
def profile_use(
    profile_id: DeploymentProfile = typer.Argument(..., help="FREE_OSS | BUDGET_FINOPS | PRO_ENTERPRISE | CUSTOM_FLEX"),
    storage: Optional[StorageBackend] = typer.Option(None, help="CUSTOM_FLEX storage backend"),
    compute: Optional[ComputeBackend] = typer.Option(None, help="CUSTOM_FLEX compute backend"),
    vm_tier: Optional[VmSizeTier] = typer.Option(None, help="CUSTOM_FLEX VM size tier"),
    tunnel: Optional[TunnelBackend] = typer.Option(None, help="CUSTOM_FLEX tunnel backend"),
    examine: Optional[ExamineMode] = typer.Option(None, help="CUSTOM_FLEX Examine delivery mode"),
    license_mode: Optional[LicenseMode] = typer.Option(None, "--license", help="CUSTOM_FLEX license mode"),
) -> None:
    """Switch active deployment profile instantaneously."""
    pipe = HybridForensicPipeline()
    overrides = None
    if profile_id == DeploymentProfile.CUSTOM_FLEX:
        cur = pipe.settings.custom_flex
        overrides = CustomFlexOverrides(
            storage_backend=storage or cur.storage_backend,
            compute_backend=compute or cur.compute_backend,
            vm_size_tier=vm_tier or cur.vm_size_tier,
            tunnel_backend=tunnel or cur.tunnel_backend,
            examine_mode=examine or cur.examine_mode,
            license_mode=license_mode or cur.license_mode,
        )
    resolved = pipe.switch_profile(profile_id, custom_overrides=overrides)
    console.print(
        f"[bold green]Switched profile -> {resolved.profile_id.value}[/] "
        f"(Storage={resolved.storage_backend.value}, Compute={resolved.compute_backend.value}, "
        f"Est={resolved.estimated_hourly_cost_eur:.2f} EUR/h)"
    )


@app.command("run")
def run_case(
    case_id: str = typer.Option("CASE-2026-001", help="Forensic Case ID"),
    evidence: Optional[Path] = typer.Option(None, help="Path to forensic image (auto-creates sample in DRY_RUN if omitted)"),
    processing: ProcessingProfile = typer.Option(ProcessingProfile.TRIAGE_FAST, help="TRIAGE_FAST or DEEP_FULL"),
) -> None:
    """Run full Ingest -> SHA-256 -> Upload -> Worker -> AXIOM -> CoC pipeline."""
    pipe = HybridForensicPipeline()
    target = evidence if evidence and evidence.exists() else pipe.create_sample_evidence(f"{case_id}_DiskImage.E01")
    result = pipe.run_case(evidence_file=target, case_id=case_id, processing_profile=processing)
    console.print(f"[bold green]Case {case_id} status:[/] {result['outcome']['status']}")
    console.print(f"  Local SHA-256:  {result['upload']['local_sha256']}")
    console.print(f"  Remote SHA-256: {result['upload']['remote_sha256']} (Match={result['upload']['verified_match']})")
    console.print(f"  Reports:        {result['reports']}")


@app.command("resume")
def resume_case(case_id: str = typer.Argument(..., help="Paused Case ID to resume")) -> None:
    """Resume a paused case from its atomic resume_state.json checkpoint."""
    pipe = HybridForensicPipeline()
    result = pipe.resume_paused_job(case_id=case_id, reset_session_quota=True)
    console.print(f"[bold green]Resumed {case_id} -> {result['outcome']['status']}[/]")


@app.command("status")
def status() -> None:
    """Display active profile, worker state, quota metrics, and RAM footprint."""
    pipe = HybridForensicPipeline()
    st = pipe.get_dashboard_state()
    console.print_json(data={
        "execution_mode": st["execution_mode"],
        "active_profile": st["active_profile"]["profile_id"],
        "worker_state": st["worker"]["state"],
        "quota": st["quota"],
        "host_metrics": st["host_metrics"],
        "paused_cases": [p["case_id"] for p in st["paused_cases"]],
    })


@coc_app.command("verify")
def coc_verify() -> None:
    """Verify the cryptographic hash chain of the Chain-of-Custody ledger."""
    pipe = HybridForensicPipeline()
    ok, count, msg = pipe.ledger.verify_chain()
    style = "bold green" if ok else "bold red"
    console.print(f"[{style}]{msg}[/] (Total entries: {count})")
    if not ok:
        raise typer.Exit(code=1)


@coc_app.command("report")
def coc_report(case_id: str = typer.Argument(..., help="Case ID to export")) -> None:
    """Generate court-ready Markdown & HTML Chain-of-Custody reports."""
    pipe = HybridForensicPipeline()
    paths = pipe.ledger.generate_case_report(case_id)
    console.print(f"[bold green]Generated reports for {case_id}:[/]")
    console.print(f"  Markdown: {paths['markdown']}")
    console.print(f"  HTML:     {paths['html']}")


if __name__ == "__main__":
    app()
