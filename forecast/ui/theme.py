"""Light and dark design tokens and the page stylesheet.

Streamlit cannot switch its own theme per session, so the config theme stays light
and this stylesheet overrides every surface the app uses.
"""

from __future__ import annotations

# up/down/forecast pass the colour-blind separation check on their own surface.
# The *_text variants are the same hues, stepped for small-text contrast.
TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "surface": "#f7f8fa",
        "hover": "#eef1f6",
        "text": "#131722",
        "muted": "#5d6472",
        "border": "#e0e3eb",
        "accent": "#2962ff",
        "on-accent": "#ffffff",
        "up": "#078a75",
        "down": "#d9363e",
        "up-text": "#06705f",
        "down-text": "#c22b33",
        "forecast": "#2962ff",
        "warn-bg": "#fff6e0",
        "warn-text": "#7a5200",
        "error-bg": "#fdecec",
        "ok-bg": "#e6f5f1",
        "info-bg": "#eaf0ff",
        "scheme": "light",
    },
    "dark": {
        "bg": "#131722",
        "surface": "#1c212e",
        "hover": "#272d3c",
        "text": "#e3e6ed",
        "muted": "#9aa1b1",
        "border": "#2d3445",
        "accent": "#4d86ee",
        "on-accent": "#ffffff",
        "up": "#1fb5a0",
        "down": "#d84a50",
        "up-text": "#2cc4ae",
        "down-text": "#f0757a",
        "forecast": "#4d86ee",
        "warn-bg": "#332a14",
        "warn-text": "#f0c463",
        "error-bg": "#3a1f24",
        "ok-bg": "#143029",
        "info-bg": "#1b2947",
        "scheme": "dark",
    },
}

_CSS = """
/* Base */
.stApp, [data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarContent"] {
    background: var(--bg); color: var(--text); color-scheme: var(--scheme);
}
[data-testid="stHeader"] { height: 2.5rem; }
[data-testid="stMainBlockContainer"] { padding: 2.75rem 1.75rem 3rem; max-width: 1440px; }
[data-testid="stSidebar"] { border-right: 1px solid var(--border); }
[data-testid="stSidebarUserContent"] { padding-top: 0; }
body p, body li, body label, body h1, body h2, body h3, body h4 { color: var(--text); }
body [data-testid="stCaptionContainer"] { opacity: 1; color: var(--muted); }
body [data-testid="stCaptionContainer"] p { color: var(--muted); }
body a { color: var(--accent); }
body hr { border-color: var(--border); margin: .75rem 0; }
.num { font-variant-numeric: tabular-nums; }
.up { color: var(--up-text); } .down { color: var(--down-text); } .flat { color: var(--muted); }
.muted { color: var(--muted); }

/* Buttons */
body button[kind="secondary"], body button[kind="secondaryFormSubmit"] {
    background: var(--bg); color: var(--text); border: 1px solid var(--border); border-radius: 8px;
}
body button[kind="secondary"]:hover, body button[kind="secondaryFormSubmit"]:hover {
    background: var(--hover); color: var(--text); border-color: var(--border);
}
body button[kind="primary"], body button[kind="primaryFormSubmit"] {
    background: var(--accent); border-color: var(--accent); border-radius: 8px;
}
body button[kind="primary"] p, body button[kind="primaryFormSubmit"] p { color: var(--on-accent); }
body button[kind="tertiary"], body button[kind="tertiary"] p { color: var(--accent); }
body button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
body button p { white-space: nowrap; }

/* Inputs, menus, dialogs */
body [data-baseweb="select"] > div, body [data-baseweb="input"], body [data-baseweb="base-input"],
body [data-baseweb] input {
    background: var(--surface); color: var(--text); border-color: var(--border);
}
body [data-baseweb] input::placeholder { color: var(--muted); opacity: 1; }
body [data-baseweb="select"] div { color: var(--text); }
body [data-baseweb="select"] svg { fill: var(--muted); }
body [data-testid="stForm"] { border: 0; padding: 0; }
[data-baseweb="popover"] > div, [data-baseweb="popover"] ul, [data-baseweb="menu"],
[data-testid="stSelectboxVirtualDropdown"] {
    background: var(--bg) !important; color: var(--text); border-color: var(--border);
}
[data-baseweb="popover"] li { color: var(--text) !important; background: var(--bg) !important; }
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] li[aria-selected="true"] {
    background: var(--hover) !important;
}
[data-testid="stDialog"] [role="dialog"] { background: var(--bg); color: var(--text); border: 1px solid var(--border); }
[data-testid="stMarkdownContainer"] :is(h1, h2, h3, h4) { color: var(--text); }
[role="dialog"], [role="dialog"] > div:first-child, [role="dialog"] > div:first-child *, [aria-label="Close"] { color: var(--text); }
[data-testid="stSliderThumbValue"] { color: var(--accent); font-family: inherit; }
body [data-baseweb="input"] button { color: var(--muted); background: transparent; }
[data-testid="stTooltipContent"] { background: var(--surface); color: var(--text); }
[data-testid="stExpander"] details { border-color: var(--border); }
[data-testid="stExpander"] summary:hover { color: var(--accent); }

/* Segmented controls */
body button[kind="segmented_control"], body button[kind="segmented_controlActive"] {
    background: transparent; border: 0; border-radius: 6px !important; color: var(--muted);
    min-height: 2rem; padding: .25rem .65rem; margin: 0;
}
body button[kind="segmented_control"]:hover { background: var(--hover); }
body button[kind="segmented_control"] p { color: var(--muted); }
body button[kind="segmented_controlActive"] { background: var(--hover); }
body button[kind="segmented_controlActive"] p { color: var(--text); font-weight: 600; }
.st-key-section { border-bottom: 1px solid var(--border); margin-top: .75rem; }
.st-key-section button[kind^="segmented_control"] {
    border-radius: 0 !important; background: transparent !important; padding: .6rem .25rem;
    margin-right: 1.25rem; border-bottom: 2px solid transparent;
}
.st-key-section button p { font-size: .95rem; }
.st-key-section button[kind="segmented_controlActive"] { border-bottom-color: var(--accent); }

/* Top bar */
.st-key-topbar { border-bottom: 1px solid var(--border); padding-bottom: .75rem; }
.st-key-topbar [data-testid="stHorizontalBlock"] { align-items: center; }
.brand { font-size: 1.2rem; font-weight: 700; letter-spacing: -.02em; white-space: nowrap; }
.brand b { color: var(--accent); }

/* Sidebar lists */
.side-title { font-size: .8rem; font-weight: 600; color: var(--muted); margin: .25rem 0 0; }
[class*="st-key-row_"] button { border: 0 !important; background: transparent !important;
    padding: .3rem .5rem; min-height: 2.1rem; justify-content: flex-start; }
[class*="st-key-row_"] button:hover { background: var(--hover) !important; }
[class*="st-key-row_"] button[kind="primary"] { background: var(--hover) !important; }
[class*="st-key-row_"] button > div { width: 100%; }
[class*="st-key-row_"] button p { display: flex; gap: .5rem; width: 100%; font-size: .85rem;
    color: var(--muted) !important; overflow: hidden; }
[class*="st-key-row_"] button p strong { color: var(--text); flex: none; min-width: 3.4rem; text-align: left; }
[class*="st-key-row_"] button p em { font-style: normal; flex: 1; text-align: left; overflow: hidden;
    text-overflow: ellipsis; }
[class*="st-key-row_"] button p code { background: none; padding: 0; font: inherit;
    font-variant-numeric: tabular-nums; color: var(--muted); flex: none; }
[class*="st-key-row_up"] button p code { color: var(--up-text); }
[class*="st-key-row_down"] button p code { color: var(--down-text); }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .35rem; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"], .st-key-topbar [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[data-testid="stSidebarHeader"] { padding-bottom: 0; }
[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] { border: 0; }

/* Quote header */
.quote h1 { font-size: 1.5rem; font-weight: 600; padding: 0; margin: 0; letter-spacing: -.01em; }
.quote .sub { color: var(--muted); font-size: .85rem; margin-top: .1rem; }
.quote .line { display: flex; flex-wrap: wrap; align-items: baseline; gap: .25rem .75rem; margin-top: .4rem; }
.quote .price { font-size: 2.5rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.1; }
.quote .change { font-size: 1.1rem; font-weight: 600; }
.quote .time { color: var(--muted); font-size: .8rem; }
.range { font-size: .8rem; color: var(--muted); }
.range .ends { display: flex; justify-content: space-between; color: var(--text); font-size: .85rem; }
.range .track { position: relative; height: 4px; border-radius: 2px; background: var(--border); margin: .6rem 0 .5rem; }
.range .dot { position: absolute; top: -4px; width: 12px; height: 12px; margin-left: -6px; border-radius: 50%;
    background: var(--accent); border: 2px solid var(--bg); }

/* Forecast summary */
.st-key-controls { margin-top: .75rem; }
.fc { display: flex; flex-wrap: wrap; gap: .5rem 2.5rem; align-items: center; background: var(--surface);
    border: 1px solid var(--border); border-radius: 10px; padding: .9rem 1.1rem; }
.fc .label { color: var(--muted); font-size: .8rem; }
.fc .value { font-size: 1.35rem; font-weight: 700; }
.fc .small { font-size: 1rem; font-weight: 600; }
.fc .verdict { flex: 1 1 16rem; font-size: .88rem; line-height: 1.4; }

/* Tables and lists */
.kv { display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); column-gap: 2.5rem; }
.kv div { display: flex; justify-content: space-between; gap: 1rem; padding: .55rem 0;
    border-bottom: 1px solid var(--border); font-size: .9rem; }
.kv span { color: var(--muted); } .kv b { font-weight: 600; }
.tbl-wrap { overflow-x: auto; }
.tbl { width: 100%; border-collapse: collapse; font-size: .9rem; margin: 0; }
.tbl th, .tbl td { border: 0 !important; border-bottom: 1px solid var(--border) !important; padding: .55rem .5rem !important;
    text-align: right; color: var(--text); }
.tbl th { color: var(--muted); font-weight: 500; font-size: .8rem; }
.tbl th:first-child, .tbl td:first-child { text-align: left; }
.sec { font-size: 1.05rem; font-weight: 600; margin: .75rem 0 .35rem; }
.news { padding: .7rem 0; border-bottom: 1px solid var(--border); }
body .news a { color: var(--text); font-weight: 600; text-decoration: none; }
body .news a:hover { color: var(--accent); }
.news .meta { color: var(--muted); font-size: .8rem; margin-top: .2rem; }
.foot { color: var(--muted); font-size: .8rem; margin-top: 2rem; border-top: 1px solid var(--border); padding-top: .75rem; }

/* Messages */
body [data-testid="stAlertContainer"] { color: var(--text); background: var(--info-bg); }
body [data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) { background: var(--warn-bg); }
body [data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) { background: var(--error-bg); }
body [data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) { background: var(--ok-bg); }
body [data-testid="stAlertContentWarning"] p { color: var(--warn-text); }

@media (max-width: 640px) {
    [data-testid="stMainBlockContainer"] { padding: 2.75rem 1rem 2rem; }
    .st-key-topbar [data-testid="stHorizontalBlock"] { flex-wrap: wrap; gap: .5rem; }
    .st-key-topbar [data-testid="stColumn"] { min-width: 0; width: auto; flex: 0 0 auto; }
    .st-key-topbar [data-testid="stColumn"]:nth-child(1) { flex: 1 1 0; }
    .st-key-topbar [data-testid="stColumn"]:nth-child(2) { order: 9; flex: 1 1 100%; }
    .quote .price { font-size: 2rem; }
    .st-key-section button[kind^="segmented_control"] { margin-right: .75rem; }
}
"""


def tokens(theme: str) -> dict[str, str]:
    return TOKENS.get(theme, TOKENS["light"])


def stylesheet(theme: str) -> str:
    variables = "".join(f"--{name}:{value};" for name, value in tokens(theme).items())
    # A blank line would end the HTML block and leak CSS into the page as text.
    rules = "\n".join(line for line in _CSS.splitlines() if line.strip())
    return f"<style>\n:root{{{variables}}}\n{rules}\n</style>"
