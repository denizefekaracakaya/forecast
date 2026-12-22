"""Page frame: top bar, sidebar lists, quote header and forecast summary."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from forecast.config import SUPPORTED_TICKERS, TICKERS_BIST, TICKERS_US
from forecast.data.companies import company_name, short_symbol
from forecast.ui import api, data
from forecast.ui import format as fmt
from forecast.ui.state import L, choice, flash, open_dialog, select_ticker, set_choice, signed_in

MARKETS = {"bist": TICKERS_BIST, "us": TICKERS_US}
# A gap below this share of the simple guess's error is too small to call.
SIMILAR_ERROR = 0.1


def market_key(ticker: str) -> str:
    return "bist" if ticker.endswith(".IS") else "us"


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ── Top bar ───────────────────────────────────────────────────────────────


def _search_picked() -> None:
    if st.session_state.search:
        select_ticker(st.session_state.search)
        set_choice("market", market_key(st.session_state.ticker))
    st.session_state.search = None


def _toggle_lang() -> None:
    st.session_state.lang = "en" if st.session_state.lang == "tr" else "tr"


def _toggle_theme() -> None:
    st.session_state.theme = "light" if st.session_state.theme == "dark" else "dark"


def top_bar() -> None:
    with st.container(key="topbar"):
        brand, search, lang, theme, account = st.columns([1.5, 5, 0.7, 0.6, 1.4])
        with brand:
            html('<div class="brand">E<b>Forecast</b></div>')
        with search:
            st.selectbox(
                L("search.label"), SUPPORTED_TICKERS, index=None, key="search",
                format_func=lambda t: f"{short_symbol(t)} · {company_name(t)}",
                placeholder=L("search.placeholder"), on_change=_search_picked,
                label_visibility="collapsed",
            )
        with lang:
            st.button(
                "EN" if st.session_state.lang == "tr" else "TR", key="lang_toggle",
                help=L("language.switch"), on_click=_toggle_lang, use_container_width=True,
            )
        with theme:
            dark = st.session_state.theme == "dark"
            st.button(
                "", key="theme_toggle", on_click=_toggle_theme, use_container_width=True,
                icon=":material/light_mode:" if dark else ":material/dark_mode:",
                help=L("theme.to_light" if dark else "theme.to_dark"),
            )
        with account:
            if signed_in():
                st.button(
                    st.session_state.username, key="open_account", icon=":material/person:",
                    on_click=open_dialog, args=("account",), use_container_width=True,
                )
            else:
                st.button(
                    L("login.button"), key="open_login", type="primary",
                    on_click=open_dialog, args=("login",), use_container_width=True,
                )


# ── Sidebar ───────────────────────────────────────────────────────────────


def _row(ticker: str, quote: dict | None, group: str) -> None:
    change = quote.get("change_pct") if quote else None
    lang = st.session_state.lang
    label = f"**{short_symbol(ticker)}** *{company_name(ticker)}*"
    if fmt.is_number(change):
        label += f" `{fmt.percent(change, lang, signed=True)}`"
    st.button(
        label, key=f"row_{fmt.direction(change)}_{group}_{ticker}",
        type="primary" if ticker == st.session_state.ticker else "secondary",
        on_click=select_ticker, args=(ticker,), use_container_width=True,
    )


def sidebar() -> None:
    with st.sidebar:
        html(f'<div class="side-title">{L("watchlist.title")}</div>')
        if signed_in():
            symbols, err = api.watchlist()
            if err:
                st.caption(err)
            elif not symbols:
                st.caption(L("watchlist.empty"))
            for ticker in symbols:
                _row(ticker, market_quotes(ticker).get(ticker), "w")
        else:
            st.caption(L("watchlist.signed_out"))

        html(f'<div class="side-title" style="margin-top:1rem">{L("market.title")}</div>')
        market = choice(
            L("market.title"), list(MARKETS), "market", market_key(st.session_state.ticker),
            lambda m: L(f"market.{m}"),
        )
        listed = data.quotes(tuple(MARKETS[market]))
        with st.container(height=520, border=False):
            for ticker in MARKETS[market]:
                # Yahoo leaves out delisted symbols; do not offer those here.
                if not listed or ticker in listed:
                    _row(ticker, listed.get(ticker), "m")


def market_quotes(ticker: str) -> dict[str, dict]:
    return data.quotes(tuple(MARKETS[market_key(ticker)]))


# ── Quote header ──────────────────────────────────────────────────────────


def _toggle_watch(ticker: str, watched: bool) -> None:
    err = api.set_watched(ticker, not watched)
    if err:
        flash("error", err)


def _range_bar(low: float, high: float, value: float, lang: str) -> str:
    position = (value - low) / (high - low) * 100 if high > low else 50
    position = min(max(position, 0), 100)
    return (
        f'<div class="range"><div>{L("week52.range")}</div>'
        f'<div class="track"><div class="dot" style="left:{position:.1f}%"></div></div>'
        f'<div class="ends num"><span>{fmt.number(low, lang)}</span><span>{fmt.number(high, lang)}</span></div></div>'
    )


def quote_header(ticker: str, stats: dict, quote: dict | None, last_day: pd.Timestamp, currency: str) -> None:
    lang = st.session_state.lang
    if quote:
        value, change, change_pct = quote["price"], quote["change"], quote["change_pct"]
        when = fmt.date_time(quote["time"], lang) if quote["time"] else fmt.short_date(last_day, lang)
        note = f"{when} · {L('quote.delayed')}"
    else:
        value, change, change_pct = stats["last_close"], stats["daily_change"], stats["daily_change_pct"]
        note = L("quote.close", date=fmt.short_date(last_day, lang))
    side = fmt.direction(change_pct)

    main, extent, action = st.columns([5, 3, 1.6], vertical_alignment="bottom")
    with main:
        html(
            f'<div class="quote"><h1>{escape(company_name(ticker))}</h1>'
            f'<div class="sub">{escape(short_symbol(ticker))} · {L("market." + market_key(ticker))}</div>'
            f'<div class="line"><span class="price num">{fmt.price(value, currency, lang)}</span>'
            f'<span class="change num {side}">{fmt.ARROWS[side]} {fmt.price(change, currency, lang, signed=True)} '
            f'({fmt.percent(change_pct, lang, signed=True)})</span></div>'
            f'<div class="time">{note}</div></div>'
        )
    with extent:
        low, high = stats.get("week52_low"), stats.get("week52_high")
        if low is not None and high is not None:
            html(_range_bar(min(low, value), max(high, value), value, lang))
    with action:
        if signed_in():
            symbols, err = api.watchlist()
            watched = ticker in symbols
            st.button(
                L("watchlist.remove" if watched else "watchlist.add"), key="watch_toggle",
                icon=":material/star:" if watched else ":material/add:", disabled=bool(err),
                on_click=_toggle_watch, args=(ticker, watched), use_container_width=True,
            )
        else:
            st.button(
                L("watchlist.add"), key="watch_toggle", icon=":material/add:",
                on_click=open_dialog, args=("login",), use_container_width=True,
            )


# ── Forecast summary ──────────────────────────────────────────────────────


def verdict(metrics: dict | None, baseline: dict | None) -> tuple[str, str]:
    """Translation key and colour class for how the model did in its own backtest."""
    if not metrics or not baseline:
        return "verdict.untested", "flat"
    model, naive = metrics["mape"], baseline["mape"]
    if not (fmt.is_number(model) and fmt.is_number(naive)):
        return "verdict.untested", "flat"
    if abs(model - naive) < SIMILAR_ERROR * naive:
        return "verdict.similar", "flat"
    return ("verdict.better", "up") if model < naive else ("verdict.worse", "down")


def forecast_card(result: dict, future: pd.DataFrame, last_close: float, horizon: int, currency: str) -> None:
    lang = st.session_state.lang
    end = future.iloc[-1]
    change = (end["yhat"] / last_close - 1) * 100 if last_close else None
    side = fmt.direction(change)
    key, tone = verdict(result["metrics"], result["baseline"])
    numbers = {}
    if key != "verdict.untested":
        numbers = {
            "model": fmt.percent(result["metrics"]["mape"], lang),
            "naive": fmt.percent(result["baseline"]["mape"], lang),
        }
    html(
        f'<div class="fc"><div><div class="label">{L("forecast.card", n=horizon)} · {fmt.short_date(end["ds"], lang, year=False)}</div>'
        f'<div class="value num">{fmt.price(end["yhat"], currency, lang)}</div></div>'
        f'<div><div class="label">{L("forecast.vs_close")}</div>'
        f'<div class="small num {side}">{fmt.ARROWS[side]} {fmt.percent(change, lang, signed=True)}</div></div>'
        f'<div><div class="label">{L("forecast.band")}</div>'
        f'<div class="small num">{fmt.number(end["yhat_lower"], lang)} – {fmt.number(end["yhat_upper"], lang)}</div></div>'
        f'<div class="verdict"><b class="{tone}">{L(key + ".title")}</b><br>'
        f'<span class="muted">{L(key, **numbers)}</span></div></div>'
    )


def footer() -> None:
    html(f'<div class="foot">{L("app.disclaimer")}</div>')
