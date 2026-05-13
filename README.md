# Meta Ads Library Scraper

A Python scraper for the public [Meta Ads Library](https://www.facebook.com/ads/library/). Search by keyword, Facebook page URL, or page slug; collect structured ad records; export to CSV or JSON.

## Approach

The scraper drives a headless Chromium instance via [Playwright](https://playwright.dev/python/) and **intercepts the page's internal GraphQL responses** rather than parsing the rendered DOM. Each response handler walks the JSON tree looking for ad-record shapes and normalizes them into a single `Ad` dataclass. This is more durable than DOM scraping (visual changes don't break parsing) but still fragile to schema renames — handled by treating missing fields as `None` rather than crashing.

### Why a UI scraper and not the official API?

Meta exposes an official Ad Library API, but it only covers:
- Political and social-issue ads, globally
- All ad categories, but only for ads delivered to the EU (Digital Services Act requirement)

It does **not** cover non-EU commercial ads, which is the bulk of the Ads Library. Since the brief asks for keyword/page search across the library and lists "scraping ability" as an explicit eval criterion, this implementation scrapes the public UI. The API would be the right answer for political-only or EU-only workloads in production.

## Layout

```
meta_ads_scraper/
  models.py       # Ad dataclass — normalized output schema
  search.py       # Parses keyword / URL / slug input, builds library URL
  parser.py       # Heuristic GraphQL-response → Ad normalizer
  scraper.py      # Playwright orchestration, scroll pagination, block detection
  retry.py        # Exponential-backoff retry decorator
  exporters.py    # CsvExporter, JsonExporter
  config.py       # Settings from env vars
  cli.py          # argparse entry point
tests/
  fixtures/       # Sample GraphQL response for parser tests
  test_*.py
```

## Setup

Requires Python 3.10+. Cross-platform (tested on Windows; macOS and Linux supported).

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
cp .env.example .env
```

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -e ".[dev]"
playwright install chromium
copy .env.example .env
```

## Usage

### Web UI (recommended — cross-platform)

```bash
python -m meta_ads_scraper.web
# or, if the package was installed after pyproject.toml registered the entry point:
meta-ads-scraper-web
```

Then open http://127.0.0.1:5005 in any browser (Chrome, Firefox, Safari, Edge — all work on Windows, macOS, Linux).

The page has a form for **query**, **search mode**, **max ads**, **country**, **ad category**, and **output format (CSV/JSON)**. When the scrape finishes the result downloads through your browser using the standard download dialog — no typed paths needed. To choose where each download is saved, enable "Ask where to save each file before downloading" in your browser settings (Chrome: `chrome://settings/downloads`).

### CLI

```bash
# Keyword search
meta-ads-scraper "running shoes" --limit 50 --format json

# By Facebook page URL
meta-ads-scraper "https://www.facebook.com/nike" --mode url --format csv

# By page slug
meta-ads-scraper "nike" --mode slug --limit 25

# Country filter, headful (watch the browser)
meta-ads-scraper "election" --country US --headful -v
```

CLI output defaults to `./output/<mode>-<query>.<format>`; override with `--output`.

### Search modes

| Mode      | Input                                            | Resolved to                            |
|-----------|--------------------------------------------------|----------------------------------------|
| `keyword` | Free-text keyword                                | `q=<keyword>&search_type=keyword_unordered` |
| `url`     | Any Facebook page URL (`facebook.com/nike`, `profile.php?id=…`, `/pages/Name/123`) | Page ID or slug, used as `view_all_page_id` or `q` |
| `slug`    | A page handle (`nike`, `@nike`)                  | `q=<slug>&search_type=keyword_unordered`. Numeric slugs are treated as page IDs. |

## Data schema

Each ad is exported as an `Ad` record:

```
ad_archive_id, page_id, page_name, page_profile_url, snapshot_url,
start_date, end_date, is_active,
creative_body, creative_link_caption, creative_link_title, creative_link_description,
cta_text, cta_type,
publisher_platforms, languages, countries,
currency, spend_lower, spend_upper, impressions_lower, impressions_upper,
media_urls
```

CSV exports flatten list fields with `|` separators; JSON preserves them as arrays.

## Reliability

- **Retries**: nav and rate-limit errors retry with exponential backoff + jitter (`with_retries` decorator). `BlockedError` is never retried — the scraper exits cleanly so the caller can intervene.
- **Pagination**: infinite-scroll until either `--limit` ads are collected or three consecutive scrolls yield no new ads.
- **Block detection**: scans for "temporarily blocked" / "too many requests" interstitials and redirects to `/checkpoint` or `/login`; surfaces these as distinct exceptions.
- **Parse safety**: the parser walks the response tree heuristically; unknown shapes return an empty list rather than raising, so one bad payload can't kill a run.

## Testing

```powershell
pytest
```

Unit tests cover URL/slug parsing, GraphQL response normalization (against a saved fixture), retry/backoff behavior, and exporter output. Live browser tests are intentionally omitted — Meta's bot detection makes them flaky CI signal; the Loom walkthrough is the live-validation channel.

## Known limitations

- **Bot detection**: Meta will occasionally challenge headless sessions. The scraper detects this and exits with `BlockedError`. Workarounds in production: residential proxies, [playwright-stealth](https://github.com/AtuboDad/playwright_stealth), or a long-lived authenticated profile (also brings ToS exposure — see below).
- **Schema drift**: the GraphQL parser is heuristic. If Meta renames the ad-archive field, parser tests will catch it but live runs will return empty until the field set is updated.
- **Rate limits**: no published threshold; the scraper paces itself with `SCRAPER_SCROLL_PAUSE_MS` (default 1.5s) and backs off on rate-limit signals.
- **Coverage**: the public Ads Library exposes commercial and political ads worldwide. Some metrics (impressions, spend ranges) are only populated for political/issue ads or EU deliveries — commercial ads outside the EU will have those fields as `None`.

## Legal note

The Jan 2024 ruling in *Meta v. Bright Data* (N.D. Cal.) found that Meta's terms do not prohibit logged-off scraping of public pages. This scraper operates logged-off. It is intended for research and competitive analysis; for production data use, the official Ad Library API (where it covers your scope) or a researcher-tier agreement via [CASD](https://transparency.meta.com/researchtools/meta-content-library/) are the durable paths.

## Alternatives considered

| Option | Why not |
|--------|---------|
| **Meta Ad Library API** | Doesn't cover non-EU commercial ads. Right answer for political/EU-only workloads. |
| **Ad Library Report CSV** | Pre-aggregated; political-only; not searchable per-ad. |
| **Third-party providers (Apify, etc.)** | Defeats the purpose of "testing your scraping ability." Right answer for production scale. |
| **DOM parsing** | More brittle to visual changes than GraphQL interception, and the GraphQL data is already structured. |
