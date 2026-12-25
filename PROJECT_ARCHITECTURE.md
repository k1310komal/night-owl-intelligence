# PROJECT_ARCHITECTURE.md — Zippto Night Owl (Phase 1)

## 1. Architectural Goals

Design a modular, auditable, reproducible analytics and AI assistant platform for **Zippto Night Owl** that:
- Keeps raw source files **immutable**.
- Separates ingestion, cleaning, validation, storage, SQL logic, statistical analysis, ML forecasting, RAG/retrieval, UI, and PDF reporting.
- Runs core analytics cleanly on local CPU hardware using **DuckDB + Pandas + SciPy/Statsmodels/Scikit-learn**.
- Isolates heavy LLM/embedding components (**Ollama + LangChain + FAISS + `all-MiniLM-L6-v2`**) so they can be toggled or deployed separately from the analytical core.

> **Environment Note:** This AI Studio workspace hosts a React/Vite web preview server on port 3000 with `python3` 3.11.2 (without `pip`, `streamlit`, or `ollama`). All Python modules will be architected to run locally or in a dedicated Python deployment container, while keeping the raw ZIP untouched.

---

## 2. Proposed Folder Structure (Improved)

```text
Zippto_Night_Owl/
│
├── data/
│   ├── raw/                  # Immutable original ZIP (never modified)
│   ├── interim/              # Optional extracted read-only snapshots (gitignored)
│   └── processed/            # Cleaned Parquet/CSV tables + validation manifests
│
├── database/
│   ├── schema.sql            # Canonical DuckDB star-schema DDL + analytical views
│   ├── database_documentation.md
│   ├── zippto_mirror.sqlite  # Executed ANSI-SQL mirror (DuckDB not installed in preview container)
│   └── db_manager.py         # Local DuckDB builder/validator CLI
│
├── sql/
│   ├── schema.sql            # Star-schema DDL copy
│   ├── metric_definitions.sql
│   ├── business_questions.sql # Q01–Q12 mandatory business questions
│   ├── revenue_analysis.sql
│   ├── unit_economics.sql
│   ├── customer_analysis.sql
│   ├── experiment_queries.sql
│   └── data_quality_queries.sql
│
├── scripts/
│   └── inspect_dataset.py    # Zero-dependency Phase 1 read-only ZIP profiler
│
├── src/
│   ├── config.py             # Paths, IST timezone, launch timestamp, business constants
│   ├── ingestion/            # Archive loader and schema verification
│   ├── cleaning/             # Deduplication, city normalization, UTC→IST, refunds
│   ├── validation/           # Great-expectations-style rule checks & anomaly ledger
│   ├── analytics/            # Business metrics & KPI aggregations (Q1–Q12)
│   ├── unit_economics/       # Contribution margin (incl. zero-order store-nights)
│   ├── experiments/          # A/B testing, SRM checks, power & hypothesis tests (SciPy/Statsmodels)
│   ├── customers/            # Cohort retention, RFM, repeat-order behavior
│   └── forecasting/          # Time-series & demand forecasting (Statsmodels/Scikit-learn)
│
├── rag/
│   ├── ingestion.py          # Chunks Markdown/docs/schema/report outputs
│   ├── embeddings.py         # Local all-MiniLM-L6-v2 embedding wrapper
│   ├── index_store.py        # FAISS dense vector index + BM25 sparse index persistence
│   ├── hybrid_retriever.py   # Reciprocal Rank Fusion (FAISS + BM25)
│   └── chatbot.py            # LangChain + Ollama router combining RAG + read-only DuckDB SQL
│
├── dashboard/
│   ├── pages/                # Multipage Streamlit views (Overview, Unit Econ, Experiments, Cohorts, Forecast, AI)
│   ├── components/           # Plotly chart builders, KPI cards, filter sidebar
│   └── state.py              # Cached DuckDB read helpers & filter state
│
├── reports/
│   ├── pdf_generator.py      # ReportLab executive PDF compiler
│   └── artifacts/            # Generated JSON profiles, charts, and PDF exports
│
├── tests/
│   ├── test_cleaning.py
│   ├── test_validation.py
│   ├── test_unit_economics.py
│   ├── test_sql_queries.py
│   └── test_rag_retrieval.py
│
├── app.py                    # Streamlit entrypoint
├── requirements.txt          # Core vs. optional ML/LLM dependency manifest
├── README.md
├── .gitignore
├── DATASET_INSPECTION.md
├── DATA_DICTIONARY.md
├── BUSINESS_QUESTION_MAPPING.md
├── PROJECT_ARCHITECTURE.md
└── PROJECT_STATUS.md
```

### Improvements Over the Base Structure
1. **Added `data/interim/`**: Prevents accidental writes to `data/raw/` while caching parsed read-only extracts.
2. **Added `scripts/`**: Separates one-time inspection/CLI utilities from production `src/` packages.
3. **Subdivided `sql/` (`ddl/`, `validation/`, `analytics/`)**: Ensures SQL powering the dashboard, PDF report, and chatbot stays single-source-of-truth.
4. **Subdivided `src/` by analytical domain**: Cleanly decouples all 17 responsibilities without monolithic notebooks or scripts.
5. **Separated `reports/artifacts/`**: Keeps generated binaries/PDFs out of source code and easy to `.gitignore`.

---

## 3. Component Responsibilities (All 17 Concerns)

| # | Concern | Module | Key Technologies |
| --- | --- | --- | --- |
| 1 | Raw data | `data/raw/` | Immutable ZIP archive |
| 2 | Processed data | `data/processed/` | Parquet / CSV outputs |
| 3 | Data cleaning | `src/cleaning/` | Pandas, NumPy |
| 4 | Data validation | `src/validation/`, `sql/validation/` | Pandas, DuckDB assertions |
| 5 | Database operations | `database/db_manager.py` | DuckDB (read/write builder, read-only query mode) |
| 6 | SQL queries | `sql/analytics/` | DuckDB SQL |
| 7 | Business analytics | `src/analytics/` | DuckDB, Pandas |
| 8 | Unit economics | `src/unit_economics/` | SQL store-calendar spine, Pandas, NumPy |
| 9 | Experiment analysis | `src/experiments/` | SciPy, Statsmodels |
| 10 | Customer analytics | `src/customers/` | Pandas, DuckDB window functions |
| 11 | Forecasting | `src/forecasting/` | Statsmodels, Scikit-learn |
| 12 | RAG document processing | `rag/ingestion.py` | LangChain text splitters |
| 13 | Hybrid retrieval | `rag/hybrid_retriever.py` | FAISS + BM25 (`rank-bm25`) + `all-MiniLM-L6-v2` |
| 14 | SQL-powered AI chatbot | `rag/chatbot.py` | LangChain + Ollama + guarded read-only DuckDB SQL |
| 15 | Streamlit dashboard | `app.py`, `dashboard/` | Streamlit, Plotly |
| 16 | PDF report generation | `reports/pdf_generator.py` | ReportLab |
| 17 | Tests | `tests/` | Pytest |

---

## 4. End-to-End Data Flow

```text
Original ZIP (data/raw/) [read-only]
        │
        ▼
Inspection & Schema Gate (scripts/inspect_dataset.py → DATASET_INSPECTION.md)
        │
        ▼
Cleaning Pipeline (src/cleaning/)
  • Deduplicate exact rows & duplicate order IDs
  • Standardize city names & categorical labels
  • Convert timestamps to canonical IST (Asia/Kolkata)
  • Tag test orders, delivered/cancelled, night window, post-launch
  • Reconcile refunds & negative rows
        │
        ▼
Validation Gate (src/validation/ + sql/validation/)
  • Referential integrity, range checks, reconciliation totals
  • Reject / quarantine ledger written to reports/artifacts/
        │
        ▼
Processed Parquet + DuckDB (data/processed/ → database/zippto.duckdb)
  • Includes full store × night-date spine (captures zero-order store-nights)
        │
        ├──────────────────┬──────────────────┬──────────────────┐
        ▼                  ▼                  ▼                  ▼
SQL Analytics Layer   Stats/ML Layer     ReportLab PDF      RAG + Chatbot
(Q1–Q12, Unit Econ)   (A/B, Forecast)    (Executive Pack)   (FAISS+BM25+Ollama)
        │                  │                  │                  │
        └──────────────────┴──────────────────┴──────────────────┘
                                   │
                                   ▼
                        Streamlit + Plotly Dashboard
```

---

## 5. AI Chatbot Architecture (RAG + SQL)

1. **Knowledge Corpus**: Data dictionary, business rules, cleaning decisions, `questions.md`, SQL query specs, and verified analytical summaries.
2. **Hybrid Retrieval**:
   - Dense index: `all-MiniLM-L6-v2` embeddings stored in **FAISS** (semantic match).
   - Sparse index: **BM25** (`rank-bm25`) for exact column names, IDs, dates, and KPI terms.
   - Fusion: Reciprocal Rank Fusion (RRF) merges top-k hits before prompt assembly.
3. **Read-Only SQL Path**:
   - Intent router (LangChain) decides between document Q&A, SQL query generation, or hybrid synthesis.
   - SQL safety validator permits **SELECT/WITH only**, blocks DDL/DML, enforces row limits, and executes against a **read-only** DuckDB connection.
4. **LLM Execution**:
   - **Ollama** local model (e.g., 7B/8B quantized instruct model — final selection deferred until local RAM/GPU specs are confirmed).
   - Answers cite exact source documents and/or executed SQL so business stakeholders can audit every number.

---

## 6. Deployment & Resource Split

| Layer | Can Run Locally (CPU / 8–16 GB RAM)? | Separate Deployment Consideration |
| --- | --- | --- |
| Inspection, Cleaning, DuckDB, SQL, Analytics | Yes (lightweight) | Optional scheduled CI/batch job |
| SciPy / Statsmodels / Scikit-learn | Yes | None required for typical CSV scale |
| Streamlit + Plotly | Yes | Containerized web service (e.g., Cloud Run / Docker) |
| ReportLab PDF | Yes | Triggered on-demand or batch |
| `all-MiniLM-L6-v2` + FAISS + BM25 | Yes (~90 MB model, CPU-friendly) | Pre-build index during build step |
| Ollama LLM inference | Depends on local RAM/VRAM (recommend >=16 GB RAM for 7B–8B quantized) | Dedicated GPU/inference host if serving multiple dashboard users |
