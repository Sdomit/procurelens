# ProcureLens

Public procurement intelligence for France and Belgium: a governed, tested data platform that
answers **where a new IT / audiovisual supplier can realistically compete**.

Runs locally (Python, DuckDB, dbt) and on Databricks (Unity Catalog, Delta, Lakeflow, Jobs)
from the same code.

> Status: local warehouse and Databricks deployment done; Phase 5 presentation layer.
> See [docs/PLAN.md](docs/PLAN.md).

## Data sources

- DECP consolidated, French award data (data.gouv.fr)
- TED Search API v3, EU notices (ted.europa.eu)
- SIRENE (INSEE) and KBO/BCE company registers
- CPV 2008 classification

## What this project demonstrates

Data contracts, data quality testing, entity resolution / master data, SCD2 history, lineage,
governance and GDPR masking, source reconciliation, dimensional modelling, Power BI.

## App and BI

Run the Streamlit explorer against the local gold warehouse (PowerShell, repository root):

```powershell
pip install -e .[dev,app]
streamlit run app/streamlit_app.py
```

To use Databricks instead, configure the backend before starting Streamlit:

```powershell
pip install -e .[databricks]
$env:PROCURELENS_BACKEND="databricks"
$env:DATABRICKS_SERVER_HOSTNAME="dbc-ce6ea394-bda4.cloud.databricks.com"
$env:DATABRICKS_HTTP_PATH="/sql/1.0/warehouses/95cb8d62696dc541"
$env:PROCURELENS_CATALOG="workspace"
streamlit run app/streamlit_app.py
```

Authentication uses OAuth by default, or `DATABRICKS_TOKEN` when set. Supplier-name masks from
Databricks are preserved. The app reads gold marts and dimensions; France = DECP, Belgium = TED.

Export gold tables for local Power BI import:

```powershell
python -m procurelens.export --db data/procurelens.duckdb --out data/export
```

See [Power BI setup, measures and KPI verification](dashboards/POWERBI.md).

## Dev

Windows, Python 3.11 (PowerShell), from the repository root:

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

Omit --fixture from the TED command to query the API in calendar-month windows. To use another
bronze directory or database, set PROCURELENS_DATA and PROCURELENS_DB to absolute paths
before running dbt. Skip the dbt integration test with python -m pytest -q -m "not dbt".

Resolve the current daily DECP resource and, after building dbt, sample supplier pairs for review:

```powershell
python -m procurelens.ingestion.decp --source latest --out data --load-date 2026-11-20
python -m procurelens.resolution.evaluate sample --db data/procurelens.duckdb --out data/labels/supplier_pairs.csv --n 200 --seed 42
python -m procurelens.resolution.evaluate score --labels data/labels/supplier_pairs.csv --out docs/eval/supplier_matching_metrics.json
```

Fill `label` with `match`, `non_match` or `unsure` and record `labeller`. Label CSVs contain
names and stay in gitignored `data/labels/`; metrics JSON contains only counts and metrics.
Recall is relative to labelled matches in the stratified sample, not all true supplier pairs.
Review proposals in `mart_supplier_review_queue`; paste reviewed seed lines into
`dbt/seeds/supplier_match_overrides.csv`, fill the review metadata, and rebuild dbt.

The committed DECP fixture masks supplier and buyer names because sole traders can be natural persons.
The TED fixture contains synthetic companies and identifiers.
Regenerate the DECP fixture from a local sample with:

```powershell
python -m procurelens.privacy make-fixture --source data/sample/decp_sample.parquet --out tests/fixtures/decp_fixture.parquet --rows 500
```
