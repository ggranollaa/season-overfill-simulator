"""Forecast accuracy and supply chain measures. Formulas are documented in CLAUDE.md.

Sign convention for bias: positive = demand came in ABOVE forecast (we under-forecast).
"""
from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from . import config


def mape(actual: Sequence[float], forecast: Sequence[float]) -> float:
    """Mean Absolute Percentage Error: average of |actual - forecast| / actual (periods with actual > 0)."""
    pairs = [(a, f) for a, f in zip(actual, forecast) if a > 0]
    if not pairs:
        return float("nan")
    return sum(abs(a - f) / a for a, f in pairs) / len(pairs)


def wape(actual: Sequence[float], forecast: Sequence[float]) -> float:
    """Weighted Absolute Percentage Error: sum |actual - forecast| / sum actual."""
    total = sum(actual)
    if total <= 0:
        return float("nan")
    return sum(abs(a - f) for a, f in zip(actual, forecast)) / total


def bias(actual: Sequence[float], forecast: Sequence[float]) -> float:
    """Forecast bias: (sum actual - sum forecast) / sum forecast. +10% = demand 10% above plan."""
    total_f = sum(forecast)
    if total_f <= 0:
        return float("nan")
    return (sum(actual) - total_f) / total_f


def fill_rate(shipped: Sequence[float], ordered: Sequence[float]) -> float:
    total = sum(ordered)
    return sum(shipped) / total if total > 0 else float("nan")


def otif(lines: pd.DataFrame) -> float:
    """On Time In Full: share of order lines shipped complete, no later than the requested week.

    Needs columns qty_ordered, qty_shipped, requested_week, ship_week.
    """
    if lines.empty:
        return float("nan")
    ok = (lines.qty_shipped >= lines.qty_ordered) & (lines.ship_week <= lines.requested_week)
    return ok.mean()


def weeks_of_supply(on_hand: float, upcoming_forecast: Sequence[float]) -> float:
    """How many future weeks of forecast the on-hand units cover (fractional)."""
    weeks = 0.0
    left = on_hand
    for f in upcoming_forecast:
        if f <= 0:
            weeks += 1
            continue
        if left >= f:
            left -= f
            weeks += 1
        else:
            return weeks + left / f
    return weeks


def sell_through(pos_units: Sequence[float], available_units: Sequence[float]) -> float:
    """Retailer sell-through: consumer (POS) units sold / units the retailer had available to sell."""
    total = sum(available_units)
    return sum(pos_units) / total if total > 0 else float("nan")


def classify_trend(order_bias: float, pos_bias: float) -> tuple[str, str]:
    """Rule-based trend flag. Returns (flag, recommendation).

    The point: orders alone don't tell you if demand is real. If consumers are buying
    more at the register (POS) too, the trend is real and overfilling is worth it.
    If orders are up but POS is flat, retailers are building inventory.
    """
    if order_bias >= config.FLAG_ORDER_BIAS and pos_bias >= config.FLAG_POS_REAL:
        return (
            "Real demand trend",
            "Orders and consumer sales are both above plan. Overfill up to the highest safe fill %.",
        )
    if order_bias >= config.FLAG_ORDER_BIAS and pos_bias < config.FLAG_POS_FLAT:
        return (
            "Retailer stocking up",
            "Orders are up but consumer sales are flat. Hold at 100% fill. Don't overfill.",
        )
    if order_bias <= -config.FLAG_ORDER_BIAS and pos_bias <= -config.FLAG_POS_REAL:
        return (
            "Demand below plan",
            "Orders and consumer sales are both below plan. Watch for excess inventory at season end.",
        )
    return ("On track", "No action needed.")
