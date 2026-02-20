"""
Output formatters — save EmailSequence to JSON and human-readable Markdown.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from .models import EmailSequence

console = Console()


def save_json(sequence: EmailSequence, path: Path) -> None:
    """Save the full sequence as a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sequence.model_dump_json(indent=2), encoding="utf-8")


def save_markdown(sequence: EmailSequence, path: Path) -> None:
    """Save the sequence as a human-readable Markdown file."""
    path.parent.mkdir(parents=True, exist_ok=True)

    p = sequence.prospect
    persona = sequence.persona
    lines: list[str] = []

    lines += [
        f"# Email Sequence — {p.name} @ {p.company}",
        "",
        f"**Generated:** {sequence.generated_at}  ",
        f"**Model:** {sequence.model_used}  ",
        "",
        "---",
        "",
        "## Prospect Persona",
        "",
        f"**{p.name}**, {p.title} at {p.company}",
        "",
        f"{persona.role_summary}",
        "",
        "**Pain points:**",
    ]
    for pp in persona.pain_points:
        lines.append(f"- {pp}")
    lines += [
        "",
        f"**Why our solution fits:** {persona.why_our_solution}",
        "",
        f"**Hook signal:** {persona.hook_signal}",
        "",
        "---",
        "",
        "## Email Sequence",
        "",
    ]

    for email in sequence.emails:
        delay_label = "Send immediately" if email.send_delay_days == 0 else f"Send +{email.send_delay_days}d after previous"
        lines += [
            f"### Email {email.step}",
            "",
            f"*{delay_label}*",
            "",
            f"**Subject:** {email.subject}",
            "",
            "---",
            "",
            email.body,
            "",
        ]
        if email.signal_used:
            lines.append(f"*Signal used: {email.signal_used}*")
        lines += ["", "---", ""]

    path.write_text("\n".join(lines), encoding="utf-8")


def print_sequence(sequence: EmailSequence) -> None:
    """Pretty-print a sequence to the terminal using Rich."""
    p = sequence.prospect
    persona = sequence.persona

    console.print(
        Panel(
            f"[bold]{p.name}[/bold] · {p.title} · {p.company}\n\n"
            f"{persona.role_summary}\n\n"
            f"[dim]Hook: {persona.hook_signal}[/dim]",
            title="[bold cyan]Prospect Persona[/bold cyan]",
            border_style="cyan",
        )
    )

    for email in sequence.emails:
        delay_label = "Immediately" if email.send_delay_days == 0 else f"+{email.send_delay_days}d"
        console.print(
            Panel(
                f"[bold]Subject:[/bold] {email.subject}\n\n{email.body}",
                title=f"[bold green]Email {email.step}[/bold green] — {delay_label}",
                border_style="green",
            )
        )
