"""Session state: defaults, translation shortcut, URL sync and small widget helpers."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import streamlit as st

from forecast.config import SUPPORTED_TICKERS
from forecast.i18n import _

DEFAULT_TICKER = "THYAO.IS"
THEMES = ("light", "dark")
LANGUAGES = ("tr", "en")

_SIGNED_OUT: dict[str, Any] = {
    "jwt": None,
    "user_id": None,
    "username": "",
    "email": "",
    "is_verified": False,
    "last_login": None,
    "watchlist": None,
    "personal_news": None,
}
_DEFAULTS: dict[str, Any] = {
    **_SIGNED_OUT,
    "lang": "tr",
    "theme": "light",
    "ticker": DEFAULT_TICKER,
    "dialog": None,
    "auth_view": "login",
    "reset_token": None,
    "flash": None,
}


def _param(name: str, allowed: Sequence[str], fallback: str) -> str:
    value = st.query_params.get(name, "")
    for option in allowed:
        if value.lower() == option.lower():
            return option
    return fallback


def init() -> None:
    """Fill in missing state; a new session starts from the URL."""
    if "ticker" not in st.session_state:
        st.session_state.ticker = _param("symbol", SUPPORTED_TICKERS, DEFAULT_TICKER)
        st.session_state.theme = _param("theme", THEMES, "light")
        st.session_state.lang = _param("lang", LANGUAGES, "tr")
    for key, value in _DEFAULTS.items():
        st.session_state.setdefault(key, value)


def sync_url() -> None:
    """Keep the address bar shareable and safe to reload."""
    for name, value in (
        ("symbol", st.session_state.ticker),
        ("theme", st.session_state.theme),
        ("lang", st.session_state.lang),
    ):
        if st.query_params.get(name) != value:
            st.query_params[name] = value


def L(key: str, **kwargs: Any) -> str:
    return _(key, st.session_state.lang, **kwargs)


def signed_in() -> bool:
    return bool(st.session_state.jwt)


def sign_out() -> None:
    st.session_state.update(_SIGNED_OUT)


def select_ticker(ticker: str) -> None:
    st.session_state.ticker = ticker


def open_dialog(name: str) -> None:
    """Open a dialog on the next full run: ``auth`` views, ``account`` or ``preferences``."""
    st.session_state.dialog = name


def flash(kind: str, text: str) -> None:
    """Show a message once, on the next full run. ``kind`` is an ``st`` alert name."""
    st.session_state.flash = (kind, text)


def set_choice(key: str, value: Any) -> None:
    """Change a :func:`choice` from a callback."""
    st.session_state[f"_{key}_value"] = value
    st.session_state[f"{key}_{st.session_state.lang}"] = value


def choice(
    label: str,
    options: Sequence[Any],
    key: str,
    default: Any,
    format_func: Callable[[Any], str],
) -> Any:
    """Segmented control that always keeps one option selected.

    The widget key carries the language because translated labels change the widget's
    identity; the selection itself is kept separately and survives that.
    """
    kept = f"_{key}_value"
    widget = f"{key}_{st.session_state.lang}"
    st.session_state.setdefault(kept, default)
    if widget not in st.session_state:
        st.session_state[widget] = st.session_state[kept]

    def remember() -> None:
        if st.session_state[widget] is None:
            st.session_state[widget] = st.session_state[kept]
        else:
            st.session_state[kept] = st.session_state[widget]

    labels = {option: format_func(option) for option in options}
    with st.container(key=key):
        st.segmented_control(
            label, options, key=widget, format_func=labels.__getitem__,
            on_change=remember, label_visibility="collapsed",
        )
    return st.session_state[kept]
