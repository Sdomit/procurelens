# Limitations

What ProcureLens can and cannot tell you. Numbers come from the
[progress log](PLAN.md#progress-log) and the gold `mart_dq_scorecard`.

## Sources

**TED: Search API only.** ted.europa.eu notice pages and eForms XML sit behind an AWS WAF bot
challenge (HTTP 202, `x-amzn-waf-action: challenge`). It is not bypassed. The original design parsed
XML for lot-level award facts; it now uses the flat Search API output, where lot results, winners
and values are separate arrays that do not always align.
- Supplier-level values are kept only when pairing is unambiguous: 68.4 % of notices with
  winners (single or aligned). 28.6 % of notices are ambiguous (median 16 winners, max 1,185:
  large frameworks) and keep notice-level facts only.
- Belgian value and bid-count coverage is low: 3,038 of 11,482 TED-BE lines are valued, and bid
  counts cover 9-28 % depending on market. Belgian rates are always shown with their coverage.

**DECP: upstream quality.** 202 current natural-key duplicates are dropped deterministically
(scorecard warn). Upstream anomaly flags (`montant_anomalie`) are trusted; values above
100 M EUR are additionally flagged as outliers and excluded from value KPIs (176 lines), because
TED has no upstream flag and single lines can dominate a market.

**Primary-source rule.** France = DECP, Belgium = TED. TED-France is used only for reconciliation.
The two are never summed, so cross-country comparisons mix two different sources and coverage profiles.

## Reconciliation: 48.5 %

Only 48.5 % of single-winner TED-France awards (with buyer SIRET and winner SIREN) have a DECP
line with the same buyer and supplier within 120 days; the strict rule gives 41.7 %. Diagnosis:
of 2,153 unmatched awards, 1,655 have no buyer and supplier pair in DECP at all (coverage gap),
and about half of the remaining 498 are coded in DECP under CPV divisions outside the project
scope. The check stays a **warning** below its 50 % threshold rather than being loosened until it passes.

## Scope

- Four CPV divisions only: 48 (software), 72 (IT services), 79 (business services),
  92 (recreational, cultural). Awards notified from 2024-01-01.
- **Single-CPV assignment.** Each award line belongs to one CPV division (the first in-scope code).
  Multi-CPV contracts are not split, and awards whose main CPV is outside scope are not loaded, which
  also explains part of the reconciliation gap.
- "New entrant" means first seen in this source window, not company formation; 2024 is the baseline
  year, so its new-entrant share is undefined.
- HHI is not additive across regions: country concentration comes from its own mart, never from
  summing regional HHI. Small markets (fewer than 50 awards) are hidden by default.

## Supplier resolution

- **No precision is quoted.** The 200-pair stratified evaluation set is labelled `codex-draft`: drafted,
  not yet verified by a human. Metrics from it are used only to sanity-check the thresholds
  (auto-merge at 0.97, review band below), not as a result.
- 2,972 name-only keys wait in the review queue (scorecard warn above 2,000). Until reviewed they stay
  unresolved, so supplier counts are an upper bound.
- KBO/BCE (Belgian register) is not integrated: its open data covers active entities only and omits
  natural persons, and its licence restricts altering the data. Belgian suppliers resolve on KBO or
  VAT numbers present in TED, then on names.
- Recall in the evaluation is relative to labelled matches in the sample, not all true pairs.

## Databricks Free Edition

- Catalogs cannot be created from the CLI (no metastore storage root), so everything lives in the
  default `workspace` catalog with schemas raw/bronze/silver/gold.
- Outbound internet from the workspace was not verified, so ingestion runs at the edge (Python) and
  files are copied to a UC volume. A production setup would ingest from a scheduled job or cloud storage.
- Serverless only, one pipeline, small SQL warehouse: fine for this volume, not a performance benchmark.
- Supplier masks are tested only for a non-member (`***`); the `procurelens_reviewers` group was not created.
- The country-level HHI mart (Phase 5) is built locally and not yet redeployed to the workspace.

## Delivery

- GitHub Actions CI is defined but has not run on GitHub yet (account issue unrelated to the code);
  all checks were run locally.
- The Power BI report is documented ([guide](../dashboards/POWERBI.md)) but the `.pbix` is not in the repo.
- The SCD2 supplier snapshot has no history yet: only one load date has been processed.
