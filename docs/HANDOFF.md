# Handoff: ProcureLens portfolio project, Phase 6 done
20261128 · repo procurelens · branch main · public at https://github.com/Sdomit/procurelens (origin)

## Goal
Data-management showcase for BE/FR data jobs: governed DECP (FR) + TED (BE) procurement warehouse, local DuckDB + dbt, deployed to Databricks Free Edition (Unity Catalog), Streamlit + Power BI.

## Status
- Done: Phases 0-6. Phase 6 = docs only: README landing page (FR summary, Mermaid, key results, screenshots, governance), `docs/{DEVELOPMENT,LIMITATIONS,CASE_STUDY,VIDEO_SCRIPT}.md`, `docs/img/01-05_*.png`.
- 2026-11-28: bundle redeployed, `procurelens_daily` SUCCESS; `mart_market_concentration_country` 24 rows on Databricks = DuckDB. README Mermaid switched to top-down (LR was unreadable on GitHub).
- Checks: dbt build PASS 90 / WARN 2 / ERROR 0 (Phase 5, unchanged); pytest 95; ruff clean.
- Blocked (user actions): GitHub account billing lock (CI cannot run yet); verify the 200 `codex-draft` labels in `data/labels/supplier_pairs.csv` before quoting precision; record the video from `docs/VIDEO_SCRIPT.md`; install Power BI Desktop and build the .pbix from `dashboards/POWERBI.md`; publish `docs/LINKEDIN_POST.md` draft; optional group `procurelens_reviewers`, KBO/BCE registration.

## Next step
After labels are verified: run `evaluate score`, add precision/recall to README key results and remove the "not quoted" lines in README, LIMITATIONS, CASE_STUDY. Then: work the review queue below 2,000, enable CI once GitHub is unlocked.

## Databricks
- Workspace `https://dbc-ce6ea394-bda4.cloud.databricks.com`, CLI profile DEFAULT (OAuth). CLI exe: `C:\Users\sarma\AppData\Local\Microsoft\WinGet\Packages\Databricks.DatabricksCLI_Microsoft.Winget.Source_8wekyb3d8bbwe\databricks.exe` (not on PATH; Bash cannot find it).
- Warehouse `95cb8d62696dc541` -> `$env:BUNDLE_VAR_warehouse_id`. Catalog `workspace`.
- Flow: `bundle deploy --auto-approve` -> `fs cp -r data/bronze dbfs:/Volumes/workspace/raw/landing --overwrite` -> `bundle run procurelens_daily`.

## Key files
- `README.md`, `docs/LIMITATIONS.md`, `docs/CASE_STUDY.md`, `docs/VIDEO_SCRIPT.md`, `docs/DEVELOPMENT.md`.
- `docs/PLAN.md`: "Phase 0 findings" + "Progress log" hold every verified number and decision.
- `databricks.yml`, `databricks/pipelines/bronze.py`, `databricks/README.md`.
- `app/streamlit_app.py`, `src/procurelens/app/data.py`, `dashboards/POWERBI.md`.

## Decisions & gotchas
- Never bypass the ted.europa.eu WAF. TED = Search API v3 only.
- DECP for FRA, TED for BEL; TED-FRA only for reconciliation. Never sum both.
- Masks gold only (silver mask broke matching). Label CSVs gitignored (GDPR); never show names in screenshots/video.
- Screenshots: launch config `procurelens-app` in `C:\Users\sarma\Documents\GitHub\Data\.claude\launch.json` (port 8502), Playwright MCP at 1440x900, wait ~20 s for first load.
- All code via Codex (`codex exec ... < /dev/null`); Claude reviews and runs checks. Windows: `PYTHONIOENCODING=utf-8`.

## Resume
- Verify: `.venv\Scripts\python -m ruff check .` · `.venv\Scripts\python -m mypy src` · `.venv\Scripts\python -m pytest -q` · `cd dbt; ..\.venv\Scripts\dbt build --profiles-dir .`

## Resume prompt (paste into new chat)
> Continue ProcureLens in C:\Users\sarma\Documents\GitHub\Data\procurelens on branch main. Read docs/HANDOFF.md, then docs/PLAN.md "Progress log". Phases 0-6 done. Next: quote matching precision once labels are human-verified, shrink review queue, enable CI. Codex writes code (`< /dev/null`), you review and run acceptance; never bypass the TED WAF.
