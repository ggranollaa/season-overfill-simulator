"""Shared Streamlit pieces: the per-visitor warehouse, the sidebar, and one place that runs all the math."""
from __future__ import annotations

import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import streamlit as st

from . import ai, config, connectors
from .allocation import AllocationRules, min_fill_required
from .data import generator as g
from .data.warehouse import Warehouse
from .finance import compare_dollars, dollars_at_risk
from .insights import retailer_outlook, sku_measures, trend_for
from .promo import promo_lift
from .scenario import ScenarioResult, compare_fills, run_scenario, safe_fill_pct
from .state import SkuBundle, build_state

# Colors (validated categorical slots from the reference palette; gray for the plan)
BLUE, BLUE_LIGHT, ORANGE, GRAY, RED, GREEN = "#257de0", "#9cc3f0", "#f47230", "#8a8a8a", "#d93a3b", "#008a17"


STEPS = {1: "Before you decide", 2: "Scenario planner", 3: "Decide", 4: "Explain to stakeholders"}


def setup_page(title: str) -> None:
    """Page config is set once in streamlit_app.py; kept as a hook for per-page setup."""


def step_header(n: int | None, title: str, question: str) -> None:
    """'Step 2 of 4' trail, the page title, and the one question this page answers."""
    if n:
        trail = "  →  ".join(f"**{i}. {t}**" if i == n else f"{i}. {t}" for i, t in STEPS.items())
        st.caption(trail)
    st.title(title)
    st.markdown(f"*{question}*")


# ---------------------------------------------------------------- warehouse per visitor


def warehouse() -> Warehouse:
    """Each browser session gets its own copy, so one visitor's 'Pull latest week' doesn't move anyone else."""
    if "db_path" not in st.session_state:
        path = Path(tempfile.gettempdir()) / f"evergrove_{uuid.uuid4().hex[:12]}.db"
        Warehouse.create(path)
        st.session_state.db_path = str(path)
    p = st.session_state.db_path
    if not Path(p).exists():
        Warehouse.create(p)
    return Warehouse(p)


def reset_warehouse() -> None:
    Warehouse.create(st.session_state.db_path)
    for k in ["fills", "rules", "pending_rules", "chat", "_brief_seen"]:
        st.session_state.pop(k, None)


# ---------------------------------------------------------------- state helpers


def _fills() -> dict:
    return st.session_state.setdefault("fills", {})


def current_rules() -> AllocationRules:
    # Default policy: ship complete order lines first (our historical practice), see CLAUDE.md
    return st.session_state.setdefault("rules", AllocationRules("max_otif"))


def fmt_week(week: float | int | None) -> str:
    if week is None:
        return "-"
    return f"week {int(week)} ({config.week_start(int(week)).strftime('%b')} {config.week_start(int(week)).day})"


def week_of(week: int) -> str:
    d = config.week_start(int(week))
    return f"{d.strftime('%b')} {d.day}"


def recommended_fill(flag: str, safe: float) -> float:
    """Business judgment on top of the math: only overfill when demand is real."""
    if flag == "Real demand trend":
        return safe
    return min(1.0, safe)


# ---------------------------------------------------------------- the one place the math runs


@dataclass
class View:
    wh: Warehouse
    sku: str
    spec: g.SkuSpec
    fill: float
    rules: AllocationRules
    b: SkuBundle
    r: ScenarioResult
    safe: float
    rec: float
    trend: dict
    promo: dict
    measures: dict
    outlook: pd.DataFrame
    dollars: dict
    compare: pd.DataFrame
    min_needed: float | None
    fine_rates: dict
    retailers: pd.DataFrame


def compute(wh: Warehouse, sku: str, fill: float, rules: AllocationRules) -> View:
    spec = g.SKU_BY_ID[sku]
    b = build_state(wh, sku)
    retailers = connectors.get_retailers(wh)
    fine_rates = dict(zip(retailers.retailer, retailers.otif_fine_rate))
    safe = safe_fill_pct(b.state)
    trend = trend_for(b)
    rec = recommended_fill(trend["flag"], safe)
    fills = sorted({1.0, 1.05, round(safe, 3), 1.10, 1.18, round(fill, 3)})
    comp = compare_fills(b.state, fills)
    dol = compare_dollars(b, fills, rules, spec.unit_price, spec.unit_cost, fine_rates)
    comp = comp.merge(dol, on="fill_pct")
    return View(
        wh=wh, sku=sku, spec=spec, fill=fill, rules=rules, b=b,
        r=run_scenario(b.state, fill), safe=safe, rec=rec, trend=trend,
        promo=promo_lift(b), measures=sku_measures(b),
        outlook=retailer_outlook(b, fill, rules).merge(retailers[["retailer", "channel"]], on="retailer"),
        dollars=dollars_at_risk(b, fill, rules, spec.unit_price, spec.unit_cost, fine_rates),
        compare=comp,
        min_needed=min_fill_required(b.lines_by_week, b.state.forecast, rules),
        fine_rates=fine_rates, retailers=retailers,
    )


# ---------------------------------------------------------------- sidebar


def _set_fill(sku: str, value: float) -> None:
    _fills()[sku] = value
    st.session_state[f"fill_slider_{sku}"] = round(value * 100, 1)


SIDEBAR_CSS = """
<style>
/* compact sidebar so every control fits on screen without scrolling */
section[data-testid="stSidebar"] div[data-testid="stSidebarUserContent"] { padding-top: 0.5rem; }
section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] { gap: 0.45rem; }
section[data-testid="stSidebar"] hr { margin: 0.3rem 0; }
div[data-testid="stSidebarHeader"] { height: 1.5rem; min-height: 1.5rem; padding: 0.25rem 1rem; }
div[data-testid="stSidebarNav"] { padding-top: 0; }
div[data-testid="stSidebarNav"] a { padding-top: 0.1rem; padding-bottom: 0.1rem; min-height: 1.8rem; }
div[data-testid="stSidebarNav"] header, div[data-testid="stNavSectionHeader"] { padding-top: 0.2rem; margin-top: 0.2rem; }
div[data-testid="stSidebarNavSeparator"] { margin-top: 0.3rem; margin-bottom: 0.3rem; }
section[data-testid="stSidebar"] button[kind] { padding: 0.15rem 0.4rem; min-height: 2rem; }
/* the "Next step" box at the bottom of each page */
.st-key-next_step { background: #eaf2fc; border: 2px solid #257de0; border-radius: 12px; padding: 1rem 1.25rem; }
.st-key-next_step a[data-testid="stPageLink-NavLink"] { background: #257de0; border-radius: 10px;
    padding: 0.8rem 1.4rem; justify-content: center; }
.st-key-next_step a[data-testid="stPageLink-NavLink"]:hover { background: #1b63b5; }
.st-key-next_step a[data-testid="stPageLink-NavLink"] p,
.st-key-next_step a[data-testid="stPageLink-NavLink"] span { color: white !important; font-size: 1.2rem; font-weight: 600; }
</style>
"""


def next_step(page: str, label: str, blurb: str) -> None:
    """Big, boxed button to the next step, so the flow is hard to miss."""
    st.write("")
    with st.container(key="next_step"):
        st.markdown(f"**Up next:** {blurb}")
        st.page_link(page, label=label, use_container_width=True)


def sidebar(wh: Warehouse, show_fill: bool = True) -> tuple[str, float, AllocationRules]:
    """SKU picker on every page; the fill % controls only where they change the page (Steps 2-4)."""
    st.markdown(SIDEBAR_CSS, unsafe_allow_html=True)
    skus = connectors.get_skus(wh)
    labels = {r.sku: f"{r.sku} · {r.description}" for r in skus.itertuples()}
    k = wh.current_week
    with st.sidebar:
        st.session_state.setdefault("sku", g.HERO_SKU)
        sku = st.selectbox(f"SKU · actuals through week {k}", list(labels), format_func=labels.get, key="sku",
                           help=f"{config.COMPANY} is a fictional brand; all data is made up.")

        fills = _fills()
        fills.setdefault(sku, 1.0)
        if show_fill:
            safe = safe_fill_pct(build_state(wh, sku).state)
            key = f"fill_slider_{sku}"
            if key not in st.session_state:
                st.session_state[key] = round(fills[sku] * 100, 1)
            pct = st.slider("Fill % of forecast", 90.0, 125.0, step=0.1, key=key, format="%.1f%%",
                            help="Ship up to this % of forecast each remaining week, never more than was ordered.")
            fills[sku] = pct / 100
            cols = st.columns(4)
            for col, v in zip(cols, [1.0, 1.05, 1.10, 1.18]):
                col.button(f"{v * 100:.0f}", key=f"q{v}_{sku}", on_click=_set_fill, args=(sku, v),
                           use_container_width=True, help=f"Set fill to {v:.0%}")
            st.button(f"Highest safe: {safe:.1%}", key=f"safe_{sku}", on_click=_set_fill, args=(sku, safe),
                      use_container_width=True, type="primary")

        st.divider()
        c1, c2 = st.columns(2)
        disabled = k >= config.SEASON_WEEKS
        if c1.button("Pull next week", use_container_width=True, disabled=disabled,
                     help="Ships next week's orders at your chosen fill % and buyer rules, then loads that week's "
                          "orders, POS and inventory from the source connectors."):
            policy = {s: (f, current_rules()) for s, f in fills.items()}
            wh.advance_week(policy)
            st.toast(f"Loaded {fmt_week(wh.current_week)} from SAP, POS and inventory connectors.")
            st.rerun()
        if c2.button("Reset demo", use_container_width=True, help="Back to the end of week 2."):
            reset_warehouse()
            st.rerun()
    return sku, fills[sku], current_rules()


MODE_LABELS = {
    "fair_share": "Fair share: same fill rate for everyone",
    "max_otif": "Maximize OTIF: complete as many orders as possible",
    "priority": "Priority order: rank the buyers",
}


def buyer_priorities(wh: Warehouse) -> None:
    retailers = connectors.get_retailers(wh)
    names = retailers.retailer.tolist()
    channels = dict(zip(retailers.retailer, retailers.channel))
    rules = current_rules()
    st.markdown(f"**Rule in use:** {rules.describe()}")

    with st.expander("Say it in plain English", expanded=True):
        txt = st.text_area("Priorities", key="priority_text", label_visibility="collapsed",
                           placeholder="Keep Northstar at 98%, then maximize OTIF for everyone else",
                           height=80)
        if st.button("Turn into rules") and txt.strip():
            with st.spinner("Reading your priorities..."):
                new, summary, problems, note = ai.parse_priorities(txt, names)
            st.session_state.pending_rules = (new, summary, problems, note)
        if "pending_rules" in st.session_state:
            new, summary, problems, note = st.session_state.pending_rules
            st.markdown(f"**Here's what I understood:** {summary}")
            st.caption("Rule: " + new.describe())
            for p in problems:
                st.warning(p)
            if note:
                st.caption(note)
            c1, c2, _ = st.columns([1, 1, 4])
            if c1.button("Apply", type="primary", use_container_width=True):
                st.session_state.rules = new
                st.session_state.pop("pending_rules")
                st.rerun()
            if c2.button("Discard", use_container_width=True):
                st.session_state.pop("pending_rules")
                st.rerun()

    with st.expander("Set rules manually", expanded=False):
        mode = st.radio("Split the rest by", list(MODE_LABELS), format_func=MODE_LABELS.get,
                        index=list(MODE_LABELS).index(rules.mode), key="mode_radio")
        mins = {}
        cols = st.columns(len(names))
        for col, n in zip(cols, names):
            v = col.number_input(f"{n} ({channels[n]}) min fill %", 0, 100,
                                 int(round(rules.minimums.get(n, 0) * 100)), step=1, key=f"min_{n}")
            if v > 0:
                mins[n] = v / 100
        rank = rules.rank or names
        if mode == "priority":
            rank = st.multiselect("Rank (first gets filled first)", names, default=rank, key="rank_ms")
        if st.button("Apply manual rules"):
            st.session_state.rules = AllocationRules(mode, mins, rank if mode == "priority" else [])
            st.rerun()


# ---------------------------------------------------------------- AI context (data care)


def ai_context(v: View) -> dict:
    """Everything Claude sees for the brief and chat.

    Data care: only SKU-level totals and percentages computed in Python. No order lines,
    no order numbers, no DC names, no retailer-level volumes.
    """
    r = v.r
    p = v.promo
    t = v.trend
    ctx = {
        "product": v.spec.description.replace("Gal", "gallon"),
        "sku": v.sku,
        "as_of": f"end of week {v.b.state.current_week} (week of {week_of(max(v.b.state.current_week, 1))})",
        "orders_vs_plan_pct": round(t["order_bias"] * 100, 1),
        "consumer_sales_vs_plan_pct": round(t["pos_bias"] * 100, 1),
        "trend_flag": t["flag"],
        "trend_recommendation": t["recommendation"],
        "highest_safe_fill_pct": round(v.safe * 100, 1),
        "recommended_fill_pct": round(v.rec * 100, 1),
        "july4_week_of": week_of(config.JULY4_PROMO_WEEK),
        "memorial_day_week_of": week_of(config.MEMORIAL_DAY_WEEK),
        "next_supply_week_of": week_of(config.NEXT_SUPPLY_WEEK),
        "selected": {
            "fill_pct": round(v.fill * 100, 1),
            "covers_season": r.covers_season,
            "runs_out_week_of": week_of(r.stockout_week) if r.stockout_week else None,
            "planned_weeks_without_product": round(r.weeks_short, 1),
            "planned_units_not_covered": round(r.plan_units_uncovered),
            "units_left_at_season_end": round(r.leftover_units),
            "empty_weeks_before_next_season": round(r.empty_weeks_before_next_supply, 1),
            "dollars_at_risk": round(v.dollars["total_at_risk"], -3),
            "july4_promo_spend_at_risk": round(v.dollars["july4_promo_at_risk"]),
        },
        "buyer_rules": v.rules.describe(),
    }
    if p.get("promo_weeks"):
        ctx["promo"] = {
            "orders_vs_plan_during_promo_pct": round(p["orders_vs_plan"] * 100, 1),
            "baseline_demand_vs_plan_pct": round(p["baseline_vs_plan"] * 100, 1),
            "promo_lift_pct_of_plan": round(p["lift_vs_plan"] * 100, 1),
            "driven_by": p["driver"],
            "promo_ends_week_of": week_of(p["promo_end_week"]),
        }
    if v.min_needed is not None:
        ctx["buyer_rules_need_fill_pct"] = round(v.min_needed * 100, 1)
        ctx["buyer_rules_conflict_with_safe_fill"] = v.min_needed > v.safe + 1e-9
    return ctx


def scenario_tool(wh: Warehouse, rules: AllocationRules):
    """The run_scenario tool Claude can call from the chat. Returns totals only."""

    def run(sku: str, fill_pct: float) -> dict:
        sku = sku.strip().upper()
        if sku not in g.SKU_BY_ID:
            raise ValueError(f"Unknown SKU {sku}. Known: {', '.join(g.SKU_BY_ID)}")
        f = fill_pct / 100 if fill_pct > 3 else fill_pct
        v = compute(wh, sku, f, rules)
        return ai_context(v)

    return run
