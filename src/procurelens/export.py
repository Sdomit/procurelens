import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb

from procurelens.app.data import GOLD_TABLES
from procurelens.quality.contracts import literal


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/procurelens.duckdb")
    parser.add_argument("--out", type=Path, default=Path("data/export"))
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        with duckdb.connect(args.db, read_only=True) as connection:
            for table in GOLD_TABLES:
                row = connection.execute(f"select count(*) from main.{table}").fetchone()
                assert row is not None
                path = literal(str(args.out / f"{table}.parquet"))
                connection.execute(f"COPY main.{table} TO {path} (FORMAT PARQUET)")
                print(f"{table}: {row[0]} rows")
    except duckdb.Error as error:
        print(f"Export failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
