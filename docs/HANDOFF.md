# Handoff: ProcureLens portfolio project, Phase 4b next
20261125 · repo procurelens (local only, no remote) · branch main

## Goal
Data-management showcase for BE/FR data jobs: governed DECP (FR) + TED (BE) procurement warehouse, local DuckDB + dbt now, Databricks (Unity Catalog) in Phase 4, Power BI in Phase 5.

## Status
- Done: Phases 0-3, 4a (Databricks port compiled offline, bundle + Lakeflow pipeline written, not yet deployed). `dbt build` PASS 88 / WARN 2 / ERROR 0; pytest 87 pass; ruff + mypy clean.
- In progress: none.
- Blocked (user actions): verify the 200 `codex-draft` labels in `data/labels/supplier_pairs.csv` before quoting precision; KBO/BCE registration (optional); Databricks Free Edition workspace + run `databricks/notebooks/00_egress_check.py` (needed Phase 4).

## Next step
Phase 4b: once workspace exists, follow `databricks/README.md` (deploy bundle, upload bronze, run job) and fix runtime gaps. Databricks dbt lives in `.venv-dbx` (dbt-databricks 1.13.1); offline check: `dbt compile --no-populate-cache --target databricks` with dummy DATABRICKS_* env vars.

## Key files
- `docs/PLAN.md`: full plan; "Phase 0 findings" + "Progress log" hold every verified number and decision.
- `src/procurelens/ingestion/{decp,ted,common}.py`: bronze loads (partition per load_date, idempotent, `_row_hash`). DECP `--source latest` resolves daily URL.
- `src/procurelens/quality/contracts.py` + `contracts/*.yml`: YAML data contracts.
- `src/procurelens/resolution/evaluate.py`: `sample` / `score` for matching eval; output `docs/eval/supplier_matching_metrics.json`.
- `dbt/models/intermediate/int_supplier_{keys,match_candidates,matches}.sql`, `dbt/macros/name_similarity.sql`, `dbt/seeds/supplier_match_overrides.csv`, `mart_supplier_review_queue`, `dbt/snapshots/snap_supplier.yml`.
- `dbt/dbt_project.yml`: vars `cpv_divisions`, `value_outlier_eur`, `match_auto_threshold` 0.97, `match_review_threshold` 0.90.

## Decisions & gotchas
- ted.europa.eu XML is behind AWS WAF bot challenge: never bypass. TED = Search API v3 only.
- Primary source rule: DECP for FRA, TED for BEL; TED-FRA only for reconciliation. Never sum both.
- Recon 48.5 % (< 50 % warn) is real: DECP coverage gaps + single-CPV scope; kept as warn.
- Auto-merge only >= 0.97 with tie margin 0.02 and no short names; name-only -> name-only only for exact names with UNK country.
- Label CSVs contain names: gitignored (GDPR, sole traders).
- Bound tests use float tolerance.
- Codex: always run `codex exec ... < /dev/null` (otherwise hangs on "Reading additional input from stdin"). Codex sandbox cannot run `.venv`; Claude runs acceptance.
- Windows console: set `PYTHONIOENCODING=utf-8` when printing names.

## Resume
- Branch: `main`, no remote (CI never run on GitHub).
- Verify: `.venv\Scripts\python -m ruff check .` · `.venv\Scripts\python -m mypy src` · `.venv\Scripts\python -m pytest -q` · `cd dbt; ..\.venv\Scripts\dbt build --profiles-dir .`
- Rebuild data: `python -m procurelens.ingestion.decp --source latest --out data --load-date <today>` and `python -m procurelens.ingestion.ted --from 2024-01-01 --to <yesterday> --out data --load-date <today>`.
- Open question: push to GitHub (public repo) now?

## Resume prompt (paste into new chat)
> Continue ProcureLens in C:\Users\sarma\Documents\GitHub\Data\procurelens on branch main. Read docs/HANDOFF.md, then docs/PLAN.md "Progress log". Next: Phase 4b deploy to Databricks. Codex writes code (run with `< /dev/null`), you review and run acceptance; never bypass the TED WAF.
