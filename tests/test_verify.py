from overfill.verify import check_text, summary

CTX = {"fill_pct": 107.2, "runs_out_week_of": "May 10", "leftover_units": 9417, "orders_vs_plan_pct": 18.6,
       "dollars": 807792, "weeks": 2.2}


def test_all_numbers_match():
    text = ("Orders for the 150-gallon deck box are running 19% above plan. Filling up to 107% keeps product "
            "through the July 4th promo, with about 9,417 units left, versus a run out the week of May 10. "
            "About $808k is at risk.")
    ok, msg = summary(check_text(text, CTX))
    assert ok, msg


def test_made_up_number_is_flagged():
    text = "Filling up to 112% runs out the week of May 24."
    claims = check_text(text, CTX)
    bad = {c.text for c in claims if not c.ok}
    assert "112%" in bad
    assert any("May 24" in b for b in bad)
    assert summary(claims)[0] is False
