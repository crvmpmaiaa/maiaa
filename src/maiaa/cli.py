"""
maiaa CLI — all user-facing commands.

Commands:
  run        Generate sequences for a CSV of prospects
  run-one    Generate a sequence for a single prospect (interactive flags)
  setup      Interactive wizard to create an offering.yaml
  validate   Validate a prospect CSV without running the pipeline
  inspect    Pretty-print a saved sequence JSON file
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer
import yaml
from rich.console import Console
from rich.prompt import Confirm, Prompt
from rich.table import Table

app = typer.Typer(
    name="maiaa",
    help="AI-powered hyper-personalised cold email sequence generator.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
console = Console()
err_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

@app.command()
def run(
    prospects: Path = typer.Option(
        ...,
        "--prospects",
        "-p",
        help="Path to prospects CSV file.",
        exists=True,
        file_okay=True,
        dir_okay=False,
    ),
    offering: Path = typer.Option(
        ...,
        "--offering",
        "-o",
        help="Path to offering YAML config file.",
        exists=True,
        file_okay=True,
        dir_okay=False,
    ),
    output_dir: Path = typer.Option(
        Path("./output"),
        "--output",
        "-d",
        help="Directory to write output files into.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show debug output."),
    skip_research: bool = typer.Option(
        False,
        "--skip-research",
        help="Skip web research (use only CSV notes). Faster and cheaper.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Validate inputs and print prospect list without running the pipeline.",
    ),
) -> None:
    """Generate email sequences for all prospects in a CSV file."""
    from .config import load_offering, load_prospects
    from .agents.orchestrator import run_pipeline

    try:
        offering_cfg = load_offering(offering)
        prospect_list = load_prospects(prospects)
    except (FileNotFoundError, ValueError) as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)

    if dry_run:
        table = Table(title=f"Prospects ({len(prospect_list)} total)")
        table.add_column("Name")
        table.add_column("Title")
        table.add_column("Company")
        table.add_column("Email")
        table.add_column("LinkedIn")
        for p in prospect_list:
            table.add_row(
                p.name, p.title, p.company, p.email,
                "✓" if p.linkedin_url else "—",
            )
        console.print(table)
        return

    stats = run_pipeline(
        prospects=prospect_list,
        offering=offering_cfg,
        output_dir=output_dir,
        verbose=verbose,
        skip_research=skip_research,
    )

    if stats.failed > 0:
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# run-one
# ---------------------------------------------------------------------------

@app.command(name="run-one")
def run_one(
    name: str = typer.Option(..., "--name", help="Prospect's full name."),
    email: str = typer.Option(..., "--email", help="Prospect's email address."),
    company: str = typer.Option(..., "--company", help="Prospect's company name."),
    title: str = typer.Option(..., "--title", help="Prospect's job title."),
    offering: Path = typer.Option(
        ...,
        "--offering",
        "-o",
        help="Path to offering YAML config file.",
        exists=True,
    ),
    linkedin_url: Optional[str] = typer.Option(None, "--linkedin", help="LinkedIn profile URL."),
    company_url: Optional[str] = typer.Option(None, "--company-url", help="Company website URL."),
    notes: Optional[str] = typer.Option(None, "--notes", help="Additional context about the prospect."),
    output_dir: Path = typer.Option(Path("./output"), "--output", "-d"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    skip_research: bool = typer.Option(False, "--skip-research"),
    print_output: bool = typer.Option(True, "--print/--no-print", help="Print the sequence to terminal."),
) -> None:
    """Generate an email sequence for a single prospect."""
    from .config import load_offering
    from .models import Prospect
    from .agents.orchestrator import run_pipeline
    from .output import print_sequence
    from .models import EmailSequence

    try:
        offering_cfg = load_offering(offering)
    except (FileNotFoundError, ValueError) as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)

    prospect = Prospect(
        name=name,
        email=email,
        company=company,
        title=title,
        linkedin_url=linkedin_url,
        company_url=company_url,
        notes=notes,
    )

    stats = run_pipeline(
        prospects=[prospect],
        offering=offering_cfg,
        output_dir=output_dir,
        verbose=verbose,
        skip_research=skip_research,
    )

    if print_output and stats.succeeded == 1:
        json_path = output_dir / f"{prospect.slug}.json"
        if json_path.exists():
            sequence = EmailSequence.model_validate_json(json_path.read_text())
            console.print()
            print_sequence(sequence)

    if stats.failed > 0:
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------

@app.command()
def validate(
    prospects: Path = typer.Option(
        ...,
        "--prospects",
        "-p",
        help="Path to prospects CSV file.",
        exists=True,
    ),
) -> None:
    """Validate a prospects CSV file and report any issues."""
    from .config import load_prospects

    try:
        prospect_list = load_prospects(prospects)
    except (FileNotFoundError, ValueError) as exc:
        err_console.print(f"[red]Validation failed:[/red] {exc}")
        raise typer.Exit(code=1)

    table = Table(title=f"[green]Valid[/green] — {len(prospect_list)} prospects loaded")
    table.add_column("#")
    table.add_column("Name")
    table.add_column("Email")
    table.add_column("Company")
    table.add_column("Title")
    table.add_column("LinkedIn")
    table.add_column("Company URL")

    for i, p in enumerate(prospect_list, start=1):
        table.add_row(
            str(i),
            p.name,
            p.email,
            p.company,
            p.title,
            "✓" if p.linkedin_url else "[dim]—[/dim]",
            "✓" if p.company_url else "[dim]—[/dim]",
        )

    console.print(table)


# ---------------------------------------------------------------------------
# inspect
# ---------------------------------------------------------------------------

@app.command()
def inspect(
    sequence_file: Path = typer.Argument(
        ...,
        help="Path to a sequence JSON file generated by maiaa.",
        exists=True,
    ),
) -> None:
    """Pretty-print a generated email sequence."""
    from .models import EmailSequence
    from .output import print_sequence

    try:
        sequence = EmailSequence.model_validate_json(sequence_file.read_text())
    except Exception as exc:
        err_console.print(f"[red]Error reading sequence file:[/red] {exc}")
        raise typer.Exit(code=1)

    print_sequence(sequence)


# ---------------------------------------------------------------------------
# setup
# ---------------------------------------------------------------------------

@app.command()
def setup(
    output: Path = typer.Option(
        Path("./offering.yaml"),
        "--output",
        "-o",
        help="Where to save the generated offering.yaml",
    ),
) -> None:
    """Interactive wizard to create an offering.yaml config file."""
    console.print(
        "\n[bold cyan]maiaa setup wizard[/bold cyan]\n"
        "Answer the questions below to generate your [bold]offering.yaml[/bold].\n"
    )

    product_name = Prompt.ask("[bold]Product/company name[/bold]")
    one_liner = Prompt.ask(
        "[bold]One-liner[/bold] (e.g. 'We help SaaS companies reduce churn by automating \
customer success')"
    )
    target_icp = Prompt.ask(
        "[bold]Ideal customer profile[/bold] (e.g. 'B2B SaaS companies, 50-500 employees, \
Series A+')"
    )

    console.print("\n[bold]Key benefits[/bold] (enter one per line, blank line to finish):")
    benefits: list[str] = []
    while True:
        b = Prompt.ask("  Benefit", default="")
        if not b:
            break
        benefits.append(b)

    console.print("\n[bold]Pain points you solve[/bold] (one per line, blank to finish):")
    pains: list[str] = []
    while True:
        p = Prompt.ask("  Pain point", default="")
        if not p:
            break
        pains.append(p)

    console.print("\n[bold]Sender details[/bold]")
    sender_name = Prompt.ask("  Your name")
    sender_title = Prompt.ask("  Your title")
    sender_company = Prompt.ask("  Your company")
    tone = Prompt.ask(
        "  Tone", choices=["conversational", "formal", "technical"], default="conversational"
    )
    signature = Prompt.ask(
        "  Email signature (press Enter for default)",
        default=f"{sender_name}\n{sender_title} @ {sender_company}",
    )

    email_seq_length = int(Prompt.ask("  Number of emails in sequence", default="4"))

    config = {
        "product_name": product_name,
        "one_liner": one_liner,
        "target_icp": target_icp,
        "key_benefits": benefits or ["[add a benefit]"],
        "pain_points_we_solve": pains or ["[add a pain point]"],
        "email_sequence_length": email_seq_length,
        "model": "claude-sonnet-4-6",
        "sender": {
            "name": sender_name,
            "title": sender_title,
            "company": sender_company,
            "tone": tone,
            "signature": signature,
        },
    }

    output.write_text(yaml.dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    console.print(f"\n[green]✓[/green] Config saved to [bold]{output}[/bold]")
    console.print(
        "\nNext step:\n"
        f"  [dim]maiaa run --prospects prospects.csv --offering {output}[/dim]"
    )


def main() -> None:
    app()
