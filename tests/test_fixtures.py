from pathlib import Path

from main import extract_book

FIXTURES = Path(__file__).parent / "fixtures"
URL = "https://books.toscrape.com/catalogue/test_1/index.html"
SOURCE = "https://books.toscrape.com/catalogue/page-1.html"


def load(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_missing_description_is_none():
    record = extract_book(load("book_no_description.html"), URL, SOURCE)
    assert record["description"] is None
    assert record["title"] == "Test Book"
    assert len(record) == 8


def test_extra_whitespace_is_cleaned():
    record = extract_book(load("book_messy_whitespace.html"), URL, SOURCE)
    assert record["price_text"] == "£1,051.77"
    assert record["availability_text"] == "In stock (22 available)"
    assert record["description"] == "A description with padding."
