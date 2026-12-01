from pathlib import Path

import pytest

from main import extract_book

FIXTURES = Path(__file__).parent / "fixtures"
URL = "https://books.toscrape.com/catalogue/test_1/index.html"
SOURCE = "https://books.toscrape.com/catalogue/page-1.html"


def load(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("description", None),
        ("product_url", URL),
        ("title", "Test Book"),
        ("price_text", "£10.50"),
        ("availability_text", "In stock (3 available)"),
        ("rating_text", "Two"),
        ("source_page", SOURCE),
    ],
)
def test_missing_description_is_none(key: str, value: str | None):
    record = extract_book(load("book_no_description.html"), URL, SOURCE)
    assert len(record) == 8


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("description", "A description with padding."),
        ("price_text", "£1,051.77"),
        ("availability_text", "In stock (22 available)"),
    ],
)
def test_extra_whitespace_is_cleaned(key: str, value: str):
    record = extract_book(load("book_messy_whitespace.html"), URL, SOURCE)
    assert record[key] == value
