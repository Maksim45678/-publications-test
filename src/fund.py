"""Распределение фонда премирования с учётом ограничений."""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

SCALE = 10_000  # доля записывается в десятитысячных: 0,8137 -> 8137


def person_totals(rows: pd.DataFrame, cap: int) -> pd.DataFrame:
    """Начислено каждому сотруднику и начисленное с учётом предела."""
    totals = rows.groupby(["staff_id", "full_name"], as_index=False).agg(
        accrued=("amount", "sum")
    )
    totals["capped"] = totals["accrued"].clip(upper=cap)
    return totals.sort_values("full_name").reset_index(drop=True)


def best_share(capped: np.ndarray, fund: int) -> float:
    """Наибольшая доля t: каждому не меньше t от начисленного.

    Переменные: выплаты y_1 ... y_n и доля t (последняя переменная).
    """
    values = np.asarray(capped, dtype=float)

    if values.ndim != 1:
        raise ValueError("Начисления должны быть одномерным массивом")

    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Начисления должны быть неотрицательными")

    if fund < 0:
        raise ValueError("Фонд не может быть отрицательным")

    n = len(values)

    if n == 0:
        return 1.0

    # Целевая функция: максимизация t через минимизацию -t.
    cost = np.zeros(n + 1)
    cost[-1] = -1

    # Ограничения y_k - t * c_k >= 0.
    share_rows = np.hstack([np.eye(n), -values.reshape(-1, 1)])

    # Ограничение суммы выплат фондом.
    fund_row = np.append(np.ones(n), 0)

    constraints = [
        LinearConstraint(share_rows, lb=0),
        LinearConstraint(fund_row, ub=fund),
    ]

    # Для выплат: 0 <= y_k <= c_k.
    # Для доли: 0 <= t <= 1.
    bounds = Bounds(
        np.zeros(n + 1),
        np.append(values, 1),
    )

    result = milp(
        cost,
        constraints=constraints,
        bounds=bounds,
    )

    if not result.success or result.x is None:
        raise ValueError(f"Распределение не найдено: {result.message}")

    return float(np.clip(result.x[-1], 0.0, 1.0))


def payments(
    totals: pd.DataFrame,
    share: float,
    fund: int,
) -> pd.DataFrame:
    """Выплаты: доля в десятитысячных, дробная часть рубля отбрасывается."""
    if "capped" not in totals.columns:
        raise ValueError("В таблице итогов отсутствует столбец capped")

    if not np.isfinite(share) or not 0 <= share <= 1:
        raise ValueError("Доля должна находиться в диапазоне от 0 до 1")

    if fund < 0:
        raise ValueError("Фонд не может быть отрицательным")

    result = totals.copy()

    if result.empty:
        result["share"] = pd.Series(dtype="float64")
        result["paid"] = pd.Series(dtype="int64")
        return result

    capped = pd.to_numeric(result["capped"], errors="raise")

    if capped.isna().any() or (capped < 0).any():
        raise ValueError("Начисления должны быть неотрицательными")

    if not np.equal(capped, np.floor(capped)).all():
        raise ValueError("Начисления должны быть целыми числами")

    # Округление доли вниз до десятитысячных.
    units = int(np.floor(share * SCALE + 1e-6))

    result["share"] = units / SCALE

    # Целочисленный расчёт выплаты.
    result["paid"] = (capped.astype("int64") * units // SCALE).astype("int64")

    if (result["paid"] > capped).any():
        raise ValueError("Выплата превышает начисление с учётом предела")

    if result["paid"].sum() > fund:
        raise ValueError("Сумма выплат превышает фонд")

    return result
