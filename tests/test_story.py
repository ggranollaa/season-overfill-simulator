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


def test_hero_fill_118_runs_out_in_week_14(wh):
    r = run_scenario(build_state(wh, "EG-DB150").state, 1.18)
    assert r.stockout_week == 14
    assert not r.covers_season


def test_hero_fill_110_misses_july4_week(wh):
    r = run_scenario(build_state(wh, "EG-DB150").state, 1.10)
    assert r.stockout_week == config.JULY4_PROMO_WEEK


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
