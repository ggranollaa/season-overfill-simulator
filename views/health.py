"""Forecast Health: every SKU's accuracy, service and trend flag in one place."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from overfill import connectors
from overfill.ui import BLUE, ORANGE, compute, current_rules, fmt_week, setup_page, sidebar, warehouse

setup_page("Forecast Health")
wh = warehouse()
sku, fill, rules = sidebar(wh)

st.title("Forecast health and trend flags")
st.caption(f"All SKUs, season to date (actuals through {fmt_week(wh.current_week)}). "
           "Flags compare orders with what shoppers actually buy at the register (POS).")

rows = []
for s in connectors.get_skus(wh).itertuples():
    v = compute(wh, s.sku, 1.0, current_rules())
    m, t = v.measures, v.trend
    rows.append({
        "SKU": s.sku, "Product": s.description,
        "Flag": t["flag"], "Orders vs plan": t["order_bias"], "POS vs plan": t["pos_bias"],
        "Safe fill": v.safe, "Recommended fill": v.rec,
        "MAPE": m["mape"], "WAPE": m["wape"], "Bias": m["bias"],
        "Fill rate": m["fill_rate"], "OTIF": m["otif"], "Weeks of supply": m["weeks_of_supply"],
        "Sell-through": m["sell_through"], "What to do": t["recommendation"],
    })
df = pd.DataFrame(rows)
icons = {"Real demand trend": "🟢", "Retailer stocking up": "🟠", "Demand below plan": "🔵", "On track": "⚪"}
show = df.copy()
show["Flag"] = [f"{icons.get(f, '')} {f}" for f in df.Flag]
for col in ["Orders vs plan", "POS vs plan", "Bias"]:
    show[col] = [f"{x:+.1%}" for x in df[col]]
for col in ["Safe fill", "Recommended fill", "MAPE", "WAPE", "Fill rate"]:
    show[col] = [f"{x:.1%}" for x in df[col]]
show["OTIF"] = [f"{x:.0%}" for x in df.OTIF]
show["Sell-through"] = [f"{x:.0%}" for x in df["Sell-through"]]
show["Weeks of supply"] = df["Weeks of supply"].round(1)
st.dataframe(show, hide_index=True, use_container_width=True)

st.subheader("Orders vs shoppers: is the demand real?")
fig = go.Figure()
fig.add_bar(x=df.Product, y=df["Orders vs plan"] * 100, name="Orders vs plan", marker_color=ORANGE,
            hovertemplate="%{x}<br>Orders %{y:+.1f}% vs plan<extra></extra>")
fig.add_bar(x=df.Product, y=df["POS vs plan"] * 100, name="Consumer sales (POS) vs plan", marker_color=BLUE,
            hovertemplate="%{x}<br>POS %{y:+.1f}% vs plan<extra></extra>")
fig.add_hline(y=0, line=dict(color="#999", width=1))
fig.update_layout(barmode="group", height=340, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                  yaxis_title="% vs plan", legend=dict(orientation="h", y=-0.2), bargap=0.3, bargroupgap=0.08)
fig.update_yaxes(gridcolor="#eeeeee", ticksuffix="%")
st.plotly_chart(fig, use_container_width=True)
st.markdown(
    "**How to read it:** when both bars are up (the 150-gallon deck box), shoppers are buying more, so overfilling "
    "is worth it up to the safe fill %. When only orders are up (the storage shed), the retailer is building store "
    "inventory. Overfilling just moves our stock onto their shelves, so the call is to hold at 100%, even though "
    "supply could cover more."
)
with st.expander("Flag rules"):
    st.markdown(
        "- **Real demand trend:** orders 8%+ above plan and POS 5%+ above plan\n"
        "- **Retailer stocking up:** orders 8%+ above plan, POS less than 3% above plan\n"
        "- **Demand below plan:** orders and POS both 8% / 5%+ below plan\n"
        "- Orders look-back: last 3 weeks of actuals plus the next booked weeks. POS: last 3 weeks of actuals."
    )
