from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import duckdb

if TYPE_CHECKING:
    import pandas as pd

GOLD_TABLES: tuple[str, ...] = (
    "dim_buyer",
    "dim_supplier",
    "dim_cpv_division",
    "dim_date",
    "fct_award_line",
    "mart_market_concentration",
    "mart_market_concentration_country",
    "mart_competition",
    "mart_buyer_dependency",
    "mart_new_entrants",
    "mart_dq_scorecard",
)


@dataclass
class GoldConnection:
    _loader: Callable[[str], pd.DataFrame]
    close: Callable[[], None]

    def load(self, table: str) -> pd.DataFrame:
        if table not in GOLD_TABLES:
            raise ValueError(f"Not a permitted gold table: {table}")
        return self._loader(table)


def connect() -> GoldConnection:
    backend = os.environ.get("PROCURELENS_BACKEND", "duckdb")
    if backend == "duckdb":
        connection = duckdb.connect(
            os.environ.get("PROCURELENS_DB", "data/procurelens.duckdb"), read_only=True
        )

        def load_duckdb(table: str) -> pd.DataFrame:
            frame: pd.DataFrame = connection.execute(f"select * from main.{table}").df()
            return frame

        return GoldConnection(load_duckdb, connection.close)
    if backend == "databricks":
        import databricks.sql as sql

        auth = (
            {"access_token": os.environ["DATABRICKS_TOKEN"]}
            if os.environ.get("DATABRICKS_TOKEN")
            else {"auth_type": "databricks-oauth"}
        )
        remote = sql.connect(
            server_hostname=os.environ["DATABRICKS_SERVER_HOSTNAME"],
            http_path=os.environ.get(
                "DATABRICKS_HTTP_PATH", "/sql/1.0/warehouses/95cb8d62696dc541"
            ),
            **auth,
        )
        catalog = os.environ.get("PROCURELENS_CATALOG", "workspace")

        def load_databricks(table: str) -> pd.DataFrame:
            with remote.cursor() as cursor:
                cursor.execute(f"select * from {catalog}.gold.{table}")
                frame: pd.DataFrame = cursor.fetchall_arrow().to_pandas()
                return frame

        return GoldConnection(load_databricks, remote.close)
    raise ValueError(f"Unknown PROCURELENS_BACKEND: {backend}")


def competition_rollup(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    counts = ["award_count", "bids_known_count", "single_bid_count"]
    result = df.groupby(by, dropna=False, as_index=False)[counts].sum()
    result["bids_coverage_pct"] = (
        100 * result["bids_known_count"] / result["award_count"].where(result["award_count"].ne(0))
    )
    result["single_bid_rate"] = (
        result["single_bid_count"]
        / result["bids_known_count"].where(result["bids_known_count"].ne(0))
    )
    result["low_sample"] = result["award_count"] < 10
    return result


def new_entrants_rollup(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    result = df.groupby(by, dropna=False, as_index=False).agg(
        award_count=("award_count", "sum"),
        supplier_known_count=("supplier_known_count", "sum"),
        new_supplier_award_count=("new_supplier_award_count", "sum"),
        is_baseline_year=("is_baseline_year", "any"),
    )
    denominator = result["award_count"].where(result["award_count"].ne(0))
    result["supplier_coverage_pct"] = 100 * result["supplier_known_count"] / denominator
    result["new_supplier_share"] = (
        result["new_supplier_award_count"] / denominator
    ).where(~result["is_baseline_year"])
    result["low_sample"] = result["award_count"] < 10
    return result


def buyer_dependency_view(
    dep: pd.DataFrame, buyers: pd.DataFrame, suppliers: pd.DataFrame, min_awards: int
) -> pd.DataFrame:
    buyer_columns = ["buyer_key", "buyer_name", "country", "region_name", "buyer_category"]
    supplier_names = suppliers[["supplier_key", "supplier_name"]].rename(
        columns={"supplier_key": "top_supplier_key", "supplier_name": "top_supplier_name"}
    )
    result = dep.merge(buyers[buyer_columns], how="left", on="buyer_key", validate="many_to_one")
    result = result.merge(supplier_names, how="left", on="top_supplier_key", validate="many_to_one")
    return result.loc[result["award_count"] >= min_awards].sort_values(
        "top_supplier_share", ascending=False
    )


def concentration_view(df: pd.DataFrame, min_awards: int) -> pd.DataFrame:
    return df.loc[(df["award_count"] >= min_awards) & df["hhi"].notna()].sort_values(
        "hhi", ascending=False
    )
