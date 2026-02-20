"""
Persona Agent — synthesises research into a prospect persona.

Single-shot call (no tools). Receives the full research output and the
offering config, returns a structured ProspectPersona.
"""

from __future__ import annotations

import json
import re
from typing import Any

import anthropic

from ..models import OfferingConfig, ProspectPersona, ProspectResearch

PERSONA_SYSTEM_PROMPT = """\
You are an expert B2B sales strategist and psychologist. Based on research about a prospect, \
you build a precise persona that a sales rep can use to write a hyper-personalised cold email.

Your persona must be:
- **Specific** — grounded in the actual research signals, not generic assumptions
- **Actionable** — each pain point must be something our offering can address
- **Honest** — if the research is thin, say so; do not invent signals

Output a JSON object in this exact format (no surrounding markdown):

```json
{
  "role_summary": "2-3 sentences describing who this person is, their career context, and what \
success looks like in their role",
  "pain_points": [
    "Specific pain point 1 — grounded in a signal from the research",
    "Specific pain point 2",
    "Specific pain point 3"
  ],
  "why_our_solution": "A 2-3 sentence narrative explaining exactly why our offering is the \
right fit for THIS person, referencing their specific context",
  "hook_signal": "The single most compelling signal to open the first email with — \
something specific and recent that shows we did our homework",
  "tone": "conversational|formal|technical"
}
```

Output ONLY the JSON.
"""


def _build_persona_prompt(research: ProspectResearch, offering: OfferingConfig) -> str:
    signals_text = "\n".join(
        f"- [{s.type}] {s.content} (relevance: {s.relevance_score:.1f})"
        + (f"\n  Source: {s.source_url}" if s.source_url else "")
        for s in sorted(research.signals, key=lambda s: s.relevance_score, reverse=True)
    )

    return f"""\
Build a persona for this prospect based on the research below.

## Prospect
Name: {research.prospect.name}
Title: {research.prospect.title}
Company: {research.prospect.company}

## Research signals
{signals_text or "No signals found — use general knowledge about this type of role."}

## Research synthesis
{research.synthesis or "No synthesis available."}

## Our offering
Product: {offering.product_name}
Value prop: {offering.one_liner}
Problems we solve: {chr(10).join(f'  - {p}' for p in offering.pain_points_we_solve)}
Key benefits: {chr(10).join(f'  - {b}' for b in offering.key_benefits)}

## Sender
{offering.sender.name}, {offering.sender.title} at {offering.sender.company}
Preferred tone: {offering.sender.tone}

Build the persona now.
"""


def _parse_persona_output(content: list[Any]) -> dict[str, Any]:
    raw_text = ""
    for block in content:
        if hasattr(block, "text"):
            raw_text += block.text

    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.split("```")[1]
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if match:
            return json.loads(match.group())
        # Graceful fallback
        return {
            "role_summary": raw_text[:300],
            "pain_points": ["Could not parse pain points"],
            "why_our_solution": "",
            "hook_signal": "",
            "tone": "conversational",
        }


def build_persona(
    research: ProspectResearch,
    offering: OfferingConfig,
    client: anthropic.Anthropic,
    model: str,
) -> ProspectPersona:
    """Single-shot persona generation — no tool use."""
    response = client.messages.create(
        model=model,
        max_tokens=1024,
        system=PERSONA_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _build_persona_prompt(research, offering)}],
    )

    data = _parse_persona_output(response.content)

    return ProspectPersona(
        prospect=research.prospect,
        role_summary=data.get("role_summary", ""),
        pain_points=data.get("pain_points", []),
        why_our_solution=data.get("why_our_solution", ""),
        hook_signal=data.get("hook_signal", ""),
        tone=data.get("tone", offering.sender.tone),  # type: ignore[arg-type]
    )
