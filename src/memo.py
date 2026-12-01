"""Служебная записка на премирование по шаблону DOCX."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from docxtpl import DocxTemplate

from src.criteria import Bonus, Criteria, Memo

PUBLICATIONS = ("публикация", "публикации", "публикаций")
EMPLOYEES = ("сотрудник", "сотрудника", "сотрудников")
RUBLES = ("рубль", "рубля", "рублей")

MILLIONS = ("миллион", "миллиона", "миллионов")
THOUSANDS = ("тысяча", "тысячи", "тысяч")

UNITS = (
    "ноль",
    "один",
    "два",
    "три",
    "четыре",
    "пять",
    "шесть",
    "семь",
    "восемь",
    "девять",
)

FEMININE_UNITS = (
    "ноль",
    "одна",
    "две",
    "три",
    "четыре",
    "пять",
    "шесть",
    "семь",
    "восемь",
    "девять",
)

TEENS = (
    "десять",
    "одиннадцать",
    "двенадцать",
    "тринадцать",
    "четырнадцать",
    "пятнадцать",
    "шестнадцать",
    "семнадцать",
    "восемнадцать",
    "девятнадцать",
)

TENS = (
    "",
    "",
    "двадцать",
    "тридцать",
    "сорок",
    "пятьдесят",
    "шестьдесят",
    "семьдесят",
    "восемьдесят",
    "девяносто",
)

HUNDREDS = (
    "",
    "сто",
    "двести",
    "триста",
    "четыреста",
    "пятьсот",
    "шестьсот",
    "семьсот",
    "восемьсот",
    "девятьсот",
)


@dataclass
class MemoInfo:
    """Сведения для записки, кроме таблицы выплат."""

    memo: Memo
    criteria: Criteria
    bonus: Bonus
    run_id: int
    registry_sha256: str
    review: int
    today: date


def plural(number: int, forms: tuple[str, str, str]) -> str:
    """Форма слова для числа: 1 публикация, 2 публикации, 5 публикаций."""
    last_two = abs(number) % 100
    last_one = abs(number) % 10

    if 11 <= last_two <= 14:
        return forms[2]

    if last_one == 1:
        return forms[0]

    if 2 <= last_one <= 4:
        return forms[1]

    return forms[2]


def format_amount(amount: int) -> str:
    """Сумма с разделением разрядов: 599940 -> «599 940»."""
    return f"{amount:,}".replace(",", " ")


def rubles(amount: int) -> str:
    """Сумма в рублях: «599 940 рублей», «1 рубль»."""
    return f"{format_amount(amount)} {plural(amount, RUBLES)}"


def period_text(criteria: Criteria) -> str:
    """Отчётный период: «2025 год» или «2024–2025 годы»."""
    if criteria.year_from == criteria.year_to:
        return f"{criteria.year_from} год"

    return f"{criteria.year_from}–{criteria.year_to} годы"


def _triplet_words(number: int, feminine: bool = False) -> list[str]:
    """Преобразует число от 1 до 999 в список слов."""
    words: list[str] = []

    hundred = number // 100
    remainder = number % 100

    if hundred:
        words.append(HUNDREDS[hundred])

    if 10 <= remainder <= 19:
        words.append(TEENS[remainder - 10])
        return words

    ten = remainder // 10
    unit = remainder % 10

    if ten:
        words.append(TENS[ten])

    if unit:
        units = FEMININE_UNITS if feminine else UNITS
        words.append(units[unit])

    return words


def table_rows(paid: pd.DataFrame) -> list[dict[str, Any]]:
    """Строки таблицы записки: №, ФИО, публикации, начислено, к выплате."""
    result: list[dict[str, Any]] = []

    for number, row in enumerate(paid.to_dict(orient="records"), start=1):
        result.append(
            {
                "number": number,
                "name": row["full_name"],
                "publications": int(row["publications"]),
                "accrued": format_amount(int(row["capped"])),
                "paid": format_amount(int(row["paid"])),
            }
        )

    return result


def memo_context(
    paid: pd.DataFrame,
    info: MemoInfo,
) -> dict[str, Any]:
    """Формирует значения всех полей шаблона служебной записки."""
    people_count = len(paid)
    publication_count = (
        int(paid["publications"].sum()) if not paid.empty else 0
    )
    accrued_total = int(paid["capped"].sum()) if not paid.empty else 0
    paid_total = int(paid["paid"].sum()) if not paid.empty else 0

    share = float(paid["share"].iloc[0]) if not paid.empty else 0.0

    return {
        "recipient": info.memo.recipient,
        "sender": info.memo.sender,
        "signer": info.memo.signer,
        "date": info.today.strftime("%d.%m.%Y"),
        "basis": info.bonus.basis,
        "period": period_text(info.criteria),
        "rows": table_rows(paid),
        "count": publication_count,
        "accrued": format_amount(accrued_total),
        "paid": format_amount(paid_total),
        "people": f"{people_count} {plural(people_count, EMPLOYEES)}",
        "publications": (
            f"{publication_count} {plural(publication_count, PUBLICATIONS)}"
        ),
        "total": rubles(paid_total),
        "total_words": amount_words(paid_total),
        "fund": rubles(info.bonus.fund),
        "cap": rubles(info.bonus.person_cap),
        "share": f"{share:.4f}".replace(".", ","),
        "review": f"{info.review} {plural(info.review, PUBLICATIONS)}",
        "registry": info.criteria.registry_version,
        "sha": info.registry_sha256[:12],
        "run_id": info.run_id,
    }


def render_memo(
    template: Path,
    context: dict[str, Any],
    path: Path,
) -> None:
    """Заполняет шаблон и сохраняет служебную записку."""
    document = DocxTemplate(template)
    document.render(context)

    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)


def amount_words(amount: int) -> str:
    """Сумма прописью от 0 до 999 999 999."""
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise TypeError("Сумма должна быть целым числом")

    if not 0 <= amount <= 999_999_999:
        raise ValueError("Сумма должна быть от 0 до 999 999 999")

    if amount == 0:
        return "Ноль рублей"

    words: list[str] = []

    millions = amount // 1_000_000
    thousands = (amount // 1_000) % 1_000
    units = amount % 1_000

    if millions:
        words.extend(_triplet_words(millions))
        words.append(plural(millions, MILLIONS))

    if thousands:
        words.extend(_triplet_words(thousands, feminine=True))
        words.append(plural(thousands, THOUSANDS))

    if units:
        words.extend(_triplet_words(units))

    words.append(plural(amount, RUBLES))

    result = " ".join(words)
    return result[0].upper() + result[1:]
