"""Дополнительные тесты расширенного уровня."""

from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from src.bonus import BonusRows
from src.tables import merge_registry, merge_registry_polars


def test_bonus_rows_schema_accepts_unique_valid_rows() -> None:
    data = pd.DataFrame(
        {
            "doi": ["d1", "d1"],
            "staff_id": ["S1", "S2"],
            "level": [1, 2],
            "n_authors": [3, 7],
            "amount": [20000, 4285],
        }
    )
    checked = BonusRows.validate(data)
    assert len(checked) == 2


def test_bonus_rows_schema_rejects_nonpositive_amount() -> None:
    data = pd.DataFrame(
        {
            "doi": ["d1"],
            "staff_id": ["S1"],
            "level": [1],
            "n_authors": [3],
            "amount": [0],
        }
    )
    with pytest.raises(pa.errors.SchemaErrors):
        BonusRows.validate(data, lazy=True)


def test_polars_lazy_join_matches_pandas(tmp_path: Path) -> None:
    pytest.importorskip("polars")
    pytest.importorskip("pyarrow")
    publications = pd.DataFrame(
        {
            "doi": ["d1", "d2", "d3"],
            "year": [2025, 2025, 2026],
            "issn": ["1111-1111", "3333-3333", None],
        }
    )
    registry = pd.DataFrame(
        {
            "journal_id": ["J1", "J2"],
            "title": ["Journal 1", "Journal 2"],
            "issn_print": ["1111-1111", "2222-2222"],
            "issn_online": ["3333-3333", None],
            "level": [1, 2],
        }
    )
    publications_path = tmp_path / "publications.parquet"
    registry_path = tmp_path / "journals.csv"
    publications.to_parquet(publications_path, index=False)
    registry.to_csv(registry_path, index=False)

    expected, _ = merge_registry(
        publications,
        registry.assign(
            issn_print=registry["issn_print"].astype("string"),
            issn_online=registry["issn_online"].astype("string"),
        ),
    )
    actual = merge_registry_polars(
        publications_path, registry_path
    ).to_pandas()
    expected_rows = (
        expected[["doi", "journal_id", "level"]]
        .sort_values("doi")
        .reset_index(drop=True)
    )
    actual_rows = (
        actual.dropna(subset=["journal_id"])[["doi", "journal_id", "level"]]
        .sort_values("doi")
        .reset_index(drop=True)
    )
    pd.testing.assert_frame_equal(
        expected_rows,
        actual_rows,
        check_dtype=False,
    )


def test_duckdb_parameterized_queries(tmp_path: Path) -> None:
    pytest.importorskip("duckdb")
    pytest.importorskip("pyarrow")
    from src.bonus import accepted_count_for_year, publications_by_year_level

    path = tmp_path / "matched.parquet"
    pd.DataFrame(
        {
            "doi": ["d1", "d2", "d3", "d4"],
            "year": [2025, 2025, 2025, 2026],
            "level": [1, 2, 3, 2],
        }
    ).to_parquet(path, index=False)
    totals = publications_by_year_level(str(path))
    assert len(totals) == 4
    assert accepted_count_for_year(str(path), 2025, 2) == 2
