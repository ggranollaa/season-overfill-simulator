"""Entry point: `streamlit run streamlit_app.py` (also the main file on Streamlit Community Cloud)."""
import streamlit as st

st.set_page_config(page_title="Season Overfill Simulator", page_icon="📦", layout="wide")

nav = st.navigation([
    st.Page("views/planner.py", title="Scenario Planner", icon="📊", default=True),
    st.Page("views/brief.py", title="Stakeholder Brief", icon="📝"),
    st.Page("views/health.py", title="Forecast Health", icon="🩺"),
    st.Page("views/export_page.py", title="Power BI Export", icon="📤"),
])
nav.run()
