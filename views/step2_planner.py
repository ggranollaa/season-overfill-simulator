"""Step 2: Scenario planner. The data page: what each fill % does to the season."""
import pandas as pd
import streamlit as st

from overfill import charts, config
from overfill.ui import next_step, compute, fmt_week, sidebar, step_header, warehouse, week_of

wh = warehouse()
sku, fill, rules = sidebar(wh)
v = compute(wh, sku, fill, rules)
r, s = v.r, v.b.state
k = s.current_week

step_header(2, "Scenario planner",
            f"If we fill up to {fill:.1%} of forecast, does the {v.spec.description.lower()} last through the "
            "July 4th sale? Move the fill % in the sidebar.")

july4_ok = r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK
c = st.columns(5)
c[0].metric("Highest safe fill", f"{v.safe:.1%}",
            help="The most we can fill and still have product through the last planned week (July 4th sale).")
if r.covers_season:
    c[1].metric("Supply lasts", "Full season", f"{r.leftover_units:,.0f} units left", delta_color="off", delta_arrow="off")
else:
    c[1].metric("Out of stock", f"Week {r.stockout_week}", f"{r.plan_units_uncovered:,.0f} units short",
                delta_color="inverse", delta_arrow="off")
c[2].metric("July 4th sale", "Covered" if july4_ok else "At risk", f"week of {week_of(config.JULY4_PROMO_WEEK)}",
            delta_color="off", delta_arrow="off")
if r.needed_pct_after_book is not None:
    c[3].metric("Needed rate", f"{r.needed_pct_after_book:.0%}",
                f"{r.needed_units_after_book:,.0f} units/wk", delta_color="off", delta_arrow="off",
                help=f"What we'd need to ship each week after week {r.book_end_week} (the end of the regular order book) to make supply last exactly "
                     "through week 16. Over 100% means spare stock; under 100% means rationing.")
c[4].metric("Dollars at risk", f"${v.dollars['total_at_risk']/1e6:,.2f}M",
            help="Rest of season: lost margin + OTIF fines + leftover stock cost + July 4th promo spend at risk.")

if not july4_ok:
    st.warning(
        f"At {fill:.1%} fill we run out the week of {week_of(r.stockout_week)}, during the July 4th sale, "
        f"with {r.plan_units_uncovered:,.0f} planned units uncovered. Fall supply doesn't land until the week of "
        f"{week_of(config.NEXT_SUPPLY_WEEK)}, so next season can't start early to fill the gap."
    )
if v.trend["flag"] == "Retailer stocking up" and fill > 1.0 + 1e-9:
    st.warning("Orders are up but shoppers aren't buying more (see Step 1). Consider holding at 100%.")

st.subheader("Weekly plan vs orders vs shipments")
st.plotly_chart(charts.weekly_detail(r, fill, k), use_container_width=True)

st.subheader("Compare fill options")
cmp = v.compare
st.dataframe(pd.DataFrame({
    "Fill %": [f"{x:.1%}" + (" (safe)" if abs(x - v.safe) < 1e-6 else "")
               + (" ← selected" if abs(x - fill) < 1e-6 else "") for x in cmp.fill_pct],
    "Out of stock": [fmt_week(w) if pd.notna(w) else "Lasts the season" for w in cmp.stockout_week],
    "July 4th sale": ["Covered" if (row.covers_season or (row.runout_week or 0) >= config.JULY4_PROMO_WEEK)
                      else "Short" for row in cmp.itertuples()],
    "Planned units short": cmp.plan_units_uncovered.round(0).astype(int),
    "Season fill rate": [f"{x:.1%}" for x in cmp.season_fill_rate],
    "Total $ at risk": [f"${x/1000:,.0f}k" for x in cmp.total_at_risk],
}), hide_index=True, use_container_width=True)
best = cmp.loc[cmp.total_at_risk.idxmin()]
st.caption(f"Lowest dollars at risk: {best.fill_pct:.1%} fill. All prices, costs and fines are fictional.")
with st.expander("Dollar breakdown and more columns"):
    st.dataframe(pd.DataFrame({
        "Fill %": [f"{x:.1%}" for x in cmp.fill_pct],
        "Lost sales": [f"${x/1000:,.0f}k" for x in cmp.lost_sales],
        "Lost margin": [f"${x/1000:,.0f}k" for x in cmp.lost_margin],
        "OTIF fines": [f"${x/1000:,.0f}k" for x in cmp.otif_fines],
        "Leftover cost": [f"${x/1000:,.0f}k" for x in cmp.leftover_cost],
        "July 4th spend at risk": [f"${x/1000:,.0f}k" for x in cmp.july4_promo_at_risk],
        "Empty weeks before fall supply": cmp.empty_weeks_before_next_supply.round(1),
        "Ship after order book (% of plan)": [f"{x:.0%}" if pd.notna(x) else "-" for x in cmp.needed_pct_after_book],
    }), hide_index=True, use_container_width=True)
    st.caption("Lost margin assumes an unfilled order is gone, not delayed. Leftover cost = units left x cost x 30%. "
               "July 4th spend = committed co-op and feature spend, at risk if supply runs out before the promo week.")

st.subheader(f"{v.spec.sku} season-to-date measures")
m = v.measures
with st.container(key="measures"):
    mc = st.columns(7)
    mc[0].metric("MAPE", f"{m['mape']:.1%}", help="Average of |orders - forecast| / orders, by week.")
    mc[1].metric("WAPE", f"{m['wape']:.1%}", help="Total |orders - forecast| / total orders.")
    mc[2].metric("Bias", f"{m['bias']:+.1%}", help="(Orders - forecast) / forecast. Positive = demand above forecast.")
    mc[3].metric("Fill rate", f"{m['fill_rate']:.1%}", help="Units shipped / units ordered.")
    mc[4].metric("OTIF", f"{m['otif']:.0%}", help="Order lines delivered on time and in full / all lines.")
    mc[5].metric("Weeks of supply", f"{m['weeks_of_supply']:.1f}",
                 help="Future weeks of forecast covered by DC stock plus this season's remaining POs.")
    mc[6].metric("Sell-through", f"{m['sell_through']:.0%}",
                 help="Shopper (POS) units / units the retailer had available (opening stock + our shipments).")

with st.expander("Weekly detail"):
    wk = r.weekly
    st.dataframe(pd.DataFrame({
        "Week": [config.week_label(w) for w in wk.week], "Type": wk.type, "Forecast": wk.forecast.round(0),
        "Orders": wk.orders.round(0), "Shipped": wk.shipped.round(0), "Unfilled": wk.unfilled.round(0),
        "Supply left": wk.supply_left.round(0),
    }), hide_index=True, use_container_width=True)
next_step("views/step3_decide.py", "Step 3 · Decide  →", "choose who gets the product and record the decision.")
