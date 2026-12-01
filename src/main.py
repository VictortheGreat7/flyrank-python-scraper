from csv import DictWriter
from datetime import UTC, datetime
from email import utils
from hashlib import sha256 as hash256
from html import escape
from json import dumps as jsondump
from json import loads as jsonload
from pathlib import Path
from random import uniform
from sys import argv
from time import monotonic, sleep
from typing import Literal
from urllib.parse import urljoin, urlparse
from uuid import uuid4

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DASHBOARD_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Scraper dashboard</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 2rem; background: #f6f7f9; color: #1c1e21; }
  h1 { margin-bottom: 1.5rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; }
  .card { background: #fff; border-radius: 8px; padding: 1rem 1.25rem; box-shadow: 0 1px 3px rgba(0,0,0,.1); }
  .card h2 { font-size: .8rem; text-transform: uppercase; color: #65676b; margin: 0 0 .5rem; }
  .card p { font-size: 1.4rem; margin: 0; }
  .bad p { color: #c0392b; }
</style>
</head>
<body>
<h1>Books scraper: last run</h1>
<div class="grid">
__CARDS__
</div>
</body>
</html>
"""

HEADERS = {
    "User-Agent": "FlyRankInternshipA9/1.0 (+https://github.com/VictortheGreat7/flyrank-python-scraper)"
}
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
START_URL = "https://books.toscrape.com/catalogue/page-1.html"
MAX_PAGES = 3
DELAY_SECONDS = 0.6
STATS = {"pages_fetched": 0, "cache_hits": 0}
INJECT_FAKE_URL = "--inject-fake-url" in argv
RENDER_DASHBOARD = "--render-dashboard" in argv
HASHES_PATH = OUTPUT_DIR / "hashes.json"
HASH_EXCLUDE = {"fetched_at"}
MAX_ATTEMPTS = 4
BACKOFF_BASE = 1.0
RETRY_AFTER_CAP = 60.0
RETRYABLE_STATUS = {429} | set(range(500, 600))
LOG_PATH = OUTPUT_DIR / "fetch-log.jsonl"
RUN_ID = uuid4().hex[:8]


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


FIELDS = list(BookRecord.model_fields)


class FetchError(Exception):
    pass


def cache_path_for(url):
    path = urlparse(url).path.strip("/")
    return CACHE_DIR / (path.replace("/", "__") or "index")


def backoff_seconds(attempt):
    delay = BACKOFF_BASE * 2 ** (attempt - 1)
    return delay + uniform(0, delay * 0.25)


def parse_retry_after(value):
    if not value:
        return None

    value = value.strip()

    if value.isdigit():
        return float(value)

    try:
        when = utils.parsedate_to_datetime(value)
    except TypeError, ValueError:
        return None

    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)

    return max(0.0, (when - datetime.now(UTC)).total_seconds())


def log_event(**fields):
    fields["ts"] = datetime.now(UTC).isoformat()
    fields["run_id"] = RUN_ID
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(jsondump(fields, ensure_ascii=False) + "\n")


def fetch_page(url):
    cache_path = cache_path_for(url)
    if cache_path.exists() and cache_path.stat().st_size > 0:
        STATS["cache_hits"] += 1
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT {cache_path.name} ({len(html)} chars)")
        return html

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
        except (requests.Timeout, requests.ConnectionError) as e:
            status, retry_after = None, None
            reason = type(e).__name__
        else:
            status = response.status_code
            if status == 200:
                log_event(
                    event="fetch", url=url, attempt=attempt, status=200, outcome="ok"
                )
                break
            retry_after = parse_retry_after(response.headers.get("Retry-After"))
            reason = f"status {status}"

        retryable = status is None or status in RETRYABLE_STATUS
        too_long = retry_after is not None and retry_after > RETRY_AFTER_CAP

        if not retryable or too_long or attempt == MAX_ATTEMPTS:
            log_event(
                event="fetch",
                url=url,
                attempt=attempt,
                status=status,
                outcome="failed",
                reason=reason,
            )
            raise FetchError(f"{reason} for {url} after {attempt} attempts(s)")

        wait = retry_after if retry_after is not None else backoff_seconds(attempt)
        log_event(
            event="fetch",
            url=url,
            attempt=attempt,
            status=status,
            outcome="retry",
            reason=reason,
            wait_seconds=round(wait, 2),
        )
        sleep(wait)

    response.encoding = "utf-8"
    html = response.text

    tmp_path = cache_path.with_suffix(".tmp")
    tmp_path.write_text(html, encoding="utf-8")
    tmp_path.replace(cache_path)

    STATS["pages_fetched"] += 1
    print(f"FETCH {cache_path.name} ({len(html)} chars)")
    sleep(DELAY_SECONDS)
    return html


def dedupe(items):
    unique = {}
    for item in items:
        unique.setdefault(item["product_url"], item)

    return list(unique.values())


def discover_book_urls():
    page_url = START_URL
    pages = 0
    discovered = []
    while page_url and pages < MAX_PAGES:
        soup = BeautifulSoup(fetch_page(page_url), "html.parser")
        pages += 1
        for a in soup.select("article.product_pod h3 a"):
            discovered.append(
                {
                    "product_url": urljoin(page_url, a["href"]),
                    "source_page": page_url,
                }
            )

        next_a = soup.select_one("li.next a")
        page_url = urljoin(page_url, next_a["href"]) if next_a else None

    discovered_books = dedupe(discovered)
    print(
        f"catalogue_pages={pages}, discovered={len(discovered)}, unique_urls={len(discovered_books)}"
    )

    return discovered_books


def clean_text(tag):
    return " ".join(tag.split())


def extract_book(html, product_url, source_page):
    soup = BeautifulSoup(html, "html.parser")
    main = soup.select_one("div.product_main")

    rating_tag = main.select_one("p.star-rating")
    desc_tag = soup.select_one("#product_description + p")

    title = clean_text(main.select_one("h1").get_text())
    price_text = clean_text(main.select_one("p.price_color").get_text())
    availability_text = clean_text(main.select_one("p.availability").get_text())
    rating_text = next(c for c in rating_tag["class"] if c != "star-rating")
    description = clean_text(desc_tag.get_text()) if desc_tag else None
    fetched_at = datetime.now(UTC).isoformat()

    return {
        "title": title,
        "product_url": product_url,
        "price_text": price_text,
        "availability_text": availability_text,
        "rating_text": rating_text,
        "description": description,
        "source_page": source_page,
        "fetched_at": fetched_at,
    }


def parse_price(price_text):
    return float(price_text.replace("£", "").replace(",", "").strip())


def normalize(raw):
    clean = dict(raw)
    clean["price_gbp"] = parse_price(raw["price_text"])
    return clean


def write_json(path, data):
    path.write_text(
        jsondump(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def validate_records(raw_records):
    valid, errors = [], []

    for raw in raw_records:
        try:
            clean = normalize(raw)
            book = BookRecord.model_validate(clean)
            valid.append(book.model_dump(mode="json"))
        except ValidationError as e:
            errors.append(
                {
                    "product_url": raw.get("product_url"),
                    "error": e.errors(
                        include_url=False, include_context=False, include_input=False
                    ),
                }
            )
        except ValueError as e:
            errors.append(
                {
                    "product_url": raw.get("product_url"),
                    "error": str(e),
                }
            )

    return valid, errors


def record_hash(record):
    content = {k: v for k, v in record.items() if k not in HASH_EXCLUDE}
    canonical = jsondump(content, sort_keys=True, ensure_ascii=False)
    return hash256(canonical.encode("utf-8")).hexdigest()


def load_previous_hashes():
    if HASHES_PATH.exists():
        return jsonload(HASHES_PATH.read_text(encoding="utf-8"))
    return {}


def diff_runs(previous, records):
    current = {r["product_url"]: record_hash(r) for r in records}

    new = [u for u in current if u not in previous]
    gone = [u for u in previous if u not in current]
    changed = [u for u in current if u in previous and current[u] != previous[u]]
    unchanged = [u for u in current if u in previous and current[u] == previous[u]]

    return current, {
        "new": len(new),
        "changed": len(changed),
        "unchanged": len(unchanged),
        "gone": len(gone),
    }


def render_dashboard(records, report):
    prices = [r["price_gbp"] for r in records]
    price_range = f"£{min(prices):.2f} to £{max(prices):.2f}" if prices else "n/a"

    cards = [
        ("Records", report["valid_records"], False),
        ("Price range", price_range, False),
        ("Invalid records", report["invalid_records"], report["invalid_records"] > 0),
        ("Failed pages", report["failed_pages"], report["failed_pages"] > 0),
        ("Last run (UTC)", report["started_at"][:19].replace("T", " "), False),
        ("Duration", f"{report['duration_seconds']} s", False),
    ]
    html_cards = "\n".join(
        f'<div class="card{" bad" if bad else ""}">'
        f"<h2>{escape(label)}</h2><p>{escape(str(value))}</p></div>"
        for label, value, bad in cards
    )
    return DASHBOARD_TEMPLATE.replace("__CARDS__", html_cards)


def main():
    log_event(
        event="run_start",
        flags=[a for a in argv[1:] if a.startswith("--")],
        max_attempts=MAX_ATTEMPTS,
        delay_seconds=DELAY_SECONDS,
    )
    started_at = datetime.now(UTC)
    t0 = monotonic()

    raw_records, failed_urls, extract_errors, valid, errors, clean_records, changes = (
        [],
        [],
        [],
        [],
        [],
        [],
        {},
    )

    try:
        discovered_books = discover_book_urls()
        if INJECT_FAKE_URL:
            discovered_books.append(
                {
                    "product_url": "https://books.toscrape.com/catalogue/this-book-does-not-exist_999/index.html",
                    "source_page": START_URL,
                }
            )

        for book in discovered_books:
            try:
                html = fetch_page(book["product_url"])
                raw_records.append(
                    extract_book(html, book["product_url"], book["source_page"])
                )
            except FetchError as e:
                print(f"FAILED {e}")
                failed_urls.append(book["product_url"])
            except (AttributeError, StopIteration, TypeError) as e:
                extract_errors.append(
                    {
                        "product_url": book["product_url"],
                        "error": f"extract failed: {e}",
                    }
                )

        print(f"detail_pages={len(raw_records)}")

        valid, errors = validate_records(raw_records)
        errors = extract_errors + errors
        clean_records = dedupe(valid)

        write_json(OUTPUT_DIR / "books.json", clean_records)
        write_json(OUTPUT_DIR / "errors.json", errors)

        print(f"records={len(clean_records)}")

        previous = load_previous_hashes()
        current, changes = diff_runs(previous, clean_records)
        write_json(HASHES_PATH, current)

        with open(OUTPUT_DIR / "books.csv", "w", newline="", encoding="utf-8-sig") as f:
            writer = DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            for record in clean_records:
                writer.writerow(
                    {k: ("" if v is None else v) for k, v in record.items()}
                )
    finally:
        report = {
            "started_at": started_at.isoformat(),
            "duration_seconds": round(monotonic() - t0, 2),
            "pages_fetched": STATS["pages_fetched"],
            "cache_hits": STATS["cache_hits"],
            "valid_records": len(clean_records),
            "invalid_records": len(errors),
            "failed_pages": len(failed_urls),
            "changes": changes,
        }

        write_json(OUTPUT_DIR / "run-report.json", report)
        if RENDER_DASHBOARD:
            (OUTPUT_DIR / "dashboard.html").write_text(
                render_dashboard(clean_records, report), encoding="utf-8"
            )

        log_event(
            event="run_end", **{k: v for k, v in report.items() if k != "started_at"}
        )


if __name__ == "__main__":
    main()
