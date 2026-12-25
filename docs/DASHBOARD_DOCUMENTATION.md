# Dashboard Documentation — Zippto Night Owl (Phase 5)

## 1. Architecture & Files

- `app.py` — Main Streamlit application, navy sidebar navigation, global filters, and `Clear Filters` reset.
- `dashboard.py` — All 8 page renderers, cached DuckDB/CSV loader, dynamic filtering, pure 4-week demand forecast model, and CSV download helpers.
- `assets/styles.css` — Light SaaS theme (`#F8FAFC` canvas, `#0F172A` navy sidebar, `#2563EB` / `#4F46E5` blue/indigo accents).
- Reuses verified Phase 1–4 artifacts without duplicating business logic or hardcoding KPIs.

## 2. Implemented Pages (8)

1. **Executive Overview** — Filtered KPIs (delivered orders, GMV, Net GMV, night contribution margin incl. fixed store cost, on-time SLA), daily orders chart, verified insights, and filtered orders CSV export.
2. **Data Quality** — Raw vs cleaned reconciliation, duplicate removal, UTC conversion, city standardization audit, and referential integrity table.
3. **Orders & Revenue** — Night vs Day summary (orders, GMV, Net GMV, AOV, discounts, parent-linked refunds, refund rate, on-time %), city GMV & hourly demand charts.
4. **Unit Economics** — Dynamic night revenue, variable costs, fixed store-night spine cost, city CM/order chart, and clearly labeled hypothetical rider cost scenarios (`+10%`, `+15%`, `+20%`).
5. **Customer Analytics** — Night-only, day-only, overlap segments, repeat rate, night order frequency chart, and 8-week cohort retention matrix.
6. **Experiment Analysis** — Original `42,000` assigned users (incl. zero-order users), SRM, lift & margin erosion, weekly novelty chart (`W1: +36.57%` → `W8: -0.03%`), and city-level results.
7. **Demand Forecasting** — Live 28-day (4-week) forecast using multiplicative day-of-week seasonality × OLS linear trend fitted over filtered actuals with a 90% residual band.
8. **AI Business Assistant** — Disabled chat input placeholder only; full RAG + read-only SQL chatbot is reserved for **Phase 6**.

## 3. Running Locally

```bash
pip install -r requirements.txt
# Optional: materialize DuckDB first (dashboard falls back automatically to data/processed/ CSVs if absent)
python3 -m src.database --init
streamlit run app.py
```

## 4. Container Verification Note

`streamlit`, `pandas`, `duckdb`, and `plotly` are not installed in this preview container, so live browser rendering of `streamlit run app.py` must be run on your local machine. Syntax compilation (`py_compile`) and all pure data/filter/forecast/KPI tests pass in `tests/test_phase5_dashboard.py`.
