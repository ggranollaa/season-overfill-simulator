"""S&OP decision log: the chosen scenario, its assumptions and who approved it."""
from __future__ import annotations

import datetime as dt

import pandas as pd

from . import config
from .data.warehouse import Warehouse

ASSUMPTIONS = (
    "Fill % caps every remaining week at fill x forecast (never above orders); orders beyond the order book = forecast; "
    "in-season POs arrive on time; trend flag from last 3 weeks of orders vs POS."
)


def log_decision(wh: Warehouse, v, decided_by: str, approved_by: str, notes: str) -> None:
    r = v.r
    with wh.connect() as con:
        con.execute(
            "INSERT INTO decision_log VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                v.b.state.current_week,
                v.sku,
                round(v.fill * 100, 1),
                v.rules.describe(),
                round(v.safe * 100, 1),
                "Lasts the season" if r.covers_season else f"Week {r.stockout_week}",
                "Yes" if (r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK) else "No",
                round(v.dollars["total_at_risk"]),
                ASSUMPTIONS,
                decided_by.strip() or "-",
                approved_by.strip() or "-",
                notes.strip(),
            ),
        )


def read_log(wh: Warehouse) -> pd.DataFrame:
    df = wh.query("SELECT * FROM decision_log ORDER BY logged_at DESC")
    return df.rename(columns={
        "logged_at": "Logged", "as_of_week": "As of week", "sku": "SKU", "fill_pct": "Fill %",
        "buyer_rules": "Buyer rules", "safe_fill_pct": "Safe fill %", "runout": "Runs out",
        "covers_july4": "July 4th covered", "dollars_at_risk": "$ at risk", "assumptions": "Assumptions",
        "decided_by": "Decided by", "approved_by": "Approved by", "notes": "Notes",
    })
