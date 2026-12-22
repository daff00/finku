from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Awaitable, Callable

import httpx

from app.core.errors import ExchangeRateUnavailableError
from app.core.money import to_money
from app.core.time import utc_now


CACHE_TTL = timedelta(hours=24)
RateProvider = Callable[[str, str], Awaitable[Decimal | str | int]]


@dataclass(frozen=True)
class ExchangeRate:
    from_currency: str
    to_currency: str
    rate: Decimal
    fetched_at: datetime
    cached: bool
    is_stale: bool


_cache: dict[tuple[str, str], ExchangeRate] = {}


async def get_exchange_rate(
    from_currency: str,
    to_currency: str = "IDR",
    *,
    force_refresh: bool = False,
    provider: RateProvider | None = None,
) -> ExchangeRate:
    pair = (from_currency.upper(), to_currency.upper())
    now = utc_now()
    cached_rate = _cache.get(pair)
    if pair[0] == pair[1]:
        return ExchangeRate(*pair, Decimal("1"), now, True, False)
    if (
        not force_refresh
        and cached_rate is not None
        and now - cached_rate.fetched_at < CACHE_TTL
    ):
        return ExchangeRate(
            cached_rate.from_currency,
            cached_rate.to_currency,
            cached_rate.rate,
            cached_rate.fetched_at,
            True,
            False,
        )

    fetch_rate = provider or _fetch_exchange_rate
    try:
        raw_rate = await fetch_rate(*pair)
        rate = to_money(raw_rate)
        if not rate.is_finite() or rate <= 0:
            raise ExchangeRateUnavailableError("Exchange rate is invalid")
    except ExchangeRateUnavailableError:
        if cached_rate is None:
            raise
        return ExchangeRate(
            cached_rate.from_currency,
            cached_rate.to_currency,
            cached_rate.rate,
            cached_rate.fetched_at,
            True,
            True,
        )
    except (httpx.HTTPError, InvalidOperation, TypeError, ValueError) as exc:
        if cached_rate is not None:
            return ExchangeRate(
                cached_rate.from_currency,
                cached_rate.to_currency,
                cached_rate.rate,
                cached_rate.fetched_at,
                True,
                True,
            )
        raise ExchangeRateUnavailableError(
            "Exchange rate is unavailable"
        ) from exc

    fresh_rate = ExchangeRate(*pair, rate, now, False, False)
    _cache[pair] = fresh_rate
    return fresh_rate


async def _fetch_exchange_rate(
    from_currency: str,
    to_currency: str,
) -> Decimal:
    url = f"https://api.exchangerate-api.com/v4/latest/{from_currency}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ExchangeRateUnavailableError(
            "Exchange rate provider is unavailable"
        ) from exc

    rates = payload.get("rates") if isinstance(payload, dict) else None
    if not isinstance(rates, dict) or to_currency not in rates:
        raise ExchangeRateUnavailableError(
            "Exchange rate provider returned no matching rate"
        )
    try:
        return to_money(str(rates[to_currency]))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ExchangeRateUnavailableError(
            "Exchange rate provider returned an invalid rate"
        ) from exc


def clear_cache() -> None:
    _cache.clear()
