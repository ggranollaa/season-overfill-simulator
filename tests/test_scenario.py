"""Hand-calculated checks for the scenario math. Each number below was worked out on paper first."""
import pytest

from overfill.scenario import SeasonState, compare_fills, run_scenario, safe_fill_pct

FLAT = {w: 10_000.0 for w in range(1, 11)}  # 10 weeks x 10,000 = 100,000 planned


def flat_state(**kw):
    base = dict(forecast=FLAT, season_supply=100_000, current_week=0, season_weeks=10, next_supply_week=11)
    base.update(kw)
    return SeasonState(**base)


def test_nola_example_week1_sells_20k():
    """Plan 100,000 over 10 weeks. Week 1 ships 20,000. Supply runs out after week 9."""
    s = flat_state(current_week=1, shipped_actual={1: 20_000}, ordered_actual={1: 20_000})
    r = run_scenario(s, 1.0)
    assert r.runout_week == pytest.approx(9.0)
    assert r.stockout_week == 10
    assert not r.covers_season
    assert r.weeks_short == pytest.approx(1.0)
    assert r.plan_units_uncovered == pytest.approx(10_000)
    # (a) to still last 10 weeks: 80,000 left / 9 weeks = 8,889 a week (88.9% of plan)
    assert r.needed_units_after_book == pytest.approx(80_000 / 9)
    assert r.needed_pct_after_book == pytest.approx(80_000 / 90_000)
    # (c) next season lands week 11, product gone after week 9 -> 1 empty week (week 10)
    assert r.empty_weeks_before_next_supply == pytest.approx(1.0)


def promo_state(supply=100_000):
    """Orders run 120% of forecast (12,000/wk) for weeks 1-3; plan holds after."""
    return flat_state(season_supply=supply, open_orders={1: 12_000, 2: 12_000, 3: 12_000})


def test_fill_105_pct():
    """Ship 10,500 x 3 = 31,500. 68,500 left for 7 weeks of 10,000 -> runs out 85% into week 10."""
    r = run_scenario(promo_state(), 1.05)
    assert r.weekly.shipped.iloc[:3].tolist() == pytest.approx([10_500] * 3)
    assert r.book_end_week == 3
    assert r.needed_units_after_book == pytest.approx(68_500 / 7)  # 9,786 a week
    assert r.needed_pct_after_book == pytest.approx(68_500 / 70_000)  # 97.9% of plan
    assert r.runout_week == pytest.approx(9.85)
    assert r.stockout_week == 10
    assert r.plan_units_uncovered == pytest.approx(1_500)
    assert r.unfilled_units == pytest.approx(3 * 1_500 + 1_500)


def test_fill_100_pct_exactly_lasts():
    r = run_scenario(promo_state(), 1.0)
    assert r.covers_season
    assert r.runout_week is None
    assert r.leftover_units == pytest.approx(0)
    assert r.empty_weeks_before_next_supply == pytest.approx(0)  # weeks 1-10 covered, supply lands week 11
    assert r.season_fill_rate == pytest.approx(100_000 / 106_000)


def test_underfill_applies_to_every_week():
    """Fill % is a cap on EVERY remaining week, not only the promo weeks (business rule in CLAUDE.md).

    At 95% we ship 9,500 a week for 10 weeks = 95,000, leaving 5,000.
    """
    r = run_scenario(promo_state(), 0.95)
    assert r.covers_season
    assert r.weekly.shipped.tolist() == pytest.approx([9_500] * 10)
    assert r.leftover_units == pytest.approx(5_000)


def test_fill_never_ships_more_than_ordered():
    r = run_scenario(promo_state(supply=200_000), 1.50)
    assert r.weekly.shipped.iloc[:3].tolist() == pytest.approx([12_000] * 3)


def test_safe_fill_pct():
    """103,000 supply: 3,000 spare over 30,000 of promo-week forecast -> safe fill is exactly 110%."""
    assert safe_fill_pct(promo_state(supply=103_000)) == pytest.approx(1.10)
    assert run_scenario(promo_state(supply=103_000), 1.10).covers_season
    assert not run_scenario(promo_state(supply=103_000), 1.101).covers_season


def test_safe_fill_when_every_order_can_ship():
    assert safe_fill_pct(promo_state(supply=200_000)) == pytest.approx(1.20)


def test_safe_fill_below_100_when_supply_short():
    """97,000 supply vs 100,000 plan: ship 97% of forecast every week to last all 10 weeks."""
    assert safe_fill_pct(promo_state(supply=97_000)) == pytest.approx(0.97)


def test_compare_fills_is_monotonic():
    df = compare_fills(promo_state(supply=103_000), [1.0, 1.05, 1.10, 1.15, 1.20])
    assert df.covers_season.tolist() == [True, True, True, False, False]
    runouts = df.runout_week.dropna().tolist()
    assert runouts == sorted(runouts, reverse=True)


def test_order_book_end_is_the_unbroken_run():
    """Orders booked far out (a July 4th promo) still count, but the 'needed rate' starts after the regular book."""
    s = flat_state(open_orders={1: 12_000, 2: 12_000, 3: 12_000, 9: 11_000, 10: 11_000})
    assert s.order_book_end == 3
    r = run_scenario(s, 1.0)
    assert r.book_end_week == 3
    assert r.weekly.orders.iloc[8] == pytest.approx(11_000)  # week 9 uses the booked promo orders
