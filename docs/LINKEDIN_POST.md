# LinkedIn post draft (not published)

Attach: the architecture diagram (README screenshot) or `docs/img/05_data_quality.png`.

---

Only 48.5 % of French public contracts published on TED could be found in France's own award data (DECP).

I could have loosened the matching rule until it read 90 %. I diagnosed it instead: most misses are coverage gaps in DECP, and the rest are coded under CPV divisions outside the scope. So that check stays a visible warning on the quality scorecard.

That is the spirit of ProcureLens, a portfolio project I built to answer one question: in which public IT and audiovisual markets in France and Belgium can a new supplier realistically compete?

What is inside:
- 3.4 M DECP rows and 17,935 TED notices -> 100,168 tested award lines
- YAML data contracts at landing, with quarantine (2,034 rows rejected)
- Supplier entity resolution: SIREN / KBO / VAT first, then Jaro-Winkler with a human review queue (identified suppliers 77 % -> 83 %)
- 16-check data quality scorecard, dbt build green (90 pass, 0 errors), 95 pytest tests incl. injected faults
- One dbt project, two engines: DuckDB locally, Databricks (Unity Catalog, Lakeflow, Asset Bundles) with identical row counts
- GDPR: supplier names masked on gold with Unity Catalog column masks, since sole traders are natural persons
- A limitations page, because every dataset has some

Code, case study and limitations: https://github.com/Sdomit/procurelens

I am looking for data engineering / analytics engineering roles in Belgium and France. Happy to walk through it.

#DataEngineering #AnalyticsEngineering #dbt #Databricks #DataQuality #OpenData
