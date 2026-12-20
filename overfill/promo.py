"""Split an order surge into baseline demand and promo lift.

Baseline = forecast x the order/forecast ratio a retailer ran BEFORE the surge
(its underlying trend). Promo lift = orders above that baseline. If the surge is
mostly lift from one retailer's promo, it ends when the promo ends; if it's mostly
baseline, consumers really are buying more and it should continue.
"""
from __future__ import annotations

import pandas as pd

from .state import SkuBundle

JUMP = 0.05  # a week is "promo" when a retailer's ratio is 5+ points above its pre-promo ratio


def promo_lift(b: SkuBundle) -> dict:
    s = b.state
    k = s.current_week
    o = b.orders.copy()
    known = o[o.requested_week <= s.order_book_end]
    by = known.groupby(["requested_week", "retailer"]).qty_ordered.sum().unstack(fill_value=0)
    fc = pd.Series(s.forecast)
    shares = by.div(by.sum(axis=1), axis=0)

    rows = []
    for r in by.columns:
        share = shares[r].iloc[: max(k, 1)].mean()  # typical share before/at the latest actuals
        ratio = by[r] / (fc.reindex(by.index) * share)
        pre = ratio.iloc[: max(k, 1)]
        # pre-promo weeks = elapsed weeks not already jumped vs the first week
        base_ratio = pre[pre <= pre.iloc[0] + JUMP].mean()
        baseline = fc.reindex(by.index) * share * base_ratio
        lift = (by[r] - baseline).where(ratio > base_ratio + JUMP, 0).clip(lower=0)
        for w in by.index:
            rows.append({"week": w, "retailer": r, "orders": by.at[w, r], "baseline": by.at[w, r] - lift[w],
                         "lift": lift[w], "base_ratio": base_ratio})
    df = pd.DataFrame(rows)
    weekly = df.groupby("week", as_index=False)[["orders", "baseline", "lift"]].sum()
    weekly["forecast"] = weekly.week.map(s.forecast)
    promo_weeks = weekly[weekly.lift > 0.01 * weekly.forecast].week.tolist()
    by_r = df.groupby("retailer").lift.sum().sort_values(ascending=False)
    total_lift = float(by_r.sum())
    in_promo = weekly[weekly.week.isin(promo_weeks)]
    out = {
        "weekly": weekly,
        "by_retailer": by_r,
        "promo_weeks": promo_weeks,
        "lift_units": total_lift,
        "driver": by_r.index[0] if total_lift > 0 else None,
        "driver_share": float(by_r.iloc[0] / total_lift) if total_lift > 0 else 0.0,
    }
    if not in_promo.empty:
        f = in_promo.forecast.sum()
        out["orders_vs_plan"] = float(in_promo.orders.sum() / f - 1)
        out["baseline_vs_plan"] = float(in_promo.baseline.sum() / f - 1)
        out["lift_vs_plan"] = float(in_promo.lift.sum() / f)
        out["promo_end_week"] = int(max(promo_weeks))
    return out
