# ProcureLens

Public procurement intelligence for France and Belgium: a governed, tested data platform that
answers **where a new IT / audiovisual supplier can realistically compete**.

Runs locally (Python, DuckDB, dbt) and on Databricks (Unity Catalog, Delta, Lakeflow, Jobs)
from the same code.

> Status: planning. See [docs/PLAN.md](docs/PLAN.md).

## Data sources

- DECP consolidated, French award data (data.gouv.fr)
- TED Search API v3, EU notices (ted.europa.eu)
- SIRENE (INSEE) and KBO/BCE company registers
- CPV 2008 classification

## What this project demonstrates

Data contracts, data quality testing, entity resolution / master data, SCD2 history, lineage,
governance and GDPR masking, source reconciliation, dimensional modelling, Power BI.

## Dev

Windows, Python 3.11 (PowerShell), from the repository root:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .[dev]
python -m procurelens.ingestion.decp --source tests/fixtures/decp_fixture.parquet --out data --load-date 2026-11-19
python -m pytest -q
python -m ruff check .
python -m mypy src
```

The committed fixture masks supplier and buyer names because sole traders can be natural persons.
Regenerate it from a local sample with:

```powershell
python -m procurelens.privacy make-fixture --source data/sample/decp_sample.parquet --out tests/fixtures/decp_fixture.parquet --rows 500
```
