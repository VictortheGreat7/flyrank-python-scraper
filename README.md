# Target Classification

- **Site**: [books.toscrape.com](https://books.toscrape.com/)
- **Why**: To learn to scrape
- **Scope**: The first 3 catalogue pages only
- **Data Collected**: Book title, URL, listed price, availability, rating, description, source page and fetch time.

It is fine to scrape the data because the site is designed for scraping practice and testing. I will not reuse this code on another site without checking its rules and terms first.

## Robots check

Requesting `https://books.toscrape.com/robots.txt` returned "no robots file found"

## Lane and Setup

- **Python lane**: Python 3.11+, requests, Beautiful Soup, Pydantic, json module.

### Instructions

- Clone the repo
- Install uv
- Run uv sync to install dependencies
- Then run this command:

```sh
uv run src/main.py
```

- Run this to add a fake book URL:

```sh
uv run src/main.py --inject-fake-url
```

- Run this if you want html for a tiny dashboard generated when run:

```sh
uv run src/main.py --render-dashboard
```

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
| Title | string | Book Title | Yes |
| Product URL | string (with `^https://` pattern) | Book's Product Page | Yes |
| Price Text | string | Book's Price as Text | Yes |
| Price GBP | float | Price as a number in pounds, parsed from Price Text | Yes |
| Availability Text | string | Book's availability and quantity in stock | Yes |
| Rating Text | Literal("One" through to "Five") | Book's rating | Yes |
| Description | string, or null if `None` | Book's description | Optional |
| Source Page | string (with `^https://` pattern) | Catalogue page where Book's Product URL was found | Yes |
| Fetched At | timestamp | Record's log of when the page was extracted | Yes |

## Politeness Rules

- User-Agent: FlyRankInternshipA9/1.0 (+repo link).
- Delay: 0.6 seconds between real requests (no delay for cache hits).
- Timeout: 10 seconds per request.
- Only the 200 status code counts as a success.
- One retry on a timeout, connection error or 5xx; no retry on 403 or 404.
- Pages are cached in `cache/` reducing re-requests.

## Limitations

- `fetched_at` records when a page was extracted, not when it was downloaded, so records read from cache carry the extraction time. Selectors are tied to this site's current HTML.
- Request run one at a time and only retry once.
- Cache existence is determined by name and non-emptiness, not age.

### Example Run Report

From a clean first run:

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

Records are also hashed to detect changes. Hashes are stored in `output/hashes.json` and changes are reported:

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

## Ethics Note

Use official public APIs when they exist. Don't bypass logins, paywalls or denied access and collect only what you need.

## Format Conversion

The program now also outputs a `books.csv`. A missing description is written as an empty cell. Since all values are text, `price_gbp` and `fetched_at` have to be parsed again if it's to be used in something like Excel.

## Tests

Run the parser tests (no network needed):

```sh
uv run pytest
```

The tests run `extract_book()` against small HTML files saved in `tests/fixtures/` and check:

- if a book page with no description gives `description: null` while still being able to extract the other fields and,
- if extracted text with extra whitespace is cleaned up.
