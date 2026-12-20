import math

import pandas as pd
import pytest

from overfill import measures as m


def test_mape_wape_bias_hand_calc():
    actual, forecast = [100, 120, 80], [110, 100, 100]
    # MAPE = (10/100 + 20/120 + 20/80) / 3 = (0.1 + 0.1667 + 0.25) / 3
    assert m.mape(actual, forecast) == pytest.approx((0.1 + 20 / 120 + 0.25) / 3)
    # WAPE = (10 + 20 + 20) / 300
    assert m.wape(actual, forecast) == pytest.approx(50 / 300)
    # Bias = (300 - 310) / 310 -> demand 3.2% under forecast
    assert m.bias(actual, forecast) == pytest.approx(-10 / 310)


def test_mape_skips_zero_actuals():
    assert m.mape([0, 100], [10, 90]) == pytest.approx(0.1)
    assert math.isnan(m.mape([0], [5]))


def test_otif():
    lines = pd.DataFrame(
        {
            "qty_ordered": [100, 100, 100, 100],
            "qty_shipped": [100, 100, 90, 100],
            "requested_week": [5, 5, 5, 5],
            "ship_week": [5, 6, 5, 4],  # on time, late, short, early
        }
    )
    assert m.otif(lines) == pytest.approx(0.5)


def test_weeks_of_supply_and_sell_through():
    assert m.weeks_of_supply(25, [10, 10, 10]) == pytest.approx(2.5)
    assert m.weeks_of_supply(40, [10, 10]) == pytest.approx(2.0)
    assert m.sell_through([80, 70], [100, 100]) == pytest.approx(0.75)
    assert m.fill_rate([90, 100], [100, 100]) == pytest.approx(0.95)


@pytest.mark.parametrize(
    "order_bias,pos_bias,flag",
    [
        (0.15, 0.10, "Real demand trend"),
        (0.15, 0.00, "Retailer stocking up"),
        (-0.12, -0.10, "Demand below plan"),
        (0.04, 0.05, "On track"),
    ],
)
def test_trend_flags(order_bias, pos_bias, flag):
    assert m.classify_trend(order_bias, pos_bias)[0] == flag
