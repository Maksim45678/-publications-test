"""Критерии проверки публикаций: описание и загрузка."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Criteria(BaseModel):
    """Критерии из локального нормативного акта."""

    model_config = ConfigDict(
        strict=True,
        str_strip_whitespace=True,
    )

    basis: str = Field(min_length=1)
    year_from: int
    year_to: int
    max_level: int = Field(ge=1, le=4)
    registry_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_period(self) -> "Criteria":
        """Проверяет корректность отчётного периода."""
        if self.year_from > self.year_to:
            raise ValueError(
                "начало периода позже его конца"
            )
        return self


def load_criteria(path: Path) -> Criteria:
    """Читает критерии из файла и проверяет их."""
    with path.open("rb") as file:
        data = tomllib.load(file)

    return Criteria.model_validate(data["criteria"])
