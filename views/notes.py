"""Notes and next steps: Power BI export, how Claude is used, precautions, what's next."""
import json

import streamlit as st

from overfill import ai, config
from overfill.export import MODEL_README, build_tables, to_zip
from overfill.ui import ai_context, compute, sidebar, step_header, warehouse

wh = warehouse()
sku, fill, rules = sidebar(wh, show_fill=False)

step_header(None, "Notes and next steps",
            "How this fits into reporting, how the AI is used safely, and what to watch out for.")

tab_pbi, tab_ai, tab_caution, tab_next = st.tabs(
    ["Power BI export", "How Claude is used", "Assumptions and precautions", "Next steps"])

with tab_pbi:
    st.warning("**Not yet tested in Power BI.** Built on a Mac without Windows access, so the files are checked as "
               "CSV only. The layout is a standard star schema that should load with Get Data > Folder.")
    st.markdown("Planners explore scenarios here. Stakeholders who just need the answer would see the same scenarios "
                "in the S&OP Power BI report they already use, refreshed from this export.")
    with st.spinner("Building tables for every SKU and fill option..."):
        tables = build_tables(wh)
    st.download_button("Download all tables (.zip)", to_zip(tables), "evergrove_overfill_powerbi.zip",
                       "application/zip", type="primary")
    st.markdown(
        "- **Dimensions:** `dim_sku`, `dim_retailer`, `dim_week`, `dim_scenario` (one row per SKU x fill option)\n"
        "- **Facts:** `fact_scenario_weekly`, `fact_scenario_summary` (runout, July 4th coverage, dollars at risk), "
        "`fact_buyer_outlook`, `fact_measures`, `fact_decision_log`"
    )
    for name, df in tables.items():
        with st.expander(f"{name} · {len(df):,} rows"):
            st.dataframe(df.head(50), hide_index=True, use_container_width=True)
    with st.expander("README inside the zip (relationships, DAX measures, report pages)"):
        st.markdown(MODEL_README)

with tab_ai:
    status = (f"Claude is connected, {ai.calls_left()} AI calls left this session." if ai.ai_available()
              else "no Claude API key is set, so AI text uses built-in templates.")
    st.markdown(f"""
**Python does every calculation. Claude explains the results.**

| Where | What Claude does | Guardrail |
|---|---|---|
| Step 3 · buyer priorities | Turns plain English into rules | Validated schema; rules shown back for you to confirm before they apply |
| Step 3 · what-if chat | Answers questions | Calls the scenario math as a tool for any new number; never calculates |
| Step 4 · brief | Writes three plain-English sentences | Every number and date is checked against the model, with a verified badge or a warning |

**Model choice:** Claude Code with a strong model (Claude Opus) built the tool. The app uses **Claude Haiku 5.5**
(`{config.AI_MODEL}`) at low effort: short summaries and simple extraction over numbers that are already
computed, so a fast, low-cost model fits.

**Spending guard:** cached answers, {config.AI_CALLS_PER_SESSION} AI calls per browser session,
{config.AI_CALLS_PER_DAY} a day for the whole app, small response limits, and a spend cap on the API key.
With no key, everything still works and uses written templates instead.

**Right now:** {status}

**Data care:** only SKU-level totals and percentages go to Claude. No order lines, order numbers, DC names or
retailer volumes. This is exactly what's sent for the current scenario:
""")
    st.code(json.dumps(ai_context(compute(wh, sku, fill, rules)), indent=2, default=str), language="json")

with tab_caution:
    st.markdown("""
**Assumptions built into the math**
- Fill % caps every remaining week at fill x forecast, never more than was ordered.
- Beyond the regular order book, orders = forecast. The July 4th promo orders are booked early.
- In-season purchase orders arrive before they're needed (no PO timing check yet).
- An unfilled order is lost, not delayed. In reality some would come back later, so lost sales are an upper bound.
- Trend flags use 3 weeks of data. Early in a season that's thin, so treat the flag as a prompt to look, not a verdict.

**Precautions**
- All data is fictional. Before real use, validate the connectors against SAP and retailer data for a past season,
  and check the tool's runout weeks against what actually happened.
- AI text is checked automatically, but a planner should still read the brief before sending it.
- Dollars at risk depend on the price, cost and fine assumptions. Finance should own those inputs.
""")

with tab_next:
    st.markdown("""
- **Product transitions:** offer the new-model deck box as a substitute to cover a gap.
- **Live connectors:** SAP IBP for the plan and orders, retailer portals or EDI 852 for POS, with a scheduled weekly refresh.
- **PO timing check:** flag weeks where shipments would get ahead of inbound purchase orders.
- **Power BI report** on top of the export, once tested on Windows.
- **Backtest:** run the tool on last season's data to measure how early it would have flagged the problem.
""")
