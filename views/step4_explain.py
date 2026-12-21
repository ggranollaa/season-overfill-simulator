"""Step 4: Explain to stakeholders. One picture and three sentences for marketing and sales."""
import streamlit as st

from overfill import ai, charts, config
from overfill.ui import next_step, ai_context, compute, sidebar, step_header, warehouse, week_of
from overfill.scenario import max_order_ratio
from overfill.verify import check_text, summary

wh = warehouse()
sku, fill, rules = sidebar(wh)
v = compute(wh, sku, fill, rules)
r = v.r
ctx = ai_context(v)

step_header(4, "Explain to stakeholders",
            "What do marketing and sales need to know, in plain English?")

top = max_order_ratio(v.b.state)
c = st.columns(3)
if r.covers_season:
    c[0].markdown(f"### 🟢 Covered through July 4th\nAt **{fill:.0%}** fill, {v.spec.description} lasts the "
                  f"season with about **{r.leftover_units:,.0f} units** left over.")
elif r.stockout_week == config.JULY4_PROMO_WEEK and r.runout_week % 1 >= 0.5:
    c[0].markdown(f"### 🟠 Short late in July 4th week\nAt **{fill:.0%}** fill, {v.spec.description} runs out "
                  f"during the sale, about **{r.plan_units_uncovered:,.0f} planned units** uncovered.")
else:
    c[0].markdown(f"### 🔴 Short for the July 4th sale\nAt **{fill:.0%}** fill, {v.spec.description} runs out "
                  f"the week of **{week_of(r.stockout_week)}**, about **{r.plan_units_uncovered:,.0f} planned "
                  "units** uncovered.")
why = {
    "Real demand trend": "shoppers are buying more, so fill as much as we safely can.",
    "Retailer stocking up": "orders are up but shoppers aren't buying more, so hold the line on fill.",
    "Demand below plan": "orders and shopper sales are below plan, so don't overfill and watch for extra stock.",
}.get(v.trend["flag"], "orders are close to plan, so there's nothing to overfill.")
c[1].markdown(f"### Recommended: {v.rec:.0%}\n**{v.trend['flag']}:** {why}")
c[2].markdown(f"### Fall product: week of {week_of(config.NEXT_SUPPLY_WEEK)}\nNext season can't start any "
              "earlier than that.")
if fill > top + 1e-9:
    st.info(f"Orders for {v.spec.description} peak at **{top:.0%}** of forecast, so any fill above that ships "
            f"the same as {top:.0%}. Changing the fill % won't move this page for this SKU.")

st.subheader(f"{v.spec.description}: what we planned to sell vs what we can supply")
st.plotly_chart(charts.overall(r, fill), use_container_width=True)

st.subheader("The brief")
with st.spinner("Writing the brief..."):
    text, note = ai.stakeholder_brief(ctx)
st.markdown(f"> {text}")
ok, msg = summary(check_text(text, ctx))
if ok:
    st.success(f"✓ {msg}")
else:
    st.error(f"⚠ {msg}. Don't forward this until it's fixed.")
st.caption(note or f"Written by Claude ({config.AI_MODEL}) from the model's numbers, then checked number by number.")
st.download_button("Download brief (.txt)", text, f"{v.sku}_brief.txt", "text/plain")
next_step("views/notes.py", "Notes and next steps  →", "the Power BI export, how Claude is used safely, and what's next.")
