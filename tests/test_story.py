"""The demo storyline depends on these numbers. If the data generator changes, these tell you."""
import pytest

from overfill import config
from overfill.data.warehouse import Warehouse
from overfill.measures import classify_trend
from overfill.scenario import run_scenario, safe_fill_pct
from overfill.state import build_state
from overfill.insights import trend_for


@pytest.fixture(scope="module")
def wh(tmp_path_factory):
    return Warehouse.create(tmp_path_factory.mktemp("wh") / "demo.db")


def test_demo_opens_at_end_of_week_2(wh):
    assert wh.current_week == config.DEMO_START_WEEK == 2


def test_hero_week3_orders_about_118pct(wh):
    s = build_state(wh, "EG-DB150").state
    assert s.open_orders[3] / s.forecast[3] == pytest.approx(1.18, abs=0.01)


def test_hero_safe_fill_about_107(wh):
    assert safe_fill_pct(build_state(wh, "EG-DB150").state) == pytest.approx(1.07, abs=0.005)


def test_hero_july4_spike_is_in_plan_and_orders(wh):
    s = build_state(wh, "EG-DB150").state
    assert s.forecast[16] > 1.8 * s.forecast[14]  # promo week spikes back to Memorial Day levels
    assert 15 in s.open_orders and 16 in s.open_orders  # July 4th orders are booked early


def test_hero_fill_118_runs_out_at_start_of_july4_week(wh):
    r = run_scenario(build_state(wh, "EG-DB150").state, 1.18)
    assert r.stockout_week == config.JULY4_PROMO_WEEK
    assert r.runout_week < 15.35  # gone in the first days of the promo week
    assert r.plan_units_uncovered > 10_000


def test_hero_fill_110_falls_short_in_july4_week(wh):
    r = run_scenario(build_state(wh, "EG-DB150").state, 1.10)
    assert r.stockout_week == config.JULY4_PROMO_WEEK
    assert 0 < r.plan_units_uncovered < 5_000


def test_safe_fill_has_lowest_dollars_at_risk(wh):
    from overfill.allocation import AllocationRules
    from overfill.finance import compare_dollars
    from overfill.data import generator as g

    b = build_state(wh, "EG-DB150")
    safe = safe_fill_pct(b.state)
    spec = g.SKU_BY_ID["EG-DB150"]
    fines = {r[0]: r[4] for r in g.RETAILERS}
    df = compare_dollars(b, [1.0, 1.05, safe, 1.10, 1.18], AllocationRules("max_otif"), spec.unit_price, spec.unit_cost, fines)
    assert df.loc[df.total_at_risk.idxmin(), "fill_pct"] == pytest.approx(safe)


def test_flags(wh):
    assert trend_for(build_state(wh, "EG-DB150"))["flag"] == "Real demand trend"
    assert trend_for(build_state(wh, "EG-SH64"))["flag"] == "Retailer stocking up"
    assert trend_for(build_state(wh, "EG-BN2"))["flag"] == "Demand below plan"
    assert trend_for(build_state(wh, "EG-DB70"))["flag"] == "On track"


def test_inventory_reconciles(wh):
    """DC on-hand = units received so far - units shipped so far."""
    b = build_state(wh, "EG-DB150")
    received = b.inbound[(b.inbound.season == config.SEASON) & (b.inbound.arrival_week <= wh.current_week)].qty.sum()
    shipped = b.orders.qty_shipped.fillna(0).sum()
    assert b.inventory.set_index("week").at[wh.current_week, "dc_on_hand"] == received - shipped


def test_pull_week_ships_at_chosen_fill(tmp_path):
    w = Warehouse.create(tmp_path / "pull.db")
    b = build_state(w, "EG-DB150")
    expected = min(b.state.open_orders[3], 1.05 * b.state.forecast[3])
    from overfill.allocation import AllocationRules

    w.advance_week({"EG-DB150": (1.05, AllocationRules())})
    b2 = build_state(w, "EG-DB150")
    assert b2.state.current_week == 3
    assert b2.state.shipped_actual[3] == pytest.approx(expected, abs=15)  # rounding to whole units per line
