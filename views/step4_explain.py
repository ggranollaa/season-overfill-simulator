"""Step 4: Explain to stakeholders. One picture and three sentences for marketing and sales."""
import streamlit as st

from overfill import ai, charts, config
from overfill.ui import next_step, ai_context, compute, sidebar, step_header, warehouse, week_of
from overfill.verify import check_text, summary

wh = warehouse()
sku, fill, rules = sidebar(wh)
v = compute(wh, sku, fill, rules)
r = v.r
ctx = ai_context(v)

step_header(4, "Explain to stakeholders",
            "What do marketing and sales need to know, in plain English?")

july4_ok = r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK
c = st.columns(3)
if july4_ok:
    c[0].markdown(f"### 🟢 July 4th sale covered\nAt **{fill:.0%}** fill, we have product through the "
                  f"week of {week_of(config.JULY4_PROMO_WEEK)}.")
else:
    c[0].markdown(f"### 🔴 Short for the July 4th sale\nAt **{fill:.0%}** fill, we run out the week of "
                  f"**{week_of(r.stockout_week)}**.")
c[1].markdown(f"### Recommended: {v.rec:.0%}\n{v.trend['flag']}: "
              + ("shoppers are buying more, so fill as much as we safely can." if v.trend["flag"] == "Real demand trend"
                 else "hold the line on fill."))
c[2].markdown(f"### Fall product: week of {week_of(config.NEXT_SUPPLY_WEEK)}\nNext season can't start any "
              "earlier than that.")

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
