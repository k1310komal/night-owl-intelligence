# Zippto Night Owl — AI-Powered Business Analytics Platform

End-to-end data cleaning, analytical SQL database, unit economics, A/B experimentation, time-validated demand forecasting, automated PDF reporting, Hybrid RAG AI assistant, and interactive Streamlit dashboard for **Zippto Night Owl** (`2026-08-03` to `2026-11-22` IST; 56 post-launch operating nights across Bengaluru, Mumbai, Gurugram, and Hyderabad).

---

## 1. Business Problem
Zippto launched midnight grocery delivery (**00:00–04:00 IST**) across 16 stores in four cities alongside an A/B free-delivery experiment (**42,000 assigned users**). Leadership needed verified answers on data quality, night vs day profitability, free-delivery incrementality, customer repeat behavior, near-term demand, and whether to scale, modify, or discontinue midnight delivery.

## 2. Project Objectives
- Clean and reconcile raw order, refund, customer, rider, store, cost, and experiment datasets.
- Build a reproducible analytical database (`DuckDB` + read-only `SQLite` mirror) answering all **12 mandatory business questions**.
- Quantify unit economics (including zero-order store-nights), experiment lift, statistical significance, and novelty fade.
- Validate 4-week night demand forecasts chronologically (no random split) and simulate hypothetical cost/volume/fee scenarios.
- Deliver an interactive 8-page Streamlit dashboard, a grounded AI Business Assistant, and automated Executive/Detailed PDF reports.

## 3. Technology Stack
- **Analytics & Data Engineering:** Python 3.11+, Pandas, NumPy, DuckDB (with read-only SQLite mirror fallback), SciPy, Statsmodels, Scikit-learn
- **Dashboard & Visualization:** Streamlit, Plotly (plus React + Vite + Recharts interactive web preview)
- **AI Business Assistant:** Deterministic read-only SQL engine + Hybrid RAG (BM25 + sublinear TF-IDF cosine + RRF) + optional configurable LLM (Cloud Gemini/OpenAI via Streamlit Secrets, or local Ollama + Llama 3.2)
- **Reporting:** ReportLab (with built-in pure-stdlib PDF 1.4 fallback)
- **Quality:** `unittest` (57 automated checks across Phases 2–7)

## 4. Key Features
- **8-Page Streamlit Dashboard (`app.py`, `dashboard.py`):** Executive Overview (with CFO verdict & PDF downloads), Data Quality, Orders & Revenue, Unit Economics (incl. Scenarios 1–4), Customer Analytics, Experiment Analysis, Demand Forecasting (model comparison + city-wise 28-day forecasts), and live AI Business Assistant.
- **Global Interactive Filters:** Date range (IST), city, hour range, night/day, and experiment group with CSV downloads and filter reset.
- **12 Mandatory + Bonus + Open-Ended AI Assistant:** Read-only SQL validation (`src/sql_safety.py`), follow-up context tracking, strategic Phase 7 recommendations, CFO summary, and honest off-topic/missing-data guardrails.
- **Downloadable CFO PDF Reports:** `Zippto_Executive_Summary_Report.pdf` and `Zippto_Detailed_Analytics_Report.pdf`.

## 5. Key Verified Findings
- **Delivered orders (post-cleaning, 16 weeks):** `316,981` (`3,702` duplicates removed; `102,224` legacy UTC rows converted to IST).
- **Night vs Day profitability (post-launch):** Night **`-₹21.52/order`** (`-₹631,513.38` total across `29,343` orders and `896` store-nights) vs Day **`+₹97.17/order`** pre-store.
- **Best / Worst night cities:** Bengaluru **`-₹1.77/order`** (closest to breakeven) · Hyderabad **`-₹52.14/order`** (steepest loss).
- **Free-delivery experiment:** `+14.85%` orders/user lift (`0.7467` vs `0.6501`, `p=0.0`), but pre-store CM/user fell **`-₹12.48`** (`p=0.0`) and lift faded from `+22.37%` (W1–W4) to `+7.46%` (W5–W8).
- **4-week night demand forecast:** **`13,926` orders** (Holt-Winters Seasonal ETS; 14-day chronological holdout MAE `16.08`, RMSE `22.29`, MAPE `3.27%`; 90% CI `12,371–15,480`).
- **CFO Verdict:** **`CONDITIONAL CONTINUE — MODIFY UNIT ECONOMICS BEFORE SCALING`** (`Mixed Evidence`).

## 6. Architecture & Folder Structure
```text
Zippto_Night_Owl/
├── app.py                     # Main Streamlit Cloud entrypoint (8-page dashboard)
├── dashboard.py               # Reusable Streamlit page renderers, filters & LLM resolver
├── requirements.txt           # Streamlit Community Cloud compatible dependencies
├── .streamlit/
│   ├── config.toml            # Theme, headless server & XSRF settings
│   └── secrets.toml.example   # Safe template for optional Cloud LLM / local Ollama keys
├── .gitignore                 # Excludes secrets, .env, venvs, caches & temp artifacts
├── server.ts                  # Optional Express backend for the React preview (/api/*)
├── assets/styles.css          # Light SaaS theme + navy sidebar styling
├── database/                  # schema.sql, db_manager.py, docs & zippto_mirror.sqlite
├── data/processed/            # Cleaned analytical CSV tables & 896-row store-night spine
├── sql/                       # Q01–Q12 & analytical SQL files
├── src/                       # Cleaning, DB, Phase 4 analytics, Hybrid RAG, SQL safety,
│                              # AI assistant, Phase 7 forecasting & PDF report modules
├── scripts/                   # Phase 3/4 runners & safe CLI assistant bridge
├── reports/                   # Data quality, SQL outputs, Phase 4 JSON & Phase 7 JSON/PDFs
├── docs/                      # Dashboard, AI Assistant, Forecasting, Insights & Report docs
└── tests/                     # 57 automated unit tests across Phases 2–7
```

## 7. Installation & Run Locally
```bash
git clone <YOUR_GITHUB_REPO_URL>
cd Zippto_Night_Owl
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Optional: materialize local DuckDB database (app also supports read-only SQLite mirror / CSVs)
python3 -m src.database --init

# Run the 8-page Streamlit dashboard
streamlit run app.py
```

### Optional LLM Configuration
- **Local Development (Ollama + Llama 3.2):** Set `LLM_PROVIDER="ollama"`, `OLLAMA_HOST="http://localhost:11434"`, and `OLLAMA_MODEL="llama3.2"` in `.streamlit/secrets.toml` (copied from `.streamlit/secrets.toml.example`) or environment variables.
- **Streamlit Community Cloud:** Add `GEMINI_API_KEY` (or `OPENAI_API_KEY`) in **App Settings → Secrets**. **Never commit real keys to GitHub.**
- **No LLM configured:** The entire dashboard and deterministic SQL / Phase 4 / Phase 7 / Hybrid RAG chatbot still work with zero errors.

## 8. Run Automated Tests
```bash
python3 -m unittest discover -s tests -v
```

## 9. Deployment URLs & Status
- **GitHub Repository URL:** *Pending your push (connect via the GitHub button or `git remote add origin ...`)*
- **Live Streamlit Community Cloud URL:** *Pending your Streamlit Cloud deployment (`https://share.streamlit.io/`, main file: `app.py`)*
- **AI Studio Preview (Dev):** https://ais-dev-4jaiujelezofmlyhssbcgz-509628157585.asia-southeast1.run.app

## 10. Updating the Live App via GitHub
1. Edit code or regenerate reports (`python3 -m src.phase7_analytics && python3 -m src.pdf_reports`).
2. Run tests: `python3 -m unittest discover -s tests -v`.
3. Commit and push to your connected GitHub branch — Streamlit Community Cloud automatically rebuilds and redeploys.

## 11. Screenshots
- Add desktop and mobile screenshots under `assets/screenshots/` after your first live Streamlit Community Cloud deployment.

## 12. Limitations & Future Improvements
- Post-launch window covers 8 weeks (56 nights); longer seasonality (festivals, weather) is unobserved.
- Dataset lacks SKU-level baskets, payment methods, marketing spend, refund reason codes, and rider shift hours.
- Static fee-removal scenarios do not model customer price elasticity or churn.
- Streamlit Cloud ephemeral storage does not persist user chat history across restarts; add an external store if multi-user persistence is needed.
- Files `data/processed/cleaned_delivered_orders.csv` (55 MB), `cleaned_orders.csv` (58 MB), and `database/zippto_mirror.sqlite` (78 MB) are under GitHub's 100 MB limit (above GitHub's 50 MB warning); consider Git LFS or Parquet conversion in future iterations for faster clones.
