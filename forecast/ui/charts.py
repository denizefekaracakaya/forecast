"""Price chart with volume and forecast (no Streamlit dependency)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from forecast.ui import format as fmt
from forecast.ui.theme import tokens

RANGES = ("1m", "3m", "6m", "ytd", "1y", "2y")
_OFFSETS = {
    "1m": pd.DateOffset(months=1),
    "3m": pd.DateOffset(months=3),
    "6m": pd.DateOffset(months=6),
    "1y": pd.DateOffset(years=1),
}


def slice_range(prices: pd.DataFrame, range_key: str) -> pd.DataFrame:
    """Rows of ``prices`` inside the range, counted back from the last day."""
    last = prices["ds"].iloc[-1]
    if range_key == "ytd":
        start = pd.Timestamp(year=last.year, month=1, day=1)
    elif range_key in _OFFSETS:
        start = last - _OFFSETS[range_key]
    else:
        return prices
    visible = prices[prices["ds"] >= start]
    # In early January the current year may hold a single day, which draws nothing.
    return visible if len(visible) >= 2 else prices.tail(2)


def future_rows(prediction: pd.DataFrame, last_day: pd.Timestamp) -> pd.DataFrame:
    rows = prediction[pd.to_datetime(prediction["ds"]) > last_day]
    return rows[["ds", "yhat", "yhat_lower", "yhat_upper"]].reset_index(drop=True)


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


def build_chart(
    prices: pd.DataFrame,
    future: pd.DataFrame | None,
    *,
    kind: str,
    range_key: str,
    theme: str,
    lang: str,
    currency: str,
    labels: dict[str, str],
    quote: dict | None = None,
) -> go.Figure:
    """``labels`` needs price, volume, forecast, band and now."""
    color = tokens(theme)
    shown = slice_range(prices, range_key)
    last_day, last_close = shown["ds"].iloc[-1], float(shown["close"].iloc[-1])

    # A quote from a day the daily history does not cover yet is drawn as a dot.
    now = None
    if quote and quote.get("time") is not None and fmt.is_number(quote.get("price")):
        quote_day = pd.Timestamp(quote["time"].date())
        if quote_day > last_day:
            now = (quote_day, float(quote["price"]))
    latest = now[1] if now else last_close
    trend = color["up"] if latest >= float(shown["close"].iloc[0]) else color["down"]

    is_candle = kind == "candle"
    values = [shown["low" if is_candle else "close"], shown["high" if is_candle else "close"]]
    values.append(pd.Series([latest]))
    if future is not None and not future.empty:
        values += [future["yhat_lower"], future["yhat_upper"]]
    lowest = min(float(v.min()) for v in values)
    highest = max(float(v.max()) for v in values)
    pad = (highest - lowest) * 0.08 or max(abs(highest) * 0.01, 0.01)
    y_range = [lowest - pad, highest + pad]

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.82, 0.18], vertical_spacing=0.03
    )
    hover_price = f"%{{y:,.2f}} {currency}"
    if is_candle:
        # Rising days are hollow, so direction does not rely on colour alone.
        fig.add_trace(
            go.Candlestick(
                x=shown["ds"], open=shown["open"], high=shown["high"],
                low=shown["low"], close=shown["close"], name=labels["price"],
                increasing={"line": {"color": color["up"], "width": 1.2}, "fillcolor": color["bg"]},
                decreasing={"line": {"color": color["down"], "width": 1.2}, "fillcolor": color["down"]},
                showlegend=False,
            ),
            row=1, col=1,
        )
    else:
        fig.add_trace(
            go.Scatter(
                x=shown["ds"], y=shown["close"], mode="lines", name=labels["price"],
                line={"color": trend, "width": 2}, fill="tozeroy",
                fillgradient={
                    "type": "vertical", "start": y_range[0], "stop": y_range[1],
                    "colorscale": [[0, _rgba(trend, 0)], [1, _rgba(trend, 0.28)]],
                },
                hovertemplate=hover_price, showlegend=False,
            ),
            row=1, col=1,
        )

    if future is not None and not future.empty:
        # Start at the last close so the forecast visibly continues the price.
        days = [last_day, *future["ds"]]
        upper = [last_close, *future["yhat_upper"]]
        lower = [last_close, *future["yhat_lower"]]
        fig.add_trace(
            go.Scatter(
                x=days + days[::-1], y=upper + lower[::-1], fill="toself", mode="lines",
                fillcolor=_rgba(color["forecast"], 0.16), line={"width": 0},
                name=labels["band"], hoverinfo="skip",
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=days, y=[last_close, *future["yhat"]], mode="lines", name=labels["forecast"],
                line={"color": color["forecast"], "width": 2, "dash": "dot"},
                hovertemplate=hover_price,
            ),
            row=1, col=1,
        )

    if now:
        fig.add_trace(
            go.Scatter(
                x=[now[0]], y=[now[1]], mode="markers", name=labels["now"],
                marker={"color": trend, "size": 9, "line": {"color": color["bg"], "width": 2}},
                hovertemplate=hover_price,
            ),
            row=1, col=1,
        )

    fig.add_trace(
        go.Bar(
            x=shown["ds"], y=shown["volume"], name=labels["volume"],
            marker={"color": _rgba(color["muted"], 0.45), "line": {"width": 0}},
            hovertemplate="%{y:.3s}", showlegend=False,
        ),
        row=2, col=1,
    )

    fig.add_hline(y=latest, line={"color": trend, "width": 1, "dash": "dot"}, opacity=0.6, row=1, col=1)
    fig.add_annotation(
        x=1, xref="paper", xanchor="left", y=latest, yref="y", showarrow=False,
        text=fmt.number(latest, lang), font={"color": "#ffffff", "size": 11},
        bgcolor=trend, borderpad=3,
    )

    end = future["ds"].iloc[-1] if future is not None and not future.empty else last_day
    axis = {"gridcolor": color["border"], "zeroline": False, "tickfont": {"color": color["muted"], "size": 11}}
    fig.update_xaxes(
        rangebreaks=[{"bounds": ["sat", "mon"]}], showgrid=False,
        range=[shown["ds"].iloc[0], end + pd.Timedelta(days=1)],
        rangeslider={"visible": False}, tickfont=axis["tickfont"], linecolor=color["border"],
        tickformat="%d.%m.%y" if lang == "tr" else "%b %d, %y", nticks=7,
        hoverformat="%d.%m.%Y" if lang == "tr" else "%b %d, %Y",
    )
    fig.update_xaxes(spikecolor=color["muted"], spikethickness=1, spikedash="solid")
    fig.update_yaxes(side="right", **axis)
    fig.update_yaxes(range=y_range, row=1, col=1)
    fig.update_yaxes(showticklabels=False, showgrid=False, row=2, col=1)
    fig.update_layout(
        height=440, margin={"l": 0, "r": 56, "t": 28, "b": 0}, hovermode="x unified",
        separators=",." if lang == "tr" else ".,",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", dragmode=False,
        font={"color": color["text"]}, bargap=0.25,
        hoverlabel={"bgcolor": color["surface"], "bordercolor": color["border"], "font": {"color": color["text"]}},
        legend={"orientation": "h", "x": 0, "y": 1.0, "yanchor": "bottom", "font": {"color": color["muted"], "size": 12}},
    )
    return fig
