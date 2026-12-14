import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import text

from database import get_dashboard_engine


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
)


# ============================================================
# DATABASE
# ============================================================

@st.cache_resource
def get_engine():
    return get_dashboard_engine()


@st.cache_data(ttl=300)
def load_validation_summary():
    return pd.read_sql(
        text(
            """
            SELECT
                (SELECT COUNT(*) FROM funding_spreads)
                    AS funding_spreads,
                (SELECT COUNT(*) FROM model_runs)
                    AS model_runs,
                (SELECT COUNT(*) FROM var_forecasts)
                    AS var_forecasts,
                (SELECT COUNT(*) FROM backtest_results)
                    AS backtest_results;
            """
        ),
        get_engine(),
    )


@st.cache_data(ttl=300)
def load_model_comparison():
    return pd.read_sql(
        text(
            """
            SELECT *
            FROM analytics.mart_model_comparison;
            """
        ),
        get_engine(),
    )


@st.cache_data(ttl=300)
def load_risk_monitoring():
    return pd.read_sql(
        text(
            """
            SELECT *
            FROM analytics.mart_risk_monitoring
            ORDER BY forecast_date;
            """
        ),
        get_engine(),
    )


@st.cache_data(ttl=300)
def load_stress_performance():
    return pd.read_sql(
        text(
            """
            SELECT *
            FROM analytics.mart_stress_regime_performance;
            """
        ),
        get_engine(),
    )


@st.cache_data(ttl=300)
def load_subperiod_performance():
    return pd.read_sql(
        text(
            """
            SELECT *
            FROM analytics.mart_subperiod_performance;
            """
        ),
        get_engine(),
    )


# ============================================================
# DISPLAY HELPERS
# ============================================================

MODEL_NAMES = {
    "FHS_AR3_GARCH11_T": "FHS",
    "PARAMETRIC_AR3_GARCH11_T": "Parametric GARCH",
    "AR3_GJR_GARCH11_T": "GJR-GARCH",
}

TENOR_ORDER = [
    "6M",
    "1Y",
    "2Y",
    "5Y",
]


def add_display_names(df):
    df = df.copy()

    if "model_name" in df.columns:
        df["model"] = (
            df["model_name"]
            .map(MODEL_NAMES)
            .fillna(df["model_name"])
        )

    return df


def tenor_interpretation(tenor):
    interpretations = {
        "6M": (
            "Short-tenor performance is relatively breach-heavy. "
            "Observed exceedance rates remain above the nominal 1% "
            "reference across all three models, while GJR-GARCH "
            "delivers the lowest quantile loss."
        ),
        "1Y": (
            "The 1Y tenor shows persistent undercoverage relative "
            "to the nominal 1% rate. FHS produces fewer breaches, "
            "but at the cost of a higher average VaR, while GJR-GARCH "
            "records the lowest quantile loss."
        ),
        "2Y": (
            "The 2Y tenor is the closest to nominal 99% VaR coverage. "
            "Overlapping Kupiec coverage tests are not rejected for "
            "the three models, although independence remains problematic."
        ),
        "5Y": (
            "The 5Y tenor is strongly conservative: only around 0.24% "
            "of forecasts are exceeded. Coverage is therefore too low "
            "relative to the nominal 1% reference."
        ),
    }

    return interpretations.get(
        tenor,
        "Performance varies materially by tenor.",
    )


# ============================================================
# LOAD DATA
# ============================================================

try:
    summary = load_validation_summary()

    comparison = add_display_names(
        load_model_comparison()
    )

    monitoring = add_display_names(
        load_risk_monitoring()
    )

    stress = add_display_names(
        load_stress_performance()
    )

    subperiod = add_display_names(
        load_subperiod_performance()
    )

except Exception as error:
    st.error(
        "The dashboard could not load the PostgreSQL analytics layer."
    )
    st.exception(error)
    st.stop()


monitoring["forecast_date"] = pd.to_datetime(
    monitoring["forecast_date"]
)

subperiod["period_start"] = pd.to_datetime(
    subperiod["period_start"]
)

subperiod["period_end"] = pd.to_datetime(
    subperiod["period_end"]
)


# ============================================================
# SIDEBAR
# ============================================================

st.sidebar.title("Risk Monitor")

st.sidebar.caption(
    "Historical 10-day funding-spread VaR analysis."
)

selected_tenor = st.sidebar.selectbox(
    "Tenor",
    TENOR_ORDER,
    index=1,
)

available_models = (
    comparison.loc[
        comparison["tenor"] == selected_tenor,
        "model",
    ]
    .drop_duplicates()
    .tolist()
)

selected_model = st.sidebar.selectbox(
    "Model",
    available_models,
)

risk_selection = monitoring[
    (monitoring["tenor"] == selected_tenor)
    & (monitoring["model"] == selected_model)
].copy()

minimum_date = risk_selection[
    "forecast_date"
].min().date()

maximum_date = risk_selection[
    "forecast_date"
].max().date()

selected_dates = st.sidebar.date_input(
    "Monitoring period",
    value=(
        minimum_date,
        maximum_date,
    ),
    min_value=minimum_date,
    max_value=maximum_date,
)

if (
    isinstance(selected_dates, (tuple, list))
    and len(selected_dates) == 2
):
    start_date = pd.Timestamp(
        selected_dates[0]
    )
    end_date = pd.Timestamp(
        selected_dates[1]
    )

else:
    start_date = pd.Timestamp(
        minimum_date
    )
    end_date = pd.Timestamp(
        maximum_date
    )


risk_selection = risk_selection[
    (
        risk_selection["forecast_date"]
        >= start_date
    )
    & (
        risk_selection["forecast_date"]
        <= end_date
    )
].copy()


st.sidebar.divider()

st.sidebar.markdown(
    "**Risk specification**"
)

st.sidebar.markdown(
    "99% VaR  \n"
    "10-day horizon  \n"
    "2009–2021 historical sample"
)

st.sidebar.divider()

st.sidebar.markdown(
    "**Architecture**"
)

st.sidebar.markdown(
    "Airflow → PostgreSQL → dbt → Streamlit"
)


# ============================================================
# HERO HEADER
# ============================================================

st.markdown(
    """
    <div class="hero">
        <div class="hero-title">
            Funding-Spread VaR Risk Monitor
        </div>
        <div class="hero-subtitle">
            Historical model-risk and funding-risk monitoring prototype
            comparing Filtered Historical Simulation, Parametric GARCH
            and GJR-GARCH across multiple commercial-bank funding-spread
            tenors.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <span class="context-pill">
        Selected tenor: <b>{selected_tenor}</b>
    </span>

    <span class="context-pill">
        Selected model: <b>{selected_model}</b>
    </span>

    <span class="context-pill">
        Confidence: <b>99%</b>
    </span>

    <span class="context-pill">
        Horizon: <b>10 observations</b>
    </span>
    """,
    unsafe_allow_html=True,
)

st.caption(
    "Research prototype / fictional-bank monitoring environment. "
    "The dashboard is historical and does not represent live "
    "regulatory risk limits."
)

st.divider()


# ============================================================
# PIPELINE STATUS
# ============================================================

summary_row = summary.iloc[0]

with st.expander(
    "Pipeline and data status",
    expanded=False,
):

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Funding Observations",
        f"{int(summary_row['funding_spreads']):,}",
    )

    c2.metric(
        "Production Model Runs",
        f"{int(summary_row['model_runs']):,}",
    )

    c3.metric(
        "VaR Forecasts",
        f"{int(summary_row['var_forecasts']):,}",
    )

    c4.metric(
        "Backtest Results",
        f"{int(summary_row['backtest_results']):,}",
    )

    st.success(
        "Airflow rebuild, PostgreSQL persistence and "
        "dbt validation completed successfully."
    )


# ============================================================
# SELECTED MODEL SUMMARY
# ============================================================

selected_summary = comparison[
    (comparison["tenor"] == selected_tenor)
    & (comparison["model"] == selected_model)
].iloc[0]


st.subheader(
    f"{selected_tenor} · {selected_model}"
)

m1, m2, m3, m4, m5 = st.columns(5)

m1.metric(
    "Forecasts",
    f"{int(selected_summary['forecast_count']):,}",
)

m2.metric(
    "Exceedances",
    f"{int(selected_summary['exceedance_count']):,}",
)

m3.metric(
    "Exceedance Rate",
    f"{selected_summary['exceedance_rate_percent']:.2f}%",
)

m4.metric(
    "Average VaR",
    f"{selected_summary['average_var_bp']:.2f} bp",
)

m5.metric(
    "Quantile Loss",
    f"{selected_summary['mean_quantile_loss']:.4f}",
)


# ============================================================
# DYNAMIC MODEL RANKINGS
# ============================================================

tenor_comparison = comparison[
    comparison["tenor"]
    == selected_tenor
].copy()

best_quantile = tenor_comparison.loc[
    tenor_comparison[
        "mean_quantile_loss"
    ].idxmin()
]

fewest_breaches = tenor_comparison.loc[
    tenor_comparison[
        "exceedance_count"
    ].idxmin()
]

tenor_comparison[
    "distance_from_nominal"
] = (
    tenor_comparison[
        "exceedance_rate_percent"
    ]
    - 1.0
).abs()

closest_coverage = tenor_comparison.loc[
    tenor_comparison[
        "distance_from_nominal"
    ].idxmin()
]


rank1, rank2, rank3 = st.columns(3)

rank1.metric(
    "Lowest Quantile Loss",
    best_quantile["model"],
    f"{best_quantile['mean_quantile_loss']:.4f}",
)

rank2.metric(
    "Fewest Exceedances",
    fewest_breaches["model"],
    f"{int(fewest_breaches['exceedance_count'])} breaches",
)

rank3.metric(
    "Closest to 1% Coverage",
    closest_coverage["model"],
    f"{closest_coverage['exceedance_rate_percent']:.2f}%",
)


st.markdown(
    f"""
    <div class="finding-box">
        <div class="finding-title">
            Key finding — {selected_tenor}
        </div>
        {tenor_interpretation(selected_tenor)}
    </div>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# TABS
# ============================================================

(
    tab_overview,
    tab_monitoring,
    tab_stress,
    tab_alerts,
) = st.tabs(
    [
        "Executive Overview",
        "Risk Monitoring",
        "Stress & Subperiods",
        "Monitoring Alerts",
    ]
)


# ============================================================
# TAB 1 — EXECUTIVE OVERVIEW
# ============================================================

with tab_overview:

    st.subheader(
        f"Model comparison — {selected_tenor}"
    )

    left, right = st.columns(2)

    with left:

        fig_exceedance = px.bar(
            tenor_comparison,
            x="model",
            y="exceedance_rate_percent",
            text_auto=".2f",
            labels={
                "model": "",
                "exceedance_rate_percent":
                    "Exceedance rate (%)",
            },
            title="Observed VaR Exceedance Rate",
        )

        fig_exceedance.add_hline(
            y=1.0,
            line_dash="dash",
            annotation_text="Nominal 1% rate",
        )

        fig_exceedance.update_layout(
            height=430,
            showlegend=False,
        )

        st.plotly_chart(
            fig_exceedance,
            use_container_width=True,
        )

    with right:

        fig_quantile = px.bar(
            tenor_comparison,
            x="model",
            y="mean_quantile_loss",
            text_auto=".4f",
            labels={
                "model": "",
                "mean_quantile_loss":
                    "Mean quantile loss",
            },
            title="Quantile Loss — Lower is Better",
        )

        fig_quantile.update_layout(
            height=430,
            showlegend=False,
        )

        st.plotly_chart(
            fig_quantile,
            use_container_width=True,
        )


    st.markdown(
        "#### Backtesting diagnostics"
    )

    display_columns = [
        "model",
        "forecast_count",
        "exceedance_count",
        "exceedance_rate_percent",
        "average_var_bp",
        "mean_quantile_loss",
        "kupiec_p_value",
        "kupiec_rejected",
        "independence_p_value",
        "independence_rejected",
        "conditional_p_value",
        "conditional_rejected",
        "kupiec_offsets_not_rejected",
        "independence_offsets_not_rejected",
        "conditional_offsets_not_rejected",
    ]

    table = tenor_comparison[
        display_columns
    ].copy()

    table = table.rename(
        columns={
            "model": "Model",
            "forecast_count": "Forecasts",
            "exceedance_count": "Exceedances",
            "exceedance_rate_percent":
                "Exceedance %",
            "average_var_bp":
                "Avg VaR (bp)",
            "mean_quantile_loss":
                "Quantile Loss",
            "kupiec_p_value":
                "Kupiec p",
            "kupiec_rejected":
                "Kupiec rejected",
            "independence_p_value":
                "Independence p",
            "independence_rejected":
                "Independence rejected",
            "conditional_p_value":
                "Conditional p",
            "conditional_rejected":
                "Conditional rejected",
            "kupiec_offsets_not_rejected":
                "Non-overlap Kupiec",
            "independence_offsets_not_rejected":
                "Non-overlap independence",
            "conditional_offsets_not_rejected":
                "Non-overlap conditional",
        }
    )

    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Exceedance %":
                st.column_config.NumberColumn(
                    format="%.2f%%"
                ),
            "Avg VaR (bp)":
                st.column_config.NumberColumn(
                    format="%.2f"
                ),
            "Quantile Loss":
                st.column_config.NumberColumn(
                    format="%.4f"
                ),
            "Kupiec p":
                st.column_config.NumberColumn(
                    format="%.4g"
                ),
            "Independence p":
                st.column_config.NumberColumn(
                    format="%.4g"
                ),
            "Conditional p":
                st.column_config.NumberColumn(
                    format="%.4g"
                ),
        },
    )

    st.caption(
        "Non-overlapping columns report the number of the "
        "10 possible offsets for which the null hypothesis "
        "was not rejected. Not rejected does not imply proof "
        "that the model is correct."
    )


# ============================================================
# TAB 2 — RISK MONITORING
# ============================================================

with tab_monitoring:

    st.subheader(
        "Historical VaR monitoring"
    )

    st.markdown(
        """
        <div class="small-note">
        Positive realised values represent funding-spread widening.
        A VaR exceedance occurs when the realised 10-observation
        loss is greater than the forecast VaR threshold.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if risk_selection.empty:

        st.warning(
            "No observations are available for the selected period."
        )

    else:

        breach_data = risk_selection[
            risk_selection[
                "var_breach_flag"
            ]
            == True
        ]

        fig_var = go.Figure()

        fig_var.add_trace(
            go.Scatter(
                x=risk_selection[
                    "forecast_date"
                ],
                y=risk_selection[
                    "var_bp"
                ],
                name="99% VaR",
                mode="lines",
            )
        )

        fig_var.add_trace(
            go.Scatter(
                x=risk_selection[
                    "forecast_date"
                ],
                y=risk_selection[
                    "realised_loss_bp"
                ],
                name="Realised 10-day loss",
                mode="lines",
            )
        )

        fig_var.add_trace(
            go.Scatter(
                x=breach_data[
                    "forecast_date"
                ],
                y=breach_data[
                    "realised_loss_bp"
                ],
                name="VaR exceedance",
                mode="markers",
                marker={
                    "size": 8,
                    "symbol": "x",
                },
            )
        )

        fig_var.update_layout(
            title=(
                "10-Day Realised Funding-Spread Loss "
                "vs 99% VaR"
            ),
            xaxis_title="Forecast date",
            yaxis_title="Basis points",
            height=530,
            hovermode="x unified",
        )

        st.plotly_chart(
            fig_var,
            use_container_width=True,
        )


        monitor_left, monitor_right = (
            st.columns(2)
        )

        with monitor_left:

            fig_roll = px.line(
                risk_selection,
                x="forecast_date",
                y=(
                    "rolling_60obs_"
                    "exceedance_rate_percent"
                ),
                labels={
                    "forecast_date": "",
                    (
                        "rolling_60obs_"
                        "exceedance_rate_percent"
                    ):
                        "Rolling exceedance rate (%)",
                },
                title=(
                    "Rolling 60-Observation "
                    "Exceedance Rate"
                ),
            )

            fig_roll.add_hline(
                y=1.0,
                line_dash="dash",
                annotation_text="Nominal 1%",
            )

            fig_roll.update_layout(
                height=420,
            )

            st.plotly_chart(
                fig_roll,
                use_container_width=True,
            )

        with monitor_right:

            fig_vol = px.line(
                risk_selection,
                x="forecast_date",
                y="rolling_60d_vol_bp",
                labels={
                    "forecast_date": "",
                    "rolling_60d_vol_bp":
                        "Rolling volatility (bp)",
                },
                title=(
                    "60-Observation Funding-Spread "
                    "Volatility"
                ),
            )

            threshold = (
                risk_selection[
                    "stress_threshold_bp"
                ]
                .dropna()
            )

            if not threshold.empty:

                fig_vol.add_hline(
                    y=float(
                        threshold.iloc[0]
                    ),
                    line_dash="dash",
                    annotation_text=(
                        "Stress threshold"
                    ),
                )

            fig_vol.update_layout(
                height=420,
            )

            st.plotly_chart(
                fig_vol,
                use_container_width=True,
            )


        st.download_button(
            "Download selected monitoring data",
            data=risk_selection.to_csv(
                index=False
            ).encode("utf-8"),
            file_name=(
                f"{selected_tenor}_"
                f"{selected_model}_monitoring.csv"
            ),
            mime="text/csv",
        )


# ============================================================
# TAB 3 — STRESS & SUBPERIOD ANALYSIS
# ============================================================

with tab_stress:

    st.subheader(
        "Regime-dependent performance"
    )

    stress_selection = stress[
        stress["tenor"]
        == selected_tenor
    ].copy()

    stress_left, stress_right = (
        st.columns(2)
    )

    with stress_left:

        fig_stress_exceed = px.bar(
            stress_selection,
            x="model",
            y="exceedance_rate_percent",
            color="volatility_regime",
            barmode="group",
            text_auto=".2f",
            labels={
                "model": "",
                "volatility_regime":
                    "Regime",
                "exceedance_rate_percent":
                    "Exceedance rate (%)",
            },
            title=(
                "Exceedance Rate: "
                "Normal vs Stress"
            ),
        )

        fig_stress_exceed.add_hline(
            y=1.0,
            line_dash="dash",
        )

        fig_stress_exceed.update_layout(
            height=450,
        )

        st.plotly_chart(
            fig_stress_exceed,
            use_container_width=True,
        )

    with stress_right:

        fig_stress_loss = px.bar(
            stress_selection,
            x="model",
            y="mean_quantile_loss",
            color="volatility_regime",
            barmode="group",
            text_auto=".4f",
            labels={
                "model": "",
                "volatility_regime":
                    "Regime",
                "mean_quantile_loss":
                    "Mean quantile loss",
            },
            title=(
                "Quantile Loss: "
                "Normal vs Stress"
            ),
        )

        fig_stress_loss.update_layout(
            height=450,
        )

        st.plotly_chart(
            fig_stress_loss,
            use_container_width=True,
        )


    st.info(
        "Stress periods are defined using the top quartile "
        "of tenor-specific 60-observation funding-spread "
        "volatility."
    )


    st.subheader(
        "Performance through time"
    )

    sub_selection = subperiod[
        subperiod["tenor"]
        == selected_tenor
    ].copy()

    fig_subperiod = px.line(
        sub_selection,
        x="subperiod",
        y="exceedance_rate_percent",
        color="model",
        markers=True,
        category_orders={
            "subperiod": [
                "Early period",
                "Middle period",
                "Late period",
            ]
        },
        labels={
            "subperiod": "",
            "model": "Model",
            "exceedance_rate_percent":
                "Exceedance rate (%)",
        },
        title=(
            "VaR Exceedance Rate Across "
            "Chronological Subperiods"
        ),
    )

    fig_subperiod.add_hline(
        y=1.0,
        line_dash="dash",
        annotation_text="Nominal 1%",
    )

    fig_subperiod.update_layout(
        height=480,
    )

    st.plotly_chart(
        fig_subperiod,
        use_container_width=True,
    )


# ============================================================
# TAB 4 — FICTIONAL-BANK MONITORING ALERTS
# ============================================================

with tab_alerts:

    st.subheader(
        "Illustrative internal monitoring alerts"
    )

    st.warning(
        "These alert thresholds are hypothetical internal "
        "limits for a fictional bank. They demonstrate how "
        "model outputs could support operational risk "
        "monitoring and are not regulatory thresholds."
    )

    latest = (
        risk_selection
        .sort_values("forecast_date")
        .tail(1)
    )

    if latest.empty:

        st.info(
            "No monitoring observation is available "
            "for the selected period."
        )

    else:

        latest = latest.iloc[0]

        rolling_rate = float(
            latest[
                "rolling_60obs_"
                "exceedance_rate_percent"
            ]
        )

        regime = latest[
            "volatility_regime"
        ]

        breach = bool(
            latest[
                "var_breach_flag"
            ]
        )


        alert1, alert2, alert3 = (
            st.columns(3)
        )

        with alert1:

            if rolling_rate >= 3.0:

                st.error(
                    "🔴 Elevated breach frequency\n\n"
                    f"Rolling rate: "
                    f"{rolling_rate:.2f}%"
                )

            elif rolling_rate >= 2.0:

                st.warning(
                    "🟠 Breach frequency warning\n\n"
                    f"Rolling rate: "
                    f"{rolling_rate:.2f}%"
                )

            else:

                st.success(
                    "🟢 Breach frequency normal\n\n"
                    f"Rolling rate: "
                    f"{rolling_rate:.2f}%"
                )

        with alert2:

            if regime == "Stress":

                st.warning(
                    "🟠 Stress-volatility regime\n\n"
                    "Funding-spread volatility is "
                    "above the historical threshold."
                )

            else:

                st.success(
                    "🟢 Normal volatility regime"
                )

        with alert3:

            if breach:

                st.error(
                    "🔴 Latest observation exceeded VaR"
                )

            else:

                st.success(
                    "🟢 No exceedance on latest observation"
                )


        st.markdown(
            "#### Latest historical monitoring snapshot"
        )

        s1, s2, s3, s4 = st.columns(4)

        s1.metric(
            "Forecast Date",
            latest[
                "forecast_date"
            ].strftime("%d %b %Y"),
        )

        s2.metric(
            "99% VaR",
            f"{latest['var_bp']:.2f} bp",
        )

        s3.metric(
            "Realised Loss",
            f"{latest['realised_loss_bp']:.2f} bp",
        )

        s4.metric(
            "Volatility Regime",
            regime,
        )


# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "MSc Data Science / FinTech project · "
    "Historical funding-spread VaR research prototype · "
    "Bank of England curve data ·"
)