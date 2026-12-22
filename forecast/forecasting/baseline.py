"""The forecast shown to users: the last close with a range from recent volatility.

No model we tried beat "the price stays the same" on unseen dates (see the README),
so the page makes no claim about direction and only says how far the price may move.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from forecast.forecasting.model import ModelError

BAND_Z = 1.2816  # two-sided 80% range of a normal distribution
VOLATILITY_WINDOW = 60
MIN_RETURNS = 20


def _volatility(close: pd.Series) -> pd.Series:
    """Daily log-return deviation, using only days up to each row."""
    returns = np.log(close.astype(float)).diff()
    return returns.rolling(VOLATILITY_WINDOW, min_periods=MIN_RETURNS).std()


def baseline_forecast(prices: pd.DataFrame, days: int) -> pd.DataFrame:
    """Next ``days`` business days: last close and its 80% range."""
    if days < 1:
        raise ValueError("Tahmin süresi en az 1 gün olmalıdır.")
    if len(prices) <= MIN_RETURNS:
        raise ModelError(f"Tahmin için en az {MIN_RETURNS + 1} günlük veri gerekir.")
    last = float(prices["close"].iloc[-1])
    width = BAND_Z * _volatility(prices["close"]).iloc[-1] * np.sqrt(np.arange(1, days + 1))
    return pd.DataFrame({
        "ds": pd.bdate_range(prices["ds"].iloc[-1] + pd.Timedelta(days=1), periods=days),
        "yhat": last,
        "yhat_lower": last * np.exp(-width),
        "yhat_upper": last * np.exp(width),
    })


def band_coverage(prices: pd.DataFrame, days: int) -> float | None:
    """Share of past days whose range held the close ``days`` later; None if too few."""
    close = prices["close"].astype(float)
    move = np.log(close.shift(-days) / close).abs()
    width = BAND_Z * _volatility(close) * np.sqrt(days)
    known = move.notna() & width.notna()
    if known.sum() < MIN_RETURNS:
        return None
    return float((move[known] <= width[known]).mean())
