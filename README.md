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
