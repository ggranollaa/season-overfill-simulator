"""Scenario Planner: the analyst view."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from overfill import config
from overfill.ui import (BLUE, BLUE_LIGHT, GRAY, GREEN, ORANGE, RED, compute, fmt_week, setup_page,
                         sidebar, warehouse, week_of)

setup_page("Scenario Planner")
wh = warehouse()
sku, fill, rules = sidebar(wh)
v = compute(wh, sku, fill, rules)
r, s = v.r, v.b.state
k = s.current_week

st.title("Season Overfill Simulator")
st.caption(
    f"{config.COMPANY} (fictional) · Spring/Summer 2027 · {v.spec.sku} {v.spec.description} · "
    f"actuals through {fmt_week(k)}"
)

# ---- the situation, in one line
if v.promo.get("promo_weeks") and k < v.promo["promo_end_week"]:
    p = v.promo
    st.info(
        f"**Orders are running {p['orders_vs_plan']:+.1%} vs forecast** from {fmt_week(p['promo_weeks'][0])} through "
        f"{fmt_week(p['promo_end_week'])}. About **{p['baseline_vs_plan']:+.0%} is baseline demand** and "
        f"**{p['lift_vs_plan']:.0%} is promo lift** from {p['driver']}. "
        f"Trend check: **{v.trend['flag']}** ({v.trend['recommendation']})"
    )
else:
    st.info(f"Trend check: **{v.trend['flag']}**. {v.trend['recommendation']}")

# ---- headline numbers
c = st.columns(5)
c[0].metric("Highest safe fill", f"{v.safe:.1%}",
            help="The most we can fill and still have product through the last planned week (July 4th promo).")
if r.covers_season:
    c[1].metric("Supply lasts", "Full season", f"{r.leftover_units:,.0f} units left", delta_color="off")
else:
    c[1].metric("Runs out", fmt_week(r.stockout_week), f"{r.weeks_short:.1f} planned weeks short", delta_color="inverse")
july4_ok = r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK
c[2].metric("July 4th promo", "Covered" if july4_ok else "At risk",
            f"week of {week_of(config.JULY4_PROMO_WEEK)}", delta_color="off")
if r.needed_pct_after_book is not None:
    c[3].metric(f"Ship after wk {r.book_end_week} (% of plan)", f"{r.needed_pct_after_book:.0%}",
                f"{r.needed_units_after_book:,.0f} units/wk", delta_color="off",
                help="(a) What we'd need to ship each week after the order book to make supply last exactly "
                     "through week 16. Over 100% means spare stock; under 100% means rationing.")
c[4].metric("Dollars at risk", f"${v.dollars['total_at_risk']/1e6:,.2f}M",
            help="Lost margin on unfilled orders + OTIF fines + leftover stock cost + July 4th promo spend at risk "
                 "(rest of season).")

if fill > v.safe + 1e-9:
    st.warning(
        f"At {fill:.1%} fill, the {v.spec.description.lower()} runs out the week of {week_of(r.stockout_week)}. "
        f"Fall supply doesn't land until the week of {week_of(config.NEXT_SUPPLY_WEEK)}, so the shelf is empty for "
        f"{r.empty_weeks_before_next_supply:.1f} weeks and marketing can't start next season early."
    )
if v.trend["flag"] == "Retailer stocking up" and fill > 1.0 + 1e-9:
    st.warning("Orders are up but shoppers aren't buying more. Overfilling here just moves our stock into "
               "retailer stores. Consider holding at 100%.")

# ---- weekly chart
wk = r.weekly.copy()
wk["label"] = [config.week_label(w) for w in wk.week]
fig = go.Figure()
act = wk[wk.type == "actual"]
fut = wk[wk.type == "scenario"]
fig.add_bar(x=act.week, y=act.shipped, name="Shipped (actual)", marker_color=BLUE,
            customdata=act.label, hovertemplate="%{customdata}<br>Shipped %{y:,.0f}<extra></extra>")
fig.add_bar(x=fut.week, y=fut.shipped, name=f"Shipped at {fill:.1%} fill (scenario)", marker_color=BLUE_LIGHT,
            customdata=fut.label, hovertemplate="%{customdata}<br>Ship %{y:,.0f}<extra></extra>")
fig.add_scatter(x=wk.week, y=wk.orders, name="Orders (actual + open order book)", mode="lines+markers",
                line=dict(color=ORANGE, width=2), marker=dict(size=8),
                customdata=wk.label, hovertemplate="%{customdata}<br>Orders %{y:,.0f}<extra></extra>")
fig.add_scatter(x=wk.week, y=wk.forecast, name="Forecast (plan)", mode="lines",
                line=dict(color=GRAY, width=2, dash="dash"),
                customdata=wk.label, hovertemplate="%{customdata}<br>Forecast %{y:,.0f}<extra></extra>")
fig.add_vline(x=k + 0.5, line=dict(color=GRAY, width=1, dash="dot"))
fig.add_annotation(x=k + 0.5, y=1.04, yref="paper", text="today", showarrow=False, font=dict(color=GRAY))
fig.add_vrect(x0=config.JULY4_PROMO_WEEK - 0.5, x1=config.JULY4_PROMO_WEEK + 0.5, fillcolor=GREEN if july4_ok else RED,
              opacity=0.08, line_width=0, annotation_text="July 4th promo", annotation_position="top left")
if r.stockout_week:
    fig.add_vline(x=r.runout_week + 0.5, line=dict(color=RED, width=2))
    fig.add_annotation(x=r.runout_week + 0.5, y=0.95, yref="paper", text=f"runs out", showarrow=False,
                       font=dict(color=RED), xanchor="right")
fig.update_layout(height=380, barmode="overlay", bargap=0.25, margin=dict(l=10, r=10, t=30, b=10),
                  legend=dict(orientation="h", y=-0.18), yaxis_title="Units per week", plot_bgcolor="white",
                  xaxis=dict(tickmode="array", tickvals=wk.week, ticktext=[f"W{w}" for w in wk.week]),
                  hovermode="x unified")
fig.update_yaxes(gridcolor="#eeeeee")
st.subheader("Weekly plan vs orders vs shipments")
st.plotly_chart(fig, use_container_width=True)

# ---- fill options side by side
st.subheader("Compare fill options")
cmp = v.compare.copy()
july = []
for row in cmp.itertuples():
    july.append("Covered" if (row.covers_season or (row.runout_week or 0) >= config.JULY4_PROMO_WEEK) else "Missed")
table = pd.DataFrame({
    "Fill %": [f"{x:.1%}" + (" (safe)" if abs(x - v.safe) < 1e-6 else "") + (" ← selected" if abs(x - fill) < 1e-6 else "")
               for x in cmp.fill_pct],
    "Runs out": [fmt_week(w) if pd.notna(w) else "Lasts the season" for w in cmp.stockout_week],
    "July 4th promo": july,
    "Empty weeks before fall supply": cmp.empty_weeks_before_next_supply.round(1),
    "Ship after order book (% of plan)": [f"{x:.0%}" if pd.notna(x) else "-" for x in cmp.needed_pct_after_book],
    "Season fill rate": [f"{x:.1%}" for x in cmp.season_fill_rate],
    "Lost margin": [f"${x/1000:,.0f}k" for x in cmp.lost_margin],
    "OTIF fines": [f"${x/1000:,.0f}k" for x in cmp.otif_fines],
    "Leftover cost": [f"${x/1000:,.0f}k" for x in cmp.leftover_cost],
    "July 4th spend at risk": [f"${x/1000:,.0f}k" for x in cmp.july4_promo_at_risk],
    "Total at risk": [f"${x/1000:,.0f}k" for x in cmp.total_at_risk],
})
st.dataframe(table, hide_index=True, use_container_width=True)
best = cmp.loc[cmp.total_at_risk.idxmin()]
st.caption(
    f"Lowest total dollars at risk: {best.fill_pct:.1%} fill. Prices, costs and fine rates are fictional. "
    "Lost sales assume an unfilled order is gone, not delayed."
)

# ---- buyers
st.subheader("Who gets the product: buyer priorities")
st.caption(f"Rule in use: **{rules.describe()}**. Change it in the sidebar.")
o = v.outlook
bt = pd.DataFrame({
    "Buyer": o.retailer,
    "Channel": o.channel,
    "Ordered (season)": o.ordered.round(0).astype(int),
    "Fill rate, rest of season": [f"{x:.1%}" for x in o.fill_rate_rest],
    "OTIF, rest of season": [f"{x:.0%}" for x in o.otif_rest],
    "Fill rate, full season": [f"{x:.1%}" for x in o.fill_rate],
    "OTIF, full season": [f"{x:.0%}" for x in o.otif],
    "OTIF fine rate": [f"{v.fine_rates.get(x, 0):.0%}" for x in o.retailer],
})
st.dataframe(bt, hide_index=True, use_container_width=True)
if v.min_needed is not None:
    if v.min_needed > v.safe + 1e-9:
        st.error(
            f"Conflict: your buyer minimums need at least **{v.min_needed:.1%}** fill in the busiest week, but the "
            f"highest safe fill is **{v.safe:.1%}**. Either lower a minimum or accept running out before the July 4th promo."
        )
    else:
        st.success(f"Your buyer minimums need at least {v.min_needed:.1%} of forecast in the busiest week, which fits "
                   f"within the safe {v.safe:.1%}. The table shows what every other buyer gets.")

# ---- promo lift
p = v.promo
if p.get("promo_weeks"):
    st.subheader("Is the surge going to last? Baseline vs promo lift")
    pw = p["weekly"]
    f2 = go.Figure()
    f2.add_bar(x=pw.week, y=pw.baseline, name="Baseline demand", marker_color=BLUE,
               hovertemplate="W%{x}<br>Baseline %{y:,.0f}<extra></extra>")
    f2.add_bar(x=pw.week, y=pw.lift, name=f"Promo lift ({p['driver']})", marker_color=ORANGE,
               hovertemplate="W%{x}<br>Promo lift %{y:,.0f}<extra></extra>")
    f2.add_scatter(x=pw.week, y=pw.forecast, name="Forecast", mode="lines", line=dict(color=GRAY, width=2, dash="dash"),
                   hovertemplate="W%{x}<br>Forecast %{y:,.0f}<extra></extra>")
    f2.update_layout(barmode="stack", height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                     legend=dict(orientation="h", y=-0.25), yaxis_title="Units ordered", hovermode="x unified",
                     xaxis=dict(tickmode="array", tickvals=pw.week, ticktext=[f"W{w}" for w in pw.week]))
    f2.update_yaxes(gridcolor="#eeeeee")
    st.plotly_chart(f2, use_container_width=True)
    st.caption(
        f"Baseline = forecast x each buyer's order rate before the surge. {p['driver_share']:.0%} of the lift comes from "
        f"{p['driver']}, and it ends after {fmt_week(p['promo_end_week'])}. The baseline part "
        f"({p['baseline_vs_plan']:+.1%} vs plan) matches consumer sales running {v.trend['pos_bias']:+.1%} at the register."
    )

# ---- season-to-date measures
st.subheader("Season-to-date measures")
m = v.measures
mc = st.columns(7)
mc[0].metric("MAPE", f"{m['mape']:.1%}", help="Average of |orders - forecast| / orders, by week.")
mc[1].metric("WAPE", f"{m['wape']:.1%}", help="Total |orders - forecast| / total orders. Weights big weeks more.")
mc[2].metric("Bias", f"{m['bias']:+.1%}", help="(Orders - forecast) / forecast. Positive = demand above forecast.")
mc[3].metric("Fill rate", f"{m['fill_rate']:.1%}", help="Units shipped / units ordered.")
mc[4].metric("OTIF", f"{m['otif']:.0%}", help="Order lines delivered on time and in full / all lines.")
mc[5].metric("Weeks of supply", f"{m['weeks_of_supply']:.1f}",
             help="Future weeks of forecast covered by DC stock plus this season's remaining POs.")
mc[6].metric("Sell-through", f"{m['sell_through']:.0%}",
             help="Consumer POS units / units the retailer had available (opening store stock + our shipments).")
st.caption("Forecast accuracy is measured against orders, not shipments, because shipments are capped by our own fill decision.")

with st.expander("Weekly detail"):
    d = wk[["label", "type", "forecast", "orders", "shipped", "unfilled", "supply_left"]].copy()
    d.columns = ["Week", "Type", "Forecast", "Orders", "Shipped", "Unfilled", "Supply left"]
    st.dataframe(d.round(0), hide_index=True, use_container_width=True)
