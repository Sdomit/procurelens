from pathlib import Path

import duckdb
import pandas as pd
import pytest

from procurelens.app.data import (
    buyer_dependency_view,
    competition_rollup,
    concentration_view,
    connect,
    new_entrants_rollup,
)


def test_competition_rollup_weights_known_bids() -> None:
    frame = pd.DataFrame({
        "country": ["FRA", "FRA", "BEL"],
        "region": ["A", "B", "Belgium"],
        "award_count": [100, 1000, 5],
        "bids_known_count": [100, 10, 0],
        "single_bid_count": [50, 8, 0],
        "single_bid_rate": [0.5, 0.8, float("nan")],
        "median_bids": [1.5, 1.0, float("nan")],
    })
    result = competition_rollup(frame, ["country"]).set_index("country")
    assert result.loc["FRA", "award_count"] == 1100
    assert result.loc["FRA", "bids_known_count"] == 110
    assert result.loc["FRA", "single_bid_count"] == 58
    assert result.loc["FRA", "single_bid_rate"] == pytest.approx(58 / 110)
    assert result.loc["FRA", "bids_coverage_pct"] == pytest.approx(100 * 110 / 1100)
    assert pd.isna(result.loc["BEL", "single_bid_rate"])
    assert result.loc["BEL", "bids_coverage_pct"] == 0
    assert result.loc["BEL", "low_sample"]
    assert not result.loc["FRA", "low_sample"]
    assert "median_bids" not in result


def test_new_entrants_rollup_baseline_and_all_award_denominator() -> None:
    frame = pd.DataFrame({
        "country": ["FRA"] * 4,
        "year": [2024, 2024, 2025, 2025],
        "award_count": [2, 3, 20, 80],
        "supplier_known_count": [2, 1, 10, 40],
        "new_supplier_award_count": [2, 1, 10, 20],
        "is_baseline_year": [True, False, False, False],
    })
    result = new_entrants_rollup(frame, ["country", "year"]).set_index("year")
    assert result.loc[2024, "is_baseline_year"]
    assert pd.isna(result.loc[2024, "new_supplier_share"])
    assert result.loc[2024, "supplier_coverage_pct"] == 60
    assert result.loc[2024, "low_sample"]
    assert not result.loc[2025, "is_baseline_year"]
    assert result.loc[2025, "award_count"] == 100
    assert result.loc[2025, "new_supplier_share"] == pytest.approx(0.3)
    assert result.loc[2025, "supplier_coverage_pct"] == 50
    assert not result.loc[2025, "low_sample"]


def test_buyer_dependency_view_filters_and_joins_names() -> None:
    dep = pd.DataFrame({
        "buyer_key": ["A", "B", "C"], "year": [2025] * 3,
        "award_count": [9, 10, 20], "top_supplier_key": ["S1", "S2", "S1"],
        "top_supplier_share": [1.0, 0.6, 0.8],
        "value_coverage_pct": [90.0, 80.0, 70.0],
        "supplier_coverage_pct": [100.0, 90.0, 80.0],
    })
    buyers = pd.DataFrame({
        "buyer_key": ["A", "B", "C"], "buyer_name": ["Buyer A", "Buyer B", "Buyer C"],
        "country": ["FRA", "BEL", "FRA"], "region_name": ["North", None, "South"],
        "buyer_category": ["Local", None, "Central"],
    })
    suppliers = pd.DataFrame({"supplier_key": ["S1", "S2"], "supplier_name": ["Acme", "***"]})
    result = buyer_dependency_view(dep, buyers, suppliers, min_awards=10)
    assert result["buyer_key"].tolist() == ["C", "B"]
    assert result["buyer_name"].tolist() == ["Buyer C", "Buyer B"]
    assert result["top_supplier_name"].tolist() == ["Acme", "***"]
    assert result["country"].tolist() == ["FRA", "BEL"]
    assert result["region_name"].iloc[0] == "South"
    assert pd.isna(result["region_name"].iloc[1])
    assert result["buyer_category"].iloc[0] == "Central"
    assert pd.isna(result["buyer_category"].iloc[1])
    assert result["value_coverage_pct"].tolist() == [70.0, 80.0]
    assert result["supplier_coverage_pct"].tolist() == [80.0, 90.0]


def test_concentration_view_filters_and_sorts() -> None:
    frame = pd.DataFrame({
        "award_count": [49, 50, 100, 200], "hhi": [9000.0, 2000.0, 5000.0, None],
        "value_coverage_pct": [50, 60, 70, 80],
    })
    result = concentration_view(frame, min_awards=50)
    assert result["hhi"].tolist() == [5000.0, 2000.0]
    assert result["value_coverage_pct"].tolist() == [70, 60]


def test_rollups_preserve_null_grain_and_handle_zero_awards() -> None:
    frame = pd.DataFrame({
        "cpv_division": [None], "award_count": [0], "bids_known_count": [0],
        "single_bid_count": [0], "supplier_known_count": [0],
        "new_supplier_award_count": [0], "is_baseline_year": [False],
    })
    competition = competition_rollup(frame, ["cpv_division"])
    entrants = new_entrants_rollup(frame, ["cpv_division"])
    assert len(competition) == len(entrants) == 1
    assert pd.isna(competition.loc[0, "bids_coverage_pct"])
    assert pd.isna(competition.loc[0, "single_bid_rate"])
    assert pd.isna(entrants.loc[0, "supplier_coverage_pct"])
    assert pd.isna(entrants.loc[0, "new_supplier_share"])


def test_load_allows_only_gold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = tmp_path / "app.duckdb"
    with duckdb.connect(str(database)) as warehouse:
        warehouse.execute("create table mart_dq_scorecard as select 1 as metric_value")
    monkeypatch.setenv("PROCURELENS_BACKEND", "duckdb")
    monkeypatch.setenv("PROCURELENS_DB", str(database))
    connection = connect()
    try:
        assert connection.load("mart_dq_scorecard")["metric_value"].tolist() == [1]
        for table in (
            "stg_decp__award_lines", "int_market_award_lines", "mart_supplier_review_queue",
            "mart_dq_scorecard; select 1",
        ):
            with pytest.raises(ValueError, match="Not a permitted gold table"):
                connection.load(table)
    finally:
        connection.close()
