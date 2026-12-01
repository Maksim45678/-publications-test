"""Хранилище SQLite: ответы сервиса (кэш) и история запусков."""

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.client import UNAVAILABLE, WorkResult, fetch_all_async
from src.criteria import Api
from src.verify import CONFIRMED

SCHEMA = """
CREATE TABLE IF NOT EXISTS responses (
    doi TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    body TEXT,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    registry_version TEXT NOT NULL,
    registry_sha256 TEXT NOT NULL,
    config_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    run_id INTEGER NOT NULL REFERENCES runs (id),
    doi TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (run_id, doi)
);
"""


def now() -> str:
    """Текущее время с часовым поясом."""
    return datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")


def connect(path: Path) -> sqlite3.Connection:
    """Открывает базу данных и создаёт таблицы, если их нет."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    return connection


# Кэш ответов сервиса


def save_result(
    connection: sqlite3.Connection,
    result: WorkResult,
) -> None:
    """Сохраняет окончательный ответ; unavailable не сохраняется."""
    if result.status == UNAVAILABLE:
        return

    body = (
        json.dumps(result.work, ensure_ascii=False)
        if result.work is not None
        else None
    )

    with connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO responses
            (doi, status, body, fetched_at)
            VALUES (?, ?, ?, ?)
            """,
            (result.doi, result.status, body, now()),
        )


def load_cached(
    connection: sqlite3.Connection,
    dois: list[str],
) -> dict[str, WorkResult]:
    """Загружает сохранённые ответы: DOI -> результат."""
    found: dict[str, WorkResult] = {}

    query = "SELECT doi, status, body FROM responses WHERE doi = ?"

    for doi in dois:
        row = connection.execute(query, (doi,)).fetchone()

        if row is not None:
            work = json.loads(row[2]) if row[2] is not None else None

            found[doi] = WorkResult(
                doi=row[0],
                status=row[1],
                work=work,
                attempts=0,
            )

    return found


async def fetch_cached(
    connection: sqlite3.Connection,
    dois: list[str],
    api: Api,
) -> list[WorkResult]:
    """Использует кэш, запрашивая только отсутствующие публикации."""
    cached = load_cached(connection, dois)
    missing = [doi for doi in dois if doi not in cached]
    fetched: dict[str, WorkResult] = {}

    if missing:
        results = await fetch_all_async(missing, api)

        for result in results:
            fetched[result.doi] = result
            save_result(connection, result)

            if result.status != UNAVAILABLE:
                cached[result.doi] = result

    combined = {**fetched, **cached}
    return [combined[doi] for doi in dois]


# История запусков


def file_sha256(path: Path) -> str:
    """Возвращает SHA-256 содержимого файла."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def start_run(
    connection: sqlite3.Connection,
    registry_version: str,
    registry: Path,
    config: Path,
) -> int:
    """Записывает запуск и возвращает его номер."""
    query = (
        "INSERT INTO runs "
        "(started_at, registry_version, registry_sha256, config_sha256) "
        "VALUES (?, ?, ?, ?)"
    )

    with connection:
        cursor = connection.execute(
            query,
            (
                now(),
                registry_version,
                file_sha256(registry),
                file_sha256(config),
            ),
        )

    if cursor.lastrowid is None:
        raise RuntimeError("запуск не записан")

    return cursor.lastrowid


def save_decisions(
    connection: sqlite3.Connection,
    run_id: int,
    decisions: pd.DataFrame,
) -> None:
    """Записывает решения запуска одной транзакцией."""
    rows = [
        (run_id, doi, decision, reason)
        for doi, decision, reason in decisions[
            ["doi", "decision", "reason"]
        ].itertuples(index=False, name=None)
    ]

    with connection:
        connection.executemany(
            "INSERT INTO decisions VALUES (?, ?, ?, ?)",
            rows,
        )


def history(connection: sqlite3.Connection) -> pd.DataFrame:
    """Запуски с количеством подтверждённых и неподтверждённых публикаций."""
    query = """
        SELECT r.id, r.started_at, r.registry_version,
               substr(r.registry_sha256, 1, 12) AS registry_sha256,
               substr(r.config_sha256, 1, 12) AS config_sha256,
               sum(d.decision = ?) AS confirmed,
               sum(d.decision <> ?) AS not_confirmed
        FROM runs AS r LEFT JOIN decisions AS d ON d.run_id = r.id
        GROUP BY r.id ORDER BY r.id
    """

    return pd.read_sql_query(
        query,
        connection,
        params=(CONFIRMED, CONFIRMED),
    )


def run_info(
    connection: sqlite3.Connection,
    run_id: int,
) -> pd.Series:
    """Возвращает сведения об одном запуске."""
    runs = pd.read_sql_query(
        "SELECT * FROM runs WHERE id = ?",
        connection,
        params=(run_id,),
    )

    if runs.empty:
        raise ValueError(f"запуск {run_id} не найден")

    return runs.iloc[0]


def last_run(connection: sqlite3.Connection) -> int | None:
    """Возвращает номер последнего запуска."""
    row = connection.execute("SELECT max(id) FROM runs").fetchone()

    return None if row[0] is None else int(row[0])


def run_decisions(
    connection: sqlite3.Connection,
    run_id: int,
) -> pd.DataFrame:
    """Возвращает решения по публикациям одного запуска."""
    return pd.read_sql_query(
        "SELECT doi, decision, reason FROM decisions WHERE run_id = ?",
        connection,
        params=(run_id,),
    )


# Основной уровень: сравнение двух запусков


def compare_runs(
    connection: sqlite3.Connection,
    first: int,
    second: int,
) -> pd.DataFrame:
    """Публикации, решение по которым в двух запусках различается."""
    old = run_decisions(connection, first)
    new = run_decisions(connection, second)

    merged = old.merge(
        new,
        on="doi",
        how="outer",
        suffixes=("_old", "_new"),
    )

    changed = merged[merged["decision_old"] != merged["decision_new"]]

    return changed.reset_index(drop=True)
