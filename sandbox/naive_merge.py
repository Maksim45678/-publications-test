"""Демонстрация кратности соединения со справочником."""

from pathlib import Path

import pandas as pd

from src.tables import issn_keys, read_registry

PUBLICATIONS = Path("data/raw/publications.parquet")
REGISTRY = Path("data/reference/journals.csv")


def main() -> None:
    publications = pd.read_parquet(PUBLICATIONS)
    registry = read_registry(REGISTRY)
    keys = issn_keys(registry)

    naive = publications.merge(keys, on="issn", how="left")
    print(f"Строк после соединения без проверки: {len(naive)}")
    try:
        publications.merge(
            keys,
            on="issn",
            how="left",
            validate="many_to_one",
        )
    except pd.errors.MergeError as error:
        print(f"Проверка кратности обнаружила проблему: {error}")


if __name__ == "__main__":
    main()
