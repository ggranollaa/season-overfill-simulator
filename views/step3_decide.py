"""Step 3: Decide. Who gets the product, test what-ifs, and record the decision for S&OP."""
import pandas as pd
import streamlit as st

from overfill import ai
from overfill.decisions import log_decision, read_log
from overfill.ui import (ai_context, buyer_priorities, compute, current_rules, next_step, scenario_tool, sidebar,
                         step_header, warehouse)

wh = warehouse()
sku, fill, _ = sidebar(wh)

step_header(3, "Decide",
            f"At {fill:.1%} fill, who gets the product when there isn't enough for every order, and what are we "
            "committing to?")

# ---- buyer priorities
st.subheader("1. Set buyer priorities")
st.caption("Minimum fill rates for key accounts are honored first. Then one rule splits the rest: fair share, "
           "maximize OTIF (complete as many orders as possible), or a ranked order.")
buyer_priorities(wh)
rules = current_rules()
v = compute(wh, sku, fill, rules)

st.subheader("2. See what each buyer gets")
o = v.outlook
st.dataframe(pd.DataFrame({
    "Buyer": o.retailer, "Channel": o.channel,
    "Ordered (season)": o.ordered.round(0).astype(int),
    "Fill rate, rest of season": [f"{x:.1%}" for x in o.fill_rate_rest],
    "OTIF, rest of season": [f"{x:.0%}" for x in o.otif_rest],
    "Fill rate, full season": [f"{x:.1%}" for x in o.fill_rate],
    "OTIF, full season": [f"{x:.0%}" for x in o.otif],
    "OTIF fine rate": [f"{v.fine_rates.get(x, 0):.0%}" for x in o.retailer],
}), hide_index=True, use_container_width=True)
c = st.columns(3)
c[0].metric("OTIF fines (rest of season)", f"${v.dollars['otif_fines']/1000:,.0f}k")
c[1].metric("Total dollars at risk", f"${v.dollars['total_at_risk']/1e6:,.2f}M")
c[2].metric("Highest safe fill", f"{v.safe:.1%}")
if v.min_needed is not None:
    if v.min_needed > v.safe + 1e-9:
        st.error(f"Conflict: your buyer minimums need at least **{v.min_needed:.1%}** of forecast in the busiest week, "
                 f"but the highest safe fill is **{v.safe:.1%}**. Lower a minimum, or accept running short in the "
                 "July 4th sale.")
    else:
        st.success(f"Your buyer minimums need at least {v.min_needed:.1%} of forecast in the busiest week, which fits "
                   f"within the safe {v.safe:.1%}.")

# ---- what-if chat
st.subheader("3. Ask a what-if question")
st.caption("Claude answers from the model's numbers: it calls the scenario math for anything new and never does "
           "the arithmetic itself. Try: \"What if we fill 110% instead?\" · \"Does the shed have the same problem?\"")
chat = st.session_state.setdefault("chat", [])
# Inside a container, st.chat_input stays in this section instead of pinning to the bottom of the page.
with st.container(border=True, key="whatif"):
    history = st.container()
    with history:
        for m in chat:
            st.chat_message(m["role"]).markdown(m["content"])
    q = st.chat_input("Ask about this scenario")
    if q:
        with history:
            st.chat_message("user").markdown(q)
            if not ai.ai_available():
                ans, note = "", "The chat needs a Claude API key. Everything else works without one."
            else:
                with st.spinner("Thinking..."):
                    ans, note = ai.chat_answer(q, chat, ai_context(v), scenario_tool(wh, rules))
            chat.append({"role": "user", "content": q})
            if ans:
                chat.append({"role": "assistant", "content": ans})
                st.chat_message("assistant").markdown(ans)
            else:
                st.info(note)

# ---- decision log
st.subheader("4. Record the decision for S&OP")
st.caption(f"Saves: {v.sku}, {fill:.1%} fill, {rules.describe()}, the outcome, the assumptions, and who decided "
           "and approved it.")
with st.form("decision"):
    c1, c2 = st.columns(2)
    decided = c1.text_input("Decided by", placeholder="Demand planner")
    approved = c2.text_input("Approved by", placeholder="S&OP lead")
    notes = st.text_area("Notes", placeholder="Why this fill %, what marketing and sales agreed to...", height=80)
    if st.form_submit_button("Save to decision log", type="primary"):
        log_decision(wh, v, decided, approved, notes)
        st.toast("Saved to the decision log.")
log = read_log(wh)
if not log.empty:
    st.dataframe(log, hide_index=True, use_container_width=True)
    st.download_button("Download decision log (CSV)", log.to_csv(index=False), "sop_decision_log.csv", "text/csv")
next_step("views/step4_explain.py", "Step 4 · Explain to stakeholders  →", "the one-page story for marketing and sales.")
