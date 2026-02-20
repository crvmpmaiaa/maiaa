"""Core data models for the maiaa pipeline."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, HttpUrl, field_validator


class Prospect(BaseModel):
    name: str
    email: str
    company: str
    title: str
    linkedin_url: str | None = None
    company_url: str | None = None
    notes: str | None = None

    @property
    def slug(self) -> str:
        """URL-safe identifier for file naming."""
        import re
        raw = f"{self.name}_{self.company}".lower()
        return re.sub(r"[^a-z0-9]+", "_", raw).strip("_")


class Signal(BaseModel):
    type: Literal[
        "linkedin_post",
        "linkedin_profile",
        "company_news",
        "funding",
        "product_launch",
        "hiring",
        "industry_trend",
        "compliance_change",
        "social_media",
        "other",
    ]
    content: str
    source_url: str | None = None
    relevance_score: float = 0.5  # 0.0–1.0; higher = more relevant


class ProspectResearch(BaseModel):
    prospect: Prospect
    signals: list[Signal]
    synthesis: str  # Claude's narrative summary of all signals
    enrichment_source: Literal["proxycurl", "apollo", "web_search", "manual"] = "web_search"


class ProspectPersona(BaseModel):
    prospect: Prospect
    role_summary: str               # Who this person is professionally
    pain_points: list[str]          # Top 3 inferred pain points (specific, not generic)
    why_our_solution: str           # Specific fit narrative for THIS prospect
    hook_signal: str                # The single best signal to lead with
    tone: Literal["conversational", "formal", "technical"] = "conversational"


class Email(BaseModel):
    step: int                       # 1 = initial, 2 = follow-up 1, etc.
    subject: str
    body: str
    send_delay_days: int            # Days after previous email (0 for first)
    signal_used: str | None = None  # Which signal this email references


class EmailSequence(BaseModel):
    prospect: Prospect
    persona: ProspectPersona
    emails: list[Email]
    model_used: str
    generated_at: str = ""

    def model_post_init(self, __context: object) -> None:
        if not self.generated_at:
            self.generated_at = datetime.utcnow().isoformat() + "Z"


class SenderConfig(BaseModel):
    name: str
    title: str
    company: str
    tone: Literal["conversational", "formal", "technical"] = "conversational"
    signature: str = ""


class OfferingConfig(BaseModel):
    product_name: str
    one_liner: str                  # "We help [ICP] achieve [outcome] by [mechanism]"
    target_icp: str                 # Ideal customer profile description
    key_benefits: list[str]
    pain_points_we_solve: list[str]
    sender: SenderConfig
    email_sequence_length: int = 4  # How many emails to generate
    model: str = "claude-sonnet-4-6"
