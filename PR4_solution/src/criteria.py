"""Критерии, требования к качеству данных и условия премирования."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Criteria(BaseModel):
    """Критерии зачёта публикации из практической работы № 3."""

    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    basis: str = Field(min_length=1)
    year_from: int
    year_to: int
    max_level: int = Field(ge=1, le=4)
    registry_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_period(self) -> "Criteria":
        """Проверяет границы отчётного периода."""
        if self.year_from > self.year_to:
            raise ValueError("начало периода позже его конца")
        return self


class Quality(BaseModel):
    """Порог качества сведённой таблицы."""

    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    min_share: float = Field(ge=0.0, le=1.0)


class Bonus(BaseModel):
    """Учебные условия предварительного премирования."""

    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    basis: str = Field(min_length=1)
    department: str = Field(min_length=1)
    level_1: int = Field(gt=0)
    level_2: int = Field(gt=0)
    person_cap: int = Field(gt=0)
    fund: int = Field(gt=0)


def _read_config(path: Path) -> dict[str, object]:
    with path.open("rb") as file:
        return tomllib.load(file)


def load_criteria(path: Path) -> Criteria:
    """Читает параметры критерия публикации из TOML."""
    return Criteria.model_validate(_read_config(path)["criteria"])


def load_quality(path: Path) -> Quality:
    """Читает порог проверки доли сопоставленных публикаций."""
    return Quality.model_validate(_read_config(path)["quality"])


def load_bonus(path: Path) -> Bonus:
    """Читает условия расчёта предварительных премий."""
    return Bonus.model_validate(_read_config(path)["bonus"])
