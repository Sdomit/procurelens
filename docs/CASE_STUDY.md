# Case study: ProcureLens

## Problem

Public procurement data in France and Belgium is open but hard to use. French award data (DECP)
is a 3.4 M-row consolidation of many publishers with inconsistent identifiers, casing and grain.
Belgian awards are only in TED, the EU journal, whose bulk XML is behind a bot challenge and whose
search output does not align winners with values. A supplier asking *"where can I realistically
win public IT or audiovisual contracts?"* needs market concentration, competition intensity,
buyer dependency and entrant openness, each with an honest statement of coverage.

The goal was a warehouse a data team could trust and operate, not a one-off notebook: contracts
at the door, tests at every layer, resolved suppliers, governed access to personal data, and the
same results on a laptop and in a lakehouse.

## Approach

1. **Phase 0 spikes before design.** One DECP download and one TED query, profiled before writing
   models. This found the real grain (one row per contract x supplier x modification, not per
   contract), the inconsistent framework flag, malformed SIRETs and the broken TED lot pairing,
   all of which shaped the model.
2. **Contracts at landing.** YAML contracts per source drive validation in Python and, on
   Databricks, Lakeflow expectations generated from the same files. Breaches go to quarantine
   (2,034 DECP rows with no notification date) instead of failing silently downstream.
3. **Medallion in dbt.** Staging (typed, renamed, normalized), intermediate (supplier mentions,
   matching, reconciliation), gold star schema (`fct_award_line`, four dimensions) and KPI marts,
   plus a scorecard mart with 16 thresholded checks.
4. **Entity resolution.** Deterministic first (SIREN, KBO, VAT), then Jaro-Winkler within country
   with blocking. Guards were added after reviewing the first pass: tie margin, short names,
   name-only candidates, an uncertain score band. Uncertain pairs go to a review queue mart and a
   manual override seed, not to an auto-merge.
5. **Portability.** Every DuckDB-only construct went behind `adapter.dispatch`; Jaro-Winkler became
   a Unity Catalog Python UDF with a parity test. Deployed with an Asset Bundle to Databricks Free
   Edition; every table row count matched DuckDB.
6. **Presentation.** Streamlit app reading gold only, Power BI guide with DAX measures and a KPI
   verification table.

## Key decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| Do not bypass the TED WAF; use the Search API | Respecting the publisher's controls is non-negotiable for a project meant to be shown to employers | Lost lot-level facts; 28.6 % of notices have ambiguous winner/value pairing and keep notice-level facts only |
| Keep ambiguous pairing as a coverage metric | A hidden gap is worse than a visible one | Belgian value KPIs rest on fewer lines; every rate ships with its coverage |
| DECP primary for France, TED primary for Belgium, never summed | Avoid double counting; each source is the most complete for its country | Cross-country comparisons mix two sources |
| 100 M EUR outlier rule | One 15.1 bn EUR TED line made Belgian IT 2024 look 93 % single-supplier | A threshold is a judgment call; 176 lines excluded from value KPIs, kept in counts |
| Reconciliation stays at 48.5 % (warn) | The gap was diagnosed (DECP coverage, CPV coding), not a matching bug; loosening the rule further would hide it | A visible warning on the scorecard |
| Auto-merge only at Jaro-Winkler >= 0.97, review band below | Merging two different suppliers corrupts every concentration KPI; a missed merge only inflates supplier counts | 2,972 keys in the review queue |
| No precision quoted on draft labels | The 200 labels are drafts, not human-verified | Weaker headline, honest one |
| Masks on gold only | A silver mask made dbt read `***` and produced zero match candidates | Silver access must be controlled with grants, not masks |
| Ingest at the edge, govern in the lakehouse | Free Edition egress unverified; a common real-world pattern anyway | Two runtimes to operate |
| Recompute rates from counts in rollups, compute HHI per grain | Averaging rates or summing HHI across regions gives wrong numbers | A second concentration mart |

## What went wrong, and what it taught me

- **DECP's download URL changes daily.** Yesterday's link returns 404. Fixed by resolving the latest
  resource through the data.gouv.fr API and recording the resolved source in load metadata.
- **Relative paths inside DuckDB views.** Staging views embedded the bronze path, so the database
  was unreadable from Streamlit or Power BI. Staging became tables.
- **Databricks development mode prefixed schema names** and a pipeline key clashed with a schema
  name. Small deploy issues, found only by deploying, which is why the deploy was a phase of its own.
- **Floating-point noise** (`1.0000000000000002` shares) broke strict bound tests; tolerances are now explicit.

## Results

100,168 gold award lines; dbt PASS 90 / WARN 2 / ERROR 0; 95 pytest tests including injected
faults; scorecard 13 pass / 3 warn / 0 fail; identified supplier mentions 77.4 % -> 82.8 %;
DuckDB and Databricks row counts identical. Early findings (2024-2026, awards with a known bid count): French software
(CPV 48) single-bid rate 64.3 % against 21.9 % in business services (CPV 79), with bid counts known
for 74-81 % of those awards; country-level concentration is low
everywhere except Belgian CPV 92 in 2024 (HHI 2,116, moderate).

## What I would do next

1. **Human-verify the 200 labels**, then publish precision and recall with confidence intervals.
2. **Work the review queue** below 2,000 keys through the override seed, and measure the effect on HHI.
3. **CI on GitHub Actions** (workflow exists) plus a scheduled Databricks run with alerting on scorecard fails.
4. **Incremental models** for the fact table once several load dates exist, and real SCD2 history.
5. **Widen scope**: more CPV divisions and multi-CPV handling, which should also raise reconciliation.
6. **KBO/BCE integration** for Belgian supplier identity, within its licence terms.
7. **Power BI on the SQL warehouse** with row-level security matching the UC mask group.
