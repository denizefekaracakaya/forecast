"""Latest (possibly delayed) quotes for many symbols in a single request."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from yfinance.data import YfData

from forecast.data.providers.yahoo import is_rate_limited

logger = logging.getLogger(__name__)

_QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"


def _parse(item: dict) -> dict | None:
    price = item.get("regularMarketPrice")
    if not isinstance(price, int | float):
        return None
    timestamp = item.get("regularMarketTime")
    time = None
    if isinstance(timestamp, int | float):
        try:
            zone = ZoneInfo(item.get("exchangeTimezoneName") or "UTC")
        except Exception:
            zone = UTC
        time = datetime.fromtimestamp(timestamp, zone)
    return {
        "price": float(price),
        "change": item.get("regularMarketChange"),
        "change_pct": item.get("regularMarketChangePercent"),
        "open": item.get("regularMarketOpen"),
        "day_low": item.get("regularMarketDayLow"),
        "day_high": item.get("regularMarketDayHigh"),
        "volume": item.get("regularMarketVolume"),
        "time": time,
    }


def fetch_quotes(tickers: Sequence[str]) -> dict[str, dict]:
    """Quotes by symbol; symbols Yahoo does not know are left out.

    Quotes are an extra on top of daily prices, so any failure returns ``{}``.
    """
    if not tickers or is_rate_limited():
        return {}
    try:
        response = YfData().get(
            _QUOTE_URL, params={"symbols": ",".join(tickers), "formatted": "false"}
        )
        response.raise_for_status()
        items = response.json()["quoteResponse"]["result"]
    except Exception as exc:
        logger.warning("Batch quotes unavailable: %s", exc)
        return {}
    quotes = {}
    for item in items:
        quote = _parse(item)
        if quote is not None:
            quotes[item["symbol"]] = quote
    return quotes
