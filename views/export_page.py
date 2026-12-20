"""Power BI-ready export of every scenario, measure and flag."""
import streamlit as st

from overfill.export import MODEL_README, build_tables, to_zip
from overfill.ui import setup_page, sidebar, warehouse

setup_page("Power BI Export")
wh = warehouse()
sidebar(wh)

st.title("Power BI-ready export")
st.warning("**Not yet tested in Power BI.** I built this on a Mac without Windows access, so the files are checked "
           "as CSV only. The layout is a standard star schema, so they should load with Get Data > Folder.")
st.markdown(
    "Planners use the simulator to explore scenarios. Stakeholders who just need the answer would see the same "
    "scenarios in the S&OP Power BI report they already use, refreshed from this export."
)

with st.spinner("Building tables for every SKU and fill option..."):
    tables = build_tables(wh)
st.download_button("Download all tables (.zip)", to_zip(tables), "evergrove_overfill_powerbi.zip",
                   "application/zip", type="primary")

st.subheader("Data model")
st.markdown(
    "- **Dimensions:** `dim_sku`, `dim_retailer`, `dim_week`, `dim_scenario` (one row per SKU x fill option)\n"
    "- **Facts:** `fact_scenario_weekly` (week x scenario), `fact_scenario_summary` (runout, July 4th coverage, "
    "dollars at risk), `fact_buyer_outlook` (fill rate and OTIF by buyer), `fact_measures` (MAPE, WAPE, bias, OTIF, "
    "flags), `fact_decision_log` (S&OP)\n"
    "- Relationships are one-to-many from each dimension, listed in the README inside the zip."
)
for name, df in tables.items():
    with st.expander(f"{name} · {len(df):,} rows"):
        st.dataframe(df.head(50), hide_index=True, use_container_width=True)
with st.expander("README in the zip"):
    st.markdown(MODEL_README)
