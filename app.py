"""Zippto Night Owl — Streamlit Dashboard Entrypoint (Phase 5).

Run locally after installing dependencies:
    pip install -r requirements.txt
    streamlit run app.py
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import streamlit as st  # type: ignore[import-not-found]

from dashboard import (
    DEFAULT_FILTERS,
    PAGE_NAMES,
    apply_filters,
    load_all_data,
    render_ai_assistant,
    render_customer_analytics,
    render_data_quality,
    render_demand_forecasting,
    render_executive_overview,
    render_experiment_analysis,
    render_orders_and_revenue,
    render_unit_economics,
)

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Platform",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parent
CSS_PATH = BASE_DIR / "assets" / "styles.css"
if CSS_PATH.exists():
    st.markdown(f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

data = load_all_data()
orders_df = data["orders"]
spine_df = data["spine"]

# Initialize session filter state
if "filters_initialized" not in st.session_state:
    st.session_state["date_range"] = (DEFAULT_FILTERS["date_start"], DEFAULT_FILTERS["date_end"])
    st.session_state["cities"] = list(DEFAULT_FILTERS["cities"])
    st.session_state["hours"] = (0, 23)
    st.session_state["daypart"] = DEFAULT_FILTERS["daypart"]
    st.session_state["exp_groups"] = list(DEFAULT_FILTERS["experiment_groups"])
    st.session_state["filters_initialized"] = True

with st.sidebar:
    st.markdown("## Zippto Night Owl")
    st.caption("Business Analytics Platform · Phase 8")
    page = st.radio("Navigation", PAGE_NAMES, label_visibility="collapsed")
    st.divider()
    st.markdown("### Global Filters")

    min_d = date.fromisoformat(str(orders_df["order_date_ist"].min()))
    max_d = date.fromisoformat(str(orders_df["order_date_ist"].max()))
    selected_range = st.date_input("Date Range (IST)", value=st.session_state["date_range"], min_value=min_d, max_value=max_d)
    if isinstance(selected_range, tuple) and len(selected_range) == 2:
        d_start, d_end = selected_range
    else:
        d_start, d_end = min_d, max_d

    all_cities = sorted(orders_df["city"].unique().tolist())
    selected_cities = st.multiselect("City", all_cities, default=st.session_state["cities"])
    hr_low, hr_high = st.slider("Hour Range (IST)", 0, 23, value=st.session_state["hours"])
    selected_daypart = st.selectbox("Night / Day", ["All", "Night (00:00–04:00)", "Day (04:00–24:00)"], index=["All", "Night (00:00–04:00)", "Day (04:00–24:00)"].index(st.session_state["daypart"]))
    selected_groups = st.multiselect("Experiment Group", ["control", "free_delivery"], default=st.session_state["exp_groups"])

    if st.button("Clear Filters", use_container_width=True):
        st.session_state["date_range"] = (DEFAULT_FILTERS["date_start"], DEFAULT_FILTERS["date_end"])
        st.session_state["cities"] = list(all_cities)
        st.session_state["hours"] = (0, 23)
        st.session_state["daypart"] = "All"
        st.session_state["exp_groups"] = ["control", "free_delivery"]
        st.rerun()

active_filters = {
    "date_start": d_start,
    "date_end": d_end,
    "cities": selected_cities if selected_cities else all_cities,
    "hours": list(range(hr_low, hr_high + 1)),
    "daypart": selected_daypart,
    "experiment_groups": selected_groups if selected_groups else ["control", "free_delivery"],
}

filtered_df, filtered_spine = apply_filters(orders_df, spine_df, active_filters)

if page == "Executive Overview":
    render_executive_overview(filtered_df, filtered_spine, data)
elif page == "Data Quality":
    render_data_quality(data)
elif page == "Orders & Revenue":
    render_orders_and_revenue(filtered_df)
elif page == "Unit Economics":
    render_unit_economics(filtered_df, filtered_spine, data)
elif page == "Customer Analytics":
    render_customer_analytics(filtered_df, data)
elif page == "Experiment Analysis":
    render_experiment_analysis(data)
elif page == "Demand Forecasting":
    render_demand_forecasting(filtered_df)
elif page == "AI Business Assistant":
    render_ai_assistant(data)
