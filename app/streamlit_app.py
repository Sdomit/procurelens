import os

import altair as alt
import pandas as pd
import streamlit as st

from procurelens.app.data import (
    GoldConnection,
    buyer_dependency_view,
    competition_rollup,
    concentration_view,
    connect,
    new_entrants_rollup,
)

st.set_page_config(page_title="ProcureLens", layout="wide")
alt.data_transformers.disable_max_rows()


@st.cache_resource
def connection() -> GoldConnection:
    return connect()


@st.cache_data(ttl=600)
def load(table: str) -> pd.DataFrame:
    return connection().load(table)


def filtered(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    for column, values in (
        ("country", countries), ("cpv_division", divisions), ("year", years)
    ):
        if column in result:
            result = result.loc[result[column].isin(values)]
    return result


def rate_chart(df: pd.DataFrame, rate: str, coverage: str, category: str) -> None:
    chart = alt.Chart(df).mark_bar().encode(
        x=alt.X(f"{category}:N", title=category.replace("_", " ")),
        y=alt.Y(f"{rate}:Q", axis=alt.Axis(format=".0%")),
        color="country:N",
        column="country:N",
        row="year:O",
        tooltip=[
            "country:N", f"{category}:N", "year:O", "award_count:Q",
            alt.Tooltip(f"{rate}:Q", format=".1%"),
            alt.Tooltip(f"{coverage}:Q", format=".1f", title="Coverage %"),
        ],
    )
    st.altair_chart(chart, width="stretch")
    st.dataframe(df, hide_index=True)


st.title("ProcureLens")
backend = os.environ.get("PROCURELENS_BACKEND", "duckdb")
location = (
    os.environ.get("DATABRICKS_SERVER_HOSTNAME", "")
    if backend == "databricks"
    else os.environ.get("PROCURELENS_DB", "data/procurelens.duckdb")
)
st.sidebar.caption(f"{backend}: {location}")
page = st.sidebar.radio("Page", [
    "Market concentration", "Competition", "Buyer dependency", "New entrants", "Data quality"
])
countries = st.sidebar.multiselect("Country", ["FRA", "BEL"], default=["FRA", "BEL"])
cpv = load("dim_cpv_division")
cpv_names = dict(zip(cpv["cpv_division"], cpv["cpv_division_name"], strict=True))
divisions = st.sidebar.multiselect(
    "CPV division", list(cpv_names), default=list(cpv_names),
    format_func=lambda code: f"{code} — {cpv_names[code]}",
)
markets = load("mart_market_concentration_country")
available_years = sorted(markets["year"].dropna().unique().tolist())
years = st.sidebar.multiselect("Year", available_years, default=available_years)

if page == "Market concentration":
    minimum = st.sidebar.slider("Minimum award count", 0, 1000, 50, step=10)
    st.sidebar.caption("low_sample markets hidden below threshold")
    overview = concentration_view(filtered(markets), minimum)
    chart = alt.Chart(overview).mark_bar().encode(
        x="cpv_division:N", y=alt.Y("hhi:Q", scale=alt.Scale(domain=[0, 10000])),
        column="country:N", row="year:O",
        color=alt.Color("concentration_band:N", scale=alt.Scale(
            domain=["unconcentrated", "moderate", "high"],
            range=["#2a9d8f", "#e9c46a", "#e76f51"],
        )),
        tooltip=[
            "country:N", "cpv_division:N", "year:O", "hhi:Q", "concentration_band:N",
            "award_count:Q", "value_coverage_pct:Q", "supplier_coverage_pct:Q",
        ],
    )
    st.altair_chart(chart, width="stretch")
    st.dataframe(overview, hide_index=True)
    with st.expander("Regional detail"):
        st.dataframe(
            concentration_view(filtered(load("mart_market_concentration")), minimum),
            hide_index=True,
        )
    st.caption(
        "HHI on awarded value excluding frameworks and unknown values; bands below 1500, "
        "1500–2500, and above 2500. Concentration is not evidence of wrongdoing."
    )
elif page == "Competition":
    competition = filtered(load("mart_competition"))
    st.caption("Belgian bid coverage is low; interpret the rate alongside bids_coverage_pct.")
    for category in ("cpv_division", "procedure"):
        st.subheader(f"Single-bid rate by {category.replace('_', ' ')}")
        rate_chart(
            competition_rollup(competition, ["country", category, "year"]),
            "single_bid_rate", "bids_coverage_pct", category,
        )
elif page == "Buyer dependency":
    minimum = st.sidebar.slider("Minimum award count", 0, 1000, 10)
    dependency = filtered(buyer_dependency_view(
        load("mart_buyer_dependency"), load("dim_buyer"), load("dim_supplier"), minimum
    ))
    st.caption("Buyer totals span all CPV divisions; the CPV filter does not apply here.")
    st.dataframe(dependency, hide_index=True)
    histogram = (
        alt.Chart(dependency).transform_filter("isValid(datum.top_supplier_share)")
        .transform_bin("share_bin", "top_supplier_share", bin=alt.Bin(step=0.1, extent=[0, 1]))
        .transform_aggregate(
            buyers="count()", awards="sum(award_count)", valued="sum(valued_award_count)",
            known="sum(supplier_known_count)", groupby=["share_bin", "share_bin_end"],
        )
        .transform_calculate(
            value_coverage_pct="100 * datum.valued / datum.awards",
            supplier_coverage_pct="100 * datum.known / datum.awards",
        )
        .mark_bar().encode(
            x=alt.X("share_bin:Q", bin="binned", title="Top supplier share",
                    axis=alt.Axis(format=".0%")),
            x2="share_bin_end:Q", y=alt.Y("buyers:Q", title="Buyer-year rows"),
            tooltip=["buyers:Q", "value_coverage_pct:Q", "supplier_coverage_pct:Q"],
        )
    )
    st.altair_chart(histogram, width="stretch")
elif page == "New entrants":
    entrants = new_entrants_rollup(
        filtered(load("mart_new_entrants")), ["country", "cpv_division", "year"]
    )
    st.caption(
        "2024 is the baseline year; the share is not defined. New means first observed in "
        "this source window, not company formation. The denominator is all award rows."
    )
    rate_chart(entrants, "new_supplier_share", "supplier_coverage_pct", "cpv_division")
else:
    quality = load("mart_dq_scorecard")
    sources = ["all", *("decp" for country in countries if country == "FRA"),
               *("ted" for country in countries if country == "BEL")]
    quality = quality.loc[quality["source_system"].isin(sources)]
    st.caption(
        "Source-level check populations are shown in award_count; metric_coverage_pct is "
        "metric availability. Year and CPV filters do not apply to the scorecard."
    )
    colors = {"pass": "#d1fae5", "warn": "#fef3c7", "fail": "#fee2e2"}
    st.dataframe(quality.style.map(
        lambda status: f"background-color: {colors.get(status, 'transparent')}",
        subset=["status"],
    ), hide_index=True)
    statuses = quality.groupby("status", as_index=False).agg(
        metric_count=("check_name", "count"), metric_coverage_pct=("metric_coverage_pct", "mean")
    )
    st.altair_chart(alt.Chart(statuses).mark_bar().encode(
        x="status:N", y="metric_count:Q",
        color=alt.Color("status:N", scale=alt.Scale(
            domain=list(colors), range=list(colors.values()),
        )),
        tooltip=["status:N", "metric_count:Q", "metric_coverage_pct:Q"],
    ), width="stretch")
    st.dataframe(statuses, hide_index=True)

st.caption("France = DECP, Belgium = TED (primary sources, never summed)")
