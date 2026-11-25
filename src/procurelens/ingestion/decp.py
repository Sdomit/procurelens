"""Ingest scoped DECP Parquet into validated bronze partitions."""

import argparse
import hashlib
import json
import shutil
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import duckdb

from procurelens.ingestion.common import count as _count
from procurelens.ingestion.common import row_hash
from procurelens.ingestion.common import write_parquet as _write_parquet
from procurelens.quality.contracts import literal, load_contract, run_contract

CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "decp.yml"
DEFAULT_CPV = ("48", "72", "79", "92")
DATASET_URL = "https://www.data.gouv.fr/api/1/datasets/608c055b35eb4e6ee20eb325/"
Fetch = Callable[[str], dict[str, Any]]


def _fetch(url: str) -> dict[str, Any]:
    with urlopen(url, timeout=30) as response:
        payload: object = json.load(response)
    if not isinstance(payload, dict):
        raise ValueError("DECP dataset response must be an object")
    return payload


def resolve_source(source: str, fetch: Fetch = _fetch) -> tuple[str, str | None]:
    """Resolve the daily resource without pinning its changing storage path."""
    if source != "latest":
        return source, None
    resources = fetch(DATASET_URL).get("resources", [])
    if isinstance(resources, list):
        for resource in resources:
            if isinstance(resource, dict) and resource.get("title") == "decp.parquet":
                url = resource.get("url")
                modified = resource.get("last_modified")
                if isinstance(url, str) and url:
                    return url, modified if isinstance(modified, str) else None
    raise ValueError("DECP dataset has no decp.parquet resource URL")


def ingest(
    source: str,
    out: str | Path,
    load_date: date,
    since: date = date(2024, 1, 1),
    cpv: tuple[str, ...] = DEFAULT_CPV,
    *,
    fetch: Fetch = _fetch,
) -> int:
    if not cpv or any(
        len(value) != 2 or not value.isascii() or not value.isdigit() for value in cpv
    ):
        raise ValueError("CPV divisions must be comma-separated two-digit codes")
    source, last_modified = resolve_source(source, fetch)
    day = load_date.isoformat()
    root = Path(out).resolve()
    bronze = root / "bronze" / "decp" / f"load_date={day}"
    quarantine = root / "quarantine" / "decp" / f"load_date={day}"
    rejected = root / "quarantine" / "decp" / day
    contract = load_contract(CONTRACT_PATH)
    with duckdb.connect(
        config={
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
        }
    ) as connection:
        if source.lower().startswith("http"):
            connection.execute("INSTALL httpfs; LOAD httpfs")
        connection.execute("CREATE TABLE source_rows AS SELECT * FROM read_parquet(?)", [source])
        result = run_contract(connection, "source_rows", contract, schema_only=True)
        source_count = _count(connection, "SELECT count(*) FROM source_rows")
        report = result.to_dict()
        report["source_rows"] = source_count
        if not result.rejected:
            source_columns = connection.table("source_rows").columns
            reserved = {"_load_id", "_loaded_at", "_source", "_row_hash"}
            if reserved.intersection(source_columns):
                raise ValueError("Source contains reserved load metadata columns")
            divisions = ", ".join(literal(value) for value in cpv)
            load_id = day + "_" + hashlib.sha256(source.encode("utf-8")).hexdigest()
            connection.execute(
                f"""CREATE TABLE landing AS
                    SELECT *, ?::VARCHAR AS _load_id, ?::TIMESTAMPTZ AS _loaded_at,
                           ?::VARCHAR AS _source,
                           {row_hash(source_columns)} AS _row_hash
                    FROM source_rows
                    WHERE (dateNotification >= ? OR dateNotification IS NULL)
                      AND left(codeCPV, 2) IN ({divisions})""",
                [load_id, datetime.now(UTC), source, since],
            )
            result = run_contract(connection, "landing", contract)
            report = result.to_dict()
            scoped = _count(connection, "SELECT count(*) FROM landing")
            errors = _count(
                connection, f"SELECT count(*) FROM landing WHERE {result.error_predicate}"
            )
            report.update(
                source_rows=source_count,
                scoped_rows=scoped,
                bronze_rows=scoped - errors,
                quarantined_rows=errors,
                load_id=load_id,
            )

        report.update(resolved_source=source, last_modified=last_modified)
        for partition in (bronze, quarantine, rejected):
            if partition.exists():
                shutil.rmtree(partition)
        if result.rejected:
            rejected.mkdir(parents=True, exist_ok=True)
            (rejected / "_rejected.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            return 1

        _write_parquet(
            connection,
            f"SELECT * FROM landing WHERE NOT ({result.error_predicate})",
            bronze / "decp.parquet",
        )
        if report["quarantined_rows"]:
            _write_parquet(
                connection,
                f"SELECT * FROM landing WHERE {result.error_predicate}",
                quarantine / "rows.parquet",
            )
        (bronze / "_dq.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--out", type=Path, default=Path("data"))
    parser.add_argument("--load-date", type=date.fromisoformat, required=True)
    parser.add_argument("--since", type=date.fromisoformat, default=date(2024, 1, 1))
    parser.add_argument("--cpv", default=",".join(DEFAULT_CPV))
    args = parser.parse_args(argv)
    try:
        return ingest(args.source, args.out, args.load_date, args.since, tuple(args.cpv.split(",")))
    except (duckdb.Error, OSError, ValueError) as error:
        parser.exit(1, f"DECP ingestion failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
