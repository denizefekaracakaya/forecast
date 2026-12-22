"""Yahoo Finance provider via yfinance."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Sequence
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFRateLimitError

from forecast.config import settings
from forecast.data import price_store
from forecast.data.normalization import normalize_ohlcv
from forecast.data.providers.base import PriceProvider
from forecast.data.rate_limiter import shared_limiter

logger = logging.getLogger(__name__)


class DataFetchError(Exception):
    ...


class RateLimitedError(DataFetchError):
    """Yahoo refused the request and no recent saved prices were available."""


MAX_RETRIES = settings.YAHOO_MAX_RETRIES

# Waits between attempts after a rate limit. Interactive callers get one short
# retry; batch jobs can afford to wait until the limit clears.
INTERACTIVE_WAITS: tuple[float, ...] = (5.0,)
BATCH_WAITS: tuple[float, ...] = (60.0, 180.0, 300.0)

# After giving up, every provider in this process skips Yahoo for this long.
RATE_LIMIT_COOLDOWN_SECONDS = 60.0
_blocked_until = 0.0


def is_rate_limited() -> bool:
    """Whether Yahoo recently refused requests and is being left alone."""
    return time.monotonic() < _blocked_until


def _backoff_seconds() -> list[float]:
    return [2.0 * (1.5**i) for i in range(MAX_RETRIES)]


BACKOFF_SECONDS = _backoff_seconds()


class YahooProvider(PriceProvider):
    def __init__(
        self,
        rate_limit_waits: Sequence[float] = INTERACTIVE_WAITS,
        allow_stale: bool = True,
    ) -> None:
        self._limiter = shared_limiter()
        self._rate_limit_waits = rate_limit_waits
        self._allow_stale = allow_stale

    def fetch_history(
        self, ticker: str, start: str | None = None, end: str | None = None
    ) -> pd.DataFrame:
        """Fetch daily prices.

        If Yahoo rate-limits a default-window request, the last saved prices are
        returned instead, with their save time in ``df.attrs["stale_since"]``.
        """
        ticker = ticker.upper().strip()
        default_window = start is None and end is None
        if end is None:
            end = datetime.now().strftime("%Y-%m-%d")
        if start is None:
            start = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")

        try:
            raw = self._download(ticker, start, end)
        except RateLimitedError:
            if default_window and self._allow_stale:
                saved = price_store.load(ticker)
                if saved is not None:
                    logger.warning("Yahoo rate limit: serving saved prices for %s", ticker)
                    return saved
            raise

        if default_window:
            price_store.save(ticker, raw)
        return raw

    def _download(self, ticker: str, start: str, end: str) -> pd.DataFrame:
        global _blocked_until

        if is_rate_limited():
            raise self._rate_limited(ticker)

        last_exc: Exception | None = None
        failures = 0
        waits = iter(self._rate_limit_waits)

        while failures < MAX_RETRIES:
            self._limiter.wait()
            try:
                # Ticker.history, unlike yf.download, raises instead of logging the
                # error, and does not share global state between threads.
                raw = yf.Ticker(ticker).history(
                    start=start, end=end, auto_adjust=True, actions=False, raise_errors=True
                )
                if raw is not None and not raw.empty:
                    # Prophet needs naive dates; keep the exchange's local day.
                    return raw.tz_localize(None)
            except YFRateLimitError as exc:
                wait = next(waits, None)
                if wait is None:
                    _blocked_until = time.monotonic() + RATE_LIMIT_COOLDOWN_SECONDS
                    raise self._rate_limited(ticker) from exc
                logger.warning("Yahoo rate limit for %s, retrying in %.0fs", ticker, wait)
                time.sleep(wait)
                continue
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Yahoo fetch attempt %d/%d failed for %s: %s",
                    failures + 1, MAX_RETRIES, ticker, exc,
                )

            failures += 1
            if failures < MAX_RETRIES:
                time.sleep(BACKOFF_SECONDS[failures - 1] * random.uniform(0.5, 1.5))

        if last_exc is not None:
            raise DataFetchError(
                f"'{ticker}' için veri indirilemedi ({MAX_RETRIES} deneme): {last_exc}"
            ) from last_exc
        raise DataFetchError(f"'{ticker}' için geçerli fiyat verisi bulunamadı.")

    @staticmethod
    def _rate_limited(ticker: str) -> RateLimitedError:
        return RateLimitedError(
            f"Yahoo Finance istek sınırına ulaşıldı, '{ticker}' verisi şu an alınamıyor. "
            "Birkaç dakika sonra tekrar deneyin."
        )

    def fetch_fundamentals(self, ticker: str) -> dict:
        from forecast.data.fundamentals import fetch_fundamentals as _fetch_fundamentals

        self._limiter.wait()
        return _fetch_fundamentals(ticker)

    def fetch_and_normalize(
        self, ticker: str, start: str | None = None, end: str | None = None
    ) -> pd.DataFrame:
        raw = self.fetch_history(ticker, start=start, end=end)
        return normalize_ohlcv(raw, ticker, source="yahoo")
