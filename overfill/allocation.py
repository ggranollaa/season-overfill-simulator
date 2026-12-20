"""Who gets the product when there isn't enough for every order: buyer priorities.

A week's available units (from the scenario) are split across retailers' order
lines using one of three rules, after any minimum fill rates are honoured:

* fair_share  - every retailer ends at the same fill rate (raised for any
                retailer with a minimum).
* max_otif    - complete as many order lines in full as possible (smallest
                lines first). This maximises OTIF %, usually at the expense of
                the biggest account.
* priority    - fill retailers completely in a ranked order; anyone not
                ranked shares what is left fairly.

OTIF here = share of order lines shipped on time AND in full. In the
simulation every allocated unit ships in the requested week, so a line is OTIF
when it is shipped in full.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

EPS = 1e-6
Mode = Literal["fair_share", "max_otif", "priority"]


@dataclass
class AllocationRules:
    mode: Mode = "fair_share"
    minimums: dict[str, float] = field(default_factory=dict)  # retailer -> minimum fill rate 0-1
    rank: list[str] = field(default_factory=list)  # for mode="priority"

    def describe(self) -> str:
        names = {
            "fair_share": "Fair share (same fill rate for every buyer)",
            "max_otif": "Maximize OTIF (complete as many order lines as possible)",
            "priority": "Priority order (" + " > ".join(self.rank) + ")" if self.rank else "Priority order",
        }
        parts = [names[self.mode]]
        for r, m in self.minimums.items():
            parts.append(f"{r} kept at {m:.0%}+ fill")
        return "; ".join(parts)


@dataclass
class Line:
    line_id: str
    retailer: str
    qty: float
    shipped: float = 0.0

    @property
    def open(self) -> float:
        return max(self.qty - self.shipped, 0.0)


def _spread(lines: list[Line], units: float, greedy: bool) -> float:
    """Give `units` to `lines`: proportionally, or greedily completing smallest lines first.

    Returns units not used (when lines are fully filled).
    """
    lines = [ln for ln in lines if ln.open > EPS]
    if not lines or units <= EPS:
        return units
    if greedy:
        for ln in sorted(lines, key=lambda x: (x.open, x.qty, x.line_id)):
            give = min(ln.open, units)
            ln.shipped += give
            units -= give
            if units <= EPS:
                break
        return max(units, 0.0)
    total_open = sum(ln.open for ln in lines)
    if units >= total_open:
        for ln in lines:
            ln.shipped = ln.qty
        return units - total_open
    share = units / total_open
    for ln in lines:
        ln.shipped += ln.open * share
    return 0.0


def _fair_share_level(ordered: dict[str, float], minimums: dict[str, float], available: float) -> float:
    """Common fill rate f such that sum(orders_r * max(min_r, f)) == available."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        need = sum(q * max(minimums.get(r, 0.0), mid) for r, q in ordered.items())
        if need > available:
            hi = mid
        else:
            lo = mid
    return lo


def allocate_week(lines: list[Line], available: float, rules: AllocationRules) -> list[Line]:
    """Split `available` units across one week's order lines. Mutates and returns the lines."""
    total = sum(ln.qty for ln in lines)
    if available + EPS >= total:
        for ln in lines:
            ln.shipped = ln.qty
        return lines

    by_r: dict[str, list[Line]] = {}
    for ln in lines:
        by_r.setdefault(ln.retailer, []).append(ln)
    ordered = {r: sum(ln.qty for ln in ls) for r, ls in by_r.items()}
    mins = {r: min(max(m, 0.0), 1.0) for r, m in rules.minimums.items() if r in ordered}

    if rules.mode == "fair_share":
        # if minimums alone exceed supply, scale them down proportionally
        need_min = sum(ordered[r] * m for r, m in mins.items())
        if need_min > available and need_min > 0:
            scale = available / need_min
            for r, m in mins.items():
                _spread(by_r[r], ordered[r] * m * scale, greedy=False)
            return lines
        level = _fair_share_level(ordered, mins, available)
        for r, ls in by_r.items():
            _spread(ls, ordered[r] * max(mins.get(r, 0.0), level), greedy=False)
        return lines

    greedy = rules.mode == "max_otif"
    left = available
    # Stage 1: minimums (scaled down if they can't all be met)
    need_min = sum(ordered[r] * m for r, m in mins.items())
    scale = min(1.0, left / need_min) if need_min > 0 else 1.0
    for r, m in mins.items():
        give = ordered[r] * m * scale
        left -= give - _spread(by_r[r], give, greedy=greedy)
    if left <= EPS:
        return lines

    # Stage 2: the rule
    if rules.mode == "max_otif":
        _spread(lines, left, greedy=True)
    else:  # priority
        ranked = [r for r in rules.rank if r in by_r]
        for r in ranked:
            left = _spread(by_r[r], left, greedy=False)
            if left <= EPS:
                return lines
        rest = [ln for r, ls in by_r.items() if r not in ranked for ln in ls]
        _spread(rest, left, greedy=False)
    return lines


def min_fill_required(
    lines_by_week: dict[int, list[Line]], forecast: dict[int, float], rules: AllocationRules
) -> float | None:
    """Lowest fill % (x forecast) that lets every week meet the minimum fill rates.

    None when the rules set no minimums.
    """
    if not rules.minimums:
        return None
    worst = 0.0
    for w, lines in lines_by_week.items():
        need = 0.0
        for r, m in rules.minimums.items():
            need += m * sum(ln.qty for ln in lines if ln.retailer == r)
        if forecast.get(w, 0) > 0:
            worst = max(worst, need / forecast[w])
    return worst


def summarize_lines(lines: list[Line]) -> pd.DataFrame:
    """Per-retailer ordered, shipped, fill rate and OTIF %."""
    rows = [
        {
            "retailer": ln.retailer,
            "ordered": ln.qty,
            "shipped": ln.shipped,
            "lines": 1,
            "otif_lines": 1 if ln.shipped + EPS >= ln.qty else 0,
        }
        for ln in lines
    ]
    if not rows:
        return pd.DataFrame(columns=["retailer", "ordered", "shipped", "fill_rate", "lines", "otif_lines", "otif"])
    df = pd.DataFrame(rows).groupby("retailer", as_index=False).sum()
    df["fill_rate"] = df.shipped / df.ordered
    df["otif"] = df.otif_lines / df.lines
    return df
