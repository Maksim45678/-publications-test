"""Поиск Hypothesis строки, на которой расходятся две реализации ISSN."""

import re

import pandas as pd
from hypothesis import find, strategies as st

from src.tables import ISSN, normalize_issn_column


def normalize_issn(value: str) -> str | None:
    """Скалярная версия из предыдущей работы: удаляет дефис и пробел."""
    chars = value.upper().replace("-", "").replace(" ", "")
    return chars if re.fullmatch(ISSN, chars) else None


def normalize_issn_column_as_in_lecture(value: str) -> str | None:
    """Первоначальная векторная версия из примера лекции 4."""
    chars = re.sub(r"[^0-9A-Z]", "", value.upper())
    return chars if re.fullmatch(ISSN, chars) else None


def main() -> None:
    alphabet = st.one_of(
        st.sampled_from(list("0123456789X-")),
        st.characters(categories=["Nd"]),
    )
    values = st.text(alphabet=alphabet, min_size=8, max_size=10)
    counterexample = find(
        values,
        lambda value: normalize_issn_column_as_in_lecture(value)
        != normalize_issn(value),
    )
    lecture_result = normalize_issn_column_as_in_lecture(counterexample)
    scalar_result = normalize_issn(counterexample)
    fixed_result = normalize_issn_column(pd.Series([counterexample])).iloc[0]

    print(f"Контрпример Hypothesis: {counterexample!r}")
    print(f"Векторная реализация из лекции: {lecture_result!r}")
    print(f"Скалярная реализация: {scalar_result!r}")
    print(f"Исправленная функция столбца: {fixed_result!r}")
    print(
        "Причина: исходная векторная реализация удаляет все посторонние "
        "символы, в том числе Unicode-цифры. Это может превратить неверную "
        "строку в формально корректный ISSN. Исправленная версия удаляет "
        "только разделители и сохраняет недопустимые символы до проверки."
    )


if __name__ == "__main__":
    main()
