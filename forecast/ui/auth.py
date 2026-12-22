"""Sign-in, account and preferences dialogs, plus e-mail link handling."""

from __future__ import annotations

from datetime import datetime
from html import escape

import streamlit as st

from forecast.config import settings
from forecast.ui import api
from forecast.ui import format as fmt
from forecast.ui.state import L, flash, open_dialog, sign_out, signed_in

PASSWORD_MIN = settings.PASSWORD_MIN_LENGTH
SECTORS = [
    "technology", "finance", "healthcare", "energy", "automotive", "retail", "telecom",
    "realestate", "manufacturing", "defense", "media", "food", "mining", "transportation",
]


def _go(view: str) -> None:
    st.session_state.auth_view = view


def _link(label: str, view: str) -> None:
    st.button(label, key=f"auth_to_{view}", type="tertiary", on_click=_go, args=(view,))


def _store_user(data: dict) -> None:
    sign_out()
    st.session_state.update(
        jwt=data["token"],
        user_id=data["id"],
        username=data["username"],
        email=data.get("email") or "",
        is_verified=data.get("is_verified", False),
        last_login=data.get("last_login"),
    )
    if data.get("language") in ("tr", "en"):
        st.session_state.lang = data["language"]


def password_error(password: str, repeated: str) -> str | None:
    if password != repeated:
        return L("auth.error.passwords_dont_match")
    if len(password) < PASSWORD_MIN:
        return L("auth.error.weak_password", n=PASSWORD_MIN)
    return None


# ── Views ─────────────────────────────────────────────────────────────────


def _login() -> None:
    st.caption(L("login.why"))
    with st.form("login_form"):
        login = st.text_input(f"{L('login.email')} / {L('login.username')}")
        password = st.text_input(L("login.password"), type="password")
        submitted = st.form_submit_button(L("login.button"), type="primary", use_container_width=True)
    if submitted:
        if not login.strip() or not password:
            st.error(L("auth.error.invalid_credentials"))
        else:
            data, err = api.request(
                "POST", "/api/v1/auth/login", {"login": login.strip(), "password": password}
            )
            if err:
                st.error(err)
            else:
                _store_user(data)
                st.rerun()
    left, right = st.columns(2)
    with left:
        _link(L("login.register_title"), "register")
    with right:
        _link(L("login.forgot_password"), "forgot_password")


def _register() -> None:
    with st.form("register_form"):
        email = st.text_input(L("login.email"))
        username = st.text_input(L("login.username"))
        password = st.text_input(L("login.password"), type="password", help=L("auth.error.weak_password", n=PASSWORD_MIN))
        repeated = st.text_input(L("login.confirm_password"), type="password")
        submitted = st.form_submit_button(L("login.register"), type="primary", use_container_width=True)
    if submitted:
        if "@" not in email:
            err = L("auth.error.email_required")
        elif len(username.strip()) < 2:
            err = L("auth.error.empty_username")
        else:
            err = password_error(password, repeated)
        if err is None:
            data, err = api.request("POST", "/api/v1/auth/register", {
                "email": email, "username": username, "password": password,
                "language": st.session_state.lang,
            })
        if err:
            st.error(err)
        else:
            _store_user(data)
            flash("success", L("login.verify_sent"))
            st.rerun()
    _link(L("login.back"), "login")


def _forgot_password() -> None:
    with st.form("forgot_form"):
        email = st.text_input(L("login.email"))
        submitted = st.form_submit_button(L("login.reset_password"), type="primary", use_container_width=True)
    if submitted:
        _, err = api.request("POST", "/api/v1/auth/forgot-password", {"email": email})
        if err:
            st.error(err)
        else:
            st.success(L("login.reset_sent"))
    _link(L("login.back"), "login")


def _reset_password() -> None:
    with st.form("reset_form"):
        password = st.text_input(L("login.new_password"), type="password")
        repeated = st.text_input(L("login.confirm_password"), type="password")
        submitted = st.form_submit_button(L("login.reset_password"), type="primary", use_container_width=True)
    if submitted:
        err = password_error(password, repeated)
        if err is None:
            _, err = api.request("POST", "/api/v1/auth/reset-password", {
                "token": st.session_state.reset_token, "password": password,
            })
        if err:
            st.error(err)
        else:
            st.session_state.reset_token = None
            flash("success", L("login.reset_success"))
            open_dialog("login")
            st.rerun()


_VIEWS = {
    "login": ("login.button", _login),
    "register": ("login.register_title", _register),
    "forgot_password": ("login.reset_password", _forgot_password),
    "reset_password": ("login.reset_password", _reset_password),
}


def auth_view() -> None:
    title, render = _VIEWS[st.session_state.auth_view]
    st.markdown(f"#### {L(title)}")
    render()


def account_view() -> None:
    st.markdown(f"<h4>{escape(st.session_state.username)}</h4>", unsafe_allow_html=True)
    if st.session_state.email:
        st.caption(st.session_state.email)
    if st.session_state.last_login:
        try:
            last_login = datetime.fromisoformat(st.session_state.last_login)
            st.caption(f"{L('login.last_login')} {fmt.date_time(last_login, st.session_state.lang)} UTC")
        except ValueError:
            pass
    if st.session_state.email and not st.session_state.is_verified:
        st.warning(L("login.verify_email"))
        if st.button(L("login.resend"), key="resend_verify"):
            _, err = api.request(
                "POST", "/api/v1/auth/resend-verification", {"email": st.session_state.email}
            )
            if err:
                st.error(err)
            else:
                st.success(L("login.verify_sent"))
    left, right = st.columns(2)
    if left.button(L("preferences.title"), key="to_preferences", icon=":material/tune:", use_container_width=True):
        open_dialog("preferences")
        st.rerun()
    if right.button(L("logout.button"), key="logout", icon=":material/logout:", use_container_width=True):
        sign_out()
        st.rerun()
    st.markdown(f"**{L('profile.change_password')}**")
    with st.form("change_password_form", clear_on_submit=True):
        current = st.text_input(L("login.current_password"), type="password")
        password = st.text_input(L("login.new_password"), type="password")
        repeated = st.text_input(L("login.confirm_password"), type="password")
        submitted = st.form_submit_button(L("profile.change_password"), use_container_width=True)
    if submitted:
        err = password_error(password, repeated)
        if err is None:
            _, err = api.request("POST", "/api/v1/auth/change-password", {
                "current_password": current, "new_password": password,
            })
        if err:
            st.error(err)
        else:
            st.success(L("profile.password_changed"))


def preferences_view() -> None:
    st.markdown(f"#### {L('preferences.title')}")
    st.caption(L("preferences.why"))
    prefs, err = api.preferences()
    if err:
        st.error(err)
        return
    with st.form("preferences_form"):
        sectors = st.multiselect(
            L("preferences.sectors"), SECTORS,
            default=[s for s in prefs.get("preferred_sectors") or [] if s in SECTORS],
            format_func=lambda s: L(f"sectors.{s}"), placeholder=L("preferences.placeholder"),
        )
        sentiment = st.select_slider(
            L("preferences.sentiment"), ["bearish", "neutral", "bullish"],
            value=prefs.get("sentiment_bias") or "neutral", format_func=lambda s: L(f"sentiment.{s}"),
        )
        risk = st.select_slider(
            L("preferences.risk"), ["low", "medium", "high"],
            value=prefs.get("risk_level") or "medium", format_func=lambda r: L(f"preferences.risk_{r}"),
        )
        submitted = st.form_submit_button(L("preferences.save"), type="primary", use_container_width=True)
    if submitted:
        err = api.save_preferences(
            {"preferred_sectors": sectors, "sentiment_bias": sentiment, "risk_level": risk}
        )
        if err:
            st.error(err)
        else:
            flash("success", L("preferences.saved"))
            st.rerun()


# ── Entry points ──────────────────────────────────────────────────────────


def handle_email_links() -> None:
    """Act on ``?verify=`` and ``?reset=`` links, then drop the token from the URL."""
    params = st.query_params
    if "verify" in params:
        _, err = api.request("POST", "/api/v1/auth/verify-email", {"token": params["verify"]})
        if err:
            flash("error", L("login.verify_error"))
        else:
            st.session_state.is_verified = True
            flash("success", L("login.verify_success"))
        del params["verify"]
    if "reset" in params:
        st.session_state.reset_token = params["reset"]
        open_dialog("reset_password")
        del params["reset"]


def show_requested_dialog() -> None:
    name = st.session_state.dialog
    if name is None:
        return
    # Cleared before showing: closing a dialog does not notify the app.
    st.session_state.dialog = None
    if name in _VIEWS:
        st.session_state.auth_view = name
        st.dialog(L("app.title"))(auth_view)()
    elif signed_in():
        view = preferences_view if name == "preferences" else account_view
        st.dialog(L("app.title"))(view)()
