# Zippto Night Owl — Automated PDF Reports Documentation (Phase 7)

## 1. Generated Reports
Both reports are generated reproducibly by `src/pdf_reports.py` directly from `reports/phase7/PHASE7_ANALYTICS.json` (zero hardcoded metrics):

| Report | File Path | Purpose |
| :--- | :--- | :--- |
| **Executive Summary Report** | `reports/phase7/Zippto_Executive_Summary_Report.pdf` | Concise CFO brief: overall verdict, key KPIs, 9 CFO decision questions & answers, top insights, headline scenarios, and recommended actions. |
| **Detailed Business Analytics Report** | `reports/phase7/Zippto_Detailed_Analytics_Report.pdf` | Full analytical appendix: model validation comparison table, city-wise 28-day forecasts, complete Scenarios 1–4 tables, all 9 5-part structured insights, CFO summary, and methodological limitations. |

## 2. Generation Engine
- Uses **ReportLab** automatically when installed in a local Python environment.
- Uses a built-in pure-stdlib **PDF 1.4 generator** (`%PDF-1.4` header, paginated Helvetica typography, valid xref table and `%%EOF` trailer) when ReportLab is unavailable (such as minimal container runtimes).

## 3. Regenerating Reports
```bash
python3 -m src.phase7_analytics   # rebuilds reports/phase7/PHASE7_ANALYTICS.json
python3 -m src.pdf_reports        # rebuilds both PDF reports
```

## 4. Download Locations
- **React Web Preview (`Insights & Reports` tab):** Direct buttons hit `GET /api/phase7/reports/executive` and `GET /api/phase7/reports/detailed` (allowlisted `application/pdf` responses with safe `path.resolve` checks).
- **Streamlit Dashboard (`Executive Overview` page):** Built-in `st.download_button` controls for both PDFs.
- **Project ZIP Bundle:** Included under `reports/phase7/`.
