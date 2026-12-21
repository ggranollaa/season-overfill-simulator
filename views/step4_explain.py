"""Step 4: Explain to stakeholders. One picture and three sentences for marketing and sales."""
import streamlit as st

from overfill import ai, charts, config, theme
from overfill.ui import next_step, tile, ai_context, compute, sidebar, step_header, warehouse, week_of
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
name = v.spec.description
if r.covers_season:
    tile(c[0], "good", "Covered", "Lasts through the July 4th sale",
         f"At **{fill:.0%}** fill, {name} lasts the season with about **{r.leftover_units:,.0f} units** left over.")
elif r.stockout_week == config.JULY4_PROMO_WEEK and r.runout_week % 1 >= 0.5:
    tile(c[0], "risk", "At risk", "Short late in the July 4th week",
         f"At **{fill:.0%}** fill, {name} runs out during the sale: about "
         f"**{r.plan_units_uncovered:,.0f} planned units** with no product.")
else:
    tile(c[0], "risk", "At risk", f"Runs out the week of {week_of(r.stockout_week)}",
         f"At **{fill:.0%}** fill, {name} misses the July 4th sale: about "
         f"**{r.plan_units_uncovered:,.0f} planned units** with no product.")
why = {
    "Real demand trend": "shoppers are buying more, so fill as much as we safely can.",
    "Retailer stocking up": "orders are up but shoppers aren't buying more, so hold the line on fill.",
    "Demand below plan": "orders and shopper sales are below plan, so don't overfill and watch for extra stock.",
}.get(v.trend["flag"], "orders are close to plan, so there's nothing to overfill.")
tile(c[1], theme.FLAG_STATUS.get(v.trend["flag"], "neutral"), v.trend["flag"], f"Recommended fill: {v.rec:.0%}",
     why[0].upper() + why[1:])
tile(c[2], "neutral", "Fixed date", f"Fall product lands the week of {week_of(config.NEXT_SUPPLY_WEEK)}",
     "Next season can't start any earlier than that, so a gap before it means empty shelves.")
st.write("")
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
    st.success(msg, icon=":material/verified:")
else:
    st.error(f"{msg}. Don't forward this until it's fixed.", icon=":material/error:")
st.caption(note or f"Written by Claude ({config.AI_MODEL}) from the model's numbers, then checked number by number.")
st.download_button("Download brief (.txt)", text, f"{v.sku}_brief.txt", "text/plain")
next_step("views/notes.py", "Notes and next steps  →", "the Power BI export, how Claude is used safely, and what's next.")
