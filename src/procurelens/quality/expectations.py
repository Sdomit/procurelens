"""Dependency-light YAML contracts and Lakeflow predicates that must hold."""

import re
from pathlib import Path
from typing import Literal, NotRequired, TypedDict, cast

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


def load_contract(path: str | Path) -> Contract:
    with Path(path).open(encoding="utf-8") as handle:
        return cast(Contract, yaml.safe_load(handle))


def _identifier(value: str) -> str:
    return "`" + value.replace("`", "``") + "`"


def _literal(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


def _rule_sql(expression: str, fields: list[Field]) -> str:
    """Translate contract identifiers and full-match regexes outside SQL literals."""
    names = {field["name"] for field in fields}
    tokens = re.findall(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|[A-Za-z_]\w*|.", expression)
    translated = []
    for token in tokens:
        if token.startswith('"'):
            translated.append(_identifier(token[1:-1].replace('""', '"')))
        elif token.startswith("'"):
            translated.append(_literal(token[1:-1].replace("''", "'")))
        elif token in names:
            translated.append(_identifier(token))
        else:
            translated.append(token)
    sql = "".join(translated)
    return re.sub(
        r"regexp_full_match\((`(?:``|[^`])+`),\s*('(?:''|[^'])*')\)",
        r"(\1 RLIKE concat('^(?:', \2, ')$'))",
        sql,
        flags=re.IGNORECASE,
    )


def expectations(contract: Contract) -> dict[str, dict[str, str]]:
    """Return error/drop and warning predicates with explicit null semantics."""
    result: dict[str, dict[str, str]] = {"error": {}, "warn": {}}
    for field in contract["fields"]:
        name = field["name"]
        column = _identifier(name)
        checks = result[field.get("severity", "error")]
        if field["required"]:
            checks[f"required.{name}"] = f"{column} IS NOT NULL"
        if "accepted_values" in field:
            values = field["accepted_values"]
            allowed = ", ".join(_literal(value) for value in values if value is not None)
            member = f"{column} IN ({allowed})" if allowed else "FALSE"
            null_test = "IS NULL OR" if None in values else "IS NOT NULL AND"
            checks[f"accepted_values.{name}"] = f"({column} {null_test} ({member}))"
        if "regex" in field:
            pattern = _literal("^(?:" + field["regex"] + ")$")
            checks[f"regex.{name}"] = f"({column} IS NULL OR {column} RLIKE {pattern})"
    for rule in contract.get("rules", []):
        when = _rule_sql(rule["when"], contract["fields"])
        assertion = _rule_sql(rule["assert"], contract["fields"])
        result[rule.get("severity", "error")][rule["name"]] = (
            f"(NOT COALESCE(({when}), FALSE) OR COALESCE(({assertion}), FALSE))"
        )
    return result
