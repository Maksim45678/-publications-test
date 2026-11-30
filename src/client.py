"""Обращение к сервису метаданных публикаций (подобие Crossref)."""

import asyncio
import os
from dataclasses import dataclass
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
)

from src.criteria import Api

FOUND = "found"  # сведения получены
NOT_FOUND = "not_found"  # публикации нет в сервисе (ответ 404)
UNAVAILABLE = "unavailable"  # сервис не ответил за все попытки
MAILTO = "PUBLICATIONS_MAILTO"  # переменная окружения: адрес для связи


@dataclass
class WorkResult:
    """Результат запроса сведений об одной публикации."""

    doi: str
    status: str  # FOUND, NOT_FOUND или UNAVAILABLE
    work: dict[str, Any] | None = None  # раздел message ответа сервиса
    attempts: int = 0  # число обращений; 0 — ответ из кэша


class Retryable(Exception):
    """Временный отказ сервиса (429, 5xx): запрос стоит повторить."""

    def __init__(self, code: int, retry_after: float | None) -> None:
        super().__init__(f"сервис ответил {code}")
        self.code = code
        self.retry_after = retry_after


RETRY_ON = (Retryable, httpx.TransportError)


def headers(api: Api) -> dict[str, str]:
    """Заголовки запроса: программа и адрес для связи с её владельцем."""
    mailto = os.environ.get(MAILTO, api.mailto)
    return {"User-Agent": f"publications/0.1 (mailto:{mailto})"}


def make_client(api: Api) -> httpx.Client:
    """Создаёт синхронный HTTP-клиент."""
    return httpx.Client(
        base_url=api.base_url,
        timeout=api.timeout,
        headers=headers(api),
    )


def make_async_client(api: Api) -> httpx.AsyncClient:
    """Создаёт асинхронный HTTP-клиент."""
    return httpx.AsyncClient(
        base_url=api.base_url,
        timeout=api.timeout,
        headers=headers(api),
    )


def retry_after(response: httpx.Response) -> float | None:
    """Значение заголовка Retry-After в секундах или None."""
    value = response.headers.get("Retry-After")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def parse_response(response: httpx.Response) -> dict[str, Any] | None:
    """Сведения о публикации; None — публикации нет в сервисе."""
    if response.status_code == 404:
        return None

    if response.status_code == 429 or 500 <= response.status_code <= 599:
        raise Retryable(response.status_code, retry_after(response))

    response.raise_for_status()

    work: dict[str, Any] = response.json()["message"]
    return work


def delay(api: Api, error: BaseException | None, attempt: int) -> float:
    """Задержка перед повтором после попытки с номером attempt, с."""
    if isinstance(error, Retryable) and error.retry_after is not None:
        return min(error.retry_after, api.max_wait)

    return min(api.backoff * 2 ** (attempt - 1), api.max_wait)


def retry_options(api: Api) -> dict[str, Any]:
    """Правила повтора запроса для tenacity."""

    def wait(state: RetryCallState) -> float:
        error = state.outcome.exception() if state.outcome else None
        return delay(api, error, state.attempt_number)

    return {
        "stop": stop_after_attempt(api.attempts),
        "wait": wait,
        "retry": retry_if_exception_type(RETRY_ON),
        "reraise": True,
    }


def fetch_work(client: httpx.Client, doi: str, api: Api) -> WorkResult:
    """Сведения об одной публикации с повторами; исключений не вызывает."""
    attempts = 0
    work = None

    try:
        for attempt in Retrying(**retry_options(api)):
            with attempt:
                attempts += 1
                response = client.get(f"/works/{doi}")
                work = parse_response(response)

    except RETRY_ON:
        return WorkResult(doi, UNAVAILABLE, attempts=attempts)

    status = NOT_FOUND if work is None else FOUND
    return WorkResult(doi, status, work, attempts)


def fetch_all(dois: list[str], api: Api) -> list[WorkResult]:
    """Последовательная загрузка: следующий запрос — после ответа."""
    with make_client(api) as client:
        return [fetch_work(client, doi, api) for doi in dois]


async def fetch_work_async(
    client: httpx.AsyncClient,
    doi: str,
    api: Api,
    limit: asyncio.Semaphore,
) -> WorkResult:
    """То же, что fetch_work; одновременных запросов не больше limit."""
    attempts = 0
    work = None

    try:
        async for attempt in AsyncRetrying(**retry_options(api)):
            with attempt:
                attempts += 1

                # Семафор ограничивает только одновременные HTTP-запросы.
                async with limit:
                    response = await client.get(f"/works/{doi}")

                # Ожидание перед повтором выполняется вне семафора.
                work = parse_response(response)

    except RETRY_ON:
        return WorkResult(doi, UNAVAILABLE, attempts=attempts)

    status = NOT_FOUND if work is None else FOUND
    return WorkResult(doi, status, work, attempts)


async def fetch_all_async(dois: list[str], api: Api) -> list[WorkResult]:
    """Асинхронная загрузка; порядок результатов совпадает с порядком DOI."""
    limit = asyncio.Semaphore(api.concurrency)

    async with make_async_client(api) as client:
        tasks = [fetch_work_async(client, doi, api, limit) for doi in dois]
        return list(await asyncio.gather(*tasks))


def service_available(api: Api) -> bool:
    """Отвечает ли сервис вообще (одна попытка, без повторов)."""
    try:
        with make_client(api) as client:
            return client.get("/works", params={"rows": 0}).is_success
    except httpx.TransportError:
        return False
