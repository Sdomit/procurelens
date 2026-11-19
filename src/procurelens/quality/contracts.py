"""SQL validation of YAML landing contracts."""

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict, cast

import duckdb
import yaml

Severity = Literal["error", "warn"]


class Field(TypedDict):
    name: str
    type: str
    required: bool
    accepted_values: NotRequired[list[str | None]]
    regex: NotRequired[str]
    severity: NotRequired[Severity]


class Contract(TypedDict):
    name: str
    fields: list[Field]
    rules: list[dict[str, str]]


@dataclass(frozen=True)
class CheckResult:
    name: str
    severity: Severity
    failed_row_count: int
    passed: bool
    scope: Literal["schema", "row"]
    detail: str = ""


@dataclass(frozen=True)
class ContractResult:
    checks: list[CheckResult]
    error_predicate: str = "FALSE"

    @property
    def rejected(self) -> bool:
        return any(check.scope == "schema" and not check.passed for check in self.checks)

    def to_dict(self) -> dict[str, Any]:
        return {"rejected": self.rejected, "checks": [asdict(check) for check in self.checks]}


def load_contract(path: str | Path) -> Contract:
    with Path(path).open(encoding="utf-8") as handle:
        return cast(Contract, yaml.safe_load(handle))


def identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def run_contract(
    connection: duckdb.DuckDBPyConnection,
    table: str | duckdb.DuckDBPyRelation,
    contract: Contract,
    *,
    schema_only: bool = False,
) -> ContractResult:
    relation = connection.table(table) if isinstance(table, str) else table
    description = relation.query("contract_rows", "DESCRIBE SELECT * FROM contract_rows")
    assert description is not None
    schema = {row[0]: row[1] for row in description.fetchall()}
    checks: list[CheckResult] = []
    for field in contract["fields"]:
        name = field["name"]
        expected = str(duckdb.sqltype(field["type"]))
        actual = schema.get(name)
        passed = actual == expected
        checks.append(
            CheckResult(
                f"schema.{name}",
                "error",
                0 if passed else 1,
                passed,
                "schema",
                "" if passed else f"expected {expected}, got {actual or 'missing'}",
            )
        )
    if schema_only or any(not check.passed for check in checks):
        return ContractResult(checks)

    predicates: list[tuple[str, Severity, str]] = []
    for field in contract["fields"]:
        name = field["name"]
        column = identifier(name)
        severity = field.get("severity", "error")
        if field["required"]:
            predicates.append((f"required.{name}", severity, f"{column} IS NULL"))
        if "accepted_values" in field:
            values = field["accepted_values"]
            allowed = ", ".join(literal(value) for value in values if value is not None)
            invalid = f"{column} NOT IN ({allowed})" if allowed else "TRUE"
            null_check = f"{column} IS NULL OR " if None not in values else ""
            predicates.append(
                (
                    f"accepted_values.{name}",
                    severity,
                    f"({null_check}({column} IS NOT NULL AND {invalid}))",
                )
            )
        if "regex" in field:
            pattern = literal(field["regex"])
            predicates.append(
                (
                    f"regex.{name}",
                    severity,
                    f"{column} IS NOT NULL AND NOT regexp_full_match({column}, {pattern})",
                )
            )
    for rule in contract.get("rules", []):
        severity = cast(Severity, rule.get("severity", "error"))
        predicates.append(
            (
                rule["name"],
                severity,
                f"COALESCE(({rule['when']}), FALSE) AND NOT COALESCE(({rule['assert']}), FALSE)",
            )
        )

    errors: list[str] = []
    if predicates:
        aggregate = relation.query(
            "contract_rows",
            "SELECT "
            + ", ".join(f"count(*) FILTER (WHERE {predicate})" for _, _, predicate in predicates)
            + " FROM contract_rows",
        )
        assert aggregate is not None
        counts = aggregate.fetchall()[0]
        for (name, severity, predicate), count in zip(predicates, counts, strict=True):
            checks.append(CheckResult(name, severity, count, count == 0, "row"))
            if severity == "error":
                errors.append(f"COALESCE(({predicate}), FALSE)")
    return ContractResult(checks, " OR ".join(errors) or "FALSE")
