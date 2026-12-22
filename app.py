"""E-Forecast — Streamlit quote page. The pieces live in ``forecast/ui``."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

import streamlit as st

from forecast.data.fundamentals import compute_price_stats
from forecast.data.providers.yahoo import DataFetchError, RateLimitedError
from forecast.forecasting.model import ModelError, currency_symbol
from forecast.ui import auth, data, layout, sections, state
from forecast.ui import format as fmt
from forecast.ui.charts import RANGES, build_chart, future_rows
from forecast.ui.state import L, choice
from forecast.ui.theme import stylesheet

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

HORIZONS = (1, 5, 10, 20)

st.set_page_config(page_title="E-Forecast", page_icon=":material/monitoring:", layout="wide")
state.init()
auth.handle_email_links()
state.sync_url()
st.markdown(stylesheet(st.session_state.theme), unsafe_allow_html=True)

ticker = st.session_state.ticker
lang = st.session_state.lang
currency = currency_symbol(ticker)

layout.top_bar()
layout.sidebar()
auth.show_requested_dialog()
if st.session_state.flash:
    alert, text = st.session_state.flash
    st.session_state.flash = None
    getattr(st, alert)(text)


def load_prices():
    listed = layout.market_quotes(ticker)
    if listed and ticker not in listed:
        # Yahoo answered for the whole market but does not know this symbol; asking
        # for its history would only retry for half a minute before failing.
        st.error(L("data_error", ticker=ticker))
        layout.footer()
        st.stop()
    try:
        with st.spinner(L("loading.prices")):
            return data.daily_prices(ticker)
    except RateLimitedError:
        st.warning(L("rate_limited", ticker=ticker))
    except DataFetchError:
        logger.warning("No prices for %s", ticker, exc_info=True)
        st.error(L("data_error", ticker=ticker))
    except Exception:
        logger.exception("Unexpected error while loading prices")
        st.error(L("unexpected_error"))
    layout.footer()
    st.stop()


prices = load_prices()
stats = compute_price_stats(prices)
quote = layout.market_quotes(ticker).get(ticker)
last_day = prices["ds"].iloc[-1]

if prices.attrs.get("stale_since"):
    saved_at = datetime.fromisoformat(prices.attrs["stale_since"])
    st.warning(L("stale_prices", saved_at=f"{fmt.date_time(saved_at, lang)} UTC"))

layout.quote_header(ticker, stats, quote, last_day, currency)

with st.container(key="controls"):
    kind_col, range_col, horizon_col = st.columns([1.6, 3.6, 4])
    with kind_col:
        kind = choice(L("chart.kind"), ["area", "candle"], "kind", "area", lambda k: L(f"chart.{k}"))
    with range_col:
        range_key = choice(L("chart.range"), RANGES, "range", "3m", lambda r: L(f"range.{r}"))
    with horizon_col:
        horizon = choice(L("horizon.label"), HORIZONS, "horizon", 5, lambda n: L("horizon.option", n=n))

chart_slot = st.empty()
card_slot = st.empty()


def draw_chart(future, key: str) -> None:
    figure = build_chart(
        prices, future, kind=kind, range_key=range_key, theme=st.session_state.theme, lang=lang,
        currency=currency, quote=quote,
        labels={name: L(f"chart.{name}") for name in ("price", "volume", "forecast", "band", "now")},
    )
    chart_slot.plotly_chart(
        figure, use_container_width=True, theme=None, key=key, config={"displayModeBar": False}
    )


# The first forecast for a symbol takes several seconds, so show the prices meanwhile.
finished = st.session_state.setdefault("finished_forecasts", set())
if (ticker, horizon) not in finished:
    draw_chart(None, "chart_prices")

result = future = None
try:
    with card_slot.container(), st.spinner(L("loading.forecast")):
        result = data.run_forecast(ticker, horizon, prices)
    future = future_rows(result["prediction"], last_day)
    finished.add((ticker, horizon))
except (ModelError, ValueError):
    logger.warning("No forecast for %s", ticker, exc_info=True)
    card_slot.error(L("model_error"))
except Exception:
    logger.exception("Unexpected error while forecasting")
    card_slot.error(L("unexpected_error"))

draw_chart(future, "chart")
if result is not None:
    with card_slot.container():
        layout.forecast_card(result, future, stats["last_close"], horizon, currency)

section = choice(L("section.label"), sections.SECTIONS, "section", "overview", lambda s: L(f"section.{s}"))
if section == "overview":
    sections.overview(ticker, stats, quote, currency, future)
elif section == "technical":
    sections.technical(stats, currency)
elif section == "news":
    sections.news(ticker)
else:
    sections.model(result, horizon, currency)

layout.footer()
