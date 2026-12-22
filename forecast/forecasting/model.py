"""Prophet model training, forecasting, and evaluation."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
from prophet import Prophet

from forecast.config import DEFAULT_PARAMS, SUPPORTED_TICKERS

logger = logging.getLogger(__name__)

MIN_BACKTEST_ROWS = 60
MIN_TRAIN_FRACTION = 0.6
DEFAULT_FOLDS = 5
MIN_YEARLY_DAYS = 730

REGRESSOR_COLUMNS = [
    "volume",
    "volume_change",
    "rolling_mean_7",
    "rsi",
    "momentum_5",
    "sma_cross",
]


def compute_rsi(close: pd.Series, window: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window=window, min_periods=window).mean()
    loss = (-delta.clip(upper=0)).rolling(window=window, min_periods=window).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.where(~((loss == 0) & (gain == 0)), 50.0)
    rsi = rsi.where(~((loss == 0) & (gain > 0)), 100.0)
    return rsi.fillna(50.0)


def prepare_prophet_df(normalized: pd.DataFrame) -> pd.DataFrame:
    df = normalized.copy()
    close = df["close"]
    volume = df["volume"]

    df["rolling_mean_7"] = close.rolling(window=7, min_periods=1).mean()
    df["rsi"] = compute_rsi(close)

    volume_pct = volume.pct_change().fillna(0).replace([np.inf, -np.inf], 0)
    df["volume_change"] = volume_pct.clip(-1, 10)

    momentum_5 = close.pct_change(periods=5).fillna(0).replace([np.inf, -np.inf], 0)
    df["momentum_5"] = momentum_5.clip(-1, 1)

    sma_20 = close.rolling(window=20, min_periods=20).mean()
    sma_50 = close.rolling(window=50, min_periods=50).mean()
    cross = (sma_20 / sma_50.replace(0, np.nan)) - 1.0
    df["sma_cross"] = cross.fillna(0).clip(-0.5, 0.5)

    prophet = pd.DataFrame({
        "ds": df["ds"],
        "y": close.values.astype(float),
    })
    for col in REGRESSOR_COLUMNS:
        prophet[col] = df[col].values.astype(float)
    return prophet


class ModelError(Exception):
    ...


def is_supported_ticker(ticker: str) -> bool:
    return ticker.upper().strip() in SUPPORTED_TICKERS


def validate_ticker(ticker: str) -> str:
    ticker = ticker.upper().strip()
    if not is_supported_ticker(ticker):
        raise ValueError(
            f"'{ticker}' desteklenmiyor. Desteklenen {len(SUPPORTED_TICKERS)} sembolün "
            "listesi için /api/v1/markets uç noktasına bakın."
        )
    return ticker


def currency_symbol(ticker: str) -> str:
    return "₺" if ticker.upper().strip().endswith(".IS") else "$"


def market_of(ticker: str) -> str:
    ticker = ticker.upper().strip()
    if ticker.endswith(".IS"):
        return "BIST (Türkiye)"
    return "ABD (US)"


def train_model(df: pd.DataFrame, params: dict[str, Any] | None = None) -> Prophet:
    params = {**DEFAULT_PARAMS, **(params or {})}
    use_regressors = params.pop("use_regressors", True)
    # Prophet needs two full years to tell a yearly pattern from a trend. On less, the
    # pattern it invents can send the forecast far off (SPCX: 140% average error).
    days = pd.to_datetime(df["ds"])
    two_years = (days.max() - days.min()).days >= MIN_YEARLY_DAYS

    model = Prophet(
        changepoint_prior_scale=params.get("changepoint_prior_scale", 0.05),
        seasonality_prior_scale=params.get("seasonality_prior_scale", 10.0),
        seasonality_mode=params.get("seasonality_mode", "multiplicative"),
        changepoint_range=params.get("changepoint_range", 0.8),
        weekly_seasonality=params.get("weekly_seasonality", True),
        yearly_seasonality=two_years and params.get("yearly_seasonality", True),
        daily_seasonality=False,
    )

    if use_regressors:
        for reg in REGRESSOR_COLUMNS:
            if reg in df.columns:
                model.add_regressor(reg)

    try:
        model.fit(df)
    except Exception as exc:
        raise ModelError(f"Model eğitimi başarısız: {exc}") from exc

    return model


def forecast(
    model: Prophet, days: int, history_df: pd.DataFrame | None = None
) -> pd.DataFrame:
    if days < 1:
        raise ValueError("Tahmin süresi en az 1 gün olmalıdır.")

    future = model.make_future_dataframe(periods=days, freq="B")

    if history_df is not None and any(c in history_df.columns for c in REGRESSOR_COLUMNS):
        hist = history_df.set_index("ds")
        for reg in REGRESSOR_COLUMNS:
            if reg in hist.columns:
                last_val = hist[reg].iloc[-1]
                future[reg] = future["ds"].map(hist[reg]).fillna(last_val)

    try:
        return model.predict(future)
    except Exception as exc:
        raise ModelError(f"Tahmin üretilemedi: {exc}") from exc


def _mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    mask = actual != 0
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


def _rmse(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.sqrt(np.mean((actual - predicted) ** 2)))


def default_horizon(n: int) -> int:
    """Backtest horizon in trading days for a history of ``n`` rows."""
    return max(5, int(n * 0.05))


def backtest_cutoffs(n: int, horizon: int, folds: int = DEFAULT_FOLDS) -> list[int]:
    """Row positions where each fold's training data ends, oldest first.

    Test windows are the ``horizon`` rows after each cutoff. They do not overlap,
    end at the latest row, and leave at least ``MIN_TRAIN_FRACTION`` for training.
    """
    available = (n - int(n * MIN_TRAIN_FRACTION)) // horizon
    return [n - horizon * k for k in range(min(folds, available), 0, -1)]


def _predict_unseen(model: Prophet, train: pd.DataFrame, dates: pd.Series) -> np.ndarray:
    """Predict ``dates`` with regressors frozen at their last training value.

    Regressors such as RSI derive from the close being predicted, so their real
    values in the test window must not be used. ``forecast`` freezes them too.
    """
    future = pd.DataFrame({"ds": dates.values})
    for reg in model.extra_regressors:
        future[reg] = train[reg].iloc[-1]
    return model.predict(future)["yhat"].to_numpy()


def evaluate(
    df: pd.DataFrame,
    params: dict[str, Any] | None = None,
    horizon: int | None = None,
    cutoffs: list[int] | None = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Rolling-origin backtest; returns ``(model metrics, naive metrics)``.

    The naive forecast repeats the last training close over the whole horizon, so
    both are scored on the same days with the same information.
    """
    n = len(df)
    if n < MIN_BACKTEST_ROWS:
        raise ModelError(f"Backtest için en az {MIN_BACKTEST_ROWS} günlük veri gerekir.")

    if horizon is None:
        horizon = default_horizon(n)
    # Short histories cannot hold out a long horizon; test the longest that fits.
    horizon = min(horizon, n - int(n * MIN_TRAIN_FRACTION))
    if cutoffs is None:
        cutoffs = backtest_cutoffs(n, horizon)

    actual, predicted, naive = [], [], []
    for cutoff in cutoffs:
        train, test = df.iloc[:cutoff], df.iloc[cutoff : cutoff + horizon]
        fold_model = train_model(train, params)
        try:
            predicted.append(_predict_unseen(fold_model, train, test["ds"]))
        except Exception as exc:
            raise ModelError(f"Backtest başarısız: {exc}") from exc
        actual.append(test["y"].to_numpy())
        naive.append(np.full(len(test), train["y"].iloc[-1]))

    y = np.concatenate(actual)
    model_pred, naive_pred = np.concatenate(predicted), np.concatenate(naive)
    return (
        {"mape": _mape(y, model_pred), "rmse": _rmse(y, model_pred)},
        {"mape": _mape(y, naive_pred), "rmse": _rmse(y, naive_pred)},
    )
