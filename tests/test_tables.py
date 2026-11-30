"""Тесты нормализации ISSN и сведения со справочником."""

import pandas as pd
import pandera.pandas as pa
import pytest

from src.tables import (
    MatchedPublications,
    check_share,
    issn_keys,
    merge_registry,
    normalize_issn_column,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0040-6090", "00406090"),
        ("0012-365x", "0012365X"),
        ("0040 6090", "00406090"),
        ("0040‑6090", "00406090"),
        (" 0040-6090 ", "00406090"),
        ("1811-90266", None),
        ("АБВГДЕЖЗ", None),
        ("", None),
        (None, None),
        ("00406090١", None),
    ],
)
def test_normalize_issn_column(
    value: str | None, expected: str | None
) -> None:
    result = normalize_issn_column(pd.Series([value], dtype="string")).iloc[0]
    if expected is None:
        assert pd.isna(result)
    else:
        assert result == expected


def test_issn_keys_excludes_missing_and_checks_mapping() -> None:
    registry = pd.DataFrame(
        {
            "journal_id": ["J1", "J2"],
            "issn_print": ["1111-1111", None],
            "issn_online": ["2222-2222", "3333-3333"],
            "level": [1, 2],
        }
    )
    keys = issn_keys(registry)
    assert len(keys) == 3
    assert not keys["issn"].isna().any()


def test_issn_keys_rejects_conflicting_journal_ids() -> None:
    registry = pd.DataFrame(
        {
            "journal_id": ["J1", "J2"],
            "issn_print": ["1111-1111", "1111-1111"],
            "issn_online": [None, None],
            "level": [1, 2],
        }
    )
    with pytest.raises(ValueError, match="Один ISSN"):
        issn_keys(registry)


def test_merge_registry_matches_online_issn_and_keeps_unmatched() -> None:
    publications = pd.DataFrame(
        {
            "doi": ["10.1000/a", "10.1000/b"],
            "year": [2025, 2025],
            "issn": ["2222-2222", None],
        }
    )
    registry = pd.DataFrame(
        {
            "journal_id": ["J1"],
            "issn_print": ["1111-1111"],
            "issn_online": ["2222-2222"],
            "level": [2],
        }
    )
    matched, unmatched = merge_registry(publications, registry)
    assert len(matched) == 1
    assert matched.loc[0, "doi"] == "10.1000/a"
    assert matched.loc[0, "journal_id"] == "J1"
    assert matched.loc[0, "level"] == 2
    assert len(unmatched) == 1
    assert unmatched.loc[0, "doi"] == "10.1000/b"


def test_check_share_returns_fraction_and_raises_below_limit() -> None:
    assert check_share(92, 100, 0.9) == pytest.approx(0.92)
    with pytest.raises(ValueError, match="порог 90%"):
        check_share(80, 100, 0.9)


def test_matched_publications_schema_rejects_duplicate_and_bad_level() -> None:
    data = pd.DataFrame(
        {
            "doi": ["10.1000/a", "10.1000/a"],
            "year": [2025, 2025],
            "issn": ["12345678", "12345678"],
            "journal_id": ["J1", "J1"],
            "level": [1, 5],
        }
    )
    with pytest.raises(pa.errors.SchemaErrors):
        MatchedPublications.validate(data, lazy=True)
