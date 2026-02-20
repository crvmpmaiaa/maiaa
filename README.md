# maiaa — AI Cold Email Outreach Agent

Generates hyper-personalized, multi-step cold email sequences for every prospect in your list — no templates, no prompt engineering needed.

## How it works

1. **Research** — A Claude-powered research agent gathers 5-10 signals per prospect: LinkedIn profile, company news, funding rounds, product launches, industry trends
2. **Persona** — A persona agent synthesises the signals into a pain-point profile and a "why us?" narrative specific to this prospect
3. **Write** — An email writer agent crafts a 3-5 email sequence that references real, specific signals. No opener clichés. Clear CTAs.

## Setup

```bash
pip install -e .
cp .env.example .env
# Add your ANTHROPIC_API_KEY (required)
# Add PROXYCURL_API_KEY for LinkedIn enrichment (optional but recommended)
```

## Usage

### Generate sequences for a list of prospects

```bash
maiaa run --prospects examples/prospects.csv --offering examples/offering.yaml
```

### Generate for a single prospect interactively

```bash
maiaa run-one --name "Jane Smith" --company "Acme Corp" --offering examples/offering.yaml
```

### Validate your prospect CSV before running

```bash
maiaa validate --prospects examples/prospects.csv
```

### Pretty-print a generated sequence

```bash
maiaa inspect output/jane_smith_acme_corp.json
```

### Create your offering config interactively

```bash
maiaa setup
```

## Input format

### `prospects.csv`

```csv
name,email,company,title,linkedin_url,company_url,notes
Jane Smith,jane@acme.com,Acme Corp,VP of Sales,https://linkedin.com/in/janesmith,https://acme.com,
```

### `offering.yaml`

See `examples/offering.yaml` for the full schema.

## Output

Each prospect gets two files in `./output/`:

- `{slug}.json` — Full structured sequence (prospect, persona, all emails)
- `{slug}.md` — Human-readable version for easy copy-paste into your outreach tool

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | Your Anthropic API key |
| `PROXYCURL_API_KEY` | No | Proxycurl key for LinkedIn enrichment |
| `APOLLO_API_KEY` | No | Apollo.io key (alternative to Proxycurl) |
| `MAIAA_MODEL` | No | Override Claude model (default: `claude-sonnet-4-6`) |
