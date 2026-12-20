"""SKU-level measures and trend flags, built from connector data.

Forecast accuracy is measured against ORDERS (what retailers asked for), not
shipments: shipments are capped by our own fill decision, so they would hide
the real forecast error.
"""
from __future__ import annotations

import pandas as pd

from . import config
from . import measures as m
from .allocation import AllocationRules, allocate_week, summarize_lines
from .scenario import run_scenario
from .state import SkuBundle


def trend_for(b: SkuBundle) -> dict:
    """Order bias (recent actuals + the next booked weeks) vs consumer POS bias (recent actuals)."""
    k = b.state.current_week
    s = b.state
    n = config.FLAG_WEEKS
    weeks = [w for w in range(max(1, k - n + 1), k + 1)] + [
        w for w in range(k + 1, k + n + 1) if w in s.open_orders
    ]
    orders = [s.ordered_actual.get(w, s.open_orders.get(w, 0.0)) for w in weeks]
    fc = [s.forecast[w] for w in weeks]
    order_bias = m.bias(orders, fc)

    pos_weeks = list(range(max(1, k - n + 1), k + 1))
    pos = b.pos[b.pos.week.isin(pos_weeks)].groupby("week").units_sold.sum()
    plan = b.plan.set_index("week").pos_plan_units
    pos_bias = m.bias([pos.get(w, 0) for w in pos_weeks], [plan[w] for w in pos_weeks]) if pos_weeks else 0.0

    flag, rec = m.classify_trend(order_bias, pos_bias)
    return {
        "flag": flag,
        "recommendation": rec,
        "order_bias": order_bias,
        "pos_bias": pos_bias,
        "order_weeks": weeks,
        "pos_weeks": pos_weeks,
    }


def sku_measures(b: SkuBundle) -> dict:
    """Season-to-date measures for one SKU."""
    s = b.state
    k = s.current_week
    weeks = list(range(1, k + 1))
    actual = [s.ordered_actual.get(w, 0.0) for w in weeks]
    fc = [s.forecast[w] for w in weeks]
    past = b.orders[b.orders.requested_week <= k].copy()
    otif_df = past.rename(columns={"ship_week": "_ship"}).assign(
        ship_week=past.delivered_week, qty_shipped=past.qty_shipped.fillna(0)
    )
    dc = b.inventory.set_index("week").dc_on_hand
    on_hand = float(dc.get(k, 0))
    inbound_left = float(
        b.inbound[(b.inbound.season == config.SEASON) & (b.inbound.arrival_week > k)].qty.sum()
    )
    upcoming = [s.forecast[w] for w in range(k + 1, s.season_weeks + 1)]
    return {
        "mape": m.mape(actual, fc),
        "wape": m.wape(actual, fc),
        "bias": m.bias(actual, fc),
        "fill_rate": m.fill_rate(past.qty_shipped.fillna(0), past.qty_ordered),
        "otif": m.otif(otif_df),
        "weeks_of_supply": m.weeks_of_supply(on_hand + inbound_left, upcoming),
        "dc_on_hand": on_hand,
        # units sold / units the retailer had available (its opening store stock + what we shipped)
        "sell_through": m.sell_through(
            b.pos.units_sold, [b.pos.units_sold.sum() + b.pos[b.pos.week == k].store_on_hand.sum()]
        ) if k > 0 else float("nan"),
    }


def retailer_outlook(b: SkuBundle, fill_pct: float, rules: AllocationRules) -> pd.DataFrame:
    """Per-retailer fill rate and OTIF for the rest of the season under a fill % and buyer rules.

    Season-to-date actual lines are included so the numbers are full-season.
    """
    s = b.state
    weekly = run_scenario(s, fill_pct).weekly.set_index("week")
    all_lines = []
    for w, lines in b.lines_by_week.items():
        fresh = [type(ln)(ln.line_id, ln.retailer, ln.qty) for ln in lines]
        all_lines += allocate_week(fresh, weekly.at[w, "shipped"], rules)
    future = summarize_lines(all_lines)
    future["period"] = "rest of season"

    past = b.orders[b.orders.requested_week <= s.current_week]
    if not past.empty:
        p = past.assign(
            shipped=past.qty_shipped.fillna(0),
            lines=1,
            otif_lines=((past.qty_shipped.fillna(0) >= past.qty_ordered) & (past.delivered_week <= past.requested_week)).astype(int),
        ).groupby("retailer", as_index=False).agg(
            ordered=("qty_ordered", "sum"), shipped=("shipped", "sum"), lines=("lines", "sum"), otif_lines=("otif_lines", "sum")
        )
        both = pd.concat([future[["retailer", "ordered", "shipped", "lines", "otif_lines"]], p])
    else:
        both = future[["retailer", "ordered", "shipped", "lines", "otif_lines"]]
    season = both.groupby("retailer", as_index=False).sum()
    season["fill_rate"] = season.shipped / season.ordered
    season["otif"] = season.otif_lines / season.lines
    fut = future.set_index("retailer")
    season["fill_rate_rest"] = season.retailer.map(fut.fill_rate)
    season["otif_rest"] = season.retailer.map(fut.otif)
    return season.sort_values("ordered", ascending=False).reset_index(drop=True)
