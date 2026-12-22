# UI Redesign Implementation Plan

**Goal:** Replace the single-file Streamlit UI with a quote-page layout.

**Architecture:** `app.py` only orchestrates; `forecast/ui/` holds focused modules. Pure functions
(formatting, range slicing, chart building) are separate from widgets so they can be tested.

**Spec:** `docs/superpowers/specs/2026-12-22-ui-redesign-design.md`

## Constraints

- Streamlit 1.44.0, Python 3.11/3.12, no new dependencies.
- Every visible string exists in both `tr` and `en`.
- External text (news, URL parameters) is escaped; news links must be http(s).

## Review focus

- Yahoo batch quotes unavailable: the page still works from daily prices.
- Forecast fails or metrics are NaN: price and chart remain, no false reliability claim.
- Unknown `?symbol=`: falls back to the default symbol.
- Expired login: the user is signed out with a message.
- Malicious news title or link: shown as text.

## Tasks

1. `forecast/data/companies.py`, `forecast/data/quotes.py` with tests
2. `ui/format.py`, `ui/theme.py`, `ui/charts.py` with tests
3. `ui/state.py`, `ui/data.py`, `ui/api.py`, i18n keys with tests
4. `ui/auth.py` (dialogs), `ui/layout.py` (top bar, sidebar, header), `ui/sections.py`
5. New `app.py`, page smoke tests
6. Browser check (light, dark, mobile, signed in), README
