"""Dollars at risk for a fill decision, in Finance's language.

All prices, costs and fine rates are fictional (see data/generator.py).
Only the rest of the season counts: what already shipped is sunk.

* Lost sales     = orders we expect but won't ship x wholesale price
* Lost margin    = the same units x (price - cost)
* OTIF fines     = for retailers with compliance programs: fine rate x value of each
                   order line not shipped on time and in full
* Leftover cost  = units left at season end x cost x markdown/carrying rate
* July 4 promo   = marketing's committed promo spend, at risk if we can't cover the promo week
* Total at risk  = lost margin + OTIF fines + leftover cost + July 4 promo spend at risk
"""
from __future__ import annotations

import pandas as pd

from . import config
from .allocation import AllocationRules, allocate_week
from .scenario import run_scenario
from .state import SkuBundle

LEFTOVER_RATE = 0.30  # markdown + carrying cost on stock left at season end, as a share of cost
JULY4_PROMO_SPEND = {"EG-DB150": 120_000.0}  # committed co-op ad + feature spend ($), fictional


def dollars_at_risk(
    b: SkuBundle, fill_pct: float, rules: AllocationRules, price: float, cost: float, fine_rates: dict[str, float]
) -> dict:
    r = run_scenario(b.state, fill_pct)
    weekly = r.weekly.set_index("week")
    future = weekly[weekly.type == "scenario"]
    lost_units = float(future.unfilled.sum())
    fines = 0.0
    for w, lines in b.lines_by_week.items():
        fresh = [type(ln)(ln.line_id, ln.retailer, ln.qty) for ln in lines]
        for ln in allocate_week(fresh, weekly.at[w, "shipped"], rules):
            if ln.shipped + 1e-6 < ln.qty:
                fines += fine_rates.get(ln.retailer, 0.0) * ln.qty * price
    leftover = r.leftover_units * cost * LEFTOVER_RATE
    promo_at_risk = 0.0
    if r.runout_week is not None and r.runout_week < config.JULY4_PROMO_WEEK:
        promo_at_risk = JULY4_PROMO_SPEND.get(b.sku, 0.0)
    lost_margin = lost_units * (price - cost)
    return {
        "fill_pct": fill_pct,
        "lost_units": lost_units,
        "lost_sales": lost_units * price,
        "lost_margin": lost_margin,
        "otif_fines": fines,
        "leftover_cost": leftover,
        "july4_promo_at_risk": promo_at_risk,
        "total_at_risk": lost_margin + fines + leftover + promo_at_risk,
    }


def compare_dollars(b, fills, rules, price, cost, fine_rates) -> pd.DataFrame:
    return pd.DataFrame([dollars_at_risk(b, f, rules, price, cost, fine_rates) for f in fills])
