# ProcureLens

**A governed EU public-procurement warehouse for France and Belgium, built twice from one codebase:
locally on DuckDB + dbt, and on Databricks with Unity Catalog.**

ProcureLens ingests French award data (DECP, 3.4 M source rows) and Belgian award notices
(TED Search API), enforces data contracts at landing, resolves 35,033 suppliers across sources
and spellings, and serves tested gold marts that answer one business question:
*in which public IT and audiovisual markets can a new supplier realistically compete?*
The showcase is data management, not only dashboards: contracts and quarantine, a 16-check
quality scorecard, entity resolution with a review queue, SCD2 history, cross-source
reconciliation, Unity Catalog column masks and PII tags, and a written list of what the data
cannot tell you ([LIMITATIONS](docs/LIMITATIONS.md)).

> **FR.** ProcureLens transforme les données ouvertes de la commande publique (DECP pour la France,
> TED pour la Belgique) en un entrepôt gouverné, testé et documenté : contrats de données,
> quarantaine, tableau de bord qualité, résolution d'entités fournisseurs, masquage RGPD des noms
> dans Unity Catalog. Le même code dbt tourne en local (DuckDB) et sur Databricks, avec des
> volumes identiques sur les deux plateformes.

## Architecture

```mermaid
flowchart TB
    subgraph Sources
        DECP["DECP consolidated<br/>data.gouv.fr (FR)"]
        TED["TED Search API v3<br/>(BE, FR for recon)"]
    end
    subgraph Ingestion["Python ingestion (edge)"]
        C["YAML data contracts<br/>contracts/*.yml"]
        Q[("Quarantine")]
    end
    subgraph Medallion["dbt medallion (same models, two adapters)"]
        B["Bronze<br/>as landed + load metadata"]
        S["Silver<br/>typed, deduped,<br/>supplier resolution"]
        G["Gold<br/>star schema + KPI marts<br/>+ DQ scorecard"]
    end
    subgraph Engines
        DD[("DuckDB<br/>local, CI")]
        UC[("Databricks UC<br/>Lakeflow + Jobs<br/>masks, tags, lineage")]
    end
    subgraph Serve
        ST["Streamlit app"]
        PBI["Power BI"]
    end
    DECP --> C
    TED --> C
    C -- breach --> Q
    C --> B --> S --> G
    G --> DD
    G --> UC
    DD --> ST
    UC --> ST
    DD -. Parquet export .-> PBI
    UC --> PBI
```

One dbt project; every engine-specific construct sits behind `adapter.dispatch`
(`duckdb__` / `databricks__`). On Databricks, bronze is a serverless Lakeflow pipeline with
Auto Loader and expectations generated from the same YAML contracts, and the job
`procurelens_daily` runs pipeline then `dbt build`, deployed with an Asset Bundle
([databricks.yml](databricks.yml)).

## Key results

| Area | Result |
|---|---|
| Scale | 3,397,932 DECP source rows -> 118,541 in scope; 17,935 TED award notices; **100,168 gold award lines** (88,686 DECP-FR, 11,482 TED-BE) |
| Contracts and quarantine | 2,034 DECP rows quarantined at landing (null `dateNotification`); 1,907 malformed SIRET and 95 unknown identifier types flagged as warnings |
| Tests | `dbt build`: **PASS 90 / WARN 2 / ERROR 0**; pytest **95 passed**, incl. injected faults (schema drift, type drift, duplicate load, idempotency); ruff + mypy clean |
| DQ scorecard | **16 checks: 13 pass, 3 warn, 0 fail** (warns: 202 DECP natural-key duplicates, recon 48.5 % < 50 %, review queue 2,972 > 2,000) |
| Platform parity | Databricks Free Edition run: **every table row count equals DuckDB**, scorecard 16/16 equal, 0 quarantined rows |
| Supplier resolution | Deterministic on SIREN / KBO / VAT, then Jaro-Winkler within country with blocking, tie-margin and short-name guards; 12,273 name-only keys -> 5,112 auto-merged, 2,972 to human review. **Identified mentions 77.4 % -> 82.8 %** |
| Reconciliation | TED-France awards found in DECP: **48.5 %** (strict rule 41.7 %); gap diagnosed as DECP coverage and CPV coding, reported as a warning, not tuned away |
| TED usability | 68.4 % of notices with winners have unambiguous supplier-level values; the rest is kept as a coverage metric |

Supplier-matching precision is **not quoted**: the 200-pair evaluation set is still a draft
pending human verification. See [LIMITATIONS](docs/LIMITATIONS.md).

## Screenshots

Streamlit app on the local DuckDB gold layer. It reads only gold tables (guarded allowlist);
no supplier names are displayed.

| Market concentration (HHI) | Competition (single-bid rate) |
|---|---|
| ![Market concentration](docs/img/01_market_concentration.png) | ![Competition](docs/img/02_competition.png) |
| **New entrants** | **Data quality scorecard** |
| ![New entrants](docs/img/04_new_entrants.png) | ![Data quality](docs/img/05_data_quality.png) |

Buyer dependency (buyer identifiers are public bodies):
![Buyer dependency](docs/img/03_buyer_dependency.png)

## Quickstart

Windows, Python 3.11, PowerShell, from the repository root. Builds on committed fixtures, no
downloads needed:

```powershell
py -3.11 -m venv .venv; .venv\Scripts\Activate.ps1
pip install -e .[dev,app]
python -m procurelens.ingestion.decp --source tests/fixtures/decp_fixture.parquet --out data --load-date 2026-11-19
python -m procurelens.ingestion.ted --from 2025-01-01 --to 2025-01-31 --out data --load-date 2026-11-19 --fixture tests/fixtures/ted_search_page.json
cd dbt; dbt build --profiles-dir .; cd ..
streamlit run app/streamlit_app.py
```

Real data (`--source latest`, TED without `--fixture`), the Databricks backend, the evaluation
workflow and Power BI export: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Governance and privacy

- **GDPR scope.** Sole traders (*entrepreneurs individuels*) are natural persons, so supplier
  names are personal data. Names are needed for matching, so they are kept in silver and
  controlled at the serving layer.
- **Unity Catalog column masks on gold.** `mask_supplier_name` returns the name only to members
  of `procurelens_reviewers`, `***` otherwise. Masks are gold-only by design: a mask on silver made
  dbt itself read `***` and silently produced zero match candidates (found and fixed during deploy).
- **PII tags.** Every name column carries the UC tag `pii = personal_name`; tables are tagged by
  layer. Column descriptions are persisted as UC comments; lineage comes from UC and
  dbt docs.
- **Label handling.** Evaluation labels contain names and live only in gitignored `data/labels/`;
  the committed metrics JSON has counts only. Committed fixtures mask names (DECP) or are synthetic (TED).
- **Source etiquette.** TED notice pages sit behind an AWS WAF bot challenge; it is not bypassed.
  TED data comes from the official Search API only.

## Documentation

- [Case study](docs/CASE_STUDY.md): problem, decisions, trade-offs, next steps
- [Limitations](docs/LIMITATIONS.md)
- [3-minute demo script](docs/VIDEO_SCRIPT.md)
- [Project plan and progress log](docs/PLAN.md): every number above, with its date
- [Power BI guide](dashboards/POWERBI.md) · [Databricks runbook](databricks/README.md) · [Development](docs/DEVELOPMENT.md)

## Stack

Python 3.11, DuckDB, dbt (dbt-duckdb, dbt-databricks), Databricks Free Edition (Unity Catalog,
Delta, Lakeflow declarative pipelines, Jobs, Asset Bundles, Python UDF), Streamlit + Altair,
Power BI, pytest, ruff, mypy.

Data: [DECP](https://www.data.gouv.fr/) (French open data) and
[TED](https://ted.europa.eu/) (EU open data).
