"""Locale-aware number and date formatting (no Streamlit dependency)."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

EMPTY = "—"

_MONTHS = {
    "tr": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}
_UNITS = {
    "tr": [(1e12, " Tn"), (1e9, " Mr"), (1e6, " Mn"), (1e3, " B")],
    "en": [(1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")],
}


def is_number(value: Any) -> bool:
    try:
        return value is not None and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def number(value: Any, lang: str, decimals: int = 2, signed: bool = False) -> str:
    if not is_number(value):
        return EMPTY
    value = round(float(value), decimals) + 0.0  # "+ 0.0" turns -0.0 into 0.0
    text = f"{value:+,.{decimals}f}" if signed and value else f"{value:,.{decimals}f}"
    if lang == "tr":
        text = text.translate(str.maketrans(",.", ".,"))
    return text


def percent(value: Any, lang: str, signed: bool = False, decimals: int = 2) -> str:
    text = number(value, lang, decimals, signed)
    return text if text == EMPTY else f"{text}%"


def price(value: Any, currency: str, lang: str, signed: bool = False) -> str:
    text = number(value, lang, signed=signed)
    if text == EMPTY:
        return text
    if lang == "tr":
        return f"{text} {currency}"
    sign = text[0] if text[0] in "+-" else ""
    return f"{sign}{currency}{text.removeprefix(sign)}"


def compact(value: Any, lang: str, currency: str = "") -> str:
    """Large amounts with a unit, e.g. ``1,25 Mr ₺`` or ``$1.25B``."""
    if not is_number(value):
        return EMPTY
    value = float(value)
    for size, unit in _UNITS[lang]:
        if abs(value) >= size:
            text = number(value / size, lang) + unit
            break
    else:
        text = number(value, lang, decimals=0)
    if not currency:
        return text
    return f"{text} {currency}" if lang == "tr" else f"{currency}{text}"


def short_date(value: date | datetime, lang: str, year: bool = True) -> str:
    month = _MONTHS[lang][value.month - 1]
    text = f"{value.day} {month}" if lang == "tr" else f"{month} {value.day}"
    if not year:
        return text
    return f"{text} {value.year}" if lang == "tr" else f"{text}, {value.year}"


def date_time(value: datetime, lang: str) -> str:
    return f"{short_date(value, lang, year=False)} {value:%H:%M}"


def direction(value: Any) -> str:
    """``up``, ``down`` or ``flat``, judged after rounding to what is displayed."""
    if not is_number(value) or round(float(value), 2) == 0:
        return "flat"
    return "up" if float(value) > 0 else "down"


ARROWS = {"up": "▲", "down": "▼", "flat": "•"}
