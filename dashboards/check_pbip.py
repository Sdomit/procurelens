r"""Check the ProcureLens PBIP against its Parquet sources (stdlib + duckdb).

Run from the repository root:
    .venv\Scripts\python dashboards\check_pbip.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from pathlib import Path

import duckdb


TABLES = {
    "dim_buyer", "dim_supplier", "dim_cpv_division", "dim_date", "fct_award_line",
    "mart_market_concentration", "mart_market_concentration_country",
    "mart_competition", "mart_buyer_dependency", "mart_new_entrants", "mart_dq_scorecard",
}
POLISH_MEASURES = {
    "fct_award_line": {"New Supplier Share Latest Year"},
    "mart_market_concentration_country": {
        "Average HHI", "HHI Award Lines", "HHI Value Coverage %", "HHI Supplier Coverage %",
    },
    "mart_buyer_dependency": {
        "Buyer Top Supplier Share", "Buyer Award Lines", "Buyer Value Coverage %", "Buyer Supplier Coverage %", "Top Supplier Value EUR",
    },
    "mart_dq_scorecard": {"Pass Checks", "Warn Checks", "Fail Checks", "Total Checks"},
}
TYPES = {
    "VARCHAR": ("string", "type text"), "INTEGER": ("int64", "Int64.Type"),
    "BIGINT": ("int64", "Int64.Type"), "DOUBLE": ("double", "type number"),
    "BOOLEAN": ("boolean", "type logical"), "DATE": ("dateTime", "type date"),
}
IDENTIFIER = r"(?:'(?:[^']|'')+'|[^\s=]+)"


def unquote(value: str) -> str:
    value = value.strip()
    return value[1:-1].replace("''", "'") if value.startswith("'") else value


def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        assert key not in result, f"Duplicate JSON key: {key}"
        result[key] = value
    return result


def check_visual_refs(node: object, tables: dict, aliases: dict | None = None) -> int:
    """Resolve both standalone Entity references and query-local Source aliases."""
    count = 0
    aliases = dict(aliases or {})
    if isinstance(node, list):
        return sum(check_visual_refs(value, tables, aliases) for value in node)
    if not isinstance(node, dict):
        return 0
    for source in node.get("From", []):
        if "Entity" in source:
            aliases[source["Name"]] = source["Entity"]
    if "Entity" in node:
        assert node["Entity"] in tables, f"Unknown Entity: {node['Entity']}"
        count += 1
    for kind, member_set in (("Column", "columns"), ("Measure", "measures")):
        field = node.get(kind)
        if not isinstance(field, dict) or "Property" not in field:
            continue
        source = field.get("Expression", {}).get("SourceRef", {})
        entity = source.get("Entity") or aliases.get(source.get("Source"))
        assert entity in tables, f"Unresolved {kind} source: {source}"
        assert field["Property"] in tables[entity][member_set], (
            f"Unknown {kind}: {entity}.{field['Property']}"
        )
        count += 1
    for value in node.values():
        count += check_visual_refs(value, tables, aliases)
    return count


def main() -> None:
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-folder", type=Path, default=base.parent / "data" / "export")
    args = parser.parse_args()
    model = base / "ProcureLens.SemanticModel" / "definition"
    report = base / "ProcureLens.Report"
    json_files = []
    docs = {}
    for file in sorted(base.rglob("*")):
        if not file.is_file() or ".pbip-validation" in file.relative_to(base).parts:
            continue
        if file.suffix.lower() in {".json", ".pbip", ".pbir", ".pbism"} or file.name == ".platform":
            docs[file] = json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=reject_duplicate_keys)
            json_files.append(file)
    assert json_files, "No project JSON files"
    paths = sorted((model / "tables").glob("*.tmdl"))
    assert {p.stem for p in paths} == TABLES, "Expected exactly the 11 allowlisted tables"
    tables = {}
    all_lineages = set()
    source_count = 0
    connection = duckdb.connect(":memory:")
    for file in paths:
        text = file.read_text(encoding="utf-8")
        name = unquote(re.search(rf"^table\s+({IDENTIFIER})\s*$", text, re.M).group(1))
        assert name == file.stem
        parquet = (args.export_folder / f"{name}.parquet").resolve()
        assert parquet.is_file(), f"Missing Parquet: {parquet}"
        literal_path = parquet.as_posix().replace("'", "''")
        actual = {row[0]: row[1] for row in connection.execute(
            f"describe select * from '{literal_path}'"
        ).fetchall()}
        columns = {}
        for match in re.finditer(rf"^\tcolumn\s+({IDENTIFIER})\s*\n((?:\t\t[^\n]*\n|\s*\n)*)", text, re.M):
            col, body = unquote(match.group(1)), match.group(2)
            source = re.search(r"^\t\tsourceColumn:\s*(.+)$", body, re.M)
            dtype = re.search(r"^\t\tdataType:\s*(\w+)$", body, re.M)
            summary = re.search(r"^\t\tsummarizeBy:\s*(\w+)$", body, re.M)
            assert source and dtype and summary, f"Incomplete column metadata: {name}.{col}"
            source_name = unquote(source.group(1))
            assert source_name in actual, f"Unknown sourceColumn: {name}.{source_name}"
            assert actual[source_name] in TYPES, f"Unsupported source type: {actual[source_name]}"
            expected, mtype = TYPES[actual[source_name]]
            assert dtype.group(1) == expected, f"Type mismatch: {name}.{col}"
            assert f'{{"{source_name}", {mtype}}}' in text, f"Missing M type: {name}.{col}"
            assert summary.group(1) == "none", f"Unexpected implicit aggregation: {name}.{col}"
            columns[col] = source_name
            source_count += 1
        assert set(columns.values()) == set(actual), f"Missing source columns in {name}"
        assert "\t\tmode: import" in text
        assert f'Parquet.Document(File.Contents(ExportFolder & "\\{name}.parquet"))' in text
        assert "Table.TransformColumnTypes" in text
        for lineage in re.findall(r"lineageTag:\s*([^\s]+)", text):
            uuid.UUID(lineage)
            assert lineage not in all_lineages, "Duplicate lineageTag"
            all_lineages.add(lineage)
        found_measures = set(unquote(n) for n in re.findall(rf"^\tmeasure\s+({IDENTIFIER})\s*=", text, re.M))
        tables[name] = {"columns": set(columns), "measures": found_measures}
    connection.close()
    assert len(tables["fct_award_line"]["measures"]) == 11 + len(POLISH_MEASURES["fct_award_line"])
    for name, table in tables.items():
        expected = POLISH_MEASURES.get(name, set())
        if name == "fct_award_line":
            assert expected <= table["measures"], f"Missing polish measures: {name}"
        else:
            assert table["measures"] == expected, f"Unexpected mart measures: {name}"
    spec = (base / "POWERBI.md").read_text(encoding="utf-8")
    fact_text = (model / "tables" / "fct_award_line.tmdl").read_text(encoding="utf-8")
    for dax in re.findall(r"```dax\n(.*?)\n```", spec, re.S):
        name, expression = dax.split("=", 1)
        pattern = rf"^\tmeasure '{re.escape(name.strip())}' =\n(.*?)\n\t\tformatString: ([^\n]+)"
        found = re.search(pattern, fact_text, re.M | re.S)
        assert found, f"Missing measure: {name.strip()}"
        restored = "\n".join(line.removeprefix("\t\t\t") for line in found.group(1).splitlines())
        assert restored == expression.strip(), f"DAX differs from POWERBI.md: {name.strip()}"
        expected_fmt = '0.0"%"' if "Coverage" in name else (
            "0.0%" if name.strip() in {"Single-Bid Rate", "Top-1 Share", "New Supplier Share", "YoY Total Value %"} else "#,0"
        )
        assert found.group(2) == expected_fmt, f"Wrong format: {name.strip()}"
    relationship_text = (model / "relationships.tmdl").read_text(encoding="utf-8")
    endpoints = re.findall(r"fromColumn: ([^\n]+)\n\tfromCardinality: many\n\ttoColumn: ([^\n]+)", relationship_text)
    assert set(endpoints) == {
        ("fct_award_line.buyer_key", "dim_buyer.buyer_key"),
        ("fct_award_line.supplier_key", "dim_supplier.supplier_key"),
        ("fct_award_line.cpv_division", "dim_cpv_division.cpv_division"),
        ("fct_award_line.award_date", "dim_date.date_day"),
    }
    assert len(endpoints) == 4 and relationship_text.count("crossFilteringBehavior: oneDirection") == 4
    model_text = (model / "model.tmdl").read_text(encoding="utf-8")
    assert "culture: en-US" in model_text and "__PBI_TimeIntelligenceEnabled = 0" in model_text
    date_text = (model / "tables" / "dim_date.tmdl").read_text(encoding="utf-8")
    assert "dataCategory: Time" in date_text and "\t\tisKey" in date_text
    refs = 0
    visuals = [p for p in docs if p.name == "visual.json"]
    for file in visuals:
        refs += check_visual_refs(docs[file], tables)
        assert not re.search(r'"Property"\s*:\s*"(?:buyer_name|supplier_name)"',
                             json.dumps(docs[file])), f"Names exposed: {file}"
    pages = [p for p in docs if p.name == "page.json"]
    assert {docs[p]["displayName"] for p in pages} == {
        "Market Overview", "Competition", "Supplier & Buyer Relationships", "Data Quality"
    }
    for file in pages:
        data = docs[file]
        assert (data["width"], data["height"]) == (1280, 720)
        check_visual_refs(data, tables)
        page_visuals = [docs[p] for p in visuals if file.parent in p.parents]
        assert len(page_visuals) <= 11, f"More than 11 visuals on {data['displayName']}"
        assert sum(v["visual"]["visualType"] == "card" for v in page_visuals) == 4, (
            f"Expected four KPI cards on {data['displayName']}"
        )
        assert sum(v["visual"]["visualType"] == "tableEx" for v in page_visuals) <= 1, (
            f"More than one table on {data['displayName']}"
        )
        visual_ids = {v["name"] for v in page_visuals}
        for interaction in data.get("visualInteractions", []):
            assert {interaction["source"], interaction["target"]} <= visual_ids, (
                f"Stale visual interaction on {data['displayName']}"
            )
        boxes = [v["position"] for v in page_visuals]
        for i, box in enumerate(boxes):
            assert box["width"] > 0 and box["height"] > 0
            assert box["x"] >= 24 and box["y"] >= 24
            assert box["x"] + box["width"] <= 1256 and box["y"] + box["height"] <= 696
            for other in boxes[i + 1:]:
                overlap = (box["x"] < other["x"] + other["width"] and other["x"] < box["x"] + box["width"]
                           and box["y"] < other["y"] + other["height"] and other["y"] < box["y"] + box["height"])
                assert not overlap, f"Overlapping visuals on {data['displayName']}"
    binding = docs[report / "definition.pbir"]["datasetReference"]
    assert binding == {"byPath": {"path": "../ProcureLens.SemanticModel"}}
    report_doc = docs[report / "definition" / "report.json"]
    custom_theme = report_doc["themeCollection"]["customTheme"]
    assert custom_theme["type"] == "RegisteredResources"
    package = next(p for p in report_doc["resourcePackages"] if p["name"] == "RegisteredResources")
    item = next(i for i in package["items"] if i["name"] == custom_theme["name"])
    assert item["type"] == "CustomTheme"
    assert report / "StaticResources" / package["name"] / item["path"] in docs
    print(f"OK: {len(json_files)} JSON documents, {len(tables)} tables, {source_count} source columns, "
          f"11 verbatim measures + {sum(map(len, POLISH_MEASURES.values()))} polish measures, "
          f"{len(pages)} pages, {len(visuals)} visuals, {refs} model references; "
          f"at most 11 visuals per page, no overlaps, 24px margins.")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, ValueError, duckdb.Error) as error:
        print(f"PBIP check failed: {error}", file=sys.stderr)
        sys.exit(1)
