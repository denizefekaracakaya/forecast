"""Tests for Prophet model helpers."""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import pytest

from forecast.forecasting import tuning
from forecast.forecasting.model import (
    ModelError,
    _mape,
    _rmse,
    backtest_cutoffs,
    currency_symbol,
    evaluate,
    is_supported_ticker,
    market_of,
    prepare_prophet_df,
    train_model,
    validate_ticker,
)


class TestHelpers:
    def test_is_supported_ticker(self) -> None:
        assert is_supported_ticker("AAPL") is True
        assert is_supported_ticker("THYAO.IS") is True
        assert is_supported_ticker("INVALID") is False

    def test_validate_ticker_supported(self) -> None:
        assert validate_ticker("aapl") == "AAPL"

    def test_validate_ticker_unsupported(self) -> None:
        with pytest.raises(ValueError, match="desteklenmiyor"):
            validate_ticker("ZYXW")

    def test_currency_symbol_bist(self) -> None:
        assert currency_symbol("THYAO.IS") == "₺"

    def test_currency_symbol_us(self) -> None:
        assert currency_symbol("AAPL") == "$"

    def test_market_of_bist(self) -> None:
        assert "BIST" in market_of("GARAN.IS")

    def test_market_of_us(self) -> None:
        assert "ABD" in market_of("MSFT")

    def test_mape_zero_actual(self) -> None:
        result = _mape(np.array([0, 0]), np.array([1, 2]))
        assert np.isnan(result)

    def test_mape_normal(self) -> None:
        actual = np.array([100.0, 200.0])
        predicted = np.array([110.0, 180.0])
        result = _mape(actual, predicted)
        expected = (abs(10 / 100) + abs(-20 / 200)) / 2 * 100
        assert result == pytest.approx(expected)

    def test_rmse(self) -> None:
        actual = np.array([100.0, 200.0])
        predicted = np.array([110.0, 180.0])
        result = _rmse(actual, predicted)
        expected = np.sqrt((10**2 + (-20) ** 2) / 2)
        assert result == pytest.approx(expected)


@pytest.fixture
def random_walk_df() -> pd.DataFrame:
    """Noisy prices; Prophet fits a perfectly straight line very slowly."""
    n = 100
    close = 100 + np.random.default_rng(0).normal(0, 1, n).cumsum()
    normalized = pd.DataFrame({
        "ds": pd.date_range("2024-01-01", periods=n, freq="B"),
        "close": close,
        "volume": np.random.default_rng(1).integers(1_000_000, 2_000_000, n),
    })
    return prepare_prophet_df(normalized)


class TestBacktest:
    def test_cutoffs_are_ordered_and_end_at_last_row(self) -> None:
        assert backtest_cutoffs(100, 10, folds=3) == [70, 80, 90]

    def test_cutoffs_keep_minimum_training_data(self) -> None:
        assert min(backtest_cutoffs(100, 10, folds=50)) == 60

    def test_short_history_raises(self, random_walk_df: pd.DataFrame) -> None:
        with pytest.raises(ModelError):
            evaluate(random_walk_df.head(59))

    def test_future_regressors_do_not_affect_score(
        self, random_walk_df: pd.DataFrame
    ) -> None:
        df = random_walk_df
        tampered = df.copy()
        tampered.loc[90:, ["volume", "rolling_mean_7", "rsi"]] = 1e9
        kwargs = {"params": {"use_regressors": True}, "horizon": 10, "cutoffs": [90]}
        assert evaluate(tampered, **kwargs) == evaluate(df, **kwargs)

    def test_naive_holds_last_close_over_horizon(
        self, random_walk_df: pd.DataFrame
    ) -> None:
        df = random_walk_df
        _, naive = evaluate(df, horizon=10, cutoffs=[90])
        actual = df["y"].to_numpy()[90:]
        assert naive["mape"] == pytest.approx(_mape(actual, np.full(10, df["y"].iloc[89])))

    def test_long_horizon_is_clamped_to_history(
        self, random_walk_df: pd.DataFrame
    ) -> None:
        metrics, _ = evaluate(random_walk_df.head(60), horizon=30)
        assert np.isfinite(metrics["mape"])


@pytest.mark.parametrize(("days", "expected"), [(400, False), (560, True)])
def test_yearly_pattern_needs_two_years(days: int, expected: bool) -> None:
    close = 100 + np.random.default_rng(0).normal(0, 1, days).cumsum()
    df = pd.DataFrame({"ds": pd.date_range("2024-01-01", periods=days, freq="B"), "y": close})
    model = train_model(df, {"use_regressors": False, "yearly_seasonality": True})
    assert ("yearly" in model.seasonalities) is expected


@pytest.mark.parametrize("use_optuna", [True, False])
def test_tuning_never_searches_on_holdout(
    random_walk_df: pd.DataFrame, monkeypatch, tmp_path, use_optuna: bool
) -> None:
    calls: list[list[int]] = []

    def fake_evaluate(df, params, horizon, cutoffs):
        calls.append(cutoffs)
        return {"mape": float(len(calls)), "rmse": 1.0}, {"mape": 2.0, "rmse": 2.0}

    if use_optuna:
        pytest.importorskip("optuna")
    else:
        monkeypatch.setitem(sys.modules, "optuna", None)
    monkeypatch.setattr(tuning, "evaluate", fake_evaluate)
    monkeypatch.setattr(tuning, "EXPERIMENTS_CSV", tmp_path / "experiments.csv")

    _, metrics, _ = tuning.tune_hyperparameters(random_walk_df, "AAPL", n_trials=3)

    *searches, holdout = calls
    assert searches
    assert all(max(search) < min(holdout) for search in searches)
    assert metrics["mape"] == len(calls)


class TestPrepareProphetDF:
    def test_has_expected_columns(self, sample_ohlcv_single: pd.DataFrame) -> None:
        from forecast.data.normalization import normalize_ohlcv

        normalized = normalize_ohlcv(sample_ohlcv_single, "SPY")
        result = prepare_prophet_df(normalized)
        for col in ("ds", "y", "volume", "rolling_mean_7", "rsi"):
            assert col in result.columns

    def test_y_matches_close(self, sample_ohlcv_single: pd.DataFrame) -> None:
        from forecast.data.normalization import normalize_ohlcv

        normalized = normalize_ohlcv(sample_ohlcv_single, "SPY")
        result = prepare_prophet_df(normalized)
        assert result["y"].iloc[0] == 100.0
