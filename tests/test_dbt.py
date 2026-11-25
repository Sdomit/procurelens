from datetime import date
from pathlib import Path

import duckdb
import pytest
from dbt.cli.main import dbtRunner

from procurelens.ingestion import decp, ted
from procurelens.quality.contracts import literal

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def parquet_count(connection: duckdb.DuckDBPyConnection, path: Path) -> int:
    row = connection.execute(f"SELECT count(*) FROM read_parquet({literal(str(path))})").fetchone()
    assert row is not None
    return int(row[0])


@pytest.mark.dbt
def test_dbt_build_latest_bronze(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = tmp_path / "data"
    database = tmp_path / "procurelens.duckdb"
    current = date(2026, 11, 19)
    source = tmp_path / "decp.parquet"
    with duckdb.connect() as connection:
        connection.read_parquet(str(FIXTURES / "decp_fixture.parquet")).create_view("fixture")
        connection.execute(
            f"""COPY (
                SELECT * FROM fixture UNION ALL
                (SELECT * REPLACE (
                    'ACME DBT TEST' AS titulaire_nom,
                    ' HORS UE ' AS titulaire_typeIdentifiant,
                    'Accord-cadré' AS nature,
                    NULL::VARCHAR AS idAccordCadre
                ) FROM fixture LIMIT 1)
            ) TO {literal(str(source))} (FORMAT PARQUET)"""
        )
    # Identical older loads make accidental inclusion of all partitions observable.
    for day in (date(2026, 11, 18), current):
        assert decp.ingest(str(source), data, day) == 0
        assert (
            ted.ingest(
                date(2025, 1, 1),
                date(2025, 1, 31),
                data,
                day,
                FIXTURES / "ted_search_page.json",
            )
            == 0
        )
    monkeypatch.chdir(ROOT / "dbt")
    monkeypatch.setenv("PROCURELENS_DATA", data.as_posix())
    monkeypatch.setenv("PROCURELENS_DB", database.as_posix())
    monkeypatch.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
    result = dbtRunner().invoke(
        [
            "build",
            "--profiles-dir",
            ".",
            "--target-path",
            str(tmp_path / "target"),
            "--log-path",
            str(tmp_path / "logs"),
        ]
    )
    assert result.success, (result.exception, result.result)
    with duckdb.connect(str(database)) as connection:
        for model, source, filename in (
            ("stg_decp__award_lines", "decp", "decp.parquet"),
            ("stg_ted__winners", "ted", "winners.parquet"),
            ("stg_ted__notices", "ted", "notices_raw.parquet"),
        ):
            count = connection.execute(f"SELECT count(*) FROM {model}").fetchone()[0]
            path = data / "bronze" / source / f"load_date={current}" / filename
            assert count == parquet_count(connection, path)
        assert connection.execute(
            "SELECT notice_version, buyer_name FROM stg_ted__notices "
            "WHERE publication_number = '100005-2025'"
        ).fetchone() == (2, "ACME GEMEENTE")
        assert connection.execute(
            "SELECT buyer_name, total_value, list_count(cpv_codes), cpv_division "
            "FROM stg_ted__notices WHERE publication_number = '100001-2025'"
        ).fetchone() == ("ACME PUBLIC EN", 100000.5, 2, "72")
        assert connection.execute(
            "SELECT winner_siren FROM stg_ted__winners "
            "WHERE publication_number = '100002-2025' ORDER BY winner_position"
        ).fetchall() == [("222222222",), (None,), ("444444444",)]
        assert connection.execute(
            "SELECT winner_siren FROM stg_ted__winners WHERE winner_identifier = '1485103-1-0-1'"
        ).fetchone() == (None,)
        assert connection.execute(
            "SELECT count(*) FROM stg_decp__award_lines WHERE "
            "supplier_id_type IN ('HORS UE', 'XXXXXXXXXXXXXXXX')"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT has_duplicate_natural_key, supplier_id_type, nature_normalized, "
            "is_framework, supplier_siret_valid FROM stg_decp__award_lines "
            "WHERE supplier_name = 'ACME DBT TEST'"
        ).fetchone() == (True, "HORS-UE", "ACCORD-CADRE", True, False)
        assert connection.execute("SELECT count(*) FROM cpv_divisions").fetchone() == (4,)
        assert connection.execute("SELECT count(*) FROM fct_award_line").fetchone()[0] > 0
        checks = {
            row[0]
            for row in connection.execute("SELECT check_name FROM mart_dq_scorecard").fetchall()
        }
        assert {
            "decp_current_rows",
            "decp_natural_key_duplicates",
            "decp_value_missing_pct",
            "decp_value_anomaly_pct",
            "decp_bids_missing_pct",
            "decp_siret_valid_pct",
            "ted_pairing_usable_pct",
            "ted_no_winner_pct",
            "supplier_identified_pct",
            "ted_fr_recon_match_pct",
            "ted_fr_recon_strict_match_pct",
            "supplier_fuzzy_auto_merged",
            "supplier_auto_merge_exact_name",
            "supplier_review_queue_size",
            "freshness_days_decp",
            "freshness_days_ted",
        } <= checks
        assert connection.execute(
            "SELECT count(*) = count(DISTINCT supplier_key) "
            "AND count(*) = count(supplier_key) FROM dim_supplier"
        ).fetchone() == (True,)
        assert connection.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_name = 'mart_supplier_review_queue'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM int_supplier_matches WHERE decision NOT IN "
            "('auto_merge', 'auto_merge_exact_name', 'manual_accept', 'manual_reject', "
            "'review', 'no_match') "
            "OR decision IS NULL"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) = count(DISTINCT source_key) FROM int_supplier_matches"
        ).fetchone() == (True,)
        assert connection.execute(
            "SELECT count(*) FROM fct_award_line f LEFT JOIN dim_supplier d "
            "ON f.supplier_key = d.supplier_key "
            "WHERE f.supplier_key IS NOT NULL AND d.supplier_key IS NULL"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM int_supplier_mentions "
            "WHERE source_system = 'ted' AND supplier_key_method IN ('kbo', 'name')"
        ).fetchone()[0] > 0
        assert connection.execute(
            "SELECT supplier_key, supplier_key_method FROM int_supplier_mentions "
            "WHERE source_system = 'ted' AND source_record_id = '100002-2025-2'"
        ).fetchone() == ("BE:0333333333", "kbo")
        assert connection.execute(
            "SELECT supplier_key LIKE 'NAME:BEL:%', supplier_key_method "
            "FROM int_supplier_mentions "
            "WHERE source_system = 'ted' AND source_record_id = '100003-2025-4'"
        ).fetchone() == (True, "name")
        assert connection.execute(
            "SELECT count(*) FROM fct_award_line WHERE source_system = 'ted' AND country = 'FRA'"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM int_award_lines WHERE source_system = 'decp'"
        ).fetchone() == connection.execute(
            "SELECT count(*) FROM (SELECT contract_uid, supplier_id, modification_id "
            "FROM stg_decp__award_lines WHERE is_current_version "
            "GROUP BY contract_uid, supplier_id, modification_id)"
        ).fetchone()
        assert connection.execute(
            "SELECT count(*) FROM int_award_lines WHERE source_system = 'decp' "
            "AND (value_status IN ('negative', 'anomaly')) AND amount_eur IS NOT NULL"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT award_count, bids_known_count, single_bid_count, single_bid_rate, median_bids "
            "FROM mart_competition WHERE country = 'BEL' AND cpv_division = '48' AND year = 2025"
        ).fetchone() == (3, 3, 1, pytest.approx(1 / 3), 3)
        assert connection.execute(
            "SELECT total_value_eur, hhi, top1_share, top3_share "
            "FROM mart_market_concentration "
            "WHERE country = 'BEL' AND cpv_division = '48' AND year = 2025"
        ).fetchone() == pytest.approx((600, 10000 * (1 / 36 + 1 / 9 + 1 / 4), 0.5, 1))
        assert connection.execute(
            "SELECT count(*) FROM mart_new_entrants WHERE year = 2024 "
            "AND (NOT is_baseline_year OR new_supplier_share IS NOT NULL)"
        ).fetchone() == (0,)
