"""The look: corporate S&OP (navy and slate, a teal accent, Inter). One place for every color.

Chart colors passed the palette validator (lightness band, chroma, colorblind separation, contrast).
Status colors are reserved for state (safe / watch / at risk) and never used as a chart series.
Text colors were checked for WCAG AA contrast (4.5:1 or better) on the backgrounds they sit on.
"""
from __future__ import annotations

# ---- brand neutrals
NAVY = "#1f3b63"        # primary: buttons, slider, card accents
NAVY_DARK = "#14243d"   # headings and hero numbers (15.6:1 on white)
INK = "#1f2937"         # body text (14.7:1)
SLATE = "#475467"       # labels and captions (7.5:1)
BORDER = "#d0d5dd"
PANEL = "#f3f5f8"

# ---- chart series (same meaning on every page)
SUPPLY = "#2b5797"        # what we ship / can supply
SUPPLY_LIGHT = "#a9bddb"  # the same, for future (scenario) weeks
ORDERS = "#0f9a8e"        # what retailers ordered (teal accent)
PLAN = "#8a94a6"          # the forecast, always a dashed gray line
GAP = "#c62828"           # planned sales with no product (an at-risk state)
EVENT = "#64748b"         # shading for Memorial Day and the July 4th sale

# ---- status: (text, background, symbol)
STATUS = {
    "good": ("#157030", "#e7f4ec", "✓"),
    "watch": ("#8a5a00", "#fdf3dc", "!"),
    "risk": ("#b42318", "#fdecea", "✕"),
    "neutral": ("#475467", "#eef1f5", "•"),
}

FLAG_STATUS = {
    "Real demand trend": "good",
    "Retailer stocking up": "watch",
    "Demand below plan": "watch",
    "On track": "neutral",
}


def pill(level: str, text: str) -> str:
    """A small status label: color plus a symbol and words, so it never relies on color alone."""
    fg, bg, sym = STATUS[level]
    return (f'<span class="status-pill" style="color:{fg};background:{bg};border-color:{fg}33">'
            f'{sym}&nbsp;{text}</span>')


APP_CSS = f"""
<style>
/* numbers line up in tables and cards */
html, body, .stApp {{ font-feature-settings: "tnum" 1, "lnum" 1; }}
h1, h2, h3, h4 {{ color: {NAVY_DARK}; letter-spacing: -0.01em; }}
h1 {{ font-weight: 700 !important; }}
h2, h3 {{ font-weight: 600 !important; }}

/* KPI cards: the hero numbers */
div[data-testid="stMetric"] {{ background: #ffffff; border: 1px solid {BORDER}; border-left: 4px solid {NAVY};
    border-radius: 8px; padding: 0.65rem 0.8rem 0.55rem; }}
[data-testid="stMetricLabel"] p {{ color: {SLATE}; font-weight: 500; font-size: 0.85rem; }}
div[data-testid="stMetricValue"] {{ color: {NAVY_DARK}; font-weight: 700; font-size: 1.65rem; }}
/* card labels and sub-lines wrap at spaces instead of cutting off; the big number never wraps */
[data-testid="stMetricLabel"] div[data-testid="stMarkdownContainer"],
[data-testid="stMetricLabel"] div[data-testid="stMarkdownContainer"] p,
[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] * {{ white-space: normal !important; overflow: visible !important;
    text-overflow: clip !important; word-break: normal !important; overflow-wrap: normal !important; }}

/* KPI cards in one row are the same height (some have a sub-line, some don't) */
div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) {{ align-items: stretch; }}
div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) > div[data-testid="stColumn"] > div,
div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) div[data-testid="stElementContainer"]:has(div[data-testid="stMetric"]) {{ height: 100%; }}
div[data-testid="stMetric"] {{ height: 100%; box-sizing: border-box; }}

/* secondary rows of measures (MAPE, WAPE...): same cards, smaller numbers */
.st-key-measures div[data-testid="stMetricValue"] {{ font-size: 1.3rem; }}
.st-key-measures div[data-testid="stMetric"] {{ border-left-color: {SLATE}; }}

/* status pills */
.status-pill {{ display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px; border: 1px solid;
    font-size: 0.8rem; font-weight: 600; letter-spacing: 0.01em; vertical-align: middle; }}
.tile {{ border: 1px solid {BORDER}; border-radius: 8px; padding: 0.9rem 1rem; height: 100%; background: #fff; }}
.tile h4 {{ margin: 0.5rem 0 0.35rem; padding: 0; font-size: 1.2rem; }}
.tile p {{ margin: 0; color: {INK}; }}

/* compact sidebar so every control fits on screen without scrolling */
section[data-testid="stSidebar"] div[data-testid="stSidebarUserContent"] {{ padding-top: 0.5rem; }}
section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] {{ gap: 0.45rem; }}
section[data-testid="stSidebar"] hr {{ margin: 0.3rem 0; }}
div[data-testid="stSidebarHeader"] {{ height: 1.5rem; min-height: 1.5rem; padding: 0.25rem 1rem; }}
div[data-testid="stSidebarNav"] {{ padding-top: 0; }}
div[data-testid="stSidebarNav"] a {{ padding-top: 0.1rem; padding-bottom: 0.1rem; min-height: 1.8rem; }}
div[data-testid="stSidebarNav"] header, div[data-testid="stNavSectionHeader"] {{ padding-top: 0.2rem; margin-top: 0.2rem; }}
div[data-testid="stSidebarNavSeparator"] {{ margin-top: 0.3rem; margin-bottom: 0.3rem; }}
section[data-testid="stSidebar"] button[kind] {{ padding: 0.15rem 0.4rem; min-height: 2rem; }}

/* the "Up next" box at the bottom of each page */
.st-key-next_step {{ background: {PANEL}; border: 1px solid {BORDER}; border-left: 4px solid {ORDERS};
    border-radius: 8px; padding: 1rem 1.25rem; }}
.st-key-next_step a[data-testid="stPageLink-NavLink"] {{ background: {NAVY}; border-radius: 8px;
    padding: 0.8rem 1.4rem; justify-content: center; }}
.st-key-next_step a[data-testid="stPageLink-NavLink"]:hover {{ background: {NAVY_DARK}; }}
.st-key-next_step a[data-testid="stPageLink-NavLink"] p,
.st-key-next_step a[data-testid="stPageLink-NavLink"] span {{ color: white !important; font-size: 1.15rem; font-weight: 600; }}
</style>
"""
