"""One connector per source system.

Today each function reads the local SQLite "warehouse". In production, only the
body of each function changes; everything downstream (scenario math, measures,
the app) keeps working because the columns stay the same.
"""
from __future__ import annotations

import pandas as pd

from .data.warehouse import Warehouse


def get_sap_orders(wh: Warehouse) -> pd.DataFrame:
    """Sales order lines: open, shipped, partial or cancelled.

    Production: an SAP S/4HANA sales order extract (e.g. a CDS view or OData
    service over VBAK/VBAP and deliveries), or the order history key figures in
    SAP IBP.
    """
    return wh.query("SELECT * FROM sap_orders ORDER BY requested_week, order_line_id")


def get_pos_sales(wh: Warehouse) -> pd.DataFrame:
    """Weekly consumer units sold and store on-hand by retailer.

    Production: each retailer's POS portal export or EDI 852 (product activity)
    feed, mapped to our SKUs.
    """
    return wh.query("SELECT * FROM pos_sales ORDER BY week, sku, retailer")


def get_inventory(wh: Warehouse) -> tuple[pd.DataFrame, pd.DataFrame]:
    """DC on-hand by week, plus purchase orders (this season's supply and next season's first PO).

    Production: SAP stock snapshot (MARD/MBEW or an IBP supply key figure) and
    open purchase orders with confirmed arrival dates.
    """
    snap = wh.query("SELECT * FROM inventory_snapshot ORDER BY week, sku")
    pos = wh.query("SELECT * FROM inbound_po ORDER BY sku, arrival_week")
    return snap, pos


def get_season_plan(wh: Warehouse) -> pd.DataFrame:
    """Weekly sell-in forecast and consumer (POS) plan.

    Production: the consensus demand plan from SAP IBP (or the S&OP file).
    """
    return wh.query("SELECT * FROM season_plan ORDER BY sku, week")


def get_skus(wh: Warehouse) -> pd.DataFrame:
    return wh.query("SELECT * FROM dim_sku")


def get_retailers(wh: Warehouse) -> pd.DataFrame:
    return wh.query("SELECT * FROM dim_retailer ORDER BY volume_share DESC")
