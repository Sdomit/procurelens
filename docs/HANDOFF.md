# Handoff: ProcureLens portfolio project, Phase 3 next
20261119-155029 · repo procurelens (local only, no remote) · branch main

## Goal
Data-management showcase for BE/FR data jobs: governed DECP (FR) + TED (BE) procurement warehouse, local DuckDB + dbt now, Databricks (Unity Catalog) in Phase 4, Power BI in Phase 5.

## Status
- Done: Phases 0, 1a, 1b, 2 (all committed, clean tree). Real data loaded; `dbt build` PASS 53 / WARN 2 / ERROR 0; pytest 30 pass; ruff + mypy clean.
- In progress: none.
- Blocked (user actions): KBO/BCE registration (needed Phase 3 BE matching, optional); Databricks Free Edition workspace + run `databricks/notebooks/00_egress_check.py` (needed Phase 4).

## Next step
Phase 3: fuzzy matching for 12,273 name-only suppliers (rapidfuzz or DuckDB `jaro_winkler_similarity`, same country, review queue) + hand-labelled 200-row eval set with precision/recall; investigate `ted_fr_recon_match_pct` 41.7 % (< 50 % threshold).

## Key files
- `docs/PLAN.md`: full plan; "Phase 0 findings" + "Progress log" hold every verified number and decision.
- `src/procurelens/ingestion/{decp,ted,common}.py`: bronze loads (partition per load_date, idempotent, `_row_hash`).
- `src/procurelens/quality/contracts.py` + `contracts/*.yml`: YAML data contracts in DuckDB SQL (schema error = reject, row error = quarantine, warn = count).
- `src/procurelens/privacy.py`: masked test fixture (names hashed; sole traders = personal data).
- `dbt/models/{staging,intermediate,marts}`, `dbt/models/_gold_models.yml`: star schema, KPI marts, `mart_dq_scorecard`.
- `dbt/dbt_project.yml`: vars `cpv_divisions`, `value_outlier_eur` (100M EUR).

## Decisions & gotchas
- ted.europa.eu XML is behind AWS WAF bot challenge: never bypass. TED = Search API v3 only; `pairing_status` gates per-supplier values (61.9 % notices usable).
- Primary source rule: DECP for FRA, TED for BEL; TED-FRA only for reconciliation. Never sum both.
- DECP grain = contract x supplier x modification; use `is_current_version`; natural key not unique (dedupe in int, flag in stg).
- Values > 100M EUR = `outlier`, excluded from value KPIs (found 15.1 bn EUR TED line distorting BE IT HHI).
- Staging is tables, not views (views kept relative bronze path, DB unreadable outside `dbt/`).
- Phase 4 debt: DuckDB-only SQL (`strip_accents`, `regexp_full_match`, `* exclude`, `list_filter`) needs `adapter.dispatch`.
- Codex sandbox cannot run `.venv` Python on this machine: Codex writes, Claude runs acceptance. Codex left an undeletable `%TEMP%\pytest-of-sarma`; pytest uses `--basetemp=.pytest_tmp`.
- `data/` and `data/sample/` are gitignored (bronze ~minutes to rebuild: DECP 95 s, TED 8 min).

## Resume
- Branch: `main`, all committed, no remote (CI workflow never run on GitHub).
- Verify: `.venv\Scripts\python -m ruff check .` · `.venv\Scripts\python -m mypy src` · `.venv\Scripts\python -m pytest -q` · `cd dbt; ..\.venv\Scripts\dbt build --profiles-dir .`
- Rebuild data if missing: `python -m procurelens.ingestion.decp --source <data.gouv decp.parquet URL> --out data --load-date <today>` and `python -m procurelens.ingestion.ted --from 2024-01-01 --to <yesterday> --out data --load-date <today>`.
- Open questions: push to GitHub (public repo) now or after Phase 3?

## Resume prompt (paste into new chat)
> Continue ProcureLens in C:\Users\sarma\Documents\GitHub\Data\procurelens on branch main. Read docs/HANDOFF.md, then docs/PLAN.md "Progress log". Next: Phase 3 (fuzzy supplier matching + 200-row labelled eval set + investigate TED-FR/DECP reconciliation gap 41.7 %). Codex writes code, you review and run acceptance; never bypass the TED WAF.
