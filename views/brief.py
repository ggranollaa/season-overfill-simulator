"""Stakeholder Brief: the plain-English view for marketing and sales, plus the S&OP decision log."""
import datetime as dt
import json

import plotly.graph_objects as go
import streamlit as st

from overfill import ai, config
from overfill.decisions import log_decision, read_log
from overfill.ui import (BLUE, GRAY, GREEN, RED, ai_context, compute, fmt_week, scenario_tool, setup_page, sidebar,
                         warehouse, week_of)
from overfill.verify import check_text, summary

setup_page("Stakeholder Brief")
wh = warehouse()
sku, fill, rules = sidebar(wh)
v = compute(wh, sku, fill, rules)
r = v.r
ctx = ai_context(v)

st.title("Stakeholder brief")
st.caption(f"For marketing and sales · {v.spec.description} · fill {fill:.1%} · {rules.describe()}")

# ---- the brief
with st.spinner("Writing the brief..."):
    text, note = ai.stakeholder_brief(ctx)
st.markdown(f"> {text}")
ok, msg = summary(check_text(text, ctx))
if ok:
    st.success(f"✓ {msg}", icon=None)
else:
    st.error(f"⚠ {msg}. Don't forward this until it's fixed.")
if note:
    st.caption(note)
else:
    st.caption(f"Written by Claude ({config.AI_MODEL}) from the numbers below. Every number and date was checked "
               "against the model's own results.")

with st.expander("What we sent to Claude (data care)"):
    st.markdown(
        "Only SKU-level totals and percentages computed in Python. **No order lines, order numbers, DC names or "
        "retailer volumes leave the app.** Claude writes the words; Python owns the numbers."
    )
    st.code(json.dumps(ctx, indent=2, default=str), language="json")

# ---- one simple picture
left, right = st.columns([3, 2])
with left:
    st.subheader("How long the product lasts")
    wk = r.weekly
    fig = go.Figure()
    fig.add_scatter(x=wk.week, y=wk.supply_left.clip(lower=0), mode="lines", line=dict(color=BLUE, width=2),
                    fill="tozeroy", fillcolor="rgba(37,125,224,0.12)", name="Units left",
                    hovertemplate="W%{x}<br>%{y:,.0f} units left<extra></extra>")
    july4_ok = r.covers_season or (r.runout_week or 0) >= config.JULY4_PROMO_WEEK
    fig.add_vrect(x0=config.JULY4_PROMO_WEEK - 0.5, x1=config.JULY4_PROMO_WEEK + 0.5, fillcolor=GREEN if july4_ok else RED,
                  opacity=0.1, line_width=0, annotation_text="July 4th promo", annotation_position="top left")
    fig.add_vline(x=config.SEASON_WEEKS + 0.5, line=dict(color=GRAY, dash="dot"))
    fig.add_annotation(x=config.SEASON_WEEKS + 0.5, y=0.08, yref="paper", text=f"Season ends · fall supply arrives "
                       f"week of {week_of(config.NEXT_SUPPLY_WEEK)}", showarrow=False, xanchor="right",
                       font=dict(color=GRAY))
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", showlegend=False,
                      yaxis_title="Units left", xaxis=dict(tickmode="array", tickvals=list(range(1, 17)),
                                                           ticktext=[f"W{w}" for w in range(1, 17)]))
    fig.update_yaxes(gridcolor="#eeeeee", rangemode="tozero")
    st.plotly_chart(fig, use_container_width=True)
with right:
    st.subheader("In one line")
    if july4_ok:
        st.markdown(f"🟢 At **{fill:.0%}** fill, product lasts through the **July 4th promo**.")
    else:
        st.markdown(f"🔴 At **{fill:.0%}** fill, we run out the **week of {week_of(r.stockout_week)}**, before the "
                    f"July 4th promo.")
    st.markdown(f"Recommended: **{v.rec:.1%}** fill ({v.trend['flag'].lower()}).")
    st.markdown(f"Fall product arrives the **week of {week_of(config.NEXT_SUPPLY_WEEK)}**, so next season can't "
                "start earlier than that.")

# ---- S&OP decision log
st.subheader("Log this decision for S&OP")
with st.form("decision"):
    c1, c2 = st.columns(2)
    decided = c1.text_input("Decided by", placeholder="Demand planner")
    approved = c2.text_input("Approved by", placeholder="S&OP lead")
    notes = st.text_area("Notes", placeholder="Why this fill %, what marketing agreed to...", height=80)
    if st.form_submit_button("Save to decision log", type="primary"):
        log_decision(wh, v, decided, approved, notes)
        st.toast("Saved to the decision log.")
log = read_log(wh)
if not log.empty:
    st.dataframe(log, hide_index=True, use_container_width=True)
    st.download_button("Download decision log (CSV)", log.to_csv(index=False), "sop_decision_log.csv", "text/csv")

# ---- chat
st.subheader("Ask a what-if question")
st.caption("Examples: \"What if we fill 110% instead?\" · \"Does the shed have the same problem?\" · "
           "\"Why not just fill every order?\"")
chat = st.session_state.setdefault("chat", [])
for m in chat:
    st.chat_message(m["role"]).markdown(m["content"])
if q := st.chat_input("Ask about this scenario"):
    st.chat_message("user").markdown(q)
    if not ai.ai_available():
        ans, note = "", "The chat needs a Claude API key. Everything else on this page works without one."
    else:
        with st.spinner("Thinking..."):
            ans, note = ai.chat_answer(q, chat, ctx, scenario_tool(wh, rules))
    chat.append({"role": "user", "content": q})
    if ans:
        chat.append({"role": "assistant", "content": ans})
        st.chat_message("assistant").markdown(ans)
    else:
        st.info(note)
