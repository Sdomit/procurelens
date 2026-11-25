import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest

from procurelens.ingestion.decp import CONTRACT_PATH, DATASET_URL, ingest, resolve_source
from procurelens.privacy import make_fixture
from procurelens.quality.contracts import literal, load_contract, run_contract

FIXTURE = Path(__file__).parent / "fixtures" / "decp_fixture.parquet"
DAY = date(2026, 11, 19)


def copy_source(tmp_path: Path, query: str) -> Path:
    target = tmp_path / "source.parquet"
    with duckdb.connect() as connection:
        connection.read_parquet(str(FIXTURE)).create_view("fixture")
        connection.execute(f"COPY ({query}) TO {literal(str(target))} (FORMAT PARQUET)")
    return target


def read_rows(path: Path, columns: str = "*") -> list[tuple[object, ...]]:
    with duckdb.connect() as connection:
        return connection.execute(
            f"SELECT {columns} FROM read_parquet({literal(str(path))})"
        ).fetchall()


def bronze(out: Path, day: date = DAY) -> Path:
    return out / "bronze" / "decp" / f"load_date={day}" / "decp.parquet"


def report(out: Path, day: date = DAY) -> dict:
    return json.loads(bronze(out, day).with_name("_dq.json").read_text(encoding="utf-8"))


def test_fixture_contract() -> None:
    with duckdb.connect() as connection:
        result = run_contract(
            connection, connection.read_parquet(str(FIXTURE)), load_contract(CONTRACT_PATH)
        )
    assert not result.rejected
    assert all(check.passed for check in result.checks if check.severity == "error")
    assert len(read_rows(FIXTURE)) == 500


@pytest.mark.parametrize(
    "projection",
    [
        "* EXCLUDE (uid)",
        "* EXCLUDE (dateNotification)",
        "* REPLACE (CAST(montant AS VARCHAR) AS montant)",
    ],
)
def test_schema_drift_rejects_cli(tmp_path: Path, projection: str) -> None:
    source = copy_source(tmp_path, f"SELECT {projection} FROM fixture")
    out = tmp_path / "output"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "procurelens.ingestion.decp",
            "--source",
            str(source),
            "--out",
            str(out),
            "--load-date",
            DAY.isoformat(),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert completed.returncode == 1, completed.stderr
    assert not list((out / "bronze").rglob("*"))
    rejection = json.loads(
        (out / "quarantine" / "decp" / DAY.isoformat() / "_rejected.json").read_text()
    )
    assert rejection["rejected"]
    assert any(not check["passed"] and check["scope"] == "schema" for check in rejection["checks"])


def test_invalid_siret_warns_and_is_kept(tmp_path: Path) -> None:
    out = tmp_path / "output"
    assert ingest(str(FIXTURE), out, DAY) == 0
    baseline = report(out)
    source = copy_source(
        tmp_path,
        """
        SELECT * FROM fixture UNION ALL
        (SELECT * REPLACE ('fault-siret' AS uid, 'SIRET' AS titulaire_typeIdentifiant,
                           '123' AS titulaire_id) FROM fixture LIMIT 1)
    """,
    )
    assert ingest(str(source), out, DAY) == 0
    after = report(out)
    before_check = next(c for c in baseline["checks"] if c["name"] == "titulaire_siret_format")
    after_check = next(c for c in after["checks"] if c["name"] == "titulaire_siret_format")
    assert after_check["severity"] == "warn"
    assert after_check["failed_row_count"] == before_check["failed_row_count"] + 1
    assert not after_check["passed"]
    assert after["bronze_rows"] == baseline["bronze_rows"] + 1
    assert ("fault-siret",) in read_rows(bronze(out), "uid")


@pytest.mark.parametrize("column,sql_type", [("uid", "VARCHAR"), ("dateNotification", "DATE")])
def test_required_null_quarantined(tmp_path: Path, column: str, sql_type: str) -> None:
    source = copy_source(
        tmp_path,
        f"""
        SELECT * FROM fixture UNION ALL
        (SELECT * REPLACE (NULL::{sql_type} AS {column}) FROM fixture LIMIT 1)
    """,
    )
    out = tmp_path / "output"
    assert ingest(str(source), out, DAY) == 0
    result = report(out)
    assert result["bronze_rows"] == 500
    assert result["quarantined_rows"] == 1
    assert all(row[0] is not None for row in read_rows(bronze(out), column))
    quarantined = out / "quarantine" / "decp" / f"load_date={DAY}" / "rows.parquet"
    assert read_rows(quarantined, column) == [(None,)]


def test_idempotent_same_partition(tmp_path: Path) -> None:
    assert ingest(str(FIXTURE), tmp_path, DAY) == 0
    before = report(tmp_path)
    hashes = set(read_rows(bronze(tmp_path), "_row_hash"))
    assert ingest(str(FIXTURE), tmp_path, DAY) == 0
    assert report(tmp_path) == before
    assert set(read_rows(bronze(tmp_path), "_row_hash")) == hashes
    assert list((tmp_path / "bronze" / "decp").iterdir()) == [bronze(tmp_path).parent]
    assert len(list(tmp_path.rglob("decp.parquet"))) == 1


def test_duplicate_load_content_hashes(tmp_path: Path) -> None:
    next_day = date(2026, 11, 20)
    source = copy_source(tmp_path, "SELECT * FROM fixture")
    assert ingest(str(FIXTURE), tmp_path, DAY) == 0
    assert ingest(str(source), tmp_path, next_day) == 0
    assert set(read_rows(bronze(tmp_path), "_row_hash")) == set(
        read_rows(bronze(tmp_path, next_day), "_row_hash")
    )
    assert set(read_rows(bronze(tmp_path), "_load_id")) != set(
        read_rows(bronze(tmp_path, next_day), "_load_id")
    )


def test_fixture_privacy() -> None:
    for column in ("titulaire_nom", "acheteur_nom"):
        assert all(
            value is None or str(value).startswith("NAME_")
            for (value,) in read_rows(FIXTURE, column)
        )


def test_privacy_masks_names_preserves_null_and_other_columns(tmp_path: Path) -> None:
    source = copy_source(
        tmp_path,
        """
        SELECT * REPLACE (
            'Private supplier' AS titulaire_nom, NULL::VARCHAR AS acheteur_nom
        ) FROM fixture ORDER BY uid LIMIT 3
    """,
    )
    target = tmp_path / "masked.parquet"
    make_fixture(str(source), target, rows=2)
    with duckdb.connect() as connection:
        expected = connection.execute("SELECT 'NAME_' || left(sha256('Private supplier'), 10)")
        masked_name = expected.fetchone()[0]
    assert read_rows(target, "titulaire_nom, acheteur_nom") == [(masked_name, None)] * 2
    assert read_rows(target, "uid, montant") == read_rows(source, "uid, montant")[:2]


def test_scope_filters(tmp_path: Path) -> None:
    source = copy_source(
        tmp_path,
        """
        SELECT * FROM fixture UNION ALL
        (SELECT * REPLACE ('excluded-cpv' AS uid, '01000000' AS codeCPV)
         FROM fixture LIMIT 1) UNION ALL
        (SELECT * REPLACE ('excluded-date' AS uid, DATE '2023-12-31' AS dateNotification)
         FROM fixture LIMIT 1)
    """,
    )
    assert ingest(str(source), tmp_path, DAY) == 0
    assert report(tmp_path)["source_rows"] == 502
    assert report(tmp_path)["bronze_rows"] == 500


def test_rerun_clears_stale_quarantine_and_bronze(tmp_path: Path) -> None:
    source = copy_source(
        tmp_path,
        """
        SELECT * FROM fixture UNION ALL
        (SELECT * REPLACE (NULL::VARCHAR AS uid) FROM fixture LIMIT 1)
    """,
    )
    assert ingest(str(source), tmp_path, DAY) == 0
    quarantine = tmp_path / "quarantine" / "decp" / f"load_date={DAY}"
    assert quarantine.exists()
    assert ingest(str(FIXTURE), tmp_path, DAY) == 0
    assert not quarantine.exists()
    source.unlink()
    source = copy_source(tmp_path, "SELECT * EXCLUDE (uid) FROM fixture")
    assert ingest(str(source), tmp_path, DAY) == 1
    assert not bronze(tmp_path).exists()
    assert ingest(str(FIXTURE), tmp_path, DAY) == 0
    assert not (tmp_path / "quarantine" / "decp" / DAY.isoformat()).exists()


def test_latest_source_resolution_and_provenance(tmp_path: Path) -> None:
    calls = []

    def fetch(url: str) -> dict:
        calls.append(url)
        return {"resources": [
            {"title": "decp.csv", "url": "https://example.invalid/ignored.csv"},
            {"title": "decp.parquet", "url": str(FIXTURE),
             "last_modified": "2026-11-20T01:02:03Z"},
        ]}

    assert ingest("latest", tmp_path, DAY, fetch=fetch) == 0
    assert calls == [DATASET_URL]
    assert report(tmp_path)["resolved_source"] == str(FIXTURE)
    assert report(tmp_path)["last_modified"] == "2026-11-20T01:02:03Z"
    assert report(tmp_path)["bronze_rows"] == 500


def test_explicit_sources_do_not_fetch() -> None:
    def fetch(url: str) -> dict:
        raise AssertionError(f"Unexpected API request: {url}")

    for source in (str(FIXTURE), "https://example.invalid/decp.parquet"):
        assert resolve_source(source, fetch) == (source, None)


@pytest.mark.parametrize("payload", [{}, {"resources": []}, {"resources": [
    {"title": "decp.parquet", "url": None},
]}])
def test_latest_missing_resource_fails(payload: dict) -> None:
    with pytest.raises(ValueError, match="no decp.parquet"):
        resolve_source("latest", lambda _: payload)
