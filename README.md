# AI BI & Text-to-SQL Copilot

An end-to-end, portfolio-ready **Business Intelligence Copilot** that translates plain-English business questions into **safe, read-only SQL**, executes them against a star-schema warehouse, renders charts, and writes an **executive-ready readout memo**.

Built for **Business Analyst**, **Data Analyst**, and **AI Analytics** workflows (1–2 years experience scope).

> **Data Disclosure:** All records in `data/analytics_warehouse.db` are **100% synthetic/simulated data** generated deterministically by `src/seed_data.py` solely for portfolio demonstration.

## Architecture

```mermaid
flowchart LR
    U["Stakeholder Question"] --> P["Semantic Planner / Optional LLM"]
    P --> G["Read-Only SQL Guardrails"]
    G --> DB[("SQLite Star Schema")]
    DB --> V["Auto Chart & Table"]
    DB --> M["Executive Memo Generator"]
    E["20-Question Eval Harness"] --> P
```

## Key Features

- **Star-Schema Warehouse (`src/seed_data.py`):** 4 regions, 10 SaaS/add-on/services products, 420 customers, 420 subscriptions, and 2,600 orders across 2025–2026 — including a planted **West Q3 2026 discounting & margin-compression scenario** for realistic root-cause analysis.
- **SQL Safety Guardrails (`src/sql_guard.py`):** Blocks DDL/DML (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `PRAGMA`), prevents multi-statement injection, enforces table allowlists, strips comments/literals before validation, and injects a safe `LIMIT`.
- **Dual-Mode NL-to-SQL (`src/semantic_engine.py`):** Works **100% offline** with zero API keys via a structured semantic planner across 20 core BA intents (MRR, ARR, ARPU, churn, margin compression, regional/channel/segment cuts, GenAI adoption, discount outliers, YoY), and supports optional `OPENAI_API_KEY` mode for custom ad-hoc SQL.
- **Executive Memo Synthesis (`src/copilot.py`):** Automatically formats headline finding, primary driver, range comparison, and recommended action.
- **Evaluation Harness (`evals/run_eval.py`):** Benchmarks intent routing, SQL execution validity, row-count assertions, and latency across 20 business questions.
- **CI & Container Ready:** Includes `unittest`/`pytest` suite, GitHub Actions CI, and `Dockerfile`.

## Quickstart

```bash
# 1. Seed the synthetic warehouse
python -m src.seed_data

# 2. Run unit tests & 20-question eval benchmark
python -m unittest discover -s tests -v
python -m evals.run_eval

# 3. Launch the Streamlit app
pip install -r requirements.txt
streamlit run app.py
```

## Verified Evaluation Summary

- **Unit Tests:** 6/6 passing (`python -m unittest discover -s tests -v`)
- **20-Question SQL Benchmark (`evals/run_eval.py`):** **100.0% Intent Accuracy**, **100.0% Execution Accuracy**, **6.94 ms** average latency on SQLite.

## Tools & Multi-Format Artifacts

| Tool / Layer | Artifact | Purpose |
| --- | --- | --- |
| **SQL** | [`sql/01_schema_ddl.sql`](sql/01_schema_ddl.sql), [`sql/02_executive_kpis.sql`](sql/02_executive_kpis.sql) | Star-schema DDL, CTEs, `LAG`/window growth, Pareto share, margin root-cause queries |
| **Power BI (DAX)** | [`powerbi/dax_measures.dax`](powerbi/dax_measures.dax), [`powerbi/README.md`](powerbi/README.md) | Ready-to-load measures for Net Revenue, Gross Margin %, Discount Cap Variance, MRR, ARR, Churn |
| **Excel (`.xlsx`)** | [`excel/regional_kpi_summary.xlsx`](excel/regional_kpi_summary.xlsx) | Formula-driven regional KPI tracker (`SUM`, `AVERAGE`, `IF` cap-breach flags) |
| **Jupyter Notebook** | [`notebooks/business_insights_case_study.ipynb`](notebooks/business_insights_case_study.ipynb) | End-to-end West Q3 margin compression & churn business case study |
| **HTML/CSS/JS Dashboard** | [`docs/index.html`](docs/index.html) | Zero-setup interactive executive dashboard (GitHub Pages ready) |
| **Python / Streamlit / CI** | `src/`, `app.py`, `evals/`, `Dockerfile`, `.github/workflows/ci.yml` | Guardrailed NL-to-SQL engine, 20-question eval harness, unit tests, containerized app |

## Project Structure

```text
ai-bi-sql-copilot/
├── .github/workflows/ci.yml
├── docs/index.html
├── evals/
│   ├── benchmark_questions.json
│   └── run_eval.py
├── excel/regional_kpi_summary.xlsx
├── notebooks/business_insights_case_study.ipynb
├── powerbi/
│   ├── README.md
│   └── dax_measures.dax
├── sql/
│   ├── 01_schema_ddl.sql
│   └── 02_executive_kpis.sql
├── src/
│   ├── copilot.py
│   ├── seed_data.py
│   ├── semantic_engine.py
│   └── sql_guard.py
├── tests/test_copilot.py
├── app.py
├── Dockerfile
└── requirements.txt
```
