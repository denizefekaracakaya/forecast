"""Tests for the Streamlit UI: formatting, chart, translations and whole-page runs."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest
from streamlit.testing.v1.element_tree import ButtonGroup

from forecast.config import SUPPORTED_TICKERS
from forecast.data import quotes as quotes_module
from forecast.data.companies import COMPANY_NAMES, company_name
from forecast.data.providers.yahoo import DataFetchError, RateLimitedError
from forecast.forecasting.baseline import baseline_forecast
from forecast.forecasting.model import ModelError
from forecast.i18n import TRANSLATIONS
from forecast.ui import api, sections
from forecast.ui import format as fmt
from forecast.ui.charts import RANGES, build_chart, slice_range
from forecast.ui.layout import verdict
from forecast.ui.theme import TOKENS, stylesheet

ROOT = Path(__file__).resolve().parent.parent


def make_raw(days: int = 500, end: str = "2026-12-21") -> pd.DataFrame:
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, days)))
    index = pd.bdate_range(end=end, periods=days)
    return pd.DataFrame(
        {"Open": close * 0.99, "High": close * 1.02, "Low": close * 0.98, "Close": close, "Volume": 1e6},
        index=index,
    )


def make_prices(days: int = 500, end: str = "2026-12-21") -> pd.DataFrame:
    raw = make_raw(days, end)
    return raw.rename(columns=str.lower).rename_axis("ds").reset_index()


def make_prediction(last_day: pd.Timestamp, horizon: int = 5) -> pd.DataFrame:
    days = pd.bdate_range(last_day, periods=horizon + 1)
    return pd.DataFrame({"ds": days, "yhat": 100.0, "yhat_lower": 95.0, "yhat_upper": 105.0})


# ── Formatting ────────────────────────────────────────────────────────────


class TestFormat:
    @pytest.mark.parametrize(
        ("lang", "signed", "expected"),
        [("tr", False, "1.234,50 ₺"), ("en", False, "₺1,234.50"), ("tr", True, "+1.234,50 ₺"), ("en", True, "+₺1,234.50")],
    )
    def test_price(self, lang, signed, expected) -> None:
        assert fmt.price(1234.5, "₺", lang, signed) == expected

    def test_negative_price_keeps_sign_before_currency(self) -> None:
        assert fmt.price(-1.79, "$", "en", signed=True) == "-$1.79"

    @pytest.mark.parametrize("value", [None, float("nan"), float("inf"), "n/a"])
    def test_missing_values(self, value) -> None:
        assert fmt.price(value, "$", "en") == fmt.EMPTY
        assert fmt.percent(value, "tr") == fmt.EMPTY
        assert fmt.compact(value, "tr", "₺") == fmt.EMPTY
        assert fmt.direction(value) == "flat"

    def test_compact(self) -> None:
        assert fmt.compact(1.25e9, "tr", "₺") == "1,25 Mr ₺"
        assert fmt.compact(1.25e9, "en", "$") == "$1.25B"
        assert fmt.compact(950, "en") == "950"

    def test_tiny_change_is_flat_and_unsigned(self) -> None:
        assert fmt.direction(-0.001) == "flat"
        assert fmt.percent(-0.001, "en", signed=True) == "0.00%"

    def test_dates(self) -> None:
        moment = datetime(2026, 12, 2, 9, 5)
        assert fmt.short_date(moment, "tr") == "2 Ara 2026"
        assert fmt.short_date(moment, "en") == "Dec 2, 2026"
        assert fmt.date_time(moment, "tr") == "2 Ara 09:05"


# ── Chart ─────────────────────────────────────────────────────────────────


class TestChart:
    LABELS = {name: name for name in ("price", "volume", "forecast", "band", "now")}

    def test_ranges(self) -> None:
        prices = make_prices()
        lengths = [len(slice_range(prices, key)) for key in ("1m", "3m", "6m", "1y", "2y")]
        assert lengths == sorted(lengths)
        assert lengths[-1] == len(prices)
        assert slice_range(prices, "ytd")["ds"].min() >= pd.Timestamp("2026-01-01")

    def test_ytd_on_first_trading_day_still_draws_a_line(self) -> None:
        assert len(slice_range(make_prices(end="2026-01-01"), "ytd")) == 2

    @pytest.mark.parametrize("kind", ["area", "candle"])
    @pytest.mark.parametrize("theme", ["light", "dark"])
    @pytest.mark.parametrize("range_key", RANGES)
    def test_builds_with_forecast_connected_to_last_close(self, kind, theme, range_key) -> None:
        prices = make_prices()
        future = baseline_forecast(prices, 5)
        fig = build_chart(
            prices, future, kind=kind, range_key=range_key, theme=theme, lang="tr",
            currency="₺", labels=self.LABELS,
        )
        line = next(t for t in fig.data if t.name == "forecast")
        assert line.y[0] == prices["close"].iloc[-1]
        assert fig.layout.yaxis.range[0] < future["yhat_lower"].min()
        assert fig.layout.yaxis.range[1] > future["yhat_upper"].max()

    def test_newer_quote_is_drawn_and_older_is_not(self) -> None:
        prices = make_prices()

        def names(day: int) -> list[str]:
            quote = {"price": 101.0, "time": datetime(2026, 12, day, 12, tzinfo=UTC)}
            fig = build_chart(
                prices, None, kind="area", range_key="1m", theme="light", lang="en",
                currency="$", labels=self.LABELS, quote=quote,
            )
            return [t.name for t in fig.data]

        assert "now" in names(22)
        assert "now" not in names(21)


# ── Reliability verdict ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("model", "naive", "key"),
    [
        (1.0, 2.0, "verdict.better"),
        (2.15, 2.19, "verdict.similar"),
        (2.24, 1.70, "verdict.worse"),
        (float("nan"), 1.0, "verdict.untested"),
    ],
)
def test_verdict(model, naive, key) -> None:
    assert verdict({"mape": model}, {"mape": naive})[0] == key


def test_verdict_without_backtest() -> None:
    assert verdict(None, None)[0] == "verdict.untested"


# ── Text, names, theme ────────────────────────────────────────────────────


def test_translations_match_and_are_all_defined() -> None:
    assert TRANSLATIONS["tr"].keys() == TRANSLATIONS["en"].keys()
    for key, text in TRANSLATIONS["tr"].items():
        fields = re.findall(r"{(\w+)}", text)
        assert set(fields) == set(re.findall(r"{(\w+)}", TRANSLATIONS["en"][key])), key
    source = "".join(p.read_text(encoding="utf-8") for p in [ROOT / "app.py", *(ROOT / "forecast/ui").glob("*.py")])
    used = set(re.findall(r'\bL\(\s*"([\w.]+)"\s*[,)]', source))
    assert used and used <= TRANSLATIONS["tr"].keys()


def test_every_symbol_has_a_name() -> None:
    assert set(COMPANY_NAMES) == set(SUPPORTED_TICKERS)
    assert company_name("NEW.IS") == "NEW"


def test_themes_define_the_same_tokens() -> None:
    assert TOKENS["light"].keys() == TOKENS["dark"].keys()
    css = stylesheet("dark")
    assert set(re.findall(r"var\(--([\w-]+)\)", css)) <= TOKENS["dark"].keys()
    assert "\n\n" not in css


# ── News ──────────────────────────────────────────────────────────────────


class TestNewsItem:
    def test_escapes_title_and_source(self) -> None:
        markup = sections.news_item(
            {"title": "<img src=x onerror=alert(1)>", "source": "<b>x</b>", "url": "https://example.com/?a=1&b=\"2"}, "tr"
        )
        assert "<img" not in markup and "<b>" not in markup
        assert 'href="https://example.com/?a=1&amp;b=&quot;2"' in markup

    @pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "", None, "http://[bad"])
    def test_unsafe_link_is_plain_text(self, url) -> None:
        assert "<a " not in sections.news_item({"title": "t", "url": url}, "en")


# ── Batch quotes ──────────────────────────────────────────────────────────


class TestQuotes:
    def _fetch(self, payload):
        with patch.object(quotes_module, "YfData") as yf_data:
            yf_data.return_value.get.return_value.json.return_value = payload
            return quotes_module.fetch_quotes(["AAPL", "NOPE"])

    def test_parses_known_symbols(self) -> None:
        item = {
            "symbol": "AAPL", "regularMarketPrice": 10, "regularMarketChangePercent": 1.5,
            "regularMarketTime": 1797886800, "exchangeTimezoneName": "America/New_York",
        }
        quotes = self._fetch({"quoteResponse": {"result": [item, {"symbol": "NOPE"}]}})
        assert list(quotes) == ["AAPL"]
        assert quotes["AAPL"]["price"] == 10.0
        assert quotes["AAPL"]["time"].hour == 16

    def test_failure_returns_nothing(self) -> None:
        assert self._fetch({"unexpected": True}) == {}

    def test_leaves_yahoo_alone_while_rate_limited(self) -> None:
        with patch.object(quotes_module, "is_rate_limited", return_value=True), patch.object(quotes_module, "YfData") as yf_data:
            assert quotes_module.fetch_quotes(["AAPL"]) == {}
        yf_data.assert_not_called()


# ── Whole page ────────────────────────────────────────────────────────────


def _selected_indices(group: ButtonGroup) -> list[int]:
    value = group.value
    selected = value if isinstance(value, list) else [] if value is None else [value]
    return [group.options.index(group.format_func(v)) for v in selected]


@pytest.fixture
def page(monkeypatch):
    """Run the app with no network. Returns a starter and the patched pieces."""
    # Streamlit 1.44's test harness only knows st.feedback, not segmented controls.
    monkeypatch.setattr(ButtonGroup, "indices", property(_selected_indices))
    # This one-off check inspects the source of every loaded module, up to a minute here.
    monkeypatch.setattr("streamlit.delta_generator._maybe_print_use_warning", lambda: None)
    st.cache_data.clear()
    raw = make_raw()

    def fake_forecast(model, horizon, history_df=None):
        return make_prediction(raw.index[-1], horizon)

    metrics = ({"mape": 2.0, "rmse": 2.0}, {"mape": 1.0, "rmse": 1.0})
    with (
        patch("forecast.ui.data.YahooProvider.fetch_history", return_value=raw) as history,
        patch("forecast.ui.data.fetch_quotes", return_value={}) as quotes,
        patch("forecast.ui.data.fetch_fundamentals", return_value={"marketCap": 5e9}),
        patch("forecast.ui.data.get_news_provider") as provider,
        patch("forecast.ui.data.train_model"),
        patch("forecast.ui.data.forecast", side_effect=fake_forecast) as predict,
        patch("forecast.ui.data.evaluate", return_value=metrics) as evaluate,
        patch("forecast.ui.api.httpx.request", side_effect=httpx.ConnectError("offline")) as gateway,
    ):
        provider.return_value.fetch_news.return_value = []

        def start(state: dict | None = None, **params: str) -> AppTest:
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
            for name, value in params.items():
                app.query_params[name] = value
            for name, value in (state or {}).items():
                app.session_state[name] = value
            return app.run()

        start.history, start.quotes, start.predict = history, quotes, predict
        start.evaluate, start.gateway = evaluate, gateway
        yield start
    st.cache_data.clear()


def text_of(app: AppTest) -> str:
    return " ".join(m.value for m in app.markdown if not m.value.startswith("<style>"))


def response(status: int, body) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("GET", "http://test"))


class TestPage:
    def test_opens_on_a_stock_without_login(self, page) -> None:
        app = page()
        assert not app.exception
        assert "Türk Hava Yolları" in text_of(app)
        assert "Yön tahmini yok" in text_of(app)
        page.evaluate.assert_not_called()  # the slow model only runs in its own section
        assert not app.text_input  # no login form in the way

    def test_url_picks_symbol_language_and_theme(self, page) -> None:
        app = page(symbol="aapl", lang="en", theme="dark")
        assert "Apple" in text_of(app) and "Key stats" in text_of(app)
        assert TOKENS["dark"]["bg"] in app.markdown[0].value

    def test_unknown_symbol_in_url_falls_back(self, page) -> None:
        app = page(symbol="<script>", lang="xx", theme="pink")
        assert not app.exception
        assert "Türk Hava Yolları" in text_of(app)
        assert app.query_params["symbol"] in ("THYAO.IS", ["THYAO.IS"])

    def test_search_opens_stock_and_clears(self, page) -> None:
        app = page()
        app.selectbox(key="search").set_value("NVDA").run()
        assert not app.exception
        assert "NVIDIA" in text_of(app)
        assert app.selectbox(key="search").value is None

    def test_language_and_theme_toggles(self, page) -> None:
        app = page()
        app.button(key="lang_toggle").click().run()
        app.button(key="theme_toggle").click().run()
        assert not app.exception
        assert "Key stats" in text_of(app)
        assert TOKENS["dark"]["bg"] in app.markdown[0].value

    @pytest.mark.parametrize("section", sections.SECTIONS)
    @pytest.mark.parametrize("lang", ["tr", "en"])
    def test_sections_render(self, page, section, lang) -> None:
        app = page({"_section_value": section}, lang=lang)
        assert not app.exception

    def test_delisted_symbols_are_not_listed(self, page) -> None:
        page.quotes.return_value = {"THYAO.IS": {"price": 1.0, "change": 0.0, "change_pct": 0.0, "time": None}}
        app = page()
        rows = [b.key for b in app.button if b.key.startswith("row_")]
        assert rows == ["row_flat_m_THYAO.IS"]

    def test_no_prices(self, page) -> None:
        page.history.side_effect = DataFetchError("x")
        app = page()
        assert not app.exception
        assert "THYAO.IS" in app.error[0].value

    def test_symbol_unknown_to_yahoo_fails_without_retrying(self, page) -> None:
        page.quotes.return_value = {"AKBNK.IS": {"price": 1.0, "change": 0.0, "change_pct": 0.0, "time": None}}
        app = page(symbol="KOZAL.IS")
        assert not app.exception
        assert "KOZAL.IS" in app.error[0].value
        page.history.assert_not_called()

    def test_rate_limited(self, page) -> None:
        page.history.side_effect = RateLimitedError("x")
        app = page()
        assert not app.exception and app.warning

    def test_too_little_history_keeps_price(self, page) -> None:
        page.history.return_value = make_raw(10)
        app = page()
        assert not app.exception
        assert app.error and "Temel veriler" in text_of(app)

    def test_model_section_compares_with_no_change(self, page) -> None:
        app = page({"_section_value": "model"})
        assert not app.exception
        assert "varsayımından kötü" in text_of(app)

    def test_model_section_survives_failure(self, page) -> None:
        page.predict.side_effect = ModelError("x")
        app = page({"_section_value": "model"})
        assert not app.exception
        assert "çalıştırılamadı" in app.info[0].value

    def test_untested_model_says_so(self, page) -> None:
        page.evaluate.side_effect = ModelError("too short")
        app = page({"_section_value": "model"})
        assert not app.exception
        assert "çok kısa" in app.info[0].value


class TestSignedIn:
    USER = {"jwt": "t", "user_id": 1, "username": "<b>ada</b>", "email": "a@example.com"}

    def test_watchlist(self, page) -> None:
        page.gateway.side_effect = lambda *a, **k: response(200, ["AAPL"])
        app = page(self.USER)
        assert not app.exception
        assert app.button(key="row_flat_w_AAPL")

    def test_gateway_down_keeps_page(self, page) -> None:
        app = page(self.USER)
        assert not app.exception
        assert "Temel veriler" in text_of(app)

    def test_expired_session_signs_out(self, page) -> None:
        page.gateway.side_effect = lambda *a, **k: response(401, {"detail": "expired"})
        app = page(self.USER)
        assert not app.exception
        assert app.session_state.jwt is None
        assert "Oturumunuzun süresi doldu" in app.warning[0].value

    @pytest.mark.parametrize("dialog", ["account", "preferences"])
    def test_dialogs_render(self, page, dialog) -> None:
        page.gateway.side_effect = lambda method, url, **k: response(
            200, {"preferred_sectors": ["energy", "gone"]} if url.endswith("preferences") else []
        )
        app = page({**self.USER, "dialog": dialog})
        assert not app.exception
        if dialog == "preferences":
            assert app.multiselect[0].value == ["energy"]

    def test_watch_failure_is_reported(self, page) -> None:
        page.gateway.side_effect = lambda method, url, **k: response(200, []) if method == "GET" else response(500, {"detail": "boom"})
        app = page(self.USER)
        app.button(key="watch_toggle").click().run()
        assert app.error[0].value == "boom"


class TestEmailLinks:
    def test_verify(self, page) -> None:
        page.gateway.side_effect = lambda *a, **k: response(200, {})
        app = page(verify="tok")
        assert not app.exception
        assert app.success and "verify" not in app.query_params

    def test_reset_opens_form_and_hides_token(self, page) -> None:
        app = page(reset="tok")
        assert not app.exception
        assert len(app.text_input) == 2 and "reset" not in app.query_params


def test_validation_error_text() -> None:
    body = {"detail": [{"msg": "Value error, Too short"}, {"msg": "Bad"}]}
    assert api._error_detail(response(422, body)) == "Too short; Bad"
