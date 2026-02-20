"""
Writer Agent — crafts a full multi-step cold email sequence.

Single-shot call (no tools). Given the prospect persona and offering config,
it writes N emails that reference real signals and avoid template language.
"""

from __future__ import annotations

import json
import re
from typing import Any

import anthropic

from ..models import Email, EmailSequence, OfferingConfig, ProspectPersona

WRITER_SYSTEM_PROMPT = """\
You are an elite cold email copywriter who has generated millions in pipeline for B2B companies. \
You write email sequences that get replies because they feel like they came from a human who \
genuinely researched the prospect — not from a template.

## Rules you never break

1. **No generic openers** — never start with "I hope this email finds you well", \
"My name is X and I work at Y", "I wanted to reach out", or any variation.
2. **Lead with THEIR world** — the first sentence must be about the prospect or their company, \
not about us.
3. **One signal per email** — reference exactly one specific, real signal (from the research). \
Do not stack multiple signals in one email.
4. **Short and scannable** — initial email ≤ 150 words. Follow-ups ≤ 100 words.
5. **One CTA per email** — one clear, low-friction ask. Never ask for a call in email 1.
6. **Vary the angle** — each follow-up must use a different signal or angle.
7. **Be human** — match the tone specified. Conversational = contractions, short sentences. \
Formal = complete sentences, no slang. Technical = specific terminology is fine.
8. **Subject lines** — specific, curiosity-driven, under 8 words. Never all-caps or clickbait.

## Output format

Output a JSON array of email objects, no surrounding markdown:

```json
[
  {
    "step": 1,
    "subject": "...",
    "body": "...",
    "send_delay_days": 0,
    "signal_used": "Brief description of which signal this email references"
  },
  {
    "step": 2,
    ...
    "send_delay_days": 3
  }
]
```

Output ONLY the JSON array.
"""


def _build_writer_prompt(persona: ProspectPersona, offering: OfferingConfig) -> str:
    pain_points_text = "\n".join(f"  - {p}" for p in persona.pain_points)

    return f"""\
Write a {offering.email_sequence_length}-email outbound sequence for this prospect.

## Prospect persona
Name: {persona.prospect.name}
Title: {persona.prospect.title}
Company: {persona.prospect.company}

Who they are: {persona.role_summary}

Pain points:
{pain_points_text}

Why our solution fits: {persona.why_our_solution}

Best hook signal: {persona.hook_signal}

Recommended tone: {persona.tone}

## Sender
From: {offering.sender.name}, {offering.sender.title} at {offering.sender.company}
Signature:
{offering.sender.signature or f"{offering.sender.name}\\n{offering.sender.title} @ {offering.sender.company}"}

## Offering
{offering.product_name}: {offering.one_liner}
Key benefits:
{chr(10).join(f'  - {b}' for b in offering.key_benefits)}

## Sequence instructions
- Email 1 (day 0): Lead with the hook signal. Show you know their world. Soft CTA — ask a \
question or offer a resource, not a call.
- Email 2 (day 3): Different angle — reference a pain point or company news. CTA: \
offer a short insight or ask if it resonates.
- Email 3 (day 7): Pivot to social proof or a specific outcome we delivered for \
a similar company. CTA: low-commitment question.
- Email 4+ (day 10+): Break-up email or a different signal angle. Keep it very short.

Write the full sequence now.
"""


def _parse_writer_output(content: list[Any]) -> list[dict[str, Any]]:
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
        # Try to find a JSON array
        match = re.search(r"\[.*\]", raw_text, re.DOTALL)
        if match:
            return json.loads(match.group())
        return []


def write_sequence(
    persona: ProspectPersona,
    offering: OfferingConfig,
    client: anthropic.Anthropic,
    model: str,
) -> EmailSequence:
    """Single-shot email sequence generation."""
    response = client.messages.create(
        model=model,
        max_tokens=3000,
        system=WRITER_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _build_writer_prompt(persona, offering)}],
    )

    raw_emails = _parse_writer_output(response.content)
    emails = [Email(**e) for e in raw_emails]

    return EmailSequence(
        prospect=persona.prospect,
        persona=persona,
        emails=emails,
        model_used=model,
    )
