# Power BI

Load only gold dimensions, `fct_award_line`, and the marts listed below. The fact already
contains primary sources only: France = DECP, Belgium = TED. Never add TED-France to the
French totals. Do not load or export `mart_supplier_review_queue`, which holds personal names.

## Model

```mermaid
erDiagram
    dim_buyer ||--o{ fct_award_line : buyer_key
    dim_supplier ||--o{ fct_award_line : supplier_key
    dim_cpv_division ||--o{ fct_award_line : cpv_division
    dim_date ||--o{ fct_award_line : "date_day = award_date"
    dim_buyer {
        string buyer_key PK
        string buyer_name
    }
    dim_supplier {
        string supplier_key PK
        string supplier_name
        date first_award_date
    }
    dim_cpv_division {
        string cpv_division PK
        string cpv_division_name
    }
    dim_date {
        date date_day PK
        int year
    }
    fct_award_line {
        string award_line_id PK
        string buyer_key FK
        string supplier_key FK
        string cpv_division FK
        date award_date FK
        decimal amount_eur
        boolean is_framework
        int bids_received
    }
```

Set each relationship to many-to-one from fact to dimension, active, with single-direction
filtering from dimension to fact. Mark `dim_date` as the date table using `date_day`.
Use `dim_date` for year slicers and time intelligence. Unknown supplier keys remain in the fact.

Load marts as standalone pre-aggregated tables, with no relationships, or only a many-to-one,
single-direction relationship to `dim_cpv_division`. Use each mart's own country/year fields
for its slicers; fact or date slicers do not filter disconnected marts. Do not relate marts
to the fact or to one another.

| Mart | Grain |
|---|---|
| `mart_market_concentration` | country, region, cpv_division, year |
| `mart_market_concentration_country` | country, cpv_division, year |
| `mart_competition` | country, region, cpv_division, year, procedure |
| `mart_buyer_dependency` | buyer_key, year |
| `mart_new_entrants` | country, region, cpv_division, year |
| `mart_dq_scorecard` | check_name (source_system identifies the assessed source) |

Recompute rates from summed counts when combining mart rows. Medians and HHI are not additive.
HHI must never be summed across regions: use the dynamic measure below or
`mart_market_concentration_country`. Country-level HHI still cannot be summed across CPVs or years.
Value KPIs exclude frameworks and unknown EUR values. All count denominators include every
award-supplier fact row, including no-winner placeholders. Values are awarded amounts, not payments;
DECP co-contractor values are not allocated across suppliers.

## DAX measures

Create these measures on the fact. Coverage measures use the same 0–100 scale as dbt; format
them as `0.0"%"`. Rates and shares use 0–1; format them as `0.0%`.

**Award Lines** — Count all primary-source award-supplier rows in the current filter context.

```dax
Award Lines = COUNTROWS(fct_award_line)
```

**Valued Award Lines** — Count rows with known EUR value and an explicitly false framework flag.

```dax
Valued Award Lines =
COALESCE(
    COUNTROWS(
        FILTER(fct_award_line,
            NOT ISBLANK(fct_award_line[amount_eur])
                && fct_award_line[is_framework] == FALSE())
    ), 0
)
```

**Total Value EUR** — Sum eligible awarded EUR values, preserving blank when none are known.

```dax
Total Value EUR =
SUMX(
    FILTER(fct_award_line,
        NOT ISBLANK(fct_award_line[amount_eur])
            && fct_award_line[is_framework] == FALSE()),
    fct_award_line[amount_eur]
)
```

**Value Coverage %** — Eligible value rows as a percentage of all award rows.

```dax
Value Coverage % = 100 * DIVIDE([Valued Award Lines], [Award Lines])
```

**Supplier Coverage %** — Rows with a known supplier key as a percentage of all award rows.

```dax
Supplier Coverage % =
100 * DIVIDE(
    COALESCE(COUNTROWS(FILTER(fct_award_line,
        NOT ISBLANK(fct_award_line[supplier_key]))), 0),
    [Award Lines]
)
```

**Bids Coverage %** — Rows with known bids, including zero bids, as a percentage of all award rows.

```dax
Bids Coverage % =
100 * DIVIDE(
    COALESCE(COUNTROWS(FILTER(fct_award_line,
        NOT ISBLANK(fct_award_line[bids_received]))), 0),
    [Award Lines]
)
```

**Single-Bid Rate** — Rows with exactly one bid divided by rows with known bids; blank if none.

```dax
Single-Bid Rate =
DIVIDE(
    COALESCE(COUNTROWS(FILTER(fct_award_line,
        fct_award_line[bids_received] == 1)), 0),
    COUNTROWS(FILTER(fct_award_line,
        NOT ISBLANK(fct_award_line[bids_received])))
)
```

**HHI** — Sum squared percentage shares of eligible supplier value, including one blank-key bucket.

```dax
HHI =
VAR TotalEligibleValue = [Total Value EUR]
RETURN IF(TotalEligibleValue > 0,
    SUMX(
        VALUES(fct_award_line[supplier_key]),
        VAR SupplierValue = CALCULATE([Total Value EUR])
        RETURN IF(NOT ISBLANK(SupplierValue),
            POWER(100 * DIVIDE(SupplierValue, TotalEligibleValue), 2))
    )
)
```

**Top-1 Share** — Largest eligible supplier-value bucket divided by total eligible value.

```dax
Top-1 Share =
VAR TotalEligibleValue = [Total Value EUR]
RETURN IF(TotalEligibleValue > 0,
    MAXX(
        VALUES(fct_award_line[supplier_key]),
        DIVIDE(CALCULATE([Total Value EUR]), TotalEligibleValue)
    )
)
```

**New Supplier Share** — Rows whose supplier was first observed in the award year divided by all rows.

```dax
New Supplier Share =
VAR HasBaseline =
    COUNTROWS(FILTER(fct_award_line, YEAR(fct_award_line[award_date]) = 2024)) > 0
VAR NewRows =
    COALESCE(COUNTROWS(FILTER(fct_award_line,
        NOT ISBLANK(RELATED(dim_supplier[first_award_date]))
            && YEAR(RELATED(dim_supplier[first_award_date]))
                = YEAR(fct_award_line[award_date]))), 0)
RETURN IF(NOT HasBaseline, DIVIDE(NewRows, [Award Lines]))
```

2024 is the left-censored baseline: its share is blank, including selections containing 2024.
First observation in the ingested primary-source window does not imply company formation.
The entrants mart's `supplier_coverage_pct` specifically measures known first award dates.

**YoY Total Value %** — Change in eligible awarded EUR value against the same dates one year earlier.

```dax
YoY Total Value % =
VAR PreviousValue =
    CALCULATE([Total Value EUR], DATEADD(dim_date[date_day], -1, YEAR))
RETURN IF(NOT ISBLANK([Total Value EUR]),
    DIVIDE([Total Value EUR] - PreviousValue, PreviousValue))
```

## Pages

Every visual must expose its coverage measure in a visible companion column/card and in chart
tooltips. Display award counts as well. Use count-weighted coverage when aggregating marts.

| Page | Visuals and coverage |
|---|---|
| Market Overview | Country/CPV/year HHI and band rankings, eligible value trend and YoY; Value Coverage % and Supplier Coverage %. Default award-count filter >= 50 for HHI rankings; regional drill-down uses the regional mart. |
| Competition | Single-Bid Rate by country, CPV, year and procedure; show Bids Coverage % beside every rate. Belgian bid coverage is low. Median bids may only be shown at its original mart grain. |
| Supplier & Buyer Relationships | Buyer dependency rankings and top-supplier share, supplier drill-through to primary award rows, new-supplier shares by year; Value Coverage % and Supplier Coverage %, or the entrants mart's first-date coverage. Buyer dependency defaults to >= 10 awards. |
| Data Quality | Scorecard status, metric/threshold, check population and count per status; show metric_coverage_pct. Source-check populations can include reconciliation and raw quality diagnostics; they are not additive award KPIs. |

Use country, CPV and year slicers, a CPV what-if selection, and award-line drill-through where
the fact supports them. Buyer dependency spans all CPVs; the scorecard has no CPV/year grain.
Explain these scopes on the pages. HHI bands: below 1500 unconcentrated, 1500 through 2500
moderate, above 2500 high. Concentration is not evidence of wrongdoing.

## Connect

### Databricks

In Power BI Desktop, choose **Get Data > Azure Databricks / Databricks**:

| Setting | Value |
|---|---|
| Server hostname | `dbc-ce6ea394-bda4.cloud.databricks.com` |
| HTTP path | `/sql/1.0/warehouses/95cb8d62696dc541` |
| Catalog | `workspace` |
| Schema | `gold` |
| Authentication | OAuth or PAT |

Select only the gold fact, dimensions and marts above. Import is recommended on Free Edition;
DirectQuery keeps the serverless SQL warehouse busy. Supplier-name columns arrive as `***`
unless the user belongs to `procurelens_reviewers`. Preserve the masked values.

### Local Parquet

```powershell
python -m procurelens.export --db data/procurelens.duckdb --out data/export
```

Choose **Get Data > Parquet** for each file in `data/export`, or use the **Folder** connector
with a separate query for each file/schema; do not combine different tables into one table.
The exporter uses an explicit gold allowlist and excludes the supplier review queue.

## KPI verification

Run against the local gold tables after dbt builds. Apply the same filters in Power BI and compare with
the Value column (DuckDB build of 2026-11-28); rates are fractions and coverage is on the 0–100 scale.

| KPI | SQL (DuckDB, against gold) | Value |
|---|---|---|
| Total award lines per country | `select country, count(*) as award_lines from main.fct_award_line group by country order by country;` | BEL 11,482; FRA 88,686 |
| Total value EUR per country | `select country, sum(case when amount_eur is not null and not is_framework then amount_eur end) as total_value_eur from main.fct_award_line group by country order by country;` | BEL 4,885,539,599; FRA 51,623,699,063 |
| Value coverage % per country | `select country, 100.0 * sum(case when amount_eur is not null and not is_framework then 1 else 0 end) / nullif(count(*), 0) as value_coverage_pct from main.fct_award_line group by country order by country;` | BEL 26.3; FRA 72.5 |
| Single-bid rate FRA CPV 48 2025 | `select 1.0 * sum(single_bid_count) / nullif(sum(bids_known_count), 0) as single_bid_rate from main.mart_competition where country = 'FRA' and cpv_division = '48' and year = 2025;` | 0.657 (65.7 %) |
| HHI FRA CPV 72 2025 | `select hhi from main.mart_market_concentration_country where country = 'FRA' and cpv_division = '72' and year = 2025;` | 147.3 |

## PBIP project

Open `dashboards/ProcureLens.pbip` in Power BI Desktop. Set the `ExportFolder` parameter
if the repository lives elsewhere, then select **Refresh**.
