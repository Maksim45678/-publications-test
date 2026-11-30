"""Нормализация ISSN, сведение таблиц и контроль качества данных."""

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

logger = logging.getLogger("publications")

ISSN = r"[0-9]{7}[0-9X]"

# Пробелы, дефисы, тире и знак минуса.
# Символы Unicode записаны непосредственно, без последовательностей \u.
ISSN_SEPARATORS = r"[\s\-‐‑‒–—―−]"


def normalize_issn_column(issn: pd.Series) -> pd.Series:
    """Нормализует весь столбец ISSN одной цепочкой операций."""
    chars = (
        issn.astype("string")
        .str.upper()
        .str.replace(ISSN_SEPARATORS, "", regex=True)
    )

    valid = chars.str.fullmatch(ISSN)
    return chars.where(valid)


def read_registry(path: Path) -> pd.DataFrame:
    """Читает справочник, сохраняя идентификаторы ISSN как строки."""
    registry = pd.read_csv(
        path,
        dtype={
            "journal_id": "string",
            "issn_print": "string",
            "issn_online": "string",
        },
    )

    for column in ("issn_print", "issn_online"):
        if column not in registry.columns:
            raise ValueError(f"В справочнике отсутствует столбец {column}")

        registry[column] = normalize_issn_column(registry[column])

    logger.info("Строк справочника: %s", len(registry))
    return registry


def journal_levels(registry: pd.DataFrame) -> pd.DataFrame:
    """Возвращает по одной записи уровня для каждого издания."""
    required = {"journal_id", "level"}
    missing = required.difference(registry.columns)

    if missing:
        raise ValueError(
            f"В справочнике отсутствуют столбцы: {sorted(missing)}"
        )

    result = registry[["journal_id", "level"]].drop_duplicates()
    duplicated = result["journal_id"].duplicated(keep=False)

    if duplicated.any():
        raise ValueError("У одного journal_id обнаружены разные уровни")

    return result.reset_index(drop=True)


def issn_keys(registry: pd.DataFrame) -> pd.DataFrame:
    """Строит таблицу соответствия ISSN и изданий без пустых ключей."""
    required = {"journal_id", "issn_print", "issn_online"}
    missing = required.difference(registry.columns)

    if missing:
        raise ValueError(
            f"В справочнике отсутствуют столбцы: {sorted(missing)}"
        )

    base = registry[["journal_id", "issn_print", "issn_online"]].copy()

    for column in ("issn_print", "issn_online"):
        base[column] = normalize_issn_column(base[column])

    keys = base.melt(
        id_vars="journal_id",
        value_vars=["issn_print", "issn_online"],
        value_name="issn",
    )[["issn", "journal_id"]]

    keys = keys.dropna(subset=["issn"]).drop_duplicates()

    conflicts = keys.loc[keys["issn"].duplicated(keep=False), "issn"].unique()

    if len(conflicts):
        raise ValueError(
            "Один ISSN относится к разным изданиям: "
            + ", ".join(map(str, conflicts[:10]))
        )

    return keys.reset_index(drop=True)


def merge_registry(
    publications: pd.DataFrame,
    registry: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Сводит публикации со справочником: сопоставленные и без пары."""
    if "issn" not in publications.columns:
        raise ValueError("В выгрузке публикаций отсутствует столбец issn")

    normalized = publications.copy()
    normalized["issn"] = normalize_issn_column(normalized["issn"])

    merged = normalized.merge(
        issn_keys(registry),
        on="issn",
        how="left",
        validate="many_to_one",
        indicator=True,
    )

    found = merged["_merge"] == "both"

    matched = merged.loc[found].drop(columns="_merge")
    unmatched = merged.loc[~found].drop(columns=["_merge", "journal_id"])

    matched = matched.merge(
        journal_levels(registry),
        on="journal_id",
        how="left",
        validate="many_to_one",
    )

    return (
        matched.reset_index(drop=True),
        unmatched.reset_index(drop=True),
    )


def check_share(matched: int, total: int, limit: float) -> float:
    """Возвращает долю сопоставленных публикаций и проверяет порог."""
    if total <= 0:
        raise ValueError("Общее число публикаций должно быть положительным")

    if not 0 <= limit <= 1:
        raise ValueError("Порог доли должен находиться в диапазоне от 0 до 1")

    share = matched / total

    if share < limit:
        raise ValueError(f"сопоставлено {share:.1%}, порог {limit:.0%}")

    return share


class MatchedPublications(pa.DataFrameModel):
    """Схема сведённой таблицы публикаций."""

    doi: Series[str] = pa.Field(unique=True, nullable=False)
    year: Series[int] = pa.Field(
        ge=2021,
        le=2026,
        nullable=False,
    )
    issn: Series[str] = pa.Field(
        str_matches=rf"^{ISSN}$",
        nullable=False,
    )
    journal_id: Series[str] = pa.Field(nullable=False)
    level: Series[int] = pa.Field(
        isin=[1, 2, 3, 4],
        nullable=False,
    )

    class Config:
        strict = True


def merge_registry_polars(
    publications_path: Path,
    registry_path: Path,
) -> Any:
    """Сводит таблицы в ленивом режиме Polars и возвращает DataFrame."""
    import polars as pl

    registry = pl.scan_csv(
        registry_path,
        schema_overrides={
            "journal_id": pl.String,
            "issn_print": pl.String,
            "issn_online": pl.String,
        },
    )

    keys = (
        registry.unique(
            subset=["journal_id"],
            keep="first",
            maintain_order=True,
        )
        .unpivot(
            index="journal_id",
            on=["issn_print", "issn_online"],
            variable_name="source",
            value_name="issn",
        )
        .with_columns(
            pl.col("issn")
            .str.to_uppercase()
            .str.replace_all(ISSN_SEPARATORS, "")
        )
        .filter(pl.col("issn").str.contains(r"^[0-9]{7}[0-9X]$"))
        .select("journal_id", "issn")
        .unique(
            subset=["issn", "journal_id"],
            maintain_order=True,
        )
    )

    levels = registry.select(
        "journal_id",
        "level",
    ).unique(
        subset=["journal_id"],
        keep="first",
        maintain_order=True,
    )

    publications = pl.scan_parquet(publications_path).with_columns(
        pl.col("issn")
        .cast(pl.String)
        .str.to_uppercase()
        .str.replace_all(ISSN_SEPARATORS, "")
    )

    result = (
        publications.join(
            keys,
            on="issn",
            how="left",
            validate="m:1",
        )
        .join(
            levels,
            on="journal_id",
            how="left",
            validate="m:1",
        )
        .collect()
    )

    return result
