import pytest

from overfill.allocation import AllocationRules, Line, allocate_week, min_fill_required, summarize_lines


def lines():
    return [Line("X1", "X", 50), Line("X2", "X", 30), Line("Y1", "Y", 20)]  # X ordered 80, Y 20


def shipped(ls):
    return {ln.line_id: round(ln.shipped, 6) for ln in ls}


def test_enough_supply_fills_everything():
    assert shipped(allocate_week(lines(), 150, AllocationRules())) == {"X1": 50, "X2": 30, "Y1": 20}


def test_fair_share_same_rate_for_all():
    # 60 of 100 ordered -> everyone at 60%
    assert shipped(allocate_week(lines(), 60, AllocationRules("fair_share"))) == {"X1": 30, "X2": 18, "Y1": 12}


def test_fair_share_with_key_account_minimum():
    # X must get 90% of 80 = 72; Y gets the other 3 of 20 (15%)
    ls = allocate_week(lines(), 75, AllocationRules("fair_share", minimums={"X": 0.9}))
    s = summarize_lines(ls).set_index("retailer")
    assert s.at["X", "shipped"] == pytest.approx(72)
    assert s.at["Y", "shipped"] == pytest.approx(3)


def test_fair_share_minimum_below_common_rate_is_not_a_cap():
    # common rate 80% is already above X's 50% minimum -> plain fair share
    ls = allocate_week(lines(), 80, AllocationRules("fair_share", minimums={"X": 0.5}))
    s = summarize_lines(ls).set_index("retailer")
    assert s.fill_rate.tolist() == pytest.approx([0.8, 0.8])


def test_max_otif_completes_smallest_lines_first():
    # 60 available: Y1 (20) and X2 (30) shipped in full, X1 gets the last 10
    ls = allocate_week(lines(), 60, AllocationRules("max_otif"))
    assert shipped(ls) == {"X1": 10, "X2": 30, "Y1": 20}
    s = summarize_lines(ls)
    assert s.otif_lines.sum() == 2


def test_max_otif_with_minimum_for_big_account():
    # X needs 75% of 80 = 60 first (greedy within X: X2 30 in full, X1 30), then 10 left for Y
    ls = allocate_week(lines(), 70, AllocationRules("max_otif", minimums={"X": 0.75}))
    assert shipped(ls) == {"X1": 30, "X2": 30, "Y1": 10}


def test_priority_rank():
    ls = allocate_week(lines(), 50, AllocationRules("priority", rank=["Y", "X"]))
    s = summarize_lines(ls).set_index("retailer")
    assert s.at["Y", "shipped"] == pytest.approx(20)
    assert s.at["X", "shipped"] == pytest.approx(30)


def test_min_fill_required():
    # X ordered 80 vs forecast 70; keeping X at 98% needs 78.4 units = 112% of forecast
    rules = AllocationRules(minimums={"X": 0.98})
    assert min_fill_required({4: lines()}, {4: 70}, rules) == pytest.approx(0.98 * 80 / 70)
    assert min_fill_required({4: lines()}, {4: 70}, AllocationRules()) is None
