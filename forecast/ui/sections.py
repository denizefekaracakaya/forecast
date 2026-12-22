"""Sections under the chart: overview, technicals, news and model."""

from __future__ import annotations

import logging
from datetime import datetime
from html import escape
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st

from forecast.config import DEFAULT_PARAMS
from forecast.data.companies import short_symbol
from forecast.forecasting.model import ModelError
from forecast.i18n import _
from forecast.ui import api, data
from forecast.ui import format as fmt
from forecast.ui.layout import html, verdict
from forecast.ui.state import L, choice, open_dialog, signed_in

logger = logging.getLogger(__name__)

SECTIONS = ("overview", "technical", "news", "model")
SENTIMENT_SIDE = {"bullish": "up", "bearish": "down"}


def _title(key: str) -> None:
    html(f'<div class="sec">{L(key)}</div>')


def _table(headers: list[str], rows: list[list[str]]) -> str:
    """Cells must already be safe HTML."""
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return (
        f'<div class="tbl-wrap"><table class="tbl num"><thead><tr>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


# ── Overview ──────────────────────────────────────────────────────────────


def overview(ticker: str, stats: dict, quote: dict | None, currency: str, future: pd.DataFrame | None) -> None:
    lang = st.session_state.lang
    with st.spinner(L("loading.stats")):
        info = data.fundamentals(ticker)
    quote = quote or {}
    day_low, day_high = quote.get("day_low"), quote.get("day_high")
    if day_low is None or day_high is None:
        day_low, day_high = stats["last_low"], stats["last_high"]
    rows = [
        ("stat.open", fmt.price(quote.get("open") or stats["last_open"], currency, lang)),
        ("stat.day_range", f"{fmt.number(day_low, lang)} – {fmt.number(day_high, lang)}"),
        ("stat.volume", fmt.compact(quote.get("volume") or stats["last_volume"], lang)),
        ("stat.avg_volume", fmt.compact(stats.get("avg_volume_30"), lang)),
        ("stat.week52_low", fmt.price(stats.get("week52_low"), currency, lang)),
        ("stat.week52_high", fmt.price(stats.get("week52_high"), currency, lang)),
        ("stat.ytd", fmt.percent(stats.get("ytd_change_pct"), lang, signed=True)),
        ("stat.market_cap", fmt.compact(info.get("marketCap"), lang, currency)),
        ("stat.pe", fmt.number(info.get("trailingPE"), lang)),
        ("stat.forward_pe", fmt.number(info.get("forwardPE"), lang)),
        ("stat.dividend", fmt.percent(info.get("dividendYield"), lang)),
        ("stat.beta", fmt.number(info.get("beta"), lang)),
    ]
    _title("stat.title")
    html('<div class="kv num">' + "".join(
        f"<div><span>{L(key)}</span><b>{value}</b></div>" for key, value in rows if value != fmt.EMPTY
    ) + "</div>")

    if future is not None and not future.empty:
        _title("forecast.table")
        html(_table(
            [L("forecast.date"), L("forecast.low"), L("forecast.label"), L("forecast.high")],
            [
                [
                    fmt.short_date(day.ds, lang),
                    fmt.price(day.yhat_lower, currency, lang),
                    f"<b>{fmt.price(day.yhat, currency, lang)}</b>",
                    fmt.price(day.yhat_upper, currency, lang),
                ]
                for day in future.itertuples()
            ],
        ))


# ── Technicals ────────────────────────────────────────────────────────────


def _reading(key: str, side: str) -> str:
    return f'<span class="{side}">{fmt.ARROWS[side]} {L(key)}</span>'


def technical_rows(stats: dict, currency: str, lang: str) -> list[list[str]]:
    rows = []
    rsi = stats.get("rsi")
    if fmt.is_number(rsi):
        key, side = ("tech.overbought", "down") if rsi >= 70 else ("tech.oversold", "up") if rsi <= 30 else ("tech.neutral", "flat")
        rows.append([L("tech.rsi"), fmt.number(rsi, lang, 1), _reading(key, side)])
    for key, label in (("sma_20", "tech.sma20"), ("sma_50", "tech.sma50")):
        value = stats.get(key)
        if fmt.is_number(value):
            above = stats["last_close"] >= value
            rows.append([L(label), fmt.price(value, currency, lang), _reading("tech.above" if above else "tech.below", "up" if above else "down")])
    cross = stats.get("sma_cross_pct")
    if fmt.is_number(cross):
        rows.append([L("tech.cross"), fmt.percent(cross, lang, signed=True), _reading("tech.trend_up" if cross > 0 else "tech.trend_down", "up" if cross > 0 else "down")])
    momentum = stats.get("momentum_5")
    if fmt.is_number(momentum):
        side = fmt.direction(momentum)
        rows.append([L("tech.momentum"), fmt.percent(momentum, lang, signed=True), _reading({"up": "tech.rising", "down": "tech.falling", "flat": "tech.neutral"}[side], side)])
    volume = stats.get("volume_vs_avg_pct")
    if fmt.is_number(volume):
        rows.append([L("tech.volume"), fmt.percent(volume, lang, signed=True), _reading("tech.volume_high" if volume > 0 else "tech.volume_low", "flat")])
    return rows


def technical(stats: dict, currency: str) -> None:
    _title("section.technical")
    st.caption(L("tech.note"))
    html(_table(
        [L("tech.indicator"), L("tech.value"), L("tech.reading")],
        technical_rows(stats, currency, st.session_state.lang),
    ))


# ── News ──────────────────────────────────────────────────────────────────


def news_item(item: dict, lang: str) -> str:
    """One headline as HTML. Titles and links come from outside, so both are untrusted."""
    title = escape(str(item.get("title") or ""))
    url = str(item.get("url") or "")
    try:
        parts = urlsplit(url)
        safe = parts.scheme in ("http", "https") and bool(parts.netloc)
    except ValueError:
        safe = False
    if safe:
        title = f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{title}</a>'

    meta = [escape(str(item.get("source") or ""))]
    published = item.get("published_at")
    if isinstance(published, str):
        try:
            published = datetime.fromisoformat(published)
        except ValueError:
            published = None
    if isinstance(published, datetime):
        meta.append(fmt.date_time(published, lang))
    if item.get("ticker"):
        meta.append(escape(short_symbol(str(item["ticker"]))))
    sentiment = item.get("sentiment")
    sentiment = sentiment if sentiment in ("bullish", "bearish") else "neutral"
    side = SENTIMENT_SIDE.get(sentiment, "flat")
    meta.append(f'<span class="{side}">{fmt.ARROWS[side]} {_("sentiment." + sentiment, lang)}</span>')
    return f'<div class="news">{title}<div class="meta">{" · ".join(m for m in meta if m)}</div></div>'


def _rate(news_id: str, ticker: str, rating: int) -> None:
    err = api.send_feedback(news_id, ticker, rating)
    st.toast(err or L("feedback.saved"))


def news(ticker: str) -> None:
    lang = st.session_state.lang
    feed = choice(L("section.news"), ["stock", "personal"], "feed", "stock", lambda f: L(f"news.{f}"))
    if feed == "personal" and not signed_in():
        st.info(L("personalized.signed_out"))
        st.button(L("login.button"), key="news_login", on_click=open_dialog, args=("login",))
        return

    err = None
    with st.spinner(L("loading.news")):
        if feed == "personal":
            items, err = api.personal_news()
        else:
            try:
                items = data.news(ticker)
            except Exception:
                items, err = [], L("news.error")
    if err:
        st.warning(err)
    elif not items:
        st.info(L("personalized.empty" if feed == "personal" else "news.empty"))
    for i, item in enumerate(items):
        if not (signed_in() and item.get("id")):
            html(news_item(item, lang))
            continue
        text, like, dislike = st.columns([12, 1, 1], vertical_alignment="center")
        with text:
            html(news_item(item, lang))
        args = (item["id"], item.get("ticker") or ticker)
        like.button("", key=f"like_{feed}_{i}", icon=":material/thumb_up:", help=L("feedback.like"), on_click=_rate, args=(*args, 1))
        dislike.button("", key=f"dislike_{feed}_{i}", icon=":material/thumb_down:", help=L("feedback.dislike"), on_click=_rate, args=(*args, -1))


# ── Model ─────────────────────────────────────────────────────────────────


def model(ticker: str, prices: pd.DataFrame, horizon: int, currency: str) -> None:
    lang = st.session_state.lang
    _title("model.title")
    st.markdown(L("model.how"))
    _title("model.prophet")
    st.markdown(L("model.prophet_how", n=horizon))
    try:
        with st.spinner(L("loading.forecast")):
            result = data.model_result(ticker, horizon, prices)
    except ModelError:
        logger.warning("No model result for %s", ticker, exc_info=True)
        st.info(L("model.none"))
        return
    metrics, baseline = result["metrics"], result["baseline"]
    change = (result["end"] / float(prices["close"].iloc[-1]) - 1) * 100
    st.markdown(L("model.says", price=fmt.price(result["end"], currency, lang), change=fmt.percent(change, lang, signed=True)))
    key, tone = verdict(metrics, baseline)
    if key == "verdict.untested":
        st.info(L("verdict.untested"))
    else:
        html(f'<b class="{tone}">{L(key)}</b>')
        html(_table(
            [L("model.metric"), L("model.ours"), L("model.naive")],
            [
                [L("model.mape"), fmt.percent(metrics["mape"], lang), fmt.percent(baseline["mape"], lang)],
                [L("model.rmse"), fmt.price(metrics["rmse"], currency, lang), fmt.price(baseline["rmse"], currency, lang)],
            ],
        ))
        st.caption(L("model.lower_better"))
    with st.expander(L("model.params")):
        html(_table([L("model.param"), L("tech.value")], [[escape(str(k)), escape(str(v))] for k, v in DEFAULT_PARAMS.items()]))
