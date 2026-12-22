#!/usr/bin/env python3
"""Compare the Prophet model with "the price stays the same" on many stocks.

Usage:
    python scripts/compare_models.py [TICKER ...] [--horizons 1 5 10 20] [--workers N]

Exits with 1 if the range shown in the app holds the real price too rarely or too
often, or if prices for most stocks are missing. The Prophet numbers are a report:
a median ratio clearly below 1 would be a reason to show its forecast again.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, median

# Allow `python scripts/<name>.py` from anywhere without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from forecast.config import DEFAULT_PARAMS
from forecast.data.normalization import normalize_ohlcv
from forecast.data.providers.yahoo import (
    BATCH_WAITS,
    DataFetchError,
    RateLimitedError,
    YahooProvider,
)
from forecast.forecasting.baseline import band_coverage
from forecast.forecasting.model import (
    ModelError,
    evaluate,
    prepare_prophet_df,
    validate_ticker,
)

TICKERS = [
    "THYAO.IS", "GARAN.IS", "AKBNK.IS", "ASELS.IS", "EREGL.IS",
    "KCHOL.IS", "BIMAS.IS", "TUPRS.IS", "SISE.IS", "TCELL.IS",
    "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "JPM", "WMT", "SPCX",
]
HORIZONS = (1, 5, 10, 20)
COVERAGE_RANGE = (0.70, 0.90)


def score(job: tuple) -> dict | None:
    """Backtest one stock at one horizon."""
    ticker, prices, horizon = job
    logging.disable(logging.INFO)
    try:
        model, naive = evaluate(prepare_prophet_df(prices), DEFAULT_PARAMS, horizon)
    except ModelError as exc:
        print(f"{ticker} {horizon}: {exc}", file=sys.stderr)
        return None
    return {
        "ticker": ticker, "horizon": horizon, "model": model["mape"], "naive": naive["mape"],
        "ratio": model["mape"] / naive["mape"] if naive["mape"] else float("nan"),
        "coverage": band_coverage(prices, horizon),
    }


def summarize(rows: list[dict]) -> tuple[list[str], bool]:
    """Report lines per horizon, and whether the shown range is well calibrated."""
    lines, passed = [], bool(rows)
    for horizon in sorted({r["horizon"] for r in rows}):
        group = [r for r in rows if r["horizon"] == horizon]
        ratios = [r["ratio"] for r in group if r["ratio"] == r["ratio"]]
        covered = [r["coverage"] for r in group if r["coverage"] is not None]
        coverage = mean(covered) if covered else float("nan")
        calibrated = COVERAGE_RANGE[0] <= coverage <= COVERAGE_RANGE[1]
        passed = passed and calibrated
        ratio_text = (
            f"median {median(ratios):.2f}, worst {max(ratios):.2f}, "
            f"better in {sum(r < 1 for r in ratios)}/{len(ratios)}"
            if ratios else "no data"
        )
        lines.append(
            f"{horizon:>2} days | Prophet error / no-change error: {ratio_text} | "
            f"range held {coverage:.0%} ({'ok' if calibrated else 'OUT OF RANGE'})"
        )
    return lines, passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare Prophet with a no-change forecast.")
    parser.add_argument("tickers", nargs="*", default=TICKERS)
    parser.add_argument("--horizons", type=int, nargs="+", default=list(HORIZONS))
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")

    provider = YahooProvider(rate_limit_waits=BATCH_WAITS, allow_stale=False)
    prices = {}
    for ticker in map(validate_ticker, args.tickers):
        try:
            prices[ticker] = normalize_ohlcv(provider.fetch_history(ticker), ticker, source="yahoo")
        except (DataFetchError, RateLimitedError) as exc:
            print(f"{ticker}: {exc}", file=sys.stderr)

    jobs = [(t, p, h) for t, p in prices.items() for h in args.horizons]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for r in pool.map(score, jobs) if r]

    for r in rows:
        held = "-" if r["coverage"] is None else f"{r['coverage']:.0%}"
        print(
            f"{r['ticker']:<9} {r['horizon']:>2} days | Prophet {r['model']:6.2f}% | "
            f"no change {r['naive']:6.2f}% | ratio {r['ratio']:.2f} | range held {held}"
        )
    lines, passed = summarize(rows)
    print("\n" + "\n".join(lines))
    if len(prices) * 2 < len(args.tickers):
        print("Prices for most stocks are missing.")
        passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
