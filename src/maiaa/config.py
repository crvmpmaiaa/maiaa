"""Load and validate configuration files (offering YAML, prospect CSV)."""

from __future__ import annotations

import csv
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .models import OfferingConfig, Prospect, SenderConfig

load_dotenv()


def load_offering(path: str | Path) -> OfferingConfig:
    """Load and validate an offering config from a YAML file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Offering config not found: {path}")

    with path.open() as f:
        raw = yaml.safe_load(f)

    # Normalise sender block
    sender_raw = raw.pop("sender", {})
    sender = SenderConfig(**sender_raw)

    return OfferingConfig(sender=sender, **raw)


def load_prospects(path: str | Path) -> list[Prospect]:
    """Load prospects from a CSV file.

    Expected columns (case-insensitive):
      name, email, company, title
    Optional columns:
      linkedin_url, company_url, notes
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Prospects file not found: {path}")

    prospects = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # Normalise header case
        if reader.fieldnames is None:
            raise ValueError("CSV file appears empty")
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]

        required = {"name", "email", "company", "title"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(
                f"Prospect CSV is missing required columns: {', '.join(sorted(missing))}"
            )

        for i, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items()}
            if not any(row.values()):
                continue  # skip blank rows
            try:
                prospects.append(
                    Prospect(
                        name=row["name"],
                        email=row["email"],
                        company=row["company"],
                        title=row["title"],
                        linkedin_url=row.get("linkedin_url") or None,
                        company_url=row.get("company_url") or None,
                        notes=row.get("notes") or None,
                    )
                )
            except Exception as exc:
                raise ValueError(f"Invalid prospect on CSV row {i}: {exc}") from exc

    if not prospects:
        raise ValueError("Prospect CSV contains no valid rows")

    return prospects


def get_anthropic_client():
    """Return an initialised Anthropic client, raising clearly if key is missing."""
    import anthropic

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY is not set. Add it to your .env file or environment."
        )
    return anthropic.Anthropic(api_key=api_key)


def resolve_model(offering: OfferingConfig) -> str:
    """Pick the model to use — env var takes priority, then offering config, then default."""
    return os.getenv("MAIAA_MODEL") or offering.model or "claude-sonnet-4-6"
