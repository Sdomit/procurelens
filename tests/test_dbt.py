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
