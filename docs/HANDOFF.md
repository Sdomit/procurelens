# Handoff: ProcureLens portfolio project, Phase 6 next
20261128 · repo procurelens (local only, no remote) · branch main

## Goal
Data-management showcase for BE/FR data jobs: governed DECP (FR) + TED (BE) procurement warehouse, local DuckDB + dbt, deployed to Databricks Free Edition (Unity Catalog), Power BI + Streamlit in Phase 5.

## Status
- Done: Phases 0-3, 4a, 4b, 5. Databricks job `procurelens_daily` (Lakeflow bronze + dbt build) runs green; row counts and scorecard equal DuckDB. Local: `dbt build` PASS 90 / WARN 2 / ERROR 0; pytest 95 pass. Phase 5: Streamlit app, country HHI mart, Parquet export, Power BI doc.
- In progress: none.
- Blocked (user actions): verify the 200 `codex-draft` labels in `data/labels/supplier_pairs.csv` before quoting precision; KBO/BCE registration (optional); optionally create group `procurelens_reviewers` to see unmasked gold names; build the .pbix from `dashboards/POWERBI.md`; redeploy bundle so `mart_market_concentration_country` exists on Databricks.

## Next step
Phase 6 polish: README walkthrough, 3-min video, limitations, case study. Optional: try the app against Databricks (`$env:PROCURELENS_BACKEND="databricks"`, `pip install -e .[databricks]`).

## Databricks
- Workspace `https://dbc-ce6ea394-bda4.cloud.databricks.com`, CLI profile DEFAULT (OAuth). CLI exe: `C:\Users\sarma\AppData\Local\Microsoft\WinGet\Packages\Databricks.DatabricksCLI_Microsoft.Winget.Source_8wekyb3d8bbwe\databricks.exe` (not on PATH; Bash cannot find it).
- Warehouse `95cb8d62696dc541` -> `$env:BUNDLE_VAR_warehouse_id`. Catalog `workspace` (Free Edition cannot create catalogs via CLI).
- Flow: `bundle deploy --auto-approve` -> `fs cp -r data/bronze dbfs:/Volumes/workspace/raw/landing --overwrite` -> `bundle run procurelens_daily`.

## Key files
- `docs/PLAN.md`: full plan; "Phase 0 findings" + "Progress log" hold every verified number and decision.
- `databricks.yml`, `databricks/pipelines/bronze.py`, `databricks/README.md`: bundle, Lakeflow bronze, runbook.
- `dbt/macros/{jaro_winkler_udf,supplier_mask,portability,supplier_resolution}.sql`: Databricks dispatch, UC Python UDF, mask.
- `src/procurelens/quality/expectations.py` + `contracts/*.yml`: contracts -> Spark expectations.
- `app/streamlit_app.py`, `src/procurelens/app/data.py` (gold-only loader + rollups), `src/procurelens/export.py`, `dashboards/POWERBI.md`, `dbt/macros/market_concentration.sql`.

## Decisions & gotchas
- ted.europa.eu XML is behind AWS WAF bot challenge: never bypass. TED = Search API v3 only.
- Primary source rule: DECP for FRA, TED for BEL; TED-FRA only for reconciliation. Never sum both.
- Column masks gold only; silver unmasked (dbt computes on names). Masks survive table rebuilds: removing one from YAML needs `ALTER ... DROP MASK`.
- Bundle dev target is plain (development mode prefixes schema names).
- Label CSVs contain names: gitignored (GDPR, sole traders).
- Codex: always `codex exec ... < /dev/null`. Codex sandbox cannot run `.venv`; Claude runs acceptance.
- Windows console: `PYTHONIOENCODING=utf-8` when printing names.
- App: never average rates across regions; recompute from counts. HHI never summed: use country mart or DAX measure.
- Run app: `pip install -e .[dev,app]` then `streamlit run app/streamlit_app.py`.

## Resume
- Verify: `.venv\Scripts\python -m ruff check .` · `.venv\Scripts\python -m mypy src` · `.venv\Scripts\python -m pytest -q` · `cd dbt; ..\.venv\Scripts\dbt build --profiles-dir .`
- Open question: push to GitHub (public repo) now?

## Resume prompt (paste into new chat)
> Continue ProcureLens in C:\Users\sarma\Documents\GitHub\Data\procurelens on branch main. Read docs/HANDOFF.md, then docs/PLAN.md "Progress log". Next: Phase 6 (polish). Codex writes code (run with `< /dev/null`), you review and run acceptance; never bypass the TED WAF.
