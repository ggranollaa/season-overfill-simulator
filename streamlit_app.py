"""Entry point: `streamlit run streamlit_app.py` (also the main file on Streamlit Community Cloud)."""
import streamlit as st

st.set_page_config(page_title="Season Overfill Simulator", page_icon=":material/inventory_2:", layout="wide")

nav = st.navigation({
    "Plan the decision": [
        st.Page("views/step1_before.py", title="1. Before you decide", icon=":material/fact_check:", default=True),
        st.Page("views/step2_planner.py", title="2. Scenario planner", icon=":material/query_stats:"),
        st.Page("views/step3_decide.py", title="3. Decide", icon=":material/rule:"),
        st.Page("views/step4_explain.py", title="4. Explain to stakeholders", icon=":material/campaign:"),
    ],
    "More": [
        st.Page("views/notes.py", title="Notes and next steps", icon=":material/description:"),
    ],
})
nav.run()
