"""Core what-if math for a seasonal overfill decision.

Plain-language version (also in CLAUDE.md):

* A SKU has a fixed amount of supply for the season (on hand + in-season POs).
* The plan says how many units we expect to ship each week.
* Retailers' orders can run above the plan. "Fill %" is how much of the
  forecast we are willing to ship when that happens: 105% means we ship up to
  1.05 x forecast each week (never more than was actually ordered).
* Shipping more now uses supply faster, so the season can end early.

The functions here are pure (no database, no Streamlit) so they can be checked
against hand calculations in tests/.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

EPS = 1e-9


@dataclass(frozen=True)
class SeasonState:
    """Everything the scenario math needs for one SKU, as of the latest actuals."""

    forecast: dict[int, float]  # week -> planned (forecast) units, weeks 1..season_weeks
    season_supply: float  # total units available for the season
    current_week: int  # last week with actuals (0 = season not started)
    shipped_actual: dict[int, float] = field(default_factory=dict)  # elapsed week -> shipped
    ordered_actual: dict[int, float] = field(default_factory=dict)  # elapsed week -> ordered
    open_orders: dict[int, float] = field(default_factory=dict)  # future week -> units on order
    season_weeks: int = 16
    next_supply_week: int = 18
    safety_stock: float = 0.0  # units held back, never shipped

    def orders_for(self, week: int) -> float:
        """Expected orders for a future week: the open order book, else the plan."""
        return self.open_orders.get(week, self.forecast[week])

    @property
    def order_book_end(self) -> int:
        """Last week of the unbroken run of open orders after today (current_week if none).

        Orders booked further out (e.g. a July 4th promo) still count as expected orders,
        but the "needed rate" question is asked about the gap after the regular order book.
        """
        w = self.current_week
        while (w + 1) in self.open_orders:
            w += 1
        return w


@dataclass
class ScenarioResult:
    fill_pct: float
    weekly: pd.DataFrame  # one row per week of the season
    runout_week: float | None  # e.g. 13.6 = supply runs out 60% of the way through week 14
    covers_season: bool  # True if supply lasts through the last planned week
    weeks_short: float  # planned weeks with no product (0 if covered)
    plan_units_uncovered: float  # planned units in the weeks after runout
    leftover_units: float  # supply left at season end (0 if it ran out)
    empty_weeks_before_next_supply: float  # weeks with no product until next season lands
    unfilled_units: float  # ordered (or expected) but not shipped, whole season
    season_fill_rate: float  # shipped / ordered, whole season
    book_end_week: int  # last week of the open order book
    needed_pct_after_book: float | None  # (a) % of plan per week needed after the order book
    needed_units_after_book: float | None  # (a) average units/week needed after the order book

    @property
    def stockout_week(self) -> int | None:
        """The week in which supply first runs short (runout 13.6 -> week 14; 9.0 -> week 10)."""
        if self.runout_week is None:
            return None
        return math.floor(self.runout_week + EPS) + 1


def run_scenario(state: SeasonState, fill_pct: float) -> ScenarioResult:
    """Simulate the rest of the season if we ship up to fill_pct x forecast each week."""
    n = state.season_weeks
    usable = state.season_supply - state.safety_stock
    cum = 0.0
    runout: float | None = None
    rows = []
    for w in range(1, n + 1):
        f = state.forecast[w]
        if w <= state.current_week:
            orders = state.ordered_actual.get(w, f)
            shipped = state.shipped_actual.get(w, 0.0)
            kind = "actual"
        else:
            orders = state.orders_for(w)
            target = min(orders, fill_pct * f)
            remaining = max(usable - cum, 0.0)
            if remaining + EPS < target:
                shipped = remaining
                if runout is None:
                    runout = (w - 1) + (remaining / target if target > 0 else 0.0)
            else:
                shipped = target
            kind = "scenario"
        cum += shipped
        rows.append(
            {
                "week": w,
                "type": kind,
                "forecast": f,
                "orders": orders,
                "shipped": shipped,
                "unfilled": max(orders - shipped, 0.0),
                "cum_shipped": cum,
                "supply_left": usable - cum,
            }
        )
    weekly = pd.DataFrame(rows)

    covers = runout is None
    weeks_short = 0.0 if covers else max(n - runout, 0.0)
    if covers:
        uncovered = 0.0
    else:
        after = weekly[weekly.week >= math.floor(runout + EPS) + 1]
        uncovered = (after.forecast - after.shipped).clip(lower=0).sum()
    leftover = max(usable - cum, 0.0) if covers else 0.0
    end_of_product = n if covers else runout
    empty_weeks = max((state.next_supply_week - 1) - end_of_product, 0.0)

    ordered_total = weekly.orders.sum()
    shipped_total = weekly.shipped.sum()

    book_end = state.order_book_end
    if book_end < n:
        left_after_book = usable - weekly.loc[weekly.week <= book_end, "shipped"].sum()
        plan_rest = sum(state.forecast[w] for w in range(book_end + 1, n + 1))
        needed_pct = max(left_after_book, 0.0) / plan_rest if plan_rest > 0 else None
        needed_units = max(left_after_book, 0.0) / (n - book_end)
    else:
        needed_pct = needed_units = None

    return ScenarioResult(
        fill_pct=fill_pct,
        weekly=weekly,
        runout_week=runout,
        covers_season=covers,
        weeks_short=weeks_short,
        plan_units_uncovered=uncovered,
        leftover_units=leftover,
        empty_weeks_before_next_supply=empty_weeks,
        unfilled_units=ordered_total - shipped_total,
        season_fill_rate=shipped_total / ordered_total if ordered_total > 0 else 1.0,
        book_end_week=book_end,
        needed_pct_after_book=needed_pct,
        needed_units_after_book=needed_units,
    )


def max_order_ratio(state: SeasonState) -> float:
    """Highest orders/forecast ratio in the remaining weeks: filling above this changes nothing."""
    ratios = [
        state.orders_for(w) / state.forecast[w]
        for w in range(state.current_week + 1, state.season_weeks + 1)
        if state.forecast[w] > 0
    ]
    return max(ratios, default=1.0)


def safe_fill_pct(state: SeasonState, floor: float = 0.5, step: float = 0.001) -> float:
    """Highest fill % that still keeps product on the shelf through the last planned week.

    Returns max_order_ratio if even filling every order is safe. Rounded down to `step`
    so the answer is always on the safe side.
    """
    hi = max(max_order_ratio(state), 1.0)
    if run_scenario(state, hi).covers_season:
        return hi
    lo = floor
    if not run_scenario(state, lo).covers_season:
        return lo
    # covers_season is monotonic in fill_pct: binary search for the boundary
    while hi - lo > step / 4:
        mid = (lo + hi) / 2
        if run_scenario(state, mid).covers_season:
            lo = mid
        else:
            hi = mid
    # snap to the step grid, staying on the safe side
    cand = round(lo / step) * step
    if run_scenario(state, cand).covers_season:
        return round(cand, 6)
    return round(math.floor(lo / step + EPS) * step, 6)


def compare_fills(state: SeasonState, fills: list[float]) -> pd.DataFrame:
    """One summary row per fill %, for the side-by-side table."""
    out = []
    for fp in fills:
        r = run_scenario(state, fp)
        out.append(
            {
                "fill_pct": fp,
                "runout_week": r.runout_week,
                "stockout_week": r.stockout_week,
                "covers_season": r.covers_season,
                "weeks_short": r.weeks_short,
                "plan_units_uncovered": r.plan_units_uncovered,
                "leftover_units": r.leftover_units,
                "empty_weeks_before_next_supply": r.empty_weeks_before_next_supply,
                "season_fill_rate": r.season_fill_rate,
                "needed_pct_after_book": r.needed_pct_after_book,
            }
        )
    return pd.DataFrame(out)
