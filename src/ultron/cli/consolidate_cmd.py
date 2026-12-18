"""Consolidation CLI command."""

from __future__ import annotations

import click


@click.command("consolidate")
@click.option("--hours-back", type=int, default=24, help="Hours of memories to consolidate")
@click.option("--force", is_flag=True, help="Run even if another consolidation is in progress")
@click.option("--status", is_flag=True, help="Show consolidation status and exit")
def consolidate(hours_back: int, force: bool, status: bool) -> None:
    """Run memory consolidation (dream cycle) manually."""
    from ultron.memory.consolidation import run_consolidation, get_status

    if status:
        st = get_status()
        click.echo(f"Consolidation Status:")
        click.echo(f"  Running: {st['running']}")
        click.echo(f"  Last run: {st['last_run_str']}")
        click.echo(f"  Log exists: {st['log_exists']}")
        click.echo(f"  USER.md exists: {st['user_md_exists']}")
        click.echo(f"  MEMORY.md exists: {st['memory_md_exists']}")
        click.echo(f"  KG stats: {st['kg_stats']}")
        return

    click.echo(f"Running consolidation (last {hours_back}h)...")
    result = run_consolidation(hours_back=hours_back, force=force)

    if result.get("status") == "completed":
        click.echo(f"✓ Consolidation complete in {result['elapsed_seconds']}s")
        click.echo(f"  Memories processed: {result['memories_processed']}")
        click.echo(f"  Extracted: {result['extracted']}")
        click.echo(f"  Applied: {result['applied']}")
        click.echo(f"  Decayed: {result['decayed']}")
    elif result.get("status") == "already_running":
        click.echo("⚠ Consolidation already running (use --force to override)")
    else:
        click.echo(f"✗ Consolidation failed: {result.get('error', 'unknown')}")
        raise SystemExit(1)