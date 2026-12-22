"""Tests for the shown forecast and the model comparison report."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from forecast.forecasting.baseline import band_coverage, baseline_forecast
from forecast.forecasting.model import ModelError

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "compare_models.py"


def make_prices(days: int, sigma: float = 0.02) -> pd.DataFrame:
    close = 100 * np.exp(np.random.default_rng(0).normal(0, sigma, days).cumsum())
    return pd.DataFrame({"ds": pd.bdate_range(end="2026-12-18", periods=days), "close": close})


def test_forecast_holds_last_close_and_widens() -> None:
    prices = make_prices(300)
    future = baseline_forecast(prices, 5)
    assert list(future["ds"]) == list(pd.bdate_range("2026-12-21", periods=5))
    assert (future["yhat"] == prices["close"].iloc[-1]).all()
    width = np.log(future["yhat_upper"] / future["yhat_lower"])
    assert width.iloc[3] == pytest.approx(2 * width.iloc[0])


@pytest.mark.parametrize("days", [1, 20])
def test_range_is_calibrated_on_a_random_walk(days: int) -> None:
    assert band_coverage(make_prices(5000), days) == pytest.approx(0.8, abs=0.05)


def test_short_history() -> None:
    assert len(baseline_forecast(make_prices(21), 1)) == 1
    with pytest.raises(ModelError):
        baseline_forecast(make_prices(20), 1)
    assert band_coverage(make_prices(30), 20) is None


def test_constant_price_gives_zero_width() -> None:
    prices = make_prices(60, sigma=0)
    assert baseline_forecast(prices, 3)["yhat_upper"].iloc[-1] == pytest.approx(100)


@pytest.mark.parametrize(
    ("coverage", "passed"), [(0.8, True), (0.5, False), (0.99, False), (None, False)]
)
def test_comparison_fails_when_range_is_off(coverage, passed) -> None:
    spec = importlib.util.spec_from_file_location("compare_models", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    lines, ok = script.summarize([{"horizon": 5, "ratio": 1.2, "coverage": coverage}])
    assert ok is passed
    assert "median 1.20" in lines[0]
    assert script.summarize([]) == ([], False)
