# 3-minute demo script

Target: data-engineering and analytics-engineering recruiters and hiring managers (BE/FR).
Record at 1440x900, browser zoom 100 %. Never show `data/labels/`, silver tables with names, or the
review queue: supplier names can be personal data. Gold names on Databricks appear masked (`***`).

| Time | Screen | Say (about 150 words per minute) |
|---|---|---|
| 0:00-0:20 | README top: title, pitch, architecture diagram | "ProcureLens is a governed public-procurement warehouse for France and Belgium. It answers one question: in which public IT and audiovisual markets can a new supplier realistically compete? The same dbt project runs on DuckDB locally and on Databricks with Unity Catalog." |
| 0:20-0:45 | `contracts/decp.yml`, then terminal with the DECP ingestion summary | "Data comes from DECP for France, 3.4 million rows, and the TED API for Belgium. Every load is checked against a YAML contract. Breaches go to quarantine: 2,034 French rows had no notification date, so they never reached the warehouse. The same contracts generate Lakeflow expectations on Databricks." |
| 0:45-1:15 | dbt lineage graph (`dbt docs serve`), then `int_supplier_matches` model | "Bronze, silver, gold. The hard part is suppliers: one consulting firm has 26 spellings. I resolve on SIREN, KBO and VAT first, then Jaro-Winkler within a country, with guards for ties and short names. Uncertain pairs go to a review queue, not an auto-merge. Identified mentions went from 77 to 83 percent." |
| 1:15-1:45 | Streamlit: Market concentration, then Competition | "Gold feeds a Streamlit app and Power BI. Concentration is computed per grain because HHI does not add up across regions. French software tenders get a single bid 64 percent of the time, business services 22. Belgian rates are shown with their coverage, because bid counts are often missing in TED." |
| 1:45-2:10 | Streamlit: Data quality page | "Sixteen quality checks run every build: thirteen pass, three warn. One warn I kept on purpose: only 48.5 percent of TED-France awards reconcile with DECP. I diagnosed it as coverage and CPV coding gaps, so the threshold stays and the warning stays visible." |
| 2:10-2:40 | Databricks: job `procurelens_daily` run graph, Catalog Explorer on `dim_supplier` showing `pii` tag and the masked column | "On Databricks Free Edition, an Asset Bundle deploys a Lakeflow pipeline and a dbt job. Row counts match DuckDB table by table. Supplier names are tagged PII and masked on gold unless you are in the reviewers group, because sole traders are natural persons under GDPR." |
| 2:40-3:00 | `docs/LIMITATIONS.md` | "And I wrote down what it cannot do: TED is API-only because I do not bypass its bot protection, scope is four CPV divisions, and I do not quote matching precision until the evaluation labels are human-verified. Code and docs are on GitHub." |

## Before recording

- Rebuild locally (`dbt build`) and start the app with `streamlit run app/streamlit_app.py`.
- Open Databricks tabs in advance; check that the last `procurelens_daily` run is green.
- Hide the browser bookmarks bar and any notifications.
- Check every frame for supplier names before publishing.
