"""Модульные тесты и тесты на основе свойств для нормализации."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.normalize import (
    issn_check_digit_ok,
    normalize_doi,
    normalize_issn,
)

# Таблица обязательных случаев нормализации ISSN.
ISSN_CASES = [
    ("0040-6090", "00406090"),
    ("0012-365x", "0012365X"),
    ("0040 6090", "00406090"),
    ("1811-90266", None),
    ("АБВГДЕЖЗ", None),
    ("", None),
    (None, None),
]


@pytest.mark.parametrize("value, expected", ISSN_CASES)
def test_normalize_issn(value, expected):
    assert normalize_issn(value) == expected


def test_normalize_issn_removes_spaces_and_hyphens():
    assert normalize_issn(" 0040 - 6090 ") == "00406090"


@given(
    digits=st.text(
        alphabet="0123456789",
        min_size=7,
        max_size=7,
    ),
    check_digit=st.sampled_from(tuple("0123456789Xx")),
)
def test_normalize_issn_uppercases_check_digit(digits, check_digit):
    value = f"{digits[:4]}-{digits[4:]}{check_digit}"
    expected = digits + check_digit.upper()

    assert normalize_issn(value) == expected


# Таблица обязательных случаев нормализации DOI.
DOI_CASES = [
    ("10.1000/ABC", "10.1000/abc"),
    ("https://doi.org/10.1000/ABC", "10.1000/abc"),
    ("http://doi.org/10.1000/ABC", "10.1000/abc"),
    ("https://dx.doi.org/10.12345/XYZ", "10.12345/xyz"),
    ("http://dx.doi.org/10.12345/XYZ", "10.12345/xyz"),
    ("doi:10.5555/HELLO", "10.5555/hello"),
    ("  https://doi.org/10.1000/ABC  ", "10.1000/abc"),
    ("", None),
    (None, None),
    ("10.123/abc", None),
    ("10.1234567890/abc", None),
    ("11.1234/abc", None),
    ("10.1234/", None),
    ("https://doi.org/not-a-doi", None),
    ("10.1234/abc def", None),
]


@pytest.mark.parametrize("value, expected", DOI_CASES)
def test_normalize_doi(value, expected):
    assert normalize_doi(value) == expected


@given(
    doi=st.from_regex(
        r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/:+-]+",
        fullmatch=True,
    )
)
def test_normalize_doi_lowercases_and_is_idempotent(doi):
    normalized = normalize_doi(doi)

    assert normalized == doi.lower()
    assert normalize_doi(normalized) == normalized


def test_issn_check_digit_ok():
    assert issn_check_digit_ok("0378-5955") is True
    assert issn_check_digit_ok("2434-561X") is True


def test_issn_check_digit_invalid():
    assert issn_check_digit_ok("0378-5954") is False
    assert issn_check_digit_ok("invalid") is False
    assert issn_check_digit_ok(None) is False
