"""Сведение учебных данных и предварительный расчёт премирования."""

import logging
from pathlib import Path

import pandas as pd

from src.bonus import BonusRows, bonus_table, summary_by_person
from src.criteria import load_bonus, load_criteria, load_quality
from src.tables import (
    MatchedPublications,
    check_share,
    merge_registry,
    read_registry,
)

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config" / "criteria.toml"
PUBLICATIONS = ROOT / "data" / "raw" / "publications.parquet"
AUTHORSHIPS = ROOT / "data" / "raw" / "authorships.parquet"
JOURNALS = ROOT / "data" / "reference" / "journals.csv"
STAFF = ROOT / "data" / "reference" / "staff.csv"
OUTPUT = ROOT / "data" / "output"


def main() -> None:
    """Выполняет полный конвейер из методических указаний."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    required_paths = [PUBLICATIONS, AUTHORSHIPS, JOURNALS, STAFF, CONFIG]
    missing = [path for path in required_paths if not path.exists()]
    if missing:
        formatted = "\n".join(
            f"- {path.relative_to(ROOT)}" for path in missing
        )
        raise FileNotFoundError(
            "Не найдены учебные файлы. Скопируйте материалы работы 4.\n"
            + formatted
        )

    criteria = load_criteria(CONFIG)
    quality = load_quality(CONFIG)
    bonus = load_bonus(CONFIG)

    publications = pd.read_parquet(PUBLICATIONS)
    authorships = pd.read_parquet(AUTHORSHIPS)
    registry = read_registry(JOURNALS)
    staff = pd.read_csv(
        STAFF,
        dtype={"staff_id": "string", "orcid": "string", "full_name": "string"},
    )

    matched, unmatched = merge_registry(publications, registry)
    share = check_share(len(matched), len(publications), quality.min_share)
    matched = MatchedPublications.validate(matched, lazy=True)

    rows = bonus_table(matched, authorships, staff, criteria, bonus)
    rows = BonusRows.validate(rows, lazy=True)
    summary = summary_by_person(rows)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    matched.to_parquet(OUTPUT / "matched.parquet", index=False)
    unmatched.to_parquet(OUTPUT / "unmatched.parquet", index=False)
    rows.to_parquet(OUTPUT / "bonus.parquet", index=False)
    summary.to_csv(OUTPUT / "bonus_draft.csv", index=False)

    print(f"Публикаций в выгрузке: {len(publications)}")
    print(f"Сопоставлено со справочником: {len(matched)} (доля {share:.4f})")
    print(f"Публикаций без пары: {len(unmatched)}")
    print(f"Публикаций к премированию: {rows['doi'].nunique()}")
    print(f"Сотрудников: {summary['staff_id'].nunique()}")
    total = int(summary["amount"].sum()) if not summary.empty else 0
    print(f"Предварительная сумма: {total} руб.")
    print(f"Результаты записаны в {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
