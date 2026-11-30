"""Тесты нормализации ORCID и предварительного премирования."""

import pandas as pd
import pandera.pandas as pa
import pytest

from src.bonus import (
    BonusRows,
    accepted_publications,
    bonus_table,
    department_staff,
    normalize_orcid_column,
    orcid_check_ok,
)
from src.criteria import Bonus, Criteria


CRITERIA = Criteria(
    basis="Учебное положение",
    year_from=2025,
    year_to=2026,
    max_level=2,
    registry_version="учебная версия",
)
BONUS = Bonus(
    basis="Учебное положение",
    department="АСУБП",
    level_1=60000,
    level_2=30000,
    person_cap=100000,
    fund=600000,
)


def test_normalize_orcid_column_cases() -> None:
    values = pd.Series(
        [
            "https://orcid.org/0000-0002-1825-0097",
            "0000000218250097",
            " 0000-0002-1694-233x ",
            "0000-0002-1825-009",
            "0000-0002-1825-0098",
            None,
        ],
        dtype="string",
    )
    result = normalize_orcid_column(values)
    assert result.iloc[0] == "0000000218250097"
    assert result.iloc[1] == "0000000218250097"
    assert result.iloc[2] == "000000021694233X"
    assert pd.isna(result.iloc[3])
    assert pd.isna(result.iloc[4])
    assert pd.isna(result.iloc[5])


def test_orcid_check_ok_uses_mod_11_2() -> None:
    assert orcid_check_ok("0000000218250097")
    assert not orcid_check_ok("0000000218250098")


def test_department_staff_filters_department_and_rejects_duplicate() -> None:
    staff = pd.DataFrame(
        {
            "staff_id": ["S1", "S2"],
            "full_name": ["Иванов И.И.", "Петров П.П."],
            "orcid": [
                "0000-0002-1825-0097",
                "0000-0002-1694-233X",
            ],
            "department": ["АСУБП", "Другая кафедра"],
        }
    )
    result = department_staff(staff, BONUS)
    assert result["staff_id"].tolist() == ["S1"]

    duplicated = pd.concat(
        [staff.iloc[[0]], staff.iloc[[0]]], ignore_index=True
    )
    with pytest.raises(ValueError, match="один ORCID"):
        department_staff(duplicated, BONUS)


def test_accepted_publications_filters_period_and_level() -> None:
    matched = pd.DataFrame(
        {
            "doi": ["d-2024", "d-u3", "d-u2"],
            "year": [2024, 2025, 2025],
            "level": [1, 3, 2],
        }
    )
    result = accepted_publications(matched, CRITERIA, BONUS)
    assert result["doi"].tolist() == ["d-u2"]
    assert result["pub_amount"].tolist() == [30000]


def test_bonus_table_divides_level_1_amount_between_all_authors() -> None:
    matched = pd.DataFrame(
        {"doi": ["d1"], "year": [2025], "level": [1]}
    )
    authors = pd.DataFrame(
        {
            "doi": ["d1", "d1", "d1"],
            "author": ["Иванов", "Петров", "Внешний автор"],
            "orcid": [
                "0000-0002-1825-0097",
                "0000-0002-1694-233X",
                None,
            ],
        }
    )
    staff = pd.DataFrame(
        {
            "staff_id": ["S1", "S2"],
            "full_name": ["Иванов И.И.", "Петров П.П."],
            "orcid": [
                "0000-0002-1825-0097",
                "0000-0002-1694-233X",
            ],
            "department": ["АСУБП", "Другая кафедра"],
        }
    )
    result = bonus_table(matched, authors, staff, CRITERIA, BONUS)
    assert len(result) == 1
    assert result.loc[0, "staff_id"] == "S1"
    assert result.loc[0, "n_authors"] == 3
    assert result.loc[0, "amount"] == 20000


def test_bonus_table_discards_fraction_for_seven_authors() -> None:
    matched = pd.DataFrame(
        {"doi": ["d2"], "year": [2026], "level": [2]}
    )
    authors = pd.DataFrame(
        {
            "doi": ["d2"] * 7,
            "author": [f"Автор {i}" for i in range(7)],
            "orcid": ["0000-0002-1825-0097"] + [None] * 6,
        }
    )
    staff = pd.DataFrame(
        {
            "staff_id": ["S1"],
            "full_name": ["Иванов И.И."],
            "orcid": ["0000-0002-1825-0097"],
            "department": ["АСУБП"],
        }
    )
    result = bonus_table(matched, authors, staff, CRITERIA, BONUS)
    assert len(result) == 1
    assert result.loc[0, "n_authors"] == 7
    assert result.loc[0, "amount"] == 4285


def test_bonus_rows_schema_rejects_duplicate_doi_staff_pair() -> None:
    data = pd.DataFrame(
        {
            "doi": ["d1", "d1"],
            "staff_id": ["S1", "S1"],
            "level": [1, 1],
            "n_authors": [3, 3],
            "amount": [20000, 20000],
        }
    )
    with pytest.raises(pa.errors.SchemaErrors):
        BonusRows.validate(data, lazy=True)
