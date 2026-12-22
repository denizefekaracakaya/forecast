"""Last successfully fetched prices on disk, used when Yahoo rate-limits us."""

from __future__ import annotations

import logging
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from forecast.config import PRICE_STORE_DIR, settings

logger = logging.getLogger(__name__)


def _path(ticker: str) -> Path:
    return PRICE_STORE_DIR / f"{ticker}.csv"


def save(ticker: str, raw: pd.DataFrame) -> None:
    """Save prices. Failures are logged: the store is only a fallback."""
    tmp: str | None = None
    try:
        PRICE_STORE_DIR.mkdir(parents=True, exist_ok=True)
        # Write then rename, so a concurrent reader never sees half a file.
        fd, tmp = tempfile.mkstemp(dir=PRICE_STORE_DIR, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            raw.to_csv(f, index_label="Date")
        os.replace(tmp, _path(ticker))
    except OSError as exc:
        logger.warning("Could not save prices for %s: %s", ticker, exc)
        if tmp is not None:
            Path(tmp).unlink(missing_ok=True)


def load(ticker: str) -> pd.DataFrame | None:
    """Return saved prices with ``attrs["stale_since"]``, or None if missing or too old."""
    path = _path(ticker)
    try:
        saved_at = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        if datetime.now(UTC) - saved_at > timedelta(days=settings.PRICE_STORE_MAX_AGE_DAYS):
            return None
        raw = pd.read_csv(path, index_col="Date", parse_dates=["Date"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        logger.warning("Could not read saved prices for %s: %s", ticker, exc)
        return None
    raw.attrs["stale_since"] = saved_at.isoformat()
    return raw
