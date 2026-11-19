"""Mask names because sole-trader suppliers can be natural persons."""

import argparse
from pathlib import Path

import duckdb

from procurelens.quality.contracts import literal


def make_fixture(source: str, out: Path, rows: int = 500) -> None:
    if rows < 0:
        raise ValueError("rows must be nonnegative")
    out.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(
        config={
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
        }
    ) as connection:
        connection.execute(
            f"""COPY (
                SELECT * REPLACE (
                    CASE WHEN titulaire_nom IS NULL THEN NULL
                         ELSE 'NAME_' || left(sha256(titulaire_nom), 10) END AS titulaire_nom,
                    CASE WHEN acheteur_nom IS NULL THEN NULL
                         ELSE 'NAME_' || left(sha256(acheteur_nom), 10) END AS acheteur_nom
                )
                FROM read_parquet({literal(source)}) ORDER BY uid LIMIT {rows}
            ) TO {literal(str(out))} (FORMAT PARQUET)"""
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fixture = commands.add_parser("make-fixture")
    fixture.add_argument("--source", required=True)
    fixture.add_argument("--out", type=Path, required=True)
    fixture.add_argument("--rows", type=int, default=500)
    args = parser.parse_args(argv)
    try:
        make_fixture(args.source, args.out, args.rows)
    except (duckdb.Error, OSError, ValueError) as error:
        parser.exit(1, f"Fixture creation failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
