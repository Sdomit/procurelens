from pathlib import Path

import duckdb
import pytest

from procurelens.app.data import GOLD_TABLES
from procurelens.export import main
from procurelens.quality.contracts import literal


def test_export_all_gold_tables(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    database = tmp_path / "warehouse.duckdb"
    output = tmp_path / "gold's export"
    with duckdb.connect(str(database)) as connection:
        for table in GOLD_TABLES:
            connection.execute(f"create table {table} as select 1 as id union all select 2")
        connection.execute("create table mart_supplier_review_queue as select 'private' as name")
    assert main(["--db", str(database), "--out", str(output)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [f"{table}: 2 rows" for table in GOLD_TABLES]
    assert {path.stem for path in output.glob("*.parquet")} == set(GOLD_TABLES)
    with duckdb.connect() as connection:
        for table in GOLD_TABLES:
            path = output / f"{table}.parquet"
            assert path.exists()
            count = connection.execute(
                f"select count(*) from read_parquet({literal(str(path))})"
            ).fetchone()
            assert count == (2,)


def test_export_missing_table_is_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "missing.duckdb"
    with duckdb.connect(str(database)) as connection:
        for table in GOLD_TABLES[:-1]:
            connection.execute(f"create table {table} as select 1 as id")
    assert main(["--db", str(database), "--out", str(tmp_path / "export")]) != 0
    assert "mart_dq_scorecard" in capsys.readouterr().err
