
"""Проверка критериев: решение по каждой публикации."""

from datetime import date

from src.criteria import Criteria
from src.matching import Match
from src.models import CheckResult, Decision


def decide(
    year: int,
    level: int | None,
    rules: Criteria,
) -> Decision:
    """Принимает решение по году и уровню издания."""

    # Проверяем, входит ли год публикации
    # в установленный отчётный период.
    if year < rules.year_from or year > rules.year_to:
        return Decision.REJECTED

    # Если уровень издания неизвестен,
    # направляем публикацию на ручную проверку.
    if level is None:
        return Decision.MANUAL

    # Уровень 1 выше уровня 2, поэтому
    # принимаем издания с уровнем не выше порогового.
    if level <= rules.max_level:
        return Decision.ACCEPTED

    # Все остальные публикации отклоняются.
    return Decision.REJECTED


def explain(
    year: int,
    level: int | None,
    rules: Criteria,
) -> str:
    """Формулирует обоснование принятого решения."""

    if not rules.year_from <= year <= rules.year_to:
        period = f"{rules.year_from}–{rules.year_to}"
        return (
            f"год {year} вне отчётного периода {period}"
        )

    if level is None:
        return "издание не найдено в справочнике"

    return (
        f"уровень издания У{level}, "
        f"пороговый уровень У{rules.max_level}"
    )


def decide_all(
    matched: list[Match],
    rules: Criteria,
    today: date,
) -> list[CheckResult]:
    """Принимает решение по каждой сопоставленной публикации."""

    results: list[CheckResult] = []

    for publication, journal, confidence in matched:
        level = journal.level if journal is not None else None

        # Отсутствие года является штатной ситуацией.
        if publication.year is None:
            decision = Decision.MANUAL
            reason = "год выхода не указан"
        else:
            decision = decide(
                publication.year,
                level,
                rules,
            )

            reason = explain(
                publication.year,
                level,
                rules,
            )

        result = CheckResult(
            publication=publication,
            journal=journal,
            doi=publication.doi,
            decision=decision,
            reason=reason,
            registry_version=rules.registry_version,
            checked_on=today,
            confidence=confidence,
        )

        results.append(result)

    return results
