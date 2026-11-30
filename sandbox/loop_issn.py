"""Сравнение перебора строк и нормализации ISSN целого столбца."""

import time
from pathlib import Path

import pandas as pd

from src.tables import normalize_issn_column

DATA = Path("data/raw/publications.parquet")


def normalize_issn(value: object) -> str | None:
    """Скалярная версия нормализации из предыдущей работы."""
    if value is None or pd.isna(value):
        return None
    if not isinstance(value, str):
        return None
    chars = value.upper().replace("-", "").replace(" ", "")
    valid = (
        len(chars) == 8
        and chars.isascii()
        and chars.isalnum()
        and chars[:7].isdigit()
        and (chars[-1].isdigit() or chars[-1] == "X")
    )
    return chars if valid else None


def main() -> None:
    publications = pd.read_parquet(DATA)
    issn = publications["issn"]
    print(f"Строк в выгрузке: {len(issn)}")

    start = time.perf_counter()
    try:
        slow = pd.Series(
            [normalize_issn(value) for value in issn], dtype="string"
        )
    except Exception as error:  # noqa: BLE001
        print(
            f"Перебор строк завершился ошибкой: "
            f"{type(error).__name__}: {error}"
        )
        print("Проверьте обработку пропусков перед вызовом скалярной функции.")
        slow = None
    loop_seconds = time.perf_counter() - start

    start = time.perf_counter()
    fast = normalize_issn_column(issn)
    vector_seconds = time.perf_counter() - start

    if slow is not None:
        same = slow.fillna("-").equals(fast.fillna("-"))
        print(f"Совпадение результатов: {same}")
    print(f"Пропусков после нормализации: {int(fast.isna().sum())}")
    print(f"Перебор строк: {loop_seconds:.3f} с")
    print(f"Операция над столбцом: {vector_seconds:.3f} с")
    if vector_seconds > 0:
        print(f"Ускорение: {loop_seconds / vector_seconds:.1f} раз")


if __name__ == "__main__":
    main()
