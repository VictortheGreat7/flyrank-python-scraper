# Polite Books Scraper

A small, polite scraping pipeline: it downloads the first three catalogue pages of Books to Scrape, visits all 60 book pages, turns the HTML into clean, schema-checked JSON, survives a broken page, and ends every run with a report.

## Target Classification

- **Site**: [books.toscrape.com](https://books.toscrape.com/)
- **Why**: To learn to scrape
- **Scope**: The first 3 catalogue pages only
- **Data Collected**: Book title, URL, listed price, availability, rating, description, source page and fetch time.

It is fine to scrape this data because the site is designed for scraping practice and testing. I will not reuse this code on another site without checking its rules and terms first.

## Robots Check

I requested `https://books.toscrape.com/robots.txt` once on September 8th 2026. It returned HTTP 404, so: no robots file found.

## Lane and Setup

- **Python lane**: Python 3.14+, requests, Beautiful Soup, Pydantic, and the built-in json module.

1. Clone the repo
2. Install [uv](https://docs.astral.sh/uv/)
3. Run `uv sync` to install dependencies
4. Run the scraper:

```sh
uv run src/main.py
```

A first run makes 63 real requests with a polite delay, so it takes about a minute and a half. Later runs read from the cache and finish in a couple of seconds.

### Optional flags

```sh
uv run src/main.py --inject-fake-url
```

Adds one made-up book URL to prove failures are handled. The run should still finish with 60 valid records and `failed_pages: 1`, and `output/fetch-log.jsonl` should show the 404 was tried once and not retried.

```sh
uv run src/main.py --render-dashboard
```

Also writes `output/dashboard.html`, a small page with the record count, price range, failures, and when the last run happened.

## Outputs

All files are written to `output/`:

| File | Contents |
| --- | --- |
| `books.json` | The 60 validated, unique records |
| `errors.json` | Records that failed validation or extraction, and the reason |
| `run-report.json` | Counts, failures, cache hits, duration, and changes since the last run |
| `books.csv` | The same records as CSV see [Format Conversion](#format-conversion) |
| `hashes.json` | One hash per record, used for change detection |
| `fetch-log.jsonl` | One JSON line per fetch attempt (URL, attempt, status, outcome). |
| `dashboard.html` | Only with `--render-dashboard` |

Downloaded pages are cached in `cache/`, which is not committed.

## Book Record Schema

```python
class BookRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    product_url: str = Field(pattern=r"^https://")
    price_text: str = Field(min_length=1)
    price_gbp: float = Field(ge=0)
    availability_text: str = Field(min_length=1)
    rating_text: Literal["One", "Two", "Three", "Four", "Five"]
    description: str | None = None
    source_page: str = Field(pattern=r"^https://")
    fetched_at: datetime
```

| Column | Type | Purpose | Required |
| --- | --- | --- | --- |
| Title | string | Book title | Yes |
| Product URL | string (with `^https://` pattern) | The book's product page, used as its identity | Yes |
| Price Text | string | The price as shown on the page | Yes |
| Price GBP | float | The price as a number in pounds, parsed from Price Text | Yes |
| Availability Text | string | Availability and quantity in stock | Yes |
| Rating Text | Literal("One" through to "Five") | The book's star rating | Yes |
| Description | string, or null if the page has none | The book's description | Optional |
| Source Page | string (with `^https://` pattern) | The catalogue page where the book's URL was found | Yes |
| Fetched At | timestamp | When the page was extracted | Yes |

## Politeness Rules

- **User-Agent**: `FlyRankInternshipA9/1.0 (+repo_link)`
- **Delay**: 0.6 seconds after every real request (no delay for cache hits)
- **Timeout**: 10 seconds per request
- **Status**: only a 200 counts as success
- **Cache**: pages are saved in `cache/`, so development re-runs don't re-request them

### Retry rules

- Up to 4 attempts (`MAX_ATTEMPTS`) on a timeout, connection error, 5xx or 429.
- No retry on 403, 404 or any other status.
- Exponential backoff (about 1 s, 2 s, 4 s) with random jitter.
- `Retry-After` is obeyed when present; if it asks for more than 60 seconds, the scraper gives up on that page.
- Every attempt is logged to `output/fetch-log.jsonl`. `fetch-log.jsonl` is append-only. Each run is bracketed by `run_start` and `run_end` events sharing a `run_id`.

## Example Run Report

From a clean first run, before change detection was added (a first run today also includes a `changes` block with `"new": 60`):

```json
{
  "started_at": "2026-11-30T13:12:54.806339+00:00",
  "duration_seconds": 97.08,
  "pages_fetched": 63,
  "cache_hits": 0,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0
}
```

No browser is needed: the data is already in the HTML the server sends, so plain HTTP requests are enough and a browser would only add cost.

## Changes Since Last Run

Each record is hashed (all fields except `fetched_at`) and the hashes are saved in `output/hashes.json`. The next run compares against them and reports how many records are new, changed, unchanged, or gone.

This report is from a run where I edited `hashes.json` on purpose to simulate changes, since the sandbox site never changes:

```json
{
  "started_at": "2026-11-30T14:48:25.672856+00:00",
  "duration_seconds": 1.51,
  "pages_fetched": 0,
  "cache_hits": 63,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0,
  "changes": {
    "new": 2,
    "changed": 1,
    "unchanged": 57,
    "gone": 2
  }
}
```

## Format Conversion

Each run also writes `output/books.csv`. CSV has no null, so a missing description is written as an empty cell, which can't be told apart from an empty string. Every value is plain text, so `price_gbp` and `fetched_at` have to be parsed again before use in something like Excel.

## Tests

Run the parser fixture tests (no network needed):

```sh
uv run pytest
```

`tests/test_fixtures.py` runs `extract_book()` against two small saved HTML files in `tests/fixtures/` and checks that:

- a book page with no description gives `description: null`, while the other fields are still extracted
- extra whitespace in the page's text is collapsed to single spaces

## Limitations

- `fetched_at` records when a page was extracted, not when it was downloaded, so records read from the cache carry the extraction time.
- The selectors are tied to this site's current HTML layout.
- Requests run one at a time.
- A cached page is trusted if its file exists and is not empty, however old it is.

## Ethics Note

If an official API exists, I use it instead of scraping. I don't try to get around logins, paywalls or blocks, and I collect only the fields I actually need.
