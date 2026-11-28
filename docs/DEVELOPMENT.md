# Development

Windows, Python 3.11 (PowerShell), from the repository root.

## Setup and local build

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .[dev]
python -m procurelens.ingestion.decp --source tests/fixtures/decp_fixture.parquet --out data --load-date 2026-11-19
python -m procurelens.ingestion.ted --from 2025-01-01 --to 2025-01-31 --out data --load-date 2026-11-19 --fixture tests/fixtures/ted_search_page.json
cd dbt; dbt build --profiles-dir .
cd ..
python -m pytest -q
python -m ruff check .
python -m mypy src
```

Omit `--fixture` from the TED command to query the API in calendar-month windows. To use another
bronze directory or database, set `PROCURELENS_DATA` and `PROCURELENS_DB` to absolute paths
before running dbt. Skip the dbt integration test with `python -m pytest -q -m "not dbt"`.

## Real data

Resolve the current daily DECP resource (the data.gouv.fr URL changes every day):

```powershell
python -m procurelens.ingestion.decp --source latest --out data --load-date 2026-11-20
```

## Supplier matching evaluation

After building dbt, sample supplier pairs for review and score them:

```powershell
python -m procurelens.resolution.evaluate sample --db data/procurelens.duckdb --out data/labels/supplier_pairs.csv --n 200 --seed 42
python -m procurelens.resolution.evaluate score --labels data/labels/supplier_pairs.csv --out docs/eval/supplier_matching_metrics.json
```

Fill `label` with `match`, `non_match` or `unsure` and record `labeller`. Label CSVs contain
names and stay in gitignored `data/labels/`; metrics JSON contains only counts and metrics.
Recall is relative to labelled matches in the stratified sample, not all true supplier pairs.
Review proposals in `mart_supplier_review_queue`; paste reviewed seed lines into
`dbt/seeds/supplier_match_overrides.csv`, fill the review metadata, and rebuild dbt.

## Fixtures and privacy

The committed DECP fixture masks supplier and buyer names because sole traders can be natural persons.
The TED fixture contains synthetic companies and identifiers. Regenerate the DECP fixture from a
local sample with:

```powershell
python -m procurelens.privacy make-fixture --source data/sample/decp_sample.parquet --out tests/fixtures/decp_fixture.parquet --rows 500
```

## App against Databricks

```powershell
pip install -e .[databricks]
$env:PROCURELENS_BACKEND="databricks"
$env:DATABRICKS_SERVER_HOSTNAME="<workspace-host>.cloud.databricks.com"
$env:DATABRICKS_HTTP_PATH="/sql/1.0/warehouses/<warehouse-id>"
$env:PROCURELENS_CATALOG="workspace"
streamlit run app/streamlit_app.py
```

Authentication uses OAuth by default, or `DATABRICKS_TOKEN` when set. Supplier-name masks from
Databricks are preserved.

## Power BI export

```powershell
python -m procurelens.export --db data/procurelens.duckdb --out data/export
```

See [dashboards/POWERBI.md](../dashboards/POWERBI.md). Databricks deployment runbook:
[databricks/README.md](../databricks/README.md).
