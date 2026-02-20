"""
Research Agent — gathers signals about a prospect via tool-use agentic loop.

The agent runs Claude with access to web_search, fetch_url, proxycurl_linkedin,
apollo_enrich, and search_news tools. It loops until Claude stops calling tools,
then parses the final structured output.
"""

from __future__ import annotations

import json
from typing import Any

import anthropic

from ..models import OfferingConfig, Prospect, ProspectResearch, Signal
from ..tools import TOOLS, execute_tool

MAX_TOOL_ROUNDS = 12  # safety cap on agentic loop iterations

RESEARCH_SYSTEM_PROMPT = """\
You are a world-class B2B sales researcher. Your job is to gather hyper-specific, \
actionable intelligence about a prospect before a cold email is sent to them.

You have access to tools to search the web, fetch URLs, and pull structured data \
from LinkedIn (via Proxycurl) and company databases (via Apollo.io if available).

## Research goals

For each prospect, find at least 5 of the following signal types:
1. **LinkedIn profile** — current role, career trajectory, how long they've been in their role, \
what they write about publicly
2. **LinkedIn activity** — recent posts, comments, articles they've shared
3. **Company news** — funding, product launches, partnerships, press releases (last 12 months)
4. **Company challenges** — hiring patterns (are they scaling a team?), Glassdoor signals, \
tech stack changes
5. **Industry trends** — any regulatory, compliance, or market shift that affects their industry
6. **Personal achievements** — promotions, awards, speaking engagements, podcast appearances

## Quality standards

- Prefer specific, recent (< 12 months), verifiable signals over generic ones
- Each signal must have a source URL where possible
- Assign a relevance score (0.0–1.0) based on how directly it connects to the offering
- Ignore anything older than 18 months unless it's a major career milestone

## Output format

After gathering research, output a JSON object in this exact format:

```json
{
  "signals": [
    {
      "type": "linkedin_profile|linkedin_post|company_news|funding|product_launch|hiring|industry_trend|compliance_change|social_media|other",
      "content": "Specific, detailed description of the signal",
      "source_url": "https://...",
      "relevance_score": 0.85
    }
  ],
  "synthesis": "2-3 paragraph narrative summarising who this person is, what they care about, \
what challenges their company is facing, and why our offering is relevant to them right now."
}
```

Output ONLY the JSON with no surrounding text or markdown code fences.
"""


def _build_research_prompt(prospect: Prospect, offering: OfferingConfig) -> str:
    linkedin_hint = f"\nLinkedIn URL: {prospect.linkedin_url}" if prospect.linkedin_url else ""
    company_url_hint = f"\nCompany website: {prospect.company_url}" if prospect.company_url else ""
    notes_hint = f"\nExtra context: {prospect.notes}" if prospect.notes else ""

    return f"""\
Research this prospect thoroughly and gather high-quality signals for personalising a cold email.

## Prospect
Name: {prospect.name}
Title: {prospect.title}
Company: {prospect.company}
Email: {prospect.email}{linkedin_hint}{company_url_hint}{notes_hint}

## Our offering
{offering.product_name}: {offering.one_liner}
Target ICP: {offering.target_icp}
Problems we solve: {', '.join(offering.pain_points_we_solve)}

## Instructions
1. Start by enriching this prospect using Proxycurl (if LinkedIn URL is available) \
and/or Apollo (if email is available)
2. Search for recent LinkedIn activity, company news, funding, product launches
3. Search for industry-level trends or regulatory changes relevant to their sector
4. Fetch the most relevant URLs you find to extract specific details
5. Once you have gathered at least 5 quality signals, output the final JSON

Begin research now.
"""


def _parse_research_output(content: list[Any]) -> tuple[list[Signal], str]:
    """Extract the structured JSON from Claude's final response."""
    raw_text = ""
    for block in content:
        if hasattr(block, "text"):
            raw_text += block.text

    raw_text = raw_text.strip()
    # Strip markdown fences if present
    if raw_text.startswith("```"):
        raw_text = raw_text.split("```")[1]
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError:
        # Attempt to extract JSON from mixed text
        import re
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if match:
            data = json.loads(match.group())
        else:
            return [], raw_text  # graceful degradation

    signals = [Signal(**s) for s in data.get("signals", [])]
    synthesis = data.get("synthesis", "")
    return signals, synthesis


def research_prospect(
    prospect: Prospect,
    offering: OfferingConfig,
    client: anthropic.Anthropic,
    model: str,
    verbose: bool = False,
) -> ProspectResearch:
    """Run the research agentic loop for a single prospect.

    Loops Claude through tool calls until it produces a final JSON output.
    """
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": _build_research_prompt(prospect, offering)}
    ]

    enrichment_source = "web_search"
    rounds = 0

    while rounds < MAX_TOOL_ROUNDS:
        rounds += 1

        response = client.messages.create(
            model=model,
            max_tokens=4096,
            system=RESEARCH_SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        if verbose:
            print(f"    [research] round {rounds}, stop_reason={response.stop_reason}")

        # Append Claude's response to the conversation
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            # Claude finished — parse the output
            break

        if response.stop_reason == "tool_use":
            # Execute all tool calls and send results back
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                if verbose:
                    print(f"    [tool] {block.name}({json.dumps(block.input)[:80]}...)")

                result_text = execute_tool(block.name, block.input)

                # Track enrichment source
                if block.name == "proxycurl_linkedin" and not result_text.startswith("[ERROR]") and not result_text.startswith("[INFO]"):
                    enrichment_source = "proxycurl"
                elif block.name == "apollo_enrich" and not result_text.startswith("[ERROR]") and not result_text.startswith("[INFO]"):
                    enrichment_source = "apollo"

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_text,
                })

            messages.append({"role": "user", "content": tool_results})
        else:
            # Unexpected stop reason
            break

    signals, synthesis = _parse_research_output(response.content)

    return ProspectResearch(
        prospect=prospect,
        signals=signals,
        synthesis=synthesis,
        enrichment_source=enrichment_source,  # type: ignore[arg-type]
    )
