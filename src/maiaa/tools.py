"""
Tool definitions and implementations for the research agent.

Tools available to Claude:
  - web_search        : DuckDuckGo HTML search (no API key needed)
  - fetch_url         : Fetch + strip a URL to plain text
  - proxycurl_linkedin: Structured LinkedIn profile data via Proxycurl API
  - apollo_enrich     : Company + contact enrichment via Apollo.io API
  - search_news       : Targeted news search for company/industry
"""

from __future__ import annotations

import os
import textwrap
from typing import Any

import httpx
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------------
# Anthropic tool schemas
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "web_search",
        "description": (
            "Search the web using DuckDuckGo. Use this to find recent news, LinkedIn posts, "
            "company announcements, industry trends, or any public information about a prospect "
            "or their company. Returns a list of result titles, URLs, and snippets."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query. Be specific — include the person's name, company, or topic.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default 5, max 10).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch_url",
        "description": (
            "Fetch the content of a URL and return it as cleaned plain text. "
            "Use this to read a specific article, LinkedIn post, company blog, or press release "
            "after finding it via web_search."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to fetch.",
                },
                "max_chars": {
                    "type": "integer",
                    "description": "Truncate output to this many characters (default 3000).",
                    "default": 3000,
                },
            },
            "required": ["url"],
        },
    },
    {
        "name": "proxycurl_linkedin",
        "description": (
            "Fetch a structured LinkedIn profile for a person using the Proxycurl API. "
            "Returns job history, skills, about section, recent activity, and education. "
            "Only works if PROXYCURL_API_KEY is set. Pass the LinkedIn profile URL."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "linkedin_url": {
                    "type": "string",
                    "description": "The full LinkedIn profile URL (e.g. https://linkedin.com/in/username).",
                },
            },
            "required": ["linkedin_url"],
        },
    },
    {
        "name": "apollo_enrich",
        "description": (
            "Enrich a contact and their company using Apollo.io. "
            "Returns job title, department, company size, tech stack, funding, and social profiles. "
            "Only works if APOLLO_API_KEY is set. Pass the prospect's email address."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "email": {
                    "type": "string",
                    "description": "The prospect's email address.",
                },
                "company_domain": {
                    "type": "string",
                    "description": "The prospect's company domain (e.g. acme.com).",
                },
            },
            "required": ["email"],
        },
    },
    {
        "name": "search_news",
        "description": (
            "Search for recent news about a company or industry topic. "
            "Optimised for funding rounds, product launches, executive changes, partnerships, "
            "regulatory changes, and press releases. Returns recent articles with dates."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "company_or_topic": {
                    "type": "string",
                    "description": "Company name or industry topic to search for.",
                },
                "focus": {
                    "type": "string",
                    "description": (
                        "What kind of news to prioritise. Options: 'funding', 'product', "
                        "'executive', 'regulatory', 'general'. Default: 'general'."
                    ),
                    "default": "general",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum results (default 5).",
                    "default": 5,
                },
            },
            "required": ["company_or_topic"],
        },
    },
]


# ---------------------------------------------------------------------------
# Tool dispatcher
# ---------------------------------------------------------------------------

def execute_tool(name: str, tool_input: dict[str, Any]) -> str:
    """Route a tool call from Claude to the correct implementation."""
    handlers = {
        "web_search": _web_search,
        "fetch_url": _fetch_url,
        "proxycurl_linkedin": _proxycurl_linkedin,
        "apollo_enrich": _apollo_enrich,
        "search_news": _search_news,
    }
    handler = handlers.get(name)
    if handler is None:
        return f"[ERROR] Unknown tool: {name}"
    try:
        return handler(**tool_input)
    except Exception as exc:
        return f"[ERROR] Tool '{name}' failed: {exc}"


# ---------------------------------------------------------------------------
# Implementations
# ---------------------------------------------------------------------------

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _web_search(query: str, max_results: int = 5) -> str:
    """DuckDuckGo HTML scrape — no API key required."""
    max_results = min(max_results, 10)
    url = "https://html.duckduckgo.com/html/"
    try:
        resp = httpx.post(
            url,
            data={"q": query, "b": ""},
            headers=_HEADERS,
            follow_redirects=True,
            timeout=15,
        )
        resp.raise_for_status()
    except httpx.HTTPError as e:
        return f"[ERROR] Search request failed: {e}"

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []
    for result in soup.select(".result")[:max_results]:
        title_el = result.select_one(".result__title")
        snippet_el = result.select_one(".result__snippet")
        link_el = result.select_one(".result__url")

        title = title_el.get_text(strip=True) if title_el else "No title"
        snippet = snippet_el.get_text(strip=True) if snippet_el else ""
        link = link_el.get_text(strip=True) if link_el else ""

        results.append(f"Title: {title}\nURL: {link}\nSnippet: {snippet}")

    if not results:
        return "No results found."
    return "\n\n---\n\n".join(results)


def _fetch_url(url: str, max_chars: int = 3000) -> str:
    """Fetch a URL and return cleaned plain text."""
    try:
        resp = httpx.get(url, headers=_HEADERS, follow_redirects=True, timeout=15)
        resp.raise_for_status()
    except httpx.HTTPError as e:
        return f"[ERROR] Could not fetch {url}: {e}"

    soup = BeautifulSoup(resp.text, "html.parser")

    # Remove noise elements
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
        tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    # Collapse excessive blank lines
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cleaned = "\n".join(lines)

    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars] + f"\n\n[... truncated at {max_chars} chars]"

    return cleaned or "[No readable content found at this URL]"


def _proxycurl_linkedin(linkedin_url: str) -> str:
    """Fetch LinkedIn profile data via Proxycurl API."""
    api_key = os.getenv("PROXYCURL_API_KEY")
    if not api_key:
        return (
            "[INFO] PROXYCURL_API_KEY not set. Falling back to web search. "
            "Set the key in .env to enable structured LinkedIn enrichment."
        )

    try:
        resp = httpx.get(
            "https://nubela.co/proxycurl/api/v2/linkedin",
            params={"url": linkedin_url, "use_cache": "if-present"},
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPError as e:
        return f"[ERROR] Proxycurl request failed: {e}"

    # Format the most relevant fields
    parts = []
    if data.get("full_name"):
        parts.append(f"Name: {data['full_name']}")
    if data.get("headline"):
        parts.append(f"Headline: {data['headline']}")
    if data.get("summary"):
        parts.append(f"About: {textwrap.shorten(data['summary'], 500)}")
    if data.get("country_full_name"):
        parts.append(f"Location: {data['country_full_name']}")

    experiences = data.get("experiences", [])
    if experiences:
        parts.append("\nExperience:")
        for exp in experiences[:4]:
            title = exp.get("title", "")
            company = exp.get("company", "")
            duration = f"{exp.get('starts_at', {}).get('year', '')}–{exp.get('ends_at', {}).get('year', 'present')}"
            desc = textwrap.shorten(exp.get("description", ""), 200)
            parts.append(f"  - {title} @ {company} ({duration}): {desc}")

    skills = data.get("skills", [])
    if skills:
        parts.append(f"\nSkills: {', '.join(skills[:10])}")

    activities = data.get("activities", [])
    if activities:
        parts.append("\nRecent LinkedIn activity:")
        for act in activities[:3]:
            parts.append(f"  - {textwrap.shorten(act.get('title', ''), 150)}")

    return "\n".join(parts) if parts else "[No data returned from Proxycurl]"


def _apollo_enrich(email: str, company_domain: str = "") -> str:
    """Enrich a contact via Apollo.io People Match API."""
    api_key = os.getenv("APOLLO_API_KEY")
    if not api_key:
        return (
            "[INFO] APOLLO_API_KEY not set. Set the key in .env to enable Apollo enrichment."
        )

    payload: dict[str, Any] = {"api_key": api_key, "email": email}
    if company_domain:
        payload["domain"] = company_domain

    try:
        resp = httpx.post(
            "https://api.apollo.io/v1/people/match",
            json=payload,
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPError as e:
        return f"[ERROR] Apollo request failed: {e}"

    person = data.get("person", {})
    if not person:
        return "[INFO] Apollo returned no match for this contact."

    parts = []
    if person.get("name"):
        parts.append(f"Name: {person['name']}")
    if person.get("title"):
        parts.append(f"Title: {person['title']}")
    if person.get("departments"):
        parts.append(f"Department: {', '.join(person['departments'])}")
    if person.get("seniority"):
        parts.append(f"Seniority: {person['seniority']}")

    org = person.get("organization", {})
    if org:
        parts.append(f"\nCompany: {org.get('name', '')}")
        if org.get("estimated_num_employees"):
            parts.append(f"Size: ~{org['estimated_num_employees']} employees")
        if org.get("industry"):
            parts.append(f"Industry: {org['industry']}")
        if org.get("short_description"):
            parts.append(f"About: {textwrap.shorten(org['short_description'], 300)}")
        if org.get("latest_funding_stage"):
            parts.append(f"Funding stage: {org['latest_funding_stage']}")
        if org.get("total_funding"):
            parts.append(f"Total funding: ${org['total_funding']:,}")
        techs = org.get("current_technologies", [])
        if techs:
            tech_names = [t.get("name", "") for t in techs[:8]]
            parts.append(f"Tech stack: {', '.join(tech_names)}")

    return "\n".join(parts) if parts else "[No enrichment data returned from Apollo]"


def _search_news(company_or_topic: str, focus: str = "general", max_results: int = 5) -> str:
    """Targeted news search using DuckDuckGo with focus keywords."""
    focus_keywords = {
        "funding": "funding round raised million investment",
        "product": "product launch release update feature announcement",
        "executive": "CEO CTO hired appointed joined leadership",
        "regulatory": "regulation compliance law ruling enforcement",
        "general": "",
    }
    suffix = focus_keywords.get(focus, "")
    query = f"{company_or_topic} {suffix}".strip()
    # Bias toward recent results
    query += " 2024 OR 2025 OR 2026"
    return _web_search(query, max_results=max_results)
