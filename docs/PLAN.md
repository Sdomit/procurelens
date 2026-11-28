# ProcureLens: Project Plan

Status: planning, v0.1 (2026-11-19)
Owner: portfolio project, independent

## 1. Pitch (30 seconds)

ProcureLens turns messy public-procurement records from France and Belgium into a governed,
tested, analytics-ready warehouse, then answers one business question:

> **"In which public IT / audiovisual markets can a new supplier realistically compete?"**

It runs two ways from the same code:

- **Local**: Python + DuckDB + dbt. Free, reproducible, runs in CI.
- **Cloud**: Databricks (Free Edition): Unity Catalog, Delta medallion layers, Lakeflow pipeline,
  Jobs, lineage, governed tables, served to Power BI.

The showcase is **data management**, not just dashboards: contracts, quality, master data,
lineage, governance, privacy, reconciliation, documented limitations.

## 2. Why this project (decision record)

| Option | Data mgmt depth | Databricks fit | Hiring signal BE/FR | Verdict |
|---|---|---|---|---|
| ProcureLens | Very high (MDM, quality, governance, PII, 2 sources to reconcile) | High (medallion, UC, lineage) | Analyst + AE + DE | **Chosen** |
| Data Black Box | High (observability) | High | DE only | Ideas folded in (section 8) |
| RenderShift | Medium | Medium | Niche | Second project later |

## 3. Business questions and KPIs

| # | Question | KPI | Grain |
|---|---|---|---|
| Q1 | How concentrated is each market? | HHI on awarded value, top-3 supplier share | CPV division x region x year |
| Q2 | How competitive are procedures? | Single-bid rate (`offresRecues = 1`), median bids | CPV x buyer type x year |
| Q3 | Do new suppliers get in? | New-supplier share (first award ever seen in window) | CPV x year |
| Q4 | Do SMEs win? | SME share of awards (from SIRENE size class) | CPV x region |
| Q5 | Which buyers depend on one supplier? | Buyer dependency = top supplier share of buyer spend | Buyer x year |
| Q6 | How trustworthy is each number? | Coverage %: value present, bids present, supplier ID valid | Every KPI |

Rules (non-negotiable, written into `docs/limitations.md`):
- Award notice value is not money paid.
- Missing value / missing bid count is NULL, never 0. Every KPI ships with its coverage %.
- Concentration is a market-structure signal, not evidence of wrongdoing.
- Frameworks (accords-cadres) report max values, flagged and excluded from HHI by default.

## 4. Data sources

| Source | Content | Format / access | Role |
|---|---|---|---|
| **DECP consolidated** (data.gouv.fr) | French award "essential data": buyer SIRET, supplier IDs, amount, procedure, bids received, CPV | Parquet + CSV, daily refresh | Primary fact source (FR) |
| **TED Search API v3** (`POST /v3/notices/search`) | EU-threshold notices, BE + FR, eForms since 2023 | JSON, no auth, max 250/page, 15k per query | Primary for BE, cross-check for FR |
| **SIRENE stock** (INSEE, data.gouv.fr) | Company legal unit: name, NAF sector, size class, status | Parquet/CSV | Dropped from MVP: DECP already carries size class + NAF (see Phase 0) |
| **KBO/BCE open data** (Belgium) | Enterprise numbers, names, NACE | CSV, free registration | Supplier enrichment (BE) |
| **CPV 2008 codes** | Procurement taxonomy | Static CSV | dbt seed |

Initial scope: 2024-01-01 to now, CPV divisions **48** (software), **72** (IT services),
**92** (audiovisual/recreational), **79** (business services) as comparison.

### Phase 0 findings (2026-11-19)

Samples (gitignored until PII masking exists): `data/sample/decp_sample.parquet` (5,000 rows,
in-scope reservoir sample, seed 42), `data/sample/ted_be_cpv72_sample.json` (30 BE award notices).

**DECP consolidated** (`decp.parquet`, 277 MB, 3,397,932 rows, 66 columns, daily build by
[decp-processing](https://github.com/ColinMaudry/decp-processing)):
- [x] Key columns: `uid` (contract), `titulaire_id` + `titulaire_typeIdentifiant`, `titulaire_nom`,
  `acheteur_id`/`acheteur_nom`, `montant`, `montant_rationalise`, `montant_anomalie`, `offresRecues`,
  `codeCPV`, `procedure`, `nature`, `idAccordCadre`, `dateNotification`, `modification_id`,
  `donneesActuelles`, `typeGroupementOperateurs`, `sourceDataset`.
- [x] Already enriched upstream from SIRENE: `titulaire_categorie` (PME/ETI/GE), `titulaire_activite_code` (NAF),
  geo for buyer and supplier. **Decision: drop SIRENE ingestion from MVP**; document that enrichment is upstream.
- [x] Scope (CPV 48/72/79/92, notified >= 2024-01-01): 118,541 rows, 76,781 distinct `uid`.
  Grain is NOT one row per contract: one row per contract x supplier x modification.
  `donneesActuelles = true` marks the current version (88,888 rows). Staging must model this.

| Quality finding (in scope) | Value | Consequence |
|---|---|---|
| `offresRecues` null | 25.0 % | Single-bid KPI needs coverage % |
| Rows with `offresRecues = 1` | 33.0 % | Strong Q2 signal, rows not contracts yet |
| `idAccordCadre` filled | 25.5 % | but `nature = 'Accord-cadre'` only 451 rows: inconsistent framework flag, derive from both |
| `montant_anomalie` suspect / aberrant | 2,811 / 1,013 | Exclude from value KPIs by default |
| `titulaire_typeIdentifiant` values | SIRET, TVA, HORS-UE, **HORS UE**, UE, IREP, `XXXXXXXXXXXXXXXX`, NULL (3,962) | Accepted-values contract + normalization |
| SIRET length != 14 | 975 x 15 chars, 532 x 5 chars | Contract test + quarantine / repair rule |
| `nature` casing | `Marché` vs `MARCHE`, `ACCORD-CADRE` | Normalize in staging |
| `titulaire_categorie` null | 7.7 % | SME KPI coverage |
| Value sum (rationalised) CPV 79 | 316 bn EUR over ~3 yrs | Implausible: includes framework ceilings, multi-row duplication. Proves why grain + framework handling matters |
| Sources mixed | `pes_marche_2024`, `decp_colmo`, `aws_marches-publics.info`, ... | Lineage to `sourceDataset` kept in silver |

**TED Search API v3** (`POST https://api.ted.europa.eu/v3/notices/search`, no auth, works):
- [x] Valid fields: `publication-number`, `notice-type` (`can-standard` = award), `buyer-name` (dict by language),
  `buyer-country` (**ISO3**: BEL, FRA), `winner-identifier`, `winner-name`, `winner-country`,
  `organisation-name-tenderer`, `tender-value`, `tender-value-cur`, `received-submissions-type-val`,
  `BT-13713-LotResult`, `contract-conclusion-date`, `classification-cpv`. `result-value-lot` returned nothing.
- [x] Volume: BE + FR, award notices, CPV 72, since 2024 = 5,702 notices (`72000000` and `72*` give the same count).
  Under the 15k per-query cap; split queries by country x year x CPV division.
- [x] **Lot pairing is broken in the flat search output**: notice 10705-2025 has 2 lot results, 12 winner IDs, 16 values.
  Arrays are not aligned. **Decision: search API for discovery only; parse eForms XML (`links.xml.MUL`) for award facts.**
- [x] In a 30-notice BE sample: 28 have `winner-identifier`, 24 have `tender-value`.
  Example winner ID `403262082` is a French SIREN (9 digits), so TED IDs can join DECP suppliers via SIREN = first 9 of SIRET.

**KBO/BCE** (Belgium):
- [x] Requires free registration at kbopub.economie.fgov.be; licence includes a "do not alter / distort" clause (secondary source, read original).
- [x] Open data covers **active entities only** and omits natural persons: closed suppliers will not match. Document as limitation.
- [ ] **User action**: register, read licence. Not blocking: deferred to Phase 3 (entity resolution).

**Databricks Free Edition egress**:
- [ ] **User action**: create workspace, run `databricks/notebooks/00_egress_check.py`, paste result here.
  Design still assumes egress is blocked (section 5.3).

## 5. Architecture

### 5.1 Logical flow (medallion)

```
           +-----------------+     +-----------------+     +------------------+
 DECP ---->|                 |     |                 |     |                  |
 TED  ---->|  BRONZE         |---->|  SILVER         |---->|  GOLD            |----> Power BI
 SIRENE -->|  raw, as-landed |     |  typed, cleaned,|     |  star schema +   |----> Streamlit
 KBO  ---->|  + load metadata|     |  deduped, MDM   |     |  KPI marts       |----> Databricks AI/BI
           +-----------------+     +-----------------+     +------------------+
                  |                        |                        |
                  +---- data contracts ----+---- dbt tests ---------+---- quality scorecard
                  +---------------- lineage (dbt docs + Unity Catalog) ----------------+
```

### 5.2 Physical: one codebase, two targets

| Concern | Local target | Databricks target |
|---|---|---|
| Storage | Parquet files + DuckDB file | Delta tables in Unity Catalog `procurelens.{bronze,silver,gold}` |
| Raw landing | `data/raw/<source>/<load_date>/` | UC Volume `/Volumes/procurelens/bronze/landing/` |
| Transform | `dbt-duckdb` | `dbt-databricks` (same models, `target: databricks`) |
| Heavy step | Python (DuckDB SQL) | PySpark notebook: entity resolution on full SIRENE |
| Streaming-ish ingest | n/a | Auto Loader inside one Lakeflow declarative pipeline (Free Edition allows one active per type) |
| Orchestration | GitHub Actions cron | Databricks Job (<= 5 concurrent tasks on Free Edition) |
| Deploy | `pip install -e .` | Databricks Asset Bundle (`databricks.yml`), deployed from CI |
| Governance | dbt docs, YAML descriptions | UC comments, tags (`pii`, `source`), lineage graph, grants |
| BI | Power BI on DuckDB export / Parquet | Power BI on SQL warehouse (2X-Small) + AI/BI dashboard |

dbt cross-engine rule: models use only ANSI SQL + `dbt_utils` macros; engine-specific bits go
in `macros/` with `adapter.dispatch`. CI runs DuckDB; Databricks run is a manual / scheduled job.

### 5.3 Hybrid ingestion (designed around Free Edition limits)

```
GitHub Actions (daily)                         Databricks
  python -m procurelens.ingestion.decp   -->   upload parquet to UC Volume (databricks SDK)
  python -m procurelens.ingestion.ted    -->       |
                                                   v
                                         Lakeflow pipeline: Auto Loader -> bronze Delta
                                                   v
                                         Job: dbt build --target databricks -> silver/gold
                                                   v
                                         Job: quality scorecard -> gold.dq_results
```

Python fetches (where internet works), Databricks processes (where compute and governance live).
This is a real pattern (ingest at the edge, govern in the lakehouse) and is an interview talking point.

## 6. Data model

### Staging (1:1 with source, renamed + typed)
`stg_decp__awards`, `stg_decp__award_suppliers`, `stg_ted__notices`, `stg_ted__awards`,
`stg_sirene__legal_units`, `stg_kbo__enterprises`, seed `cpv_codes`.

### Intermediate
- `int_suppliers_unified`: every supplier mention from every source, with ID type.
- `int_supplier_matches`: mention -> golden supplier, `match_method` (`siret_exact`, `kbo_exact`, `vat_exact`, `name_fuzzy`), `match_score`, `needs_review`.
- `int_awards_unified`: DECP + TED awards in one shape, `source_system`, dedup key for FR notices present in both.

### Gold (star schema)

```
                 dim_date
                    |
dim_buyer ---- fct_award_line ---- dim_supplier (SCD2 via dbt snapshot)
                    |
                 dim_cpv          dim_procedure
```

- `fct_award_line`: grain = one award x one supplier (co-contractors split, flagged `is_joint_award`).
  Measures: `awarded_amount_eur` (nullable), `bids_received` (nullable), `is_framework`.
- `dim_supplier`: golden record, `sme_flag`, `nace`, `country`, `is_natural_person` (PII handling).

### Marts
`mart_market_concentration`, `mart_competition`, `mart_buyer_dependency`, `mart_new_entrants`,
`mart_opportunity_explorer`, `mart_dq_scorecard`.

## 7. Data management features (the showcase)

| Capability | Implementation | Evidence in repo |
|---|---|---|
| Data contracts | YAML schema per source in `contracts/`, validated at landing (pandera or pydantic), breach = load quarantined | `contracts/*.yml`, quarantine table |
| Data quality | dbt generic + custom tests (SIRET Luhn check, amount ranges, date order, referential integrity), severity warn/error | `dbt test` output, `mart_dq_scorecard` |
| Master data / entity resolution | Deterministic on SIRET / KBO / VAT, then fuzzy (rapidfuzz) on normalized names within same country; below threshold -> review queue | `int_supplier_matches`, hand-labelled 200-row eval set with precision/recall |
| History | dbt snapshot on suppliers (SCD2): name changes, closures | `snapshots/` |
| Idempotent incremental loads | load_id + content hash; re-run same day = no duplicates | pytest idempotency test |
| Lineage | dbt docs graph + Unity Catalog lineage | screenshots in `docs/` |
| Catalog / metadata | Column descriptions in dbt YAML pushed as UC comments (`persist_docs`) | UC table pages |
| Governance and privacy | Sole traders (entrepreneurs individuels) are natural persons: names are personal data under GDPR. Hash/mask in silver, tag `pii` in UC, column mask for non-admin group | `docs/governance.md`, UC tags |
| Reconciliation | FR awards above EU threshold should exist in both DECP and TED; mismatch rate reported | `mart_dq_scorecard.recon_*` |
| Observability (from Data Black Box) | Freshness + volume anomaly checks per source; 3 injected-fault scenarios in tests (missing day, duplicate load, schema drift) | `tests/test_faults.py` |

## 8. Repository layout

```
procurelens/
  README.md                 results + screenshots first, setup second
  pyproject.toml            package + ruff + mypy + pytest config
  databricks.yml            Asset Bundle: pipeline + job definitions
  .github/workflows/ci.yml  lint, unit tests, dbt build on DuckDB sample
  .github/workflows/ingest.yml  scheduled ingestion + upload to Databricks
  contracts/                source data contracts (YAML)
  src/procurelens/
    ingestion/              decp.py, ted.py, sirene.py, kbo.py, upload.py
    resolution/             normalize.py, match.py
    quality/                contracts.py, scorecard.py
  dbt/                      dbt_project.yml, profiles (env-based), models/, snapshots/, seeds/, macros/
  databricks/notebooks/     entity_resolution_spark.py, bronze_autoloader.py
  orchestration/            notes on Job vs Airflow choice (no Airflow in MVP)
  dashboards/               .pbix, theme, DAX measure list, screenshots
  app/                      Streamlit Opportunity Explorer
  tests/                    unit, contract, idempotency, fault-injection
  data/sample/              small committed extract so CI + reviewers run without downloads
  docs/                     PLAN, architecture, data_dictionary, methodology, governance, limitations
```

No Airflow in v1: Databricks Jobs + GitHub Actions cover scheduling. Explaining why is worth
more in an interview than running it. Add later only if a role demands it.

## 9. Milestones

| Phase | Weeks | Deliverable | Done when |
|---|---|---|---|
| 0. Spikes | 0.5 | Verified field lists, sample files in `data/sample/` | All Phase 0 boxes ticked |
| 1. Local pipeline | 1.5 | DECP + TED ingestion, contracts, bronze/silver in DuckDB | `make ingest && dbt build` green on sample |
| 2. Model + quality | 1 | Star schema, marts, tests, SCD2, scorecard | `dbt build` green, coverage % in every mart |
| 3. Entity resolution | 1 | Deterministic + fuzzy match, eval set | Precision >= target measured and documented (target set after eval, not invented) |
| 4. Databricks | 1 | Bundle, Volume upload, Lakeflow bronze, dbt on Databricks, UC tags/lineage/mask | Same row counts local vs Databricks (reconciliation test) |
| 5. BI + app | 1 | Power BI 4 pages + Streamlit explorer | KPI values in PBI = SQL query values (verification table) |
| 6. Polish | 0.5 | README, 3-min video, limitations, case study | Stranger can run it from README |

**Apply for jobs after Phase 2.**

## 10. Power BI

Pages: Market Overview, Competition, Supplier & Buyer Relationships, Data Quality.
- Import from gold marts (local Parquet) or DirectQuery to Databricks SQL warehouse.
- DAX: HHI, YoY change, coverage-weighted KPIs, what-if CPV filter, drill-through to award line.
- Every visual shows coverage. Data Quality page is a first-class page, not an appendix.

## 11. Testing and CI

| Layer | Tool | Command |
|---|---|---|
| Lint / types | ruff, mypy | `python -m ruff check .` / `python -m mypy src` |
| Unit | pytest | `python -m pytest -q` |
| Contracts | pandera/pydantic on sample | part of pytest |
| SQL | dbt tests, sqlfluff (dialect ansi) | `dbt build --target duckdb` / `sqlfluff lint dbt/models` |
| Idempotency | pytest: ingest twice, assert counts equal | part of pytest |
| Fault injection | pytest: 3 scenarios must be detected | part of pytest |
| Cross-engine | row-count + KPI checksum DuckDB vs Databricks | manual job, results in `docs/` |

CI runs only on sample data (fast, free). No Databricks call from PR CI.

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| DECP v2 format churn / messy publication | Broken staging | Contracts + quarantine; pin to consolidated tabular dataset |
| TED winner fields not paired per lot (confirmed Phase 0) | Wrong supplier-value links | Search API for discovery, eForms XML for award facts |
| Databricks Free blocks outbound fetch | Ingestion fails in cloud | Edge ingestion (5.3), already the design |
| Free Edition quotas / changes | Cloud demo down | Local path is the source of truth; cloud screenshots + video |
| Fuzzy match false merges | Wrong concentration numbers | Conservative threshold, review queue, measured precision |
| GDPR (sole traders) | Publishing personal data | Mask in silver, never in sample data or screenshots |
| Scope creep | Never ships | Phase gates; Opportunity Explorer is last |

## 13. Interview demo script (3 min)

1. Business question + one finding with its coverage %.
2. Click a KPI, drill to award lines, show raw source record.
3. Show a supplier that appears under 3 spellings, resolved by SIRET, and one sent to review.
4. Unity Catalog: lineage from gold KPI to bronze file, `pii` tag, masked column.
5. Run fault test: duplicate load injected, scorecard turns red, pipeline quarantines it.
6. Limitations slide.

## Progress log

**Phase 1a (2026-11-19), done**: DECP ingestion + YAML data contract + quarantine + PII-masked fixture + CI.
First real load from data.gouv.fr (95 s): 3,397,932 source rows, 120,575 in scope,
118,541 to bronze, 2,034 quarantined (`dateNotification` null). Warnings: 1,907 malformed SIRET,
95 unknown `titulaire_typeIdentifiant`. 13 tests (schema drift, type drift, null key, bad SIRET,
idempotency, duplicate load, privacy, scope).

**Phase 1b (2026-11-19), done**: TED ingestion (Search API v3, monthly windows, iteration pagination,
retry) + winner/value pairing + TED contract + dbt staging on DuckDB. 30 tests.

- **Design change**: ted.europa.eu notice pages and XML sit behind an AWS WAF bot challenge
  (HTTP 202, `x-amzn-waf-action: challenge`). Not bypassed. eForms XML parsing dropped; TED comes from the
  Search API only, and per-supplier values are kept only when pairing is unambiguous.
- Real load 2024-01-01..2026-11-18 (8 min 20 s): 17,935 award notices (FRA 14,121, BEL 3,724; ~90 have a
  non-BE/FR first buyer: joint procurement, staging takes the first buyer).
- Pairing at notice level: single 10,599 (59.1 %), aligned 494 (2.8 %), ambiguous 5,123 (28.6 %,
  median 16 winners, max 1,185: large frameworks), no_winner 1,719 (9.6 %). **61.9 % of notices have usable
  supplier-level values.** Becomes a coverage metric, not a hidden gap.
- 12,504 of 51,924 winner rows carry a SIREN; 4,760 distinct SIRENs also appear as DECP suppliers:
  the cross-source join works.
- dbt build on real data: PASS 14, WARN 2 (2 unexpected `supplier_id_type` values, 86 negative amounts in DECP).
- Fixed: staging views embedded the relative bronze path, so the DuckDB file was unreadable outside `dbt/`.
  Staging is now materialized as tables.
- **Cross-engine debt for Phase 4**: staging uses DuckDB-only SQL (`strip_accents`, `regexp_full_match`,
  `* exclude`); wrap in `adapter.dispatch` macros before running on Databricks.

**Phase 2 (2026-11-19), done**: intermediate layer, star schema (dim_supplier, dim_buyer, dim_cpv_division,
dim_date, fct_award_line), SCD2 snapshot on suppliers, 5 KPI marts, DQ scorecard. dbt on real data:
PASS 53, WARN 2, ERROR 0 (55 nodes). 30 pytest.

- Source rule: DECP primary for France, TED primary for Belgium, TED-France only for reconciliation.
- fct_award_line: 88,686 DECP-FR lines (85,939 valued) + 11,482 TED-BE lines (3,038 valued).
- Deterministic entity resolution: 24,247 suppliers by SIREN, 1,985 by KBO, 955 by VAT, 12,273 by
  normalized name only (Phase 3 target). One SIREN (EY Consulting) has 26 name variants across 276 mentions.
- **Outlier rule added** after KPI review: one TED line (Vlaamse Overheid, 15.1 bn EUR) alone made Belgian IT
  2024 look 93 % single-supplier; another (1.09 bn EUR software, small municipality) is a likely typo.
  TED has no upstream anomaly flag, so values above `var('value_outlier_eur')` (100 M EUR) get
  `value_status = 'outlier'` and leave value KPIs: 176 lines (153 DECP, 23 TED).
- Fixed: TED negative values reached `amount_eur`; TED `cpv_division` used the first CPV even when out of scope
  (1,107 FK failures), now first in-scope CPV.
- Scorecard warns: `decp_natural_key_duplicates` 202; **`ted_fr_recon_match_pct` 41.7 % < 50 %**: only 42 % of
  single-winner TED-France awards with SIRET buyer + SIREN winner have a DECP line (same buyer, supplier,
  +-120 days). Either DECP coverage gaps or match rule too strict: investigate in Phase 3.
- Findings preview: single-bid rate FR software (CPV 48) 64 % vs business services (79) 22 %; new-supplier
  award share FR 33 % (2025) / 24 % (2026 partial). BE bid-count coverage only 9-28 %, shown as coverage.
- Known: `low_sample` threshold 10 still lets small overseas markets (Saint-Pierre-et-Miquelon, Martinique)
  top the HHI ranking; dashboards should default to award_count >= 50.

### Phase 3: entity resolution + reconciliation (2026-11-21)
- **Recon gap diagnosed**: of 2,153 unmatched TED-FR awards, 1,655 have no buyer+supplier pair in DECP at all
  (coverage gap); 498 exist in full DECP within +-120 days, about half coded under out-of-scope CPVs (71, 50, 30, 32).
  Rule widened to buyer SIRET-current or SIREN-any-version: `ted_fr_recon_match_pct` 41.7 % -> **48.5 %** (still warn
  at 50 %, kept honest); strict rate 41.7 % reported as info.
- DECP URL changes daily (404 on yesterday's link): `--source latest` resolves `decp.parquet` via data.gouv API,
  records `resolved_source` + `last_modified` in `_dq.json`.
- **Fuzzy matching** (`jaro_winkler` via `adapter.dispatch` macro `name_similarity`, same country, blocking):
  12,273 name-only keys -> auto_merge 3,253 + auto_merge_exact_name 1,859 (UNK-country duplicates) + review 2,972 +
  no_match 4,189. Guards after first-pass review: tie margin 0.02 (`ambiguous_identified_candidates` 486),
  short names (1,477), name-only candidates (366), score band 0.90-0.97 (643). Manual override seed, review-queue
  mart, SCD2 snapshot. `supplier_identified_pct` 77.4 % -> 82.8 %. Review queue 2,972 > 2,000 = warn.
- **Eval set**: 200 stratified pairs (4 bands x 50), labels in gitignored `data/labels/` (names = personal data
  for sole traders); metrics JSON has no names. On **draft labels (codex-draft, not yet human-verified)**: threshold
  0.97 precision 1.000 / recall 0.416; 0.95 -> 0.863 / 0.818; 0.90 -> 0.639 / 0.987. Supports 0.97 auto + review band.
- Float noise: share/HHI bound tests use 1e-9 / 1e-6 tolerance (dependency share = 1.0000000000000002).
- Checks: dbt build PASS 88 / WARN 2 / ERROR 0 (90 nodes); pytest 41; ruff + mypy clean.

### Phase 4a: Databricks portability, offline (2026-11-25)
- Every DuckDB-only construct behind `adapter.dispatch` (`duckdb__` = previous SQL, `databricks__` = Spark SQL):
  sources (bronze read_parquet vs UC tables), JSON/array functions, `* exclude` -> `* except`, regex, accents,
  string types, date spine (`sequence` vs recursive CTE), freshness `datediff`. Layer schemas silver/gold on UC only.
- Jaro-Winkler on Databricks = Unity Catalog Python UDF created in `on-run-start`; parity test vs DuckDB on 40 pairs.
- Governance: table tags, column tag `pii` on supplier names, column mask for non-`procurelens_reviewers`.
- Asset Bundle `databricks.yml`: schemas raw/bronze/silver/gold, managed volume `raw.landing`, serverless Lakeflow
  pipeline `databricks/pipelines/bronze.py` (Auto Loader, expectations generated from `contracts/*.yml` via
  `procurelens.quality.expectations`, quarantine tables), job `procurelens_daily` (pipeline -> dbt_task).
- Verified offline: DuckDB build identical (PASS 88 / WARN 2, same row counts and scorecard); pytest 87; Databricks
  target compiles (`dbt compile --no-populate-cache`, separate `.venv-dbx`: dbt-databricks 1.13.1 conflicts with
  dbt-duckdb pins); 81 compiled files parse with sqlglot `databricks` dialect. **Not yet run on a workspace.**

### Phase 4b: Databricks Free Edition deploy (2026-11-27)
- Workspace dbc-ce6ea394-bda4 (Free Edition), CLI v1.28.0 OAuth profile DEFAULT, Serverless Starter Warehouse 95cb8d62696dc541.
- Free Edition cannot create catalogs via CLI (no metastore storage root): catalog default -> `workspace`.
- Bundle fixes: pipeline key `bronze` clashed with schema `bronze` -> `bronze_pipeline`; dev `mode: development` prefixed schemas `dev_<user>_*` (empty `name_prefix` preset ignored) -> dev target is plain.
- Bug: supplier mask on silver made dbt read `***` (0 match candidates). Masks now gold-only; stale silver masks dropped with ALTER ... DROP MASK (dbt rebuilds keep masks); masked snapshot dropped and rebuilt.
- Result: `procurelens_daily` (Lakeflow bronze + dbt build) SUCCESS. Every table row count equals DuckDB; 0 quarantined rows; scorecard 16/16 equal (freshness differs only by elapsed days); dim_date +2 days; snap_supplier fresh (no history). Python UDF and column masks both work on Free Edition.
- `00_egress_check.py` not run (ingestion stays at the edge regardless).

### Phase 5: presentation layer (2026-11-28)
- New mart `mart_market_concentration_country` (country x CPV x year): HHI is not additive across regions.
  Logic moved to macro `market_concentration(grain)`; regional mart output identical (EXCEPT ALL both ways = 0).
  Country HHI all unconcentrated except BEL CPV 92 2024 (2,116, moderate).
- Streamlit app `app/streamlit_app.py` (Altair, 5 pages: concentration, competition, buyer dependency,
  new entrants, DQ). Reads only gold through `procurelens.app.data.GOLD_TABLES` guard (no silver, no review
  queue); DuckDB default, Databricks SQL warehouse via `PROCURELENS_BACKEND=databricks`. Cross-region rollups
  recompute rates from counts (`competition_rollup`, `new_entrants_rollup`), never average rates.
- Power BI: `dashboards/POWERBI.md` (star schema, DAX, Databricks/Parquet connection, KPI verification table
  with DuckDB values). Parquet export: `python -m procurelens.export` -> gitignored `data/export/`.
- Checks: dbt build PASS 90 / WARN 2 / ERROR 0; pytest 95; ruff + mypy clean; all 5 pages render (AppTest +
  browser). Not done: .pbix (user builds), Databricks backend not exercised from the app, new mart not yet
  deployed to Databricks (next `bundle run`).

### Phase 6: portfolio polish (2026-11-28)
- README rewritten as landing page (pitch, FR summary, Mermaid architecture, verified key results, screenshots,
  quickstart, governance). Dev commands moved to `docs/DEVELOPMENT.md` (workspace host replaced by placeholders).
- New `docs/LIMITATIONS.md`, `docs/CASE_STUDY.md`, `docs/VIDEO_SCRIPT.md` (3 min). 5 Streamlit screenshots in
  `docs/img/` (DuckDB backend; no supplier names on any page).
- Verified for docs: single-bid rate 2024-2026 FRA CPV 48 64.3 % vs CPV 79 21.9 % (bids known 74-81 %);
  scorecard 13 pass / 3 warn / 0 fail. Matching precision still not quoted (labels `codex-draft`).
- No code changes.
runtime gaps (function existence, mask, dbt_task profile).

## 14. Next actions

1. Phase 0 spikes (download one DECP parquet + one TED query; write findings into this file).
2. `pyproject.toml`, `dbt_project.yml`, CI workflow.
3. DECP ingestion + contract.
