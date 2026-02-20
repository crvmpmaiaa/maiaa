"""
Orchestrator — runs the full research → persona → write pipeline per prospect.

Handles progress reporting, error recovery, and result collection.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import anthropic
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from ..config import get_anthropic_client, resolve_model
from ..models import EmailSequence, OfferingConfig, Prospect
from ..output import save_json, save_markdown
from .persona import build_persona
from .researcher import research_prospect
from .writer import write_sequence

console = Console()


@dataclass
class PipelineResult:
    prospect: Prospect
    sequence: EmailSequence | None = None
    error: str | None = None

    @property
    def success(self) -> bool:
        return self.sequence is not None


@dataclass
class PipelineStats:
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)


def run_pipeline(
    prospects: list[Prospect],
    offering: OfferingConfig,
    output_dir: Path,
    verbose: bool = False,
    skip_research: bool = False,
) -> PipelineStats:
    """Run the full pipeline for all prospects.

    Args:
        prospects: List of prospects to process.
        offering: Product/offering configuration.
        output_dir: Directory to write output files into.
        verbose: Print debug information during processing.
        skip_research: Skip the research step (useful for testing/cost saving).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    client = get_anthropic_client()
    model = resolve_model(offering)
    stats = PipelineStats(total=len(prospects))

    console.print(
        f"\n[bold green]maiaa[/bold green] — running pipeline for "
        f"[bold]{len(prospects)}[/bold] prospect(s) using [cyan]{model}[/cyan]\n"
    )

    for i, prospect in enumerate(prospects, start=1):
        console.rule(f"[{i}/{len(prospects)}] {prospect.name} — {prospect.company}")

        result = _run_one(
            prospect=prospect,
            offering=offering,
            client=client,
            model=model,
            output_dir=output_dir,
            verbose=verbose,
            skip_research=skip_research,
        )

        if result.success:
            stats.succeeded += 1
            assert result.sequence is not None
            json_path = output_dir / f"{prospect.slug}.json"
            md_path = output_dir / f"{prospect.slug}.md"
            save_json(result.sequence, json_path)
            save_markdown(result.sequence, md_path)
            console.print(
                f"  [green]✓[/green] Sequence written → "
                f"[dim]{json_path.name}[/dim], [dim]{md_path.name}[/dim]"
            )
        else:
            stats.failed += 1
            stats.errors.append((prospect.name, result.error or "Unknown error"))
            console.print(f"  [red]✗[/red] Failed: {result.error}")

    # Summary
    console.print()
    console.rule("Summary")
    console.print(
        f"  [green]{stats.succeeded} succeeded[/green]  "
        f"[red]{stats.failed} failed[/red]  "
        f"out of {stats.total} prospects"
    )
    if stats.errors:
        console.print("\n  Failures:")
        for name, err in stats.errors:
            console.print(f"    [dim]{name}:[/dim] {err}")

    return stats


def _run_one(
    prospect: Prospect,
    offering: OfferingConfig,
    client: anthropic.Anthropic,
    model: str,
    output_dir: Path,
    verbose: bool,
    skip_research: bool,
) -> PipelineResult:
    """Run the pipeline for a single prospect, returning success or failure."""
    try:
        # Step 1: Research
        if skip_research:
            from ..models import ProspectResearch
            research = ProspectResearch(
                prospect=prospect,
                signals=[],
                synthesis=prospect.notes or "",
                enrichment_source="manual",
            )
            console.print("  [dim]Research skipped (--skip-research)[/dim]")
        else:
            console.print("  [cyan]→ Researching...[/cyan]", end=" ")
            research = research_prospect(
                prospect=prospect,
                offering=offering,
                client=client,
                model=model,
                verbose=verbose,
            )
            console.print(
                f"[green]done[/green] ({len(research.signals)} signals, "
                f"source: {research.enrichment_source})"
            )

        # Step 2: Persona
        console.print("  [cyan]→ Building persona...[/cyan]", end=" ")
        persona = build_persona(
            research=research,
            offering=offering,
            client=client,
            model=model,
        )
        console.print("[green]done[/green]")

        # Step 3: Write sequence
        console.print("  [cyan]→ Writing email sequence...[/cyan]", end=" ")
        sequence = write_sequence(
            persona=persona,
            offering=offering,
            client=client,
            model=model,
        )
        console.print(f"[green]done[/green] ({len(sequence.emails)} emails)")

        return PipelineResult(prospect=prospect, sequence=sequence)

    except anthropic.APIError as exc:
        return PipelineResult(prospect=prospect, error=f"Anthropic API error: {exc}")
    except Exception as exc:
        return PipelineResult(prospect=prospect, error=str(exc))


def run_one_prospect(
    prospect: Prospect,
    offering: OfferingConfig,
    output_dir: Path,
    verbose: bool = False,
    skip_research: bool = False,
) -> EmailSequence | None:
    """Convenience wrapper for single-prospect runs (used by CLI run-one command)."""
    stats = run_pipeline(
        prospects=[prospect],
        offering=offering,
        output_dir=output_dir,
        verbose=verbose,
        skip_research=skip_research,
    )
    if stats.succeeded == 1:
        json_path = output_dir / f"{prospect.slug}.json"
        if json_path.exists():
            import json
            from ..models import EmailSequence
            return EmailSequence.model_validate_json(json_path.read_text())
    return None
