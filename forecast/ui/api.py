"""Gateway client: every call returns ``(data, error message)``."""

from __future__ import annotations

import time
from typing import Any

import httpx
import streamlit as st

from forecast.config import settings
from forecast.ui.state import L, flash, open_dialog, sign_out

GATEWAY_BASE = f"http://{settings.GATEWAY_HOST}:{settings.GATEWAY_PORT}"
PERSONAL_NEWS_TTL = 300

Result = tuple[Any, str | None]


def _error_detail(resp: httpx.Response) -> str:
    fallback = f"HTTP {resp.status_code}"
    try:
        detail = resp.json().get("detail", fallback)
    except Exception:
        return fallback
    # FastAPI validation errors (422) carry a list of {loc, msg, ...} objects.
    if isinstance(detail, list):
        msgs = [str(d.get("msg", "")).removeprefix("Value error, ") for d in detail if isinstance(d, dict)]
        return "; ".join(m for m in msgs if m) or fallback
    return str(detail)


def request(method: str, path: str, body: dict | None = None, timeout: float = 15) -> Result:
    token = st.session_state.jwt
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        resp = httpx.request(
            method, f"{GATEWAY_BASE}{path}", json=body, headers=headers, timeout=timeout
        )
    except httpx.HTTPError:
        return None, L("auth.error.network")

    if resp.is_success:
        try:
            return resp.json(), None
        except ValueError:
            return None, L("auth.error.network")
    if resp.status_code == 401 and path.startswith("/api/v1/users/"):
        # The token expired or the gateway restarted with a new key.
        sign_out()
        flash("warning", L("auth.error.session_expired"))
        open_dialog("login")
        st.rerun()
    if resp.status_code == 401:
        return None, L("auth.error.invalid_credentials")
    if resp.status_code == 429:
        return None, L("auth.error.too_many_attempts")
    return None, _error_detail(resp)


def _user_path(suffix: str) -> str:
    return f"/api/v1/users/{st.session_state.user_id}/{suffix}"


# ── Watchlist ─────────────────────────────────────────────────────────────


def watchlist() -> Result:
    """The signed-in user's symbols, loaded once per session."""
    if st.session_state.watchlist is None:
        data, err = request("GET", _user_path("watchlist"))
        if err:
            return [], err
        st.session_state.watchlist = data if isinstance(data, list) else []
    return st.session_state.watchlist, None


def set_watched(ticker: str, watched: bool) -> str | None:
    if watched:
        _, err = request("POST", _user_path("watchlist"), {"ticker": ticker})
    else:
        _, err = request("DELETE", _user_path(f"watchlist/{ticker}"))
    st.session_state.watchlist = None
    st.session_state.personal_news = None
    return err


# ── Preferences and news ──────────────────────────────────────────────────


def preferences() -> Result:
    return request("GET", _user_path("preferences"))


def save_preferences(body: dict) -> str | None:
    _, err = request("PUT", _user_path("preferences"), body)
    st.session_state.personal_news = None
    return err


def personal_news() -> Result:
    saved = st.session_state.personal_news
    if saved and time.monotonic() - saved[0] < PERSONAL_NEWS_TTL:
        return saved[1], None
    # The gateway collects news for every watched symbol, which takes a while.
    data, err = request("GET", _user_path("news?max_results=20"), timeout=60)
    if err:
        return [], err
    items = (data or {}).get("data", [])
    st.session_state.personal_news = (time.monotonic(), items)
    return items, None


def send_feedback(news_id: str, ticker: str, rating: int) -> str | None:
    _, err = request("POST", _user_path("feedback"), {"news_id": news_id, "ticker": ticker, "rating": rating})
    st.session_state.personal_news = None
    return err
