"""A small SQLite database that stands in for the data warehouse.

Tables mirror the three source systems the tool reads from:

* sap_orders          - SAP-style sales order lines (open and shipped)
* pos_sales           - retailer POS feed: consumer units sold and store on-hand
* inventory_snapshot  - DC on-hand at the end of each week
* inbound_po          - purchase orders: this season's supply and next season's first arrival
* season_plan         - the weekly sell-in forecast and consumer (POS) plan
* dim_sku, dim_retailer, meta

The hidden "truth" lives in generator.py. Each "Pull latest week" reveals one
more week: it ships that week's orders under the fill % and buyer priorities
the planner chose, adds the week's POS data, and books the next open orders.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from .. import config
from . import generator as g

SCHEMA = """
CREATE TABLE dim_sku (sku TEXT PRIMARY KEY, description TEXT, category TEXT, unit_price REAL, unit_cost REAL, story TEXT);
CREATE TABLE dim_retailer (retailer TEXT PRIMARY KEY, channel TEXT, volume_share REAL, dc_count INTEGER,
                           otif_fine_rate REAL);
CREATE TABLE season_plan (season TEXT, sku TEXT, week INTEGER, week_start TEXT,
                          forecast_units INTEGER, pos_plan_units INTEGER, PRIMARY KEY (season, sku, week));
CREATE TABLE sap_orders (order_line_id TEXT PRIMARY KEY, sku TEXT, retailer TEXT, ship_to_dc TEXT,
                         order_week INTEGER, requested_week INTEGER, qty_ordered INTEGER,
                         qty_shipped INTEGER, ship_week INTEGER, delivered_week INTEGER, status TEXT);
CREATE TABLE pos_sales (week INTEGER, sku TEXT, retailer TEXT, units_sold INTEGER, store_on_hand INTEGER,
                        PRIMARY KEY (week, sku, retailer));
CREATE TABLE inventory_snapshot (week INTEGER, sku TEXT, dc_on_hand INTEGER, PRIMARY KEY (week, sku));
CREATE TABLE inbound_po (po_number TEXT PRIMARY KEY, sku TEXT, season TEXT, arrival_week INTEGER, qty INTEGER);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE decision_log (logged_at TEXT, as_of_week INTEGER, sku TEXT, fill_pct REAL, buyer_rules TEXT,
                           safe_fill_pct REAL, runout TEXT, covers_july4 TEXT, dollars_at_risk REAL,
                           assumptions TEXT, decided_by TEXT, approved_by TEXT, notes TEXT);
"""


def order_horizon(current_week: int) -> int:
    """Last week with open orders on the books, as of `current_week`."""
    return min(config.SEASON_WEEKS, max(config.ORDER_BOOK_END_WEEK, current_week + config.MIN_ORDER_HORIZON))


class Warehouse:
    def __init__(self, path: str | Path):
        self.path = str(path)

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def query(self, sql: str, params: tuple = ()) -> pd.DataFrame:
        with self.connect() as con:
            return pd.read_sql_query(sql, con, params=params)

    @property
    def current_week(self) -> int:
        with self.connect() as con:
            row = con.execute("SELECT value FROM meta WHERE key='current_week'").fetchone()
        return int(row[0]) if row else 0

    # ---------- build ----------
    @classmethod
    def create(cls, path: str | Path, start_week: int = config.DEMO_START_WEEK) -> "Warehouse":
        """Build a fresh warehouse and play the season forward to `start_week` at 100% fill."""
        Path(path).unlink(missing_ok=True)
        wh = cls(path)
        with wh.connect() as con:
            con.executescript(SCHEMA)
            con.executemany(
                "INSERT INTO dim_sku VALUES (?,?,?,?,?,?)",
                [(s.sku, s.description, s.category, s.unit_price, s.unit_cost, s.story) for s in g.SKUS],
            )
            con.executemany("INSERT INTO dim_retailer VALUES (?,?,?,?,?)", g.RETAILERS)
            for s in g.SKUS:
                fc = g.season_forecast(s)
                pp = g.pos_plan(s.sku)
                con.executemany(
                    "INSERT INTO season_plan VALUES (?,?,?,?,?,?)",
                    [(config.SEASON, s.sku, w, config.week_start(w).isoformat(), fc[w], pp[w]) for w in fc],
                )
                con.executemany(
                    "INSERT INTO inbound_po VALUES (:po_number,:sku,:season,:arrival_week,:qty)", g.inbound_pos(s)
                )
            con.execute("INSERT INTO meta VALUES ('current_week', '0')")
        wh._book_orders_through(order_horizon(0))
        for _ in range(start_week):
            wh.advance_week({})
        return wh

    def _book_orders_through(self, horizon: int) -> None:
        with self.connect() as con:
            booked = {r[0] for r in con.execute("SELECT DISTINCT sku || '|' || requested_week FROM sap_orders")}
            rows = []
            for s in g.SKUS:
                for w in sorted(set(range(1, horizon + 1)) | set(config.JULY4_ORDER_WEEKS)):
                    if f"{s.sku}|{w}" in booked:
                        continue
                    for ln in g.truth_order_lines(s.sku, w):
                        rows.append({**ln, "qty_shipped": None, "ship_week": None, "delivered_week": None,
                                     "status": "OPEN"})
            con.executemany(
                "INSERT INTO sap_orders VALUES (:order_line_id,:sku,:retailer,:ship_to_dc,:order_week,"
                ":requested_week,:qty_ordered,:qty_shipped,:ship_week,:delivered_week,:status)",
                rows,
            )

    # ---------- weekly cycle ----------
    def advance_week(self, policy: dict) -> int:
        """Reveal the next week. `policy` maps sku -> (fill_pct, AllocationRules).

        SKUs not in `policy` ship at 100% fill, complete order lines first (max_otif), our default practice.

        Returns the new current week.
        """
        # local imports avoid a cycle (connectors/state import the warehouse)
        from ..allocation import AllocationRules, allocate_week
        from ..scenario import run_scenario
        from ..state import build_state

        k = self.current_week
        if k >= config.SEASON_WEEKS:
            return k
        w = k + 1
        with self.connect() as con:
            for s in g.SKUS:
                fill, rules = policy.get(s.sku, (1.0, AllocationRules("max_otif")))
                bundle = build_state(self, s.sku)
                available = run_scenario(bundle.state, fill).weekly.set_index("week").at[w, "shipped"]
                lines = allocate_week(bundle.lines_by_week[w], available, rules)
                for ln in lines:
                    shipped = int(round(ln.shipped))
                    late = g.carrier_late(ln.line_id)
                    con.execute(
                        "UPDATE sap_orders SET qty_shipped=?, ship_week=?, delivered_week=?, status=? "
                        "WHERE order_line_id=?",
                        (shipped, w, w + 1 if (late and shipped) else w,
                         "SHIPPED" if shipped >= ln.qty else ("PARTIAL" if shipped else "CANCELLED"), ln.line_id),
                    )
                shipped_by_r = {}
                for ln in lines:
                    shipped_by_r[ln.retailer] = shipped_by_r.get(ln.retailer, 0) + int(round(ln.shipped))

                # POS: consumers buy what they want, limited by what's in the store
                prev = {
                    r: oh
                    for r, oh in con.execute(
                        "SELECT retailer, store_on_hand FROM pos_sales WHERE sku=? AND week=?", (s.sku, k)
                    )
                }
                pp = g.pos_plan(s.sku)
                for row in g.truth_pos(s.sku, w):
                    r = row["retailer"]
                    share = next(x[2] for x in g.RETAILERS if x[0] == r)
                    start_oh = prev.get(r, int(round(pp[1] * share * 1.5)))  # stores open with 1.5 wks of stock
                    have = start_oh + shipped_by_r.get(r, 0)
                    sold = min(row["units_sold"], have)
                    con.execute(
                        "INSERT INTO pos_sales VALUES (?,?,?,?,?)", (w, s.sku, r, sold, have - sold)
                    )

                # DC inventory
                received = con.execute(
                    "SELECT COALESCE(SUM(qty),0) FROM inbound_po WHERE sku=? AND season=? AND arrival_week<=?",
                    (s.sku, config.SEASON, w),
                ).fetchone()[0]
                shipped_total = con.execute(
                    "SELECT COALESCE(SUM(qty_shipped),0) FROM sap_orders WHERE sku=? AND ship_week IS NOT NULL",
                    (s.sku,),
                ).fetchone()[0]
                con.execute("INSERT INTO inventory_snapshot VALUES (?,?,?)", (w, s.sku, received - shipped_total))
            con.execute("UPDATE meta SET value=? WHERE key='current_week'", (str(w),))
        self._book_orders_through(order_horizon(w))
        return w
