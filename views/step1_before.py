"""Step 1: Before you decide. Is the extra demand real, and how good has the forecast been?"""
import pandas as pd
import streamlit as st

from overfill import charts, connectors
from overfill.ui import next_step, compute, current_rules, fmt_week, sidebar, step_header, warehouse

wh = warehouse()
sku, fill, rules = sidebar(wh, show_fill=False)
v = compute(wh, sku, fill, rules)

step_header(1, "Before you decide",
            "Orders are above forecast. Is that real demand we should chase, or something that will fade?")

# ---- the answer first
ICONS = {"Real demand trend": "🟢", "Retailer stocking up": "🟠", "Demand below plan": "🔵", "On track": "⚪"}
t = v.trend
st.subheader(f"{ICONS.get(t['flag'], '')} {v.spec.description}: {t['flag']}")
c = st.columns(3)
c[0].metric("Orders vs plan", f"{t['order_bias']:+.1%}", help="Last 3 weeks of orders plus the next booked weeks.")
c[1].metric("Shoppers (POS) vs plan", f"{t['pos_bias']:+.1%}",
            help="What consumers bought at the register, last 3 weeks.")
c[2].metric("Highest fill worth considering", f"{v.rec:.1%}",
            help="The highest safe fill % if demand is real; 100% (or less) if it isn't.")
st.markdown(f"**What to do:** {t['recommendation']}")

# ---- order inflation
p = v.promo
if p.get("promo_weeks"):
    st.subheader("Order inflation: how much of the surge is a promo?")
    st.plotly_chart(charts.promo_split(p), use_container_width=True)
    st.markdown(
        f"From {fmt_week(p['promo_weeks'][0])} to {fmt_week(p['promo_end_week'])}, orders run "
        f"**{p['orders_vs_plan']:+.1%}** vs forecast. About **{p['baseline_vs_plan']:+.1%} is baseline demand** "
        f"(the trend we'd expect to keep) and **{p['lift_vs_plan']:.1%} is promo lift**, {p['driver_share']:.0%} of it "
        f"from {p['driver']}. The lift ends with the promo; the baseline is backed by shoppers buying "
        f"{t['pos_bias']:+.1%} at the register."
    )
    st.caption("Baseline = forecast x each buyer's order rate before the surge. Lift = orders above that. "
               "The July 4th sale is in the plan already, so it isn't counted as unplanned lift.")
else:
    st.info("No promo surge on this SKU's order book.")

# ---- all SKUs
st.subheader("Orders vs shoppers, every SKU")
rows = []
for s in connectors.get_skus(wh).itertuples():
    sv = compute(wh, s.sku, 1.0, current_rules())
    m, tr = sv.measures, sv.trend
    rows.append({"SKU": s.sku, "Product": s.description, "Flag": tr["flag"],
                 "Orders vs plan": tr["order_bias"], "POS vs plan": tr["pos_bias"], "Safe fill": sv.safe,
                 "Recommended fill": sv.rec, "MAPE": m["mape"], "WAPE": m["wape"], "Bias": m["bias"],
                 "Fill rate": m["fill_rate"], "OTIF": m["otif"], "Weeks of supply": m["weeks_of_supply"],
                 "Sell-through": m["sell_through"], "What to do": tr["recommendation"]})
df = pd.DataFrame(rows)
st.plotly_chart(charts.orders_vs_pos(df), use_container_width=True)
st.markdown(
    "**How to read it:** both bars up (the 150-gallon deck box) means shoppers really are buying more, so "
    "overfilling is worth it. Only the orange bar up (the storage shed) means the retailer is filling its stores. "
    "Overfilling just moves our stock onto their shelves, so hold at 100% even if supply could cover more."
)

st.subheader("Forecast health")
st.caption("Season to date. Accuracy is measured against orders, not shipments, because shipments are capped by "
           "our own fill decision.")
st.dataframe(pd.DataFrame({
    "SKU": df.SKU, "Product": df.Product,
    "Flag": [f"{ICONS.get(f, '')} {f}" for f in df.Flag],
    "MAPE": [f"{x:.1%}" for x in df.MAPE], "WAPE": [f"{x:.1%}" for x in df.WAPE],
    "Bias": [f"{x:+.1%}" for x in df.Bias], "Fill rate": [f"{x:.1%}" for x in df["Fill rate"]],
    "OTIF": [f"{x:.0%}" for x in df.OTIF], "Recommended fill": [f"{x:.1%}" for x in df["Recommended fill"]],
}), hide_index=True, use_container_width=True)
with st.expander("All measures and flag rules"):
    full = df.copy()
    for col in ["Orders vs plan", "POS vs plan", "Bias"]:
        full[col] = [f"{x:+.1%}" for x in df[col]]
    for col in ["Safe fill", "Recommended fill", "MAPE", "WAPE", "Fill rate", "OTIF", "Sell-through"]:
        full[col] = [f"{x:.1%}" for x in df[col]]
    full["Weeks of supply"] = df["Weeks of supply"].round(1)
    st.dataframe(full, hide_index=True, use_container_width=True)
    st.markdown(
        "- **MAPE:** average of |orders - forecast| / orders, by week. **WAPE:** total |orders - forecast| / "
        "total orders.\n"
        "- **Bias:** (orders - forecast) / forecast. Positive = demand above forecast.\n"
        "- **Real demand trend:** orders 8%+ and POS 5%+ above plan. **Retailer stocking up:** orders 8%+ above "
        "plan, POS under 3%. **Demand below plan:** orders 8%+ and POS 5%+ below plan."
    )
next_step("views/step2_planner.py", "Step 2 · Scenario planner  →", "see what each fill % does to the season.")
