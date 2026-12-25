# Zippto Night Owl — AI Business Assistant Documentation (Phase 6)

## Architecture

The AI Business Assistant uses a single verified Python engine (`src/ai_assistant.py`) shared across the Streamlit dashboard (`app.py` / `dashboard.py`), the Express backend (`server.ts` via `scripts/assistant_cli.py`), and automated tests (`tests/test_phase6_ai_assistant.py`).

### Core Modules
- **`src/rag_engine.py`** — Hybrid RAG combining BM25 lexical ranking and sublinear TF-IDF cosine similarity (unigrams + bigrams) using Reciprocal Rank Fusion (`k = 60`) across project Markdown docs (`METRIC_DEFINITIONS.md`, `DATA_DICTIONARY.md`, `DATASET_INSPECTION.md`, `BUSINESS_QUESTION_MAPPING.md`, `PROJECT_ARCHITECTURE.md`, `PHASE2_DATA_QUALITY_STATUS.md`, `SQL_RESULTS_VALIDATION.md`, `database/database_documentation.md`, `reports/phase4/PHASE4_REPORT.md`, `docs/DASHBOARD_DOCUMENTATION.md`).
- **`src/sql_safety.py`** — Live schema introspection (`DuckDB` when available, otherwise read-only `database/zippto_mirror.sqlite`) and strict read-only SQL validator. Blocks multi-statement queries, mutating/admin keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `PRAGMA`, `ATTACH`, `sqlite_master`, etc.), unknown tables, and unknown columns. Enforces safe `LIMIT` caps (`default 100`, `max 250`).
- **`src/ai_assistant.py`** — 10-step natural-language query engine supporting:
  1. **All 12 Mandatory Business Questions (Q01–Q12)** via live SQL execution (zero hardcoded KPIs).
  2. **Bonus Business Questions** — Customer behavior overlap & segmentation, revenue/profitability by city/hour, cost drivers, rider cost sensitivity scenarios (`+10%`, `+15%`, `+20%`, or custom `%`), experiment statistical significance, SRM/balance, novelty fade (W1–W8), city-level experiment breakdown, GMV/CM per assigned user, and 4-week demand forecasting with live 14-day holdout backtest (`MAE`, `RMSE`, `MAPE`).
  3. **Open-Ended Dataset Question Answering** — Dynamic schema-aware SQL planner for arbitrary queries (top-N customers, orders between hours X and Y, weekday/week/month breakdowns, avg delivery time, store operating costs, top profitable stores, refund rate by dimension, volume vs rider cost Pearson correlation, customers with `>= N` orders, city night vs day comparison, promo codes, order statuses, rider counts/rates, source system breakdown).
  4. **Novel LLM NL→SQL Handoff (`server.ts`)** — For novel domain queries not covered by the deterministic planner, `server.ts` invokes server-side **Gemini (`gemini-helium`)** via `@google/genai` Interactions API (`ai.interactions.create`), validates the generated SQL through `src/sql_safety.py`, executes it read-only, and grounds the plain-English summary strictly on the returned rows.
  5. **Follow-Up Context Resolution** — Carries `context_state` (`last_qid`, `last_city`, `last_daypart`, `last_month`) so short follow-ups like `"What about Mumbai?"`, `"Break that down by city"`, or `"And is that statistically significant?"` resolve accurately.
  6. **Honest Guardrails** — Clearly declines off-topic questions and explains exactly which column/table is missing for unavailable attributes (phone/email/names, SKUs, payment methods, weather/traffic, ratings/tips, GPS/distance, app telemetry).

## Endpoints (`server.ts`)
- `GET /api/assistant/health` — Returns backend readiness and whether server-side Gemini NL→SQL is configured.
- `GET /api/assistant/schema` — Returns live discovered tables, views, columns, row counts, and Hybrid RAG index stats.
- `POST /api/assistant/ask` — Runs the unified assistant with conversation history and `context_state`.
- `POST /api/assistant/run-sql` — Read-only SQL sandbox validated by `src/sql_safety.py`.

## Verification
- Automated suite: `python3 -m unittest discover -s tests -v` (**45/45 tests passing**, cross-checking all 12 mandatory questions, 18 bonus + 4 forecasting questions, 16 open-ended questions, follow-ups, paraphrases, filters, Hybrid RAG, SQL safety blocks, and off-topic/missing-data guardrails).
- Note on local DuckDB/Streamlit runtime: install `requirements.txt` and run `streamlit run app.py` (when `database/zippto.duckdb` exists and `duckdb` is installed, the assistant automatically queries DuckDB; otherwise it seamlessly queries the verified read-only `database/zippto_mirror.sqlite` mirror).
