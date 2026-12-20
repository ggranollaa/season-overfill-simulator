"""Turn connector data into the inputs the scenario math needs."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import config, connectors
from .allocation import Line
from .data.warehouse import Warehouse
from .scenario import SeasonState


@dataclass
class SkuBundle:
    sku: str
    state: SeasonState
    lines_by_week: dict[int, list[Line]]  # future weeks -> order lines to allocate
    orders: pd.DataFrame  # this SKU's SAP order lines
    pos: pd.DataFrame  # this SKU's POS rows
    plan: pd.DataFrame  # this SKU's season plan
    inventory: pd.DataFrame  # DC on-hand by week
    inbound: pd.DataFrame  # POs for this SKU


def build_state(wh: Warehouse, sku: str) -> SkuBundle:
    k = wh.current_week
    plan = connectors.get_season_plan(wh)
    plan = plan[plan.sku == sku].reset_index(drop=True)
    orders = connectors.get_sap_orders(wh)
    orders = orders[orders.sku == sku].reset_index(drop=True)
    pos = connectors.get_pos_sales(wh)
    pos = pos[pos.sku == sku].reset_index(drop=True)
    snap, inbound = connectors.get_inventory(wh)
    snap = snap[snap.sku == sku].reset_index(drop=True)
    inbound = inbound[inbound.sku == sku].reset_index(drop=True)
    retailers = connectors.get_retailers(wh)

    forecast = dict(zip(plan.week, plan.forecast_units.astype(float)))
    supply = float(inbound.loc[inbound.season == config.SEASON, "qty"].sum())

    past = orders[orders.requested_week <= k]
    shipped_actual = past.groupby("requested_week").qty_shipped.sum().astype(float).to_dict()
    ordered_actual = past.groupby("requested_week").qty_ordered.sum().astype(float).to_dict()
    future = orders[(orders.requested_week > k) & (orders.status == "OPEN")]
    open_orders = future.groupby("requested_week").qty_ordered.sum().astype(float).to_dict()

    lines_by_week: dict[int, list[Line]] = {}
    for w in range(k + 1, config.SEASON_WEEKS + 1):
        wk = future[future.requested_week == w]
        if not wk.empty:
            lines_by_week[w] = [
                Line(r.order_line_id, r.retailer, float(r.qty_ordered)) for r in wk.itertuples()
            ]
        else:  # beyond the order book: assume orders = forecast, split by usual retailer share
            lines_by_week[w] = []
            for r in retailers.itertuples():
                n = int(r.dc_count)
                for i in range(1, n + 1):
                    lines_by_week[w].append(
                        Line(f"EXP-{w:02d}-{r.retailer[:2].upper()}{i}", r.retailer,
                             forecast[w] * r.volume_share / n)
                    )

    state = SeasonState(
        forecast=forecast,
        season_supply=supply,
        current_week=k,
        shipped_actual=shipped_actual,
        ordered_actual=ordered_actual,
        open_orders=open_orders,
        season_weeks=config.SEASON_WEEKS,
        next_supply_week=config.NEXT_SUPPLY_WEEK,
    )
    return SkuBundle(sku, state, lines_by_week, orders, pos, plan, snap, inbound)
