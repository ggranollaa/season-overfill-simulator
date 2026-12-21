"""Season calendar and business constants for the fictional Evergrove Outdoor demo.

Everything here is made up. Change a constant here and the whole app follows.
"""
from __future__ import annotations

import datetime as dt

COMPANY = "Evergrove Outdoor"  # fictional brand
SEASON = "SS27"  # Spring/Summer 2027
NEXT_SEASON = "FW27"

SEASON_START = dt.date(2027, 3, 15)  # Monday of week 1
SEASON_WEEKS = 16  # planned season length: week 1 (Mar 15) .. week 16 (Jun 28 - Jul 4)
NEXT_SUPPLY_WEEK = 18  # fall (FW27) supply lands at the DC in week 18
JULY4_PROMO_WEEK = 16  # marketing's July 4th promo runs in the last planned week
MEMORIAL_DAY_WEEK = 12

# The "spring order book": retailers have placed orders through Memorial Day.
# Beyond the order book we assume orders = forecast (the plan holds).
ORDER_BOOK_END_WEEK = MEMORIAL_DAY_WEEK
MIN_ORDER_HORIZON = 4  # retailers always have at least 4 weeks of open orders
# July 4th promo: retailers book these orders up front, so they are on the order book from the start.
JULY4_ORDER_WEEKS = (15, 16)  # promo load-in week + promo week

DEMO_START_WEEK = 2  # the app opens at the end of week 2, as week 3 orders arrive

# Trend flag thresholds (see CLAUDE.md, "Trend flags")
FLAG_ORDER_BIAS = 0.08  # orders 8%+ above forecast
FLAG_POS_REAL = 0.05  # consumer (POS) sales 5%+ above plan -> real demand
FLAG_POS_FLAT = 0.03  # POS within +3% of plan while orders are up -> stocking up
FLAG_WEEKS = 3  # look-back window for flags

# Claude model for in-app features (brief, chat, priorities). See CLAUDE.md, "Model choice".
AI_MODEL = "claude-haiku-5-5"
AI_CALLS_PER_SESSION = 20
AI_CALLS_PER_DAY = 400


def week_start(week: int) -> dt.date:
    return SEASON_START + dt.timedelta(weeks=week - 1)


def week_label(week: int) -> str:
    """'W04 (Apr 5)'."""
    d = week_start(week)
    return f"W{week:02d} ({d.strftime('%b')} {d.day})"


def week_range(week: int) -> str:
    """'Apr 5 - Apr 11'."""
    s = week_start(week)
    e = s + dt.timedelta(days=6)
    return f"{s.strftime('%b')} {s.day} - {e.strftime('%b')} {e.day}"
