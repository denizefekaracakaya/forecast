"""Cached data access for the UI."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from forecast.config import DEFAULT_PARAMS, settings
from forecast.data.fundamentals import fetch_fundamentals
from forecast.data.news import get_news_provider
from forecast.data.normalization import normalize_ohlcv
from forecast.data.providers.yahoo import YahooProvider
from forecast.data.quotes import fetch_quotes
from forecast.forecasting.model import (
    ModelError,
    evaluate,
    forecast,
    prepare_prophet_df,
    train_model,
)

QUOTE_TTL = 300


@st.cache_data(ttl=settings.CACHE_TTL_SECONDS, show_spinner=False)
def _daily_prices(ticker: str) -> pd.DataFrame:
    return normalize_ohlcv(YahooProvider().fetch_history(ticker), ticker, source="yahoo")


def daily_prices(ticker: str) -> pd.DataFrame:
    df = _daily_prices(ticker)
    if df.attrs.get("stale_since"):
        # Do not keep saved prices for the whole cache TTL.
        _daily_prices.clear(ticker)
    return df


@st.cache_data(ttl=QUOTE_TTL, show_spinner=False)
def quotes(tickers: tuple[str, ...]) -> dict[str, dict]:
    return fetch_quotes(tickers)


@st.cache_data(ttl=settings.CACHE_TTL_SECONDS, show_spinner=False)
def _model_result(ticker: str, horizon: int, last_day: str, _prices: pd.DataFrame) -> dict:
    history = prepare_prophet_df(_prices)
    prediction = forecast(train_model(history, DEFAULT_PARAMS), horizon, history_df=history)
    try:
        metrics, baseline = evaluate(history, DEFAULT_PARAMS, horizon)
    except ModelError:
        # Too little history to test on; the result is still shown, marked as untested.
        metrics = baseline = None
    return {"end": float(prediction["yhat"].iloc[-1]), "metrics": metrics, "baseline": baseline}


def model_result(ticker: str, horizon: int, prices: pd.DataFrame) -> dict:
    """Prophet's forecast and backtest; keyed by the last price day so it follows new data."""
    return _model_result(ticker, horizon, str(prices["ds"].iloc[-1]), prices)


@st.cache_data(ttl=settings.CACHE_TTL_SECONDS, show_spinner=False)
def fundamentals(ticker: str) -> dict:
    return fetch_fundamentals(ticker)


@st.cache_data(ttl=300, show_spinner=False)
def news(ticker: str) -> list[dict]:
    items = get_news_provider().fetch_news(ticker, max_results=settings.NEWS_MAX_RESULTS)
    return [
        {
            "id": n.id, "title": n.title, "source": n.source, "url": n.url,
            "published_at": n.published_at, "sentiment": n.sentiment,
        }
        for n in items
    ]
