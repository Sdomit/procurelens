"""Shared DuckDB helpers for bronze ingestion."""

from pathlib import Path

import duckdb

from procurelens.quality.contracts import identifier, literal


def count(connection: duckdb.DuckDBPyConnection, query: str) -> int:
    row = connection.execute(query).fetchone()
    assert row is not None
    return int(row[0])


def write_parquet(connection: duckdb.DuckDBPyConnection, query: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection.execute(f"COPY ({query}) TO {literal(str(path))} (FORMAT PARQUET)")


def row_hash(columns: list[str]) -> str:
    # Length prefixes distinguish NULL, empty strings and embedded delimiters.
    values = ", ".join(
        f"COALESCE(length(CAST({identifier(column)} AS VARCHAR))::VARCHAR || ':' || "
        f"CAST({identifier(column)} AS VARCHAR), '-1:')"
        for column in sorted(columns)
    )
    return f"md5(concat({values}))"
