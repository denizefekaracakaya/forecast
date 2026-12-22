"""Tests for Yahoo Finance provider."""

from __future__ import annotations

import os
import time
from unittest.mock import patch

import pandas as pd
import pytest
from yfinance.exceptions import YFRateLimitError

from forecast.config import settings
from forecast.data import price_store
from forecast.data.providers import yahoo
from forecast.data.providers.yahoo import (
    BACKOFF_SECONDS,
    MAX_RETRIES,
    DataFetchError,
    RateLimitedError,
    YahooProvider,
)

HISTORY = "forecast.data.providers.yahoo.yf.Ticker.history"


class TestYahooProvider:
    def test_backoff_length(self) -> None:
        assert len(BACKOFF_SECONDS) == MAX_RETRIES

    def test_backoff_values_positive(self) -> None:
        assert all(s > 0 for s in BACKOFF_SECONDS)

    @patch(HISTORY)
    def test_fetch_history_success(self, mock_history) -> None:
        dates = pd.date_range("2024-01-01", periods=5, freq="B")
        mock_df = pd.DataFrame({"Close": range(100, 105)}, index=dates)
        mock_history.return_value = mock_df

        provider = YahooProvider()
        result = provider.fetch_history("AAPL")

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 5
        mock_history.assert_called_once()

    @patch(HISTORY)
    def test_fetch_history_empty_retries(self, mock_history) -> None:
        mock_history.return_value = pd.DataFrame()

        provider = YahooProvider()
        with pytest.raises(DataFetchError):
            provider.fetch_history("INVALID")
        assert mock_history.call_count == MAX_RETRIES

    @patch(HISTORY)
    def test_fetch_history_exception_retries(self, mock_history) -> None:
        mock_history.side_effect = ConnectionError("timeout")

        provider = YahooProvider()
        with pytest.raises(DataFetchError, match="timeout"):
            provider.fetch_history("AAPL")
        assert mock_history.call_count == MAX_RETRIES

    @patch(HISTORY)
    def test_fetch_history_succeeds_on_retry(self, mock_history) -> None:
        dates = pd.date_range("2024-01-01", periods=3, freq="B")
        good_df = pd.DataFrame({"Close": [100, 101, 102]}, index=dates)
        mock_history.side_effect = [ConnectionError("fail"), ConnectionError("fail"), good_df]

        provider = YahooProvider()
        result = provider.fetch_history("AAPL")
        assert len(result) == 3
        assert mock_history.call_count == 3

    @patch(HISTORY)
    def test_fetch_and_normalize(self, mock_history) -> None:
        dates = pd.date_range("2024-01-01", periods=5, freq="B")
        mock_df = pd.DataFrame({"Close": range(100, 105)}, index=dates)
        mock_history.return_value = mock_df

        provider = YahooProvider()
        result = provider.fetch_and_normalize("AAPL")

        assert "ds" in result.columns
        assert "close" in result.columns
        assert "ticker" in result.columns
        assert result["ticker"].iloc[0] == "AAPL"


class TestRateLimit:
    @pytest.fixture
    def prices(self) -> pd.DataFrame:
        dates = pd.date_range("2024-01-01", periods=3, freq="B", tz="Europe/Istanbul", name="Date")
        return pd.DataFrame({"Close": [100.0, 101.0, 102.0], "Volume": [1, 2, 3]}, index=dates)

    @patch(HISTORY)
    def test_retries_once_then_raises(self, mock_history) -> None:
        mock_history.side_effect = YFRateLimitError()
        with pytest.raises(RateLimitedError):
            YahooProvider().fetch_history("AAPL")
        assert mock_history.call_count == 2

    @patch(HISTORY)
    def test_cooldown_skips_yahoo_then_ends(self, mock_history, prices, monkeypatch) -> None:
        mock_history.side_effect = YFRateLimitError()
        with pytest.raises(RateLimitedError):
            YahooProvider(rate_limit_waits=()).fetch_history("AAPL")
        with pytest.raises(RateLimitedError):
            YahooProvider().fetch_history("MSFT")
        assert mock_history.call_count == 1

        later = time.monotonic() + yahoo.RATE_LIMIT_COOLDOWN_SECONDS + 1
        monkeypatch.setattr(yahoo.time, "monotonic", lambda: later)
        mock_history.side_effect = None
        mock_history.return_value = prices
        assert len(YahooProvider().fetch_history("MSFT")) == 3

    @patch(HISTORY)
    def test_batch_waits_outlast_limit(self, mock_history, prices) -> None:
        mock_history.side_effect = [YFRateLimitError(), YFRateLimitError(), YFRateLimitError(), prices]
        result = YahooProvider(rate_limit_waits=yahoo.BATCH_WAITS).fetch_history("AAPL")
        assert len(result) == 3

    @patch(HISTORY)
    def test_serves_saved_prices(self, mock_history, prices) -> None:
        mock_history.return_value = prices
        fresh = YahooProvider().fetch_and_normalize("THYAO.IS")
        assert "stale_since" not in fresh.attrs

        mock_history.side_effect = YFRateLimitError()
        saved = YahooProvider().fetch_and_normalize("THYAO.IS")
        assert saved.attrs["stale_since"]
        pd.testing.assert_frame_equal(saved, fresh, check_dtype=False)

    @patch(HISTORY)
    def test_saved_prices_not_used_when_disallowed(self, mock_history, prices) -> None:
        mock_history.return_value = prices
        YahooProvider().fetch_history("AAPL")

        mock_history.side_effect = YFRateLimitError()
        with pytest.raises(RateLimitedError):
            YahooProvider(allow_stale=False).fetch_history("AAPL")
        with pytest.raises(RateLimitedError):
            YahooProvider().fetch_history("AAPL", start="2024-01-01", end="2024-01-03")

    @patch(HISTORY)
    def test_too_old_saved_prices_are_ignored(self, mock_history, prices) -> None:
        mock_history.return_value = prices
        YahooProvider().fetch_history("AAPL")
        old = time.time() - (settings.PRICE_STORE_MAX_AGE_DAYS + 1) * 86400
        os.utime(price_store.PRICE_STORE_DIR / "AAPL.csv", (old, old))

        mock_history.side_effect = YFRateLimitError()
        with pytest.raises(RateLimitedError):
            YahooProvider().fetch_history("AAPL")

    @patch(HISTORY)
    def test_dates_are_naive_local_days(self, mock_history, prices) -> None:
        mock_history.return_value = prices
        result = YahooProvider().fetch_history("THYAO.IS")
        assert result.index.tz is None
        assert result.index[0] == pd.Timestamp("2024-01-01")
