"""Power BI-ready export: a small star schema as CSV files in one zip.

NOT YET TESTED IN POWER BI (built on a Mac, no Windows access). The tables follow
the usual star-schema layout so they should load with Get Data > Folder or Text/CSV.
"""
from __future__ import annotations

import io
import zipfile

import pandas as pd

from . import config, connectors
from .decisions import read_log
from .ui import compute, current_rules

FILLS = [1.0, 1.05, 1.10, 1.18]

MODEL_README = """# Evergrove overfill scenarios: Power BI data model

Status: NOT YET TESTED IN POWER BI. Built and checked as CSV only.

Load: Get Data > Folder (this unzipped folder), or Text/CSV per file.

## Relationships (all one-to-many, single direction)
- dim_sku[sku] -> fact_scenario_weekly[sku], fact_scenario_summary[sku], fact_measures[sku], fact_buyer_outlook[sku]
- dim_week[week] -> fact_scenario_weekly[week]
- dim_retailer[retailer] -> fact_buyer_outlook[retailer]
- dim_scenario[scenario_id] -> fact_scenario_weekly[scenario_id], fact_scenario_summary[scenario_id], fact_buyer_outlook[scenario_id]

## Suggested measures (DAX)
Total Shipped = SUM(fact_scenario_weekly[shipped])
Fill Rate = DIVIDE([Total Shipped], SUM(fact_scenario_weekly[orders]))
Dollars at Risk = SUM(fact_scenario_summary[total_at_risk])
Covers July 4 = IF(MAX(fact_scenario_summary[covers_july4]) = 1, "Covered", "At risk")

## Suggested report pages
1. Scenario picker (slicer on dim_scenario[fill_pct]) with runout week, July 4 coverage, dollars at risk.
2. Weekly plan vs orders vs shipped (line + column) by SKU.
3. Buyer fill rate and OTIF by scenario.
4. Forecast health: MAPE, WAPE, bias, trend flag by SKU.
5. S&OP decision log.
"""


def build_tables(wh) -> dict[str, pd.DataFrame]:
    rules = current_rules()
    skus = connectors.get_skus(wh)
    retailers = connectors.get_retailers(wh)
    weeks = pd.DataFrame({"week": range(1, config.SEASON_WEEKS + 1)})
    weeks["week_start"] = [config.week_start(w).isoformat() for w in weeks.week]
    weeks["label"] = [config.week_label(w) for w in weeks.week]
    weeks["is_memorial_day_week"] = (weeks.week == config.MEMORIAL_DAY_WEEK).astype(int)
    weeks["is_july4_promo_week"] = (weeks.week == config.JULY4_PROMO_WEEK).astype(int)

    scen_rows, weekly_rows, summary_rows, meas_rows, buyer_rows = [], [], [], [], []
    for s in skus.itertuples():
        base = compute(wh, s.sku, 1.0, rules)
        fills = sorted(set(FILLS + [round(base.safe, 3)]))
        m = base.measures
        meas_rows.append({"sku": s.sku, "as_of_week": wh.current_week, **{k: round(v, 4) for k, v in m.items()},
                          "trend_flag": base.trend["flag"], "order_bias_recent": round(base.trend["order_bias"], 4),
                          "pos_bias_recent": round(base.trend["pos_bias"], 4)})
        for f in fills:
            sid = f"{s.sku}@{f:.3f}"
            v = compute(wh, s.sku, f, rules)
            r = v.r
            scen_rows.append({"scenario_id": sid, "sku": s.sku, "fill_pct": round(f * 100, 1),
                              "is_safe_fill": int(abs(f - base.safe) < 1e-6), "buyer_rules": rules.describe()})
            w = r.weekly.assign(scenario_id=sid, sku=s.sku)
            weekly_rows.append(w[["scenario_id", "sku", "week", "type", "forecast", "orders", "shipped", "unfilled",
                                  "supply_left"]].round(1))
            summary_rows.append({
                "scenario_id": sid, "sku": s.sku, "fill_pct": round(f * 100, 1),
                "runout_week": round(r.runout_week, 2) if r.runout_week else None,
                "stockout_week": r.stockout_week, "covers_season": int(r.covers_season),
                "covers_july4": int(r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK),
                "weeks_short": round(r.weeks_short, 2), "leftover_units": round(r.leftover_units),
                "empty_weeks_before_next_supply": round(r.empty_weeks_before_next_supply, 2),
                "season_fill_rate": round(r.season_fill_rate, 4),
                "needed_pct_after_order_book": round(r.needed_pct_after_book, 4) if r.needed_pct_after_book else None,
                **{k: round(val, 2) for k, val in v.dollars.items() if k != "fill_pct"},
            })
            o = v.outlook.assign(scenario_id=sid, sku=s.sku)
            buyer_rows.append(o[["scenario_id", "sku", "retailer", "ordered", "shipped", "fill_rate", "otif",
                                 "fill_rate_rest", "otif_rest"]].round(4))

    return {
        "dim_sku": skus.drop(columns=["story"]),
        "dim_retailer": retailers,
        "dim_week": weeks,
        "dim_scenario": pd.DataFrame(scen_rows),
        "fact_scenario_weekly": pd.concat(weekly_rows, ignore_index=True),
        "fact_scenario_summary": pd.DataFrame(summary_rows),
        "fact_buyer_outlook": pd.concat(buyer_rows, ignore_index=True),
        "fact_measures": pd.DataFrame(meas_rows),
        "fact_decision_log": read_log(wh),
    }


def to_zip(tables: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df in tables.items():
            z.writestr(f"{name}.csv", df.to_csv(index=False))
        z.writestr("README_data_model.md", MODEL_README)
    return buf.getvalue()
