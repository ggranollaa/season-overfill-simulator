"""Made-up season data for the fictional Evergrove Outdoor brand.

The generator builds the full "truth" for the season (what retailers will order
and what consumers will buy each week) from a fixed random seed, so the demo is
the same every time. The warehouse only reveals it one week at a time.

Nothing here is real company data.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import config

SEED = 2027

RETAILERS = [
    # name, channel, share of SKU volume, order lines (DCs / fulfillment nodes) per week,
    # OTIF compliance fine (% of the value of each order line not shipped on time and in full)
    ("Northstar Home", "Big box", 0.46, 5, 0.03),
    ("Lakeside Hardware Co-op", "Hardware co-op", 0.22, 3, 0.0),
    ("Trailhead Direct", "E-commerce", 0.18, 4, 0.02),
    ("Pine & Porch Garden", "Garden center", 0.14, 2, 0.0),
]
RETAILER_NAMES = [r[0] for r in RETAILERS]
KEY_ACCOUNT = "Northstar Home"


@dataclass(frozen=True)
class SkuSpec:
    sku: str
    description: str
    category: str
    shape: tuple[float, ...]  # relative weekly plan, 16 weeks
    scale: float  # units per shape point
    supply: int  # total season supply (units)
    unit_price: float  # wholesale price to retailers ($)
    unit_cost: float  # landed cost ($)
    story: str  # what the demo uses this SKU to show


# Seasonal curve: ramps from mid-March, peaks the week of Memorial Day (week 12), dips in
# early June, then spikes again for the July 4th sale: retailer load-in (week 15) and the promo week (16).
_PATIO = (5.0, 6.2, 7.5, 8.8, 10.1, 11.2, 12.0, 12.6, 13.1, 13.8, 14.6, 15.2, 11.0, 8.4, 11.5, 15.0)
_GARDEN = (6.5, 8.4, 10.6, 12.8, 14.1, 14.6, 14.2, 13.3, 12.0, 10.6, 9.5, 8.7, 7.1, 5.9, 5.0, 4.6)

SKUS = [
    SkuSpec("EG-DB150", "150-Gal Resin Deck Box", "Deck boxes", _PATIO, 1000.0, 186_400, 89.0, 52.0,
            "Hero SKU: unplanned big-box promo pushes orders ~18% over forecast; consumer sales are up too."),
    SkuSpec("EG-SH64", "6x4 Resin Storage Shed", "Sheds", _PATIO, 310.0, 56_950, 329.0, 214.0,
            "Contrast SKU: big-box orders are up, but consumer sales are flat (retailer stocking up)."),
    SkuSpec("EG-DB70", "70-Gal Deck Box", "Deck boxes", _PATIO, 640.0, 119_200, 59.0, 34.0,
            "On track."),
    SkuSpec("EG-BN2", "2-Seat Storage Bench", "Benches", _PATIO, 270.0, 49_400, 119.0, 71.0,
            "Demand running below plan (excess risk)."),
    SkuSpec("EG-CC80", "80-Qt Rolling Patio Cooler", "Coolers", _PATIO, 420.0, 77_350, 69.0, 41.0,
            "Slightly above plan, within normal range."),
    SkuSpec("EG-PL3", "Raised Garden Planter", "Garden", _GARDEN, 380.0, 62_940, 45.0, 24.0,
            "Early-peaking garden curve, on track."),
]
SKU_BY_ID = {s.sku: s for s in SKUS}
HERO_SKU = "EG-DB150"
CONTRAST_SKU = "EG-SH64"


def order_multiplier(sku: str, retailer: str, week: int) -> float:
    """How far a retailer's orders run above (or below) forecast in a given week."""
    if sku == HERO_SKU:
        if week <= 2:
            return 1.06 if week == 1 else 1.08  # warm early spring
        if week <= config.MEMORIAL_DAY_WEEK:  # unplanned spring promo at Northstar from week 3
            return {"Northstar Home": 1.33, "Lakeside Hardware Co-op": 1.05,
                    "Trailhead Direct": 1.11, "Pine & Porch Garden": 1.00}[retailer]
        if week in config.JULY4_ORDER_WEEKS:  # July 4th promo orders, booked early, sized up with the trend
            return 1.10
        return 1.03
    if sku == CONTRAST_SKU:
        if week <= 2:
            return 1.03
        if week <= 8 and retailer == "Northstar Home":
            return 1.40  # Northstar building store inventory for an end-cap display
        return 1.00
    return {"EG-DB70": 1.02, "EG-BN2": 0.88, "EG-CC80": 1.04, "EG-PL3": 1.00}[sku]


def pos_multiplier(sku: str, week: int) -> float:
    """How far consumer (register) sales run above or below the POS plan."""
    if sku == HERO_SKU:
        return min(1.09 + 0.02 * (week - 1), 1.14)
    if sku == CONTRAST_SKU:
        return 0.99
    return {"EG-DB70": 1.01, "EG-BN2": 0.90, "EG-CC80": 1.06, "EG-PL3": 1.00}[sku]


def season_forecast(spec: SkuSpec) -> dict[int, int]:
    """Weekly sell-in forecast (units we expect to ship). Non-round on purpose."""
    rng = np.random.default_rng(_seed(spec.sku, "forecast"))
    return {
        w: int(round(v * spec.scale * rng.uniform(0.985, 1.015)))
        for w, v in enumerate(spec.shape, start=1)
    }


def _seed(*parts) -> int:
    """Stable seed from strings/ints (Python's hash() is randomized per process)."""
    s = SEED
    for p in parts:
        for ch in str(p):
            s = (s * 131 + ord(ch)) % 2**32
    return s


def dc_weights(sku: str, retailer: str, n_lines: int) -> np.ndarray:
    """Fixed split of a retailer's order across its distribution centers."""
    rng = np.random.default_rng(_seed(sku, retailer, "dc"))
    w = rng.dirichlet(np.full(n_lines, 4.0))
    return w


def truth_order_lines(sku: str, week: int) -> list[dict]:
    """All order lines retailers will place for delivery in `week` (the hidden truth)."""
    spec = SKU_BY_ID[sku]
    f = season_forecast(spec)[week]
    rng = np.random.default_rng(_seed(sku, week, "orders"))
    lines = []
    for name, _channel, share, n, _fine in RETAILERS:
        retailer_qty = f * share * order_multiplier(sku, name, week) * rng.uniform(0.98, 1.02)
        for i, wt in enumerate(dc_weights(sku, name, n), start=1):
            lead = int(rng.integers(2, 5))
            lines.append(
                {
                    "order_line_id": f"SO-{sku[3:]}-{week:02d}-{name[:2].upper()}{i}",
                    "sku": sku,
                    "retailer": name,
                    "ship_to_dc": f"{name.split()[0]} DC {i}",
                    "order_week": max(week - lead, -4),
                    "requested_week": week,
                    "qty_ordered": int(round(retailer_qty * wt)),
                }
            )
    return lines


def pos_plan(sku: str) -> dict[int, int]:
    """Consumer sell-through plan: sell-in forecast less the retailer pipeline build."""
    f = season_forecast(SKU_BY_ID[sku])
    return {w: int(round(v * 0.96)) for w, v in f.items()}


def truth_pos(sku: str, week: int) -> list[dict]:
    """Consumer sales by retailer for `week` (the hidden truth)."""
    plan = pos_plan(sku)[week]
    rng = np.random.default_rng(_seed(sku, week, "pos"))
    return [
        {
            "sku": sku,
            "retailer": name,
            "week": week,
            "units_sold": int(round(plan * share * pos_multiplier(sku, week) * rng.uniform(0.97, 1.03))),
        }
        for name, _c, share, _n, _f in RETAILERS
    ]


def carrier_late(order_line_id: str) -> bool:
    """About 3% of lines are delivered a week late by the carrier (hurts OTIF)."""
    return np.random.default_rng(_seed(order_line_id, "late")).random() < 0.03


def inbound_pos(spec: SkuSpec) -> list[dict]:
    """Season supply = starting DC stock + in-season POs; plus next season's first PO."""
    start = int(round(spec.supply * 0.42))
    rest = spec.supply - start
    p1 = int(round(rest * 0.40))
    p2 = int(round(rest * 0.35))
    p3 = rest - p1 - p2
    code = spec.sku[3:]
    return [
        {"po_number": f"PO-{code}-SS27-0", "sku": spec.sku, "season": config.SEASON, "arrival_week": 0, "qty": start},
        {"po_number": f"PO-{code}-SS27-1", "sku": spec.sku, "season": config.SEASON, "arrival_week": 2, "qty": p1},
        {"po_number": f"PO-{code}-SS27-2", "sku": spec.sku, "season": config.SEASON, "arrival_week": 5, "qty": p2},
        {"po_number": f"PO-{code}-SS27-3", "sku": spec.sku, "season": config.SEASON, "arrival_week": 8, "qty": p3},
        {"po_number": f"PO-{code}-FW27-1", "sku": spec.sku, "season": config.NEXT_SEASON,
         "arrival_week": config.NEXT_SUPPLY_WEEK, "qty": int(round(spec.supply * 0.30))},
    ]
