"""Нормализация ORCID и предварительный расчёт премирования."""

from typing import ClassVar

import duckdb
import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

from src.criteria import Bonus, Criteria
from src.models import Decision
from src.rules import decide

ORCID = r"[0-9]{15}[0-9X]"


def normalize_orcid_column(orcid: pd.Series) -> pd.Series:
    """Нормализует столбец ORCID и превращает неверные значения в пропуски."""
    chars = orcid.astype("string").str.upper()
    chars = chars.str.replace(r"^HTTPS?://ORCID\.ORG/", "", regex=True)
    chars = chars.str.replace(r"[\s\-]", "", regex=True)
    valid = chars.str.fullmatch(ORCID)
    normalized = chars.where(valid)

    # Проверка MOD 11-2 применяется отдельно: это правило зависит от
    # всех предыдущих цифр и не выражается обычной строковой операцией.
    checked = normalized.apply(
        lambda value: pd.notna(value) and orcid_check_ok(str(value))
    )
    return normalized.where(checked)


def orcid_check_ok(value: str) -> bool:
    """Проверяет контрольный символ ORCID по ISO 7064 MOD 11-2."""
    if (
        len(value) != 16
        or not value[:15].isascii()
        or not value[:15].isdigit()
    ):
        return False

    if not (value[-1].isdigit() or value[-1] == "X"):
        return False

    total = 0
    for char in value[:15]:
        total = (total + int(char)) * 2

    remainder = (12 - total % 11) % 11
    expected = "X" if remainder == 10 else str(remainder)

    return value[-1] == expected


def department_staff(staff: pd.DataFrame, bonus: Bonus) -> pd.DataFrame:
    """Отбирает сотрудников кафедры и проверяет уникальность ORCID."""
    required = {"staff_id", "full_name", "orcid", "department"}
    missing = required.difference(staff.columns)

    if missing:
        raise ValueError(
            f"В справочнике сотрудников нет столбцов: {sorted(missing)}"
        )

    result = staff.loc[staff["department"] == bonus.department].copy()
    result["orcid"] = normalize_orcid_column(result["orcid"])
    result = result.dropna(subset=["orcid"])

    if result["orcid"].duplicated().any():
        raise ValueError("У двух сотрудников кафедры указан один ORCID")

    columns = ["staff_id", "full_name", "orcid", "department"]
    return result[columns].reset_index(drop=True)


def accepted_publications(
    matched: pd.DataFrame,
    criteria: Criteria,
    bonus: Bonus,
) -> pd.DataFrame:
    """Отбирает засчитанные публикации и добавляет сумму по уровню."""
    required = {"doi", "year", "level"}
    missing = required.difference(matched.columns)

    if missing:
        raise ValueError(
            f"В сведённой таблице нет столбцов: {sorted(missing)}"
        )

    def accepted(row: pd.Series) -> bool:
        if pd.isna(row["year"]):
            return False

        level = None if pd.isna(row["level"]) else int(row["level"])
        return decide(int(row["year"]), level, criteria) == Decision.ACCEPTED

    result = matched.loc[matched.apply(accepted, axis=1)].copy()
    amounts = {1: bonus.level_1, 2: bonus.level_2}
    result["pub_amount"] = result["level"].map(amounts)

    if result["pub_amount"].isna().any():
        invalid = sorted(
            result.loc[result["pub_amount"].isna(), "level"].unique()
        )
        raise ValueError(f"Для уровней {invalid} не заданы суммы премирования")

    result["pub_amount"] = result["pub_amount"].astype("int64")
    return result.reset_index(drop=True)


def bonus_table(
    matched: pd.DataFrame,
    authorships: pd.DataFrame,
    staff: pd.DataFrame,
    criteria: Criteria,
    bonus: Bonus,
) -> pd.DataFrame:
    """Делит сумму между всеми авторами и выбирает сотрудников кафедры."""
    required_authors = {"doi", "author", "orcid"}
    missing = required_authors.difference(authorships.columns)

    if missing:
        raise ValueError(f"В таблице авторов нет столбцов: {sorted(missing)}")

    publications = accepted_publications(matched, criteria, bonus)

    if publications.empty:
        return pd.DataFrame(
            columns=[
                "doi",
                "year",
                "level",
                "n_authors",
                "pub_amount",
                "staff_id",
                "full_name",
                "amount",
            ]
        )

    # Число авторов рассчитывается до исключения авторов без ORCID.
    authors_count = (
        authorships.groupby("doi").size().rename("n_authors").reset_index()
    )

    publications = publications.merge(
        authors_count,
        on="doi",
        how="left",
        validate="one_to_one",
    )

    if publications["n_authors"].isna().any():
        raise ValueError(
            "Для одной или нескольких публикаций не найдены авторы"
        )

    publications["n_authors"] = publications["n_authors"].astype("int64")

    authors = authorships[["doi", "author", "orcid"]].copy()
    authors["orcid"] = normalize_orcid_column(authors["orcid"])
    authors = authors.dropna(subset=["orcid"]).drop_duplicates(
        subset=["doi", "orcid"]
    )

    with_authors = publications.merge(
        authors,
        on="doi",
        how="inner",
        validate="one_to_many",
    )

    staff_by_department = department_staff(staff, bonus)

    result = with_authors.merge(
        staff_by_department[["orcid", "staff_id", "full_name"]],
        on="orcid",
        how="inner",
        validate="many_to_one",
    )

    result["amount"] = result["pub_amount"] // result["n_authors"]
    result["amount"] = result["amount"].astype("int64")

    columns = [
        "doi",
        "year",
        "level",
        "n_authors",
        "pub_amount",
        "staff_id",
        "full_name",
        "amount",
    ]

    return result[columns].reset_index(drop=True)


class BonusRows(pa.DataFrameModel):
    """Схема строк предварительного премирования (расширенный уровень)."""

    doi: Series[str] = pa.Field(nullable=False)
    staff_id: Series[str] = pa.Field(nullable=False)
    level: Series[int] = pa.Field(isin=[1, 2], nullable=False)
    n_authors: Series[int] = pa.Field(ge=1, nullable=False)
    amount: Series[int] = pa.Field(gt=0, nullable=False)

    class Config:
        unique: ClassVar[list[str]] = ["doi", "staff_id"]


def summary_by_person(bonus_rows: pd.DataFrame) -> pd.DataFrame:
    """Группирует предварительные суммы по сотрудникам запросом DuckDB."""
    if bonus_rows.empty:
        return pd.DataFrame(
            columns=["staff_id", "full_name", "publications", "amount"]
        )

    connection = duckdb.connect()

    try:
        connection.register("bonus_rows", bonus_rows)

        relation = connection.sql(
            """
            SELECT
                staff_id,
                any_value(full_name) AS full_name,
                COUNT(DISTINCT doi) AS publications,
                SUM(amount) AS amount
            FROM bonus_rows
            GROUP BY staff_id
            ORDER BY amount DESC, full_name
            """
        )

        if relation is None:
            raise RuntimeError("DuckDB не вернул таблицу итогов")

        return relation.df()

    finally:
        connection.close()


def publications_by_year_level(path: str) -> pd.DataFrame:
    """Считает публикации по годам и уровням из Parquet с помощью DuckDB."""
    connection = duckdb.connect()

    try:
        relation = connection.execute(
            """
            SELECT year, level, COUNT(*) AS publications
            FROM read_parquet(?)
            GROUP BY year, level
            ORDER BY year, level
            """,
            [path],
        )

        if relation is None:
            raise RuntimeError("DuckDB не вернул таблицу статистики")

        return relation.df()

    finally:
        connection.close()


def accepted_count_for_year(
    path: str,
    year: int,
    threshold_level: int,
) -> int:
    """Считает публикации заданного года не ниже порогового уровня У."""
    connection = duckdb.connect()

    try:
        relation = connection.execute(
            """
            SELECT COUNT(*) AS publication_count
            FROM read_parquet(?)
            WHERE year = ? AND level <= ?
            """,
            [path, year, threshold_level],
        )

        if relation is None:
            raise RuntimeError("DuckDB не вернул число публикаций")

        row = relation.fetchone()

        if row is None:
            raise RuntimeError("DuckDB вернул пустой результат")

        return int(row[0])

    finally:
        connection.close()
