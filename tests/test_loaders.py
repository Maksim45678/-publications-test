"""Тесты загрузки и проверки справочника научных изданий."""

from pathlib import Path

import pytest

from src.loaders import load_registry, load_registry_rows


def test_missing_registry(tmp_path: Path) -> None:
    """Проверяет ошибку при отсутствии файла справочника."""

    path = tmp_path / "registry.csv"

    with pytest.raises(
        FileNotFoundError,
        match="не найден",
    ):
        load_registry_rows(path)


def test_empty_registry(tmp_path: Path) -> None:
    """Проверяет ошибку, если в файле есть только заголовок."""

    path = tmp_path / "registry.csv"

    path.write_text(
        "title,issn_print,issn_online,level\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="пуст",
    ):
        load_registry_rows(path)


@pytest.mark.parametrize(
    "invalid_row",
    [
        pytest.param(
            "Журнал,0040-6090,7",
            id="wrong-number-of-columns",
        ),
        pytest.param(
            "Журнал,0040-6090,,abc",
            id="level-is-not-a-number",
        ),
        pytest.param(
            "Журнал,0040-6090,,7",
            id="level-out-of-range",
        ),
    ],
)
def test_registry_error_contains_line_number(
    tmp_path: Path,
    invalid_row: str,
) -> None:
    """Проверяет номер строки для трёх видов ошибок."""

    path = tmp_path / "registry.csv"

    path.write_text(
        "title,issn_print,issn_online,level\n"
        "Корректный журнал,0040-6090,,2\n"
        f"{invalid_row}\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="строка 3",
    ):
        load_registry(path)


def test_load_registry_by_both_issn(
    tmp_path: Path,
) -> None:
    """Проверяет поиск издания по двум ISSN и пустой уровень."""

    path = tmp_path / "registry.csv"

    path.write_text(
        "title,issn_print,issn_online,level\n"
        "Тестовый научный журнал,0040-6090,0012-365X,\n",
        encoding="utf-8",
    )

    registry = load_registry(path)

    # Проверяем наличие печатного ISSN.
    assert "00406090" in registry

    # Проверяем наличие электронного ISSN.
    assert "0012365X" in registry

    # Оба ISSN должны ссылаться на одно издание.
    print_journal = registry["00406090"]
    online_journal = registry["0012365X"]

    assert print_journal is online_journal

    # Проверяем название научного издания.
    assert print_journal.title == "Тестовый научный журнал"

    # Пустой уровень должен превращаться в None.
    assert print_journal.level is None
