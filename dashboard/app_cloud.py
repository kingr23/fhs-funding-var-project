import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from pathlib import Path


# ============================================================
# PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="Funding-Spread VaR Risk Monitor",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ============================================================
# STYLING
# ============================================================

st.markdown(
    """
    <style>

    .block-container {
        padding-top: 1.8rem;
        padding-bottom: 3rem;
        max-width: 1500px;
    }

    [data-testid="stMetric"] {
        background: rgba(248, 249, 250, 0.75);
        border: 1px solid rgba(49, 51, 63, 0.14);
        border-radius: 14px;
        padding: 16px;
    }

    [data-testid="stMetricLabel"] {
        font-size: 0.82rem;
        opacity: 0.78;
    }

    [data-testid="stMetricValue"] {
        font-size: 1.65rem;
    }

    .hero {
        padding: 1.1rem 0 0.8rem 0;
    }

    .hero-title {
        font-size: 2.35rem;
        font-weight: 700;
        margin-bottom: 0.2rem;
    }

    .hero-subtitle {
        font-size: 1rem;
        opacity: 0.72;
        max-width: 1000px;
    }

    .context-pill {
        display: inline-block;
        padding: 0.3rem 0.65rem;
        margin-right: 0.4rem;
        margin-top: 0.6rem;
        border-radius: 999px;
        border: 1px solid rgba(49, 51, 63, 0.18);
        font-size: 0.83rem;
    }

    .finding-box {
        padding: 1rem 1.1rem;
        border-radius: 12px;
        border-left: 4px solid #4b5563;
        background: rgba(248, 249, 250, 0.72);
        margin-bottom: 1rem;
    }

    .finding-title {
        font-weight: 700;
        margin-bottom: 0.25rem;
    }

    .small-note {
        font-size: 0.87rem;
        opacity: 0.72;
    }

    </style>
    """,
    unsafe_allow_html=True,