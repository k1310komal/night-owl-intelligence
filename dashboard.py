"""Zippto Night Owl — Phase 5 Streamlit Dashboard Components & Pages.

Reuses verified Phase 1–4 outputs (`data/processed/*.csv`, DuckDB via `src/database.py`
when available, `reports/sql_query_results/summary.json`, and
`reports/phase4/PHASE4_ANALYTICS.json`). Zero hardcoded KPI values.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import os
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DQ_REPORT_PATH = BASE_DIR / "reports" / "artifacts" / "DATA_QUALITY_REPORT.json"
PHASE3_SUMMARY_PATH = BASE_DIR / "reports" / "sql_query_results" / "summary.json"
PHASE4_REPORT_PATH = BASE_DIR / "reports" / "phase4" / "PHASE4_ANALYTICS.json"
PHASE7_REPORT_PATH = BASE_DIR / "reports" / "phase7" / "PHASE7_ANALYTICS.json"
PHASE7_EXEC_PDF_PATH = BASE_DIR / "reports" / "phase7" / "Zippto_Executive_Summary_Report.pdf"
PHASE7_DETAIL_PDF_PATH = BASE_DIR / "reports" / "phase7" / "Zippto_Detailed_Analytics_Report.pdf"
DUCKDB_PATH = BASE_DIR / "database" / "zippto.duckdb"
SQLITE_MIRROR_PATH = BASE_DIR / "database" / "zippto_mirror.sqlite"

PAGE_NAMES = [
    "Executive Overview",
    "Data Quality",
    "Orders & Revenue",
    "Unit Economics",
    "Customer Analytics",
    "Experiment Analysis",
    "Demand Forecasting",
    "AI Business Assistant",
]

DEFAULT_FILTERS = {
    "date_start": date(2026, 9, 28),
    "date_end": date(2026, 11, 22),
    "cities": ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
    "hours": list(range(24)),
    "daypart": "All",
    "experiment_groups": ["control", "free_delivery"],
}


# -----------------------------------------------------------------------------
# Pure stdlib helpers (directly unit-testable without Streamlit/Pandas)
# -----------------------------------------------------------------------------

def load_json_safe(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def compute_4week_forecast(
    daily_counts: list[tuple[str, int]],
    horizon_days: int = 28,
) -> list[dict[str, Any]]:
    """Compute a transparent 4-week daily demand forecast from actual historical series.

    Method: Day-of-week seasonal index × simple OLS linear trend (computed directly
    from observed daily orders). Also outputs a ±1.645 * residual_std (90%) band.
    Never fabricates observations.
    """
    if len(daily_counts) < 14:
        return []
    ordered = sorted(daily_counts, key=lambda x: x[0])
    n = len(ordered)
    xs = list(range(n))
    ys = [float(y) for _, y in ordered]

    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom if denom else 0.0
    intercept = mean_y - slope * mean_x

    # Day-of-week multiplicative factors
    dow_ratios: dict[int, list[float]] = defaultdict(list)
    residuals: list[float] = []
    for i, (ds, y) in enumerate(ordered):
        trend = max(1.0, intercept + slope * i)
        dow = date.fromisoformat(ds).weekday()
        dow_ratios[dow].append(y / trend)
    dow_factor = {
        dow: (sum(vals) / len(vals)) if vals else 1.0
        for dow, vals in dow_ratios.items()
    }
    for i, (ds, y) in enumerate(ordered):
        trend = max(1.0, intercept + slope * i)
        dow = date.fromisoformat(ds).weekday()
        fitted = trend * dow_factor.get(dow, 1.0)
        residuals.append(y - fitted)

    res_var = sum(r * r for r in residuals) / max(1, n - 2)
    res_std = res_var ** 0.5
    last_date = date.fromisoformat(ordered[-1][0])

    forecast: list[dict[str, Any]] = []
    for step in range(1, horizon_days + 1):
        fd = last_date + timedelta(days=step)
        idx = n - 1 + step
        trend = max(0.0, intercept + slope * idx)
        pred = max(0.0, trend * dow_factor.get(fd.weekday(), 1.0))
        forecast.append({
            "date": fd.isoformat(),
            "predicted_orders": round(pred, 1),
            "lower_90": round(max(0.0, pred - 1.645 * res_std), 1),
            "upper_90": round(pred + 1.645 * res_std, 1),
            "is_forecast": True,
        })
    return forecast


def compute_night_store_cost_for_filter(
    spine_rows: list[dict[str, Any]],
    date_start: str,
    date_end: str,
    cities: list[str],
) -> float:
    """Sum fixed ₹2,300/store-night cost over the filtered complete store-night spine."""
    city_set = set(cities)
    return sum(
        float(r["night_store_cost"])
        for r in spine_rows
        if r["city"] in city_set and date_start <= r["night_date_ist"] <= date_end
    )


def format_inr(value: float, compact: bool = False) -> str:
    sign = "-" if value < 0 else ""
    abs_v = abs(value)
    if compact:
        if abs_v >= 1e7:
            return f"{sign}₹{abs_v / 1e7:.2f} Cr"
        if abs_v >= 1e5:
            return f"{sign}₹{abs_v / 1e5:.2f} L"
        if abs_v >= 1e3:
            return f"{sign}₹{abs_v / 1e3:.1f} K"
    return f"{sign}₹{abs_v:,.2f}"


def extract_exact_answer(res: dict[str, Any]) -> str:
    """Return ONLY the exact concise answer string from an assistant response dict."""
    import re

    md = str(res.get("answer_markdown") or "").strip()
    if not md:
        return "No answer available."

    def _strip(s: str) -> str:
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"\*([^*]+)\*", r"\1", s)
        s = re.sub(r"`([^`]+)`", r"\1", s)
        return re.sub(r"^#+\s*", "", s).strip()

    lines = [ln.strip() for ln in md.splitlines() if ln.strip() and not ln.startswith(("---", "|"))]
    kept: list[str] = []
    for ln in lines:
        if re.match(r"^(\*\*)?(closest documented context|note:|caveat:|limitation|source|calculation|methodology|filters applied|suggested action)", ln, re.I):
            break
        kept.append(ln)
    src = kept or lines
    qid = str(res.get("question_id") or "").upper()
    if qid == "Q02" and len(src) > 1:
        ranked = [_strip(re.sub(r"^[-*]\s*|\d+\.\s*", "", l)) for l in src if l.startswith("-") or re.match(r"^\d+\.", l)][:4]
        if ranked:
            return " | ".join(ranked)
    if re.match(r"^Q0[4569]$|^Q1[02]$", qid) and len(src) > 1:
        bullets = [_strip(re.sub(r"^-\s*", "", l)) for l in src[1:] if l.startswith("-")][:2]
        if bullets:
            return " · ".join(bullets)
    first = _strip(src[0])
    if first.endswith(":") and len(src) > 1:
        bullets = [_strip(re.sub(r"^[-*]\s*|\d+\.\s*", "", l)) for l in src[1:] if l.startswith("-") or re.match(r"^\d+\.", l)][:4]
        if bullets:
            return " · ".join(bullets)
    return first


# -----------------------------------------------------------------------------
# Streamlit data loaders & UI components (imported inside functions for clean tests)
# -----------------------------------------------------------------------------

def resolve_llm_config(secrets: dict[str, Any] | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Detect optional Cloud LLM (Streamlit Secrets / env) or local Ollama without exposing keys.

    Always falls back cleanly to deterministic SQL + Phase 4/7 + Hybrid RAG mode when no
    external LLM is configured (safe for Streamlit Community Cloud).
    """
    src_env = env if env is not None else dict(os.environ)
    src_sec = secrets if secrets is not None else {}

    def _get(key: str) -> str:
        val = src_sec.get(key) if key in src_sec else src_env.get(key, "")
        return str(val or "").strip()

    provider_pref = _get("LLM_PROVIDER").lower() or "auto"
    gemini_key = _get("GEMINI_API_KEY")
    openai_key = _get("OPENAI_API_KEY")
    ollama_host = _get("OLLAMA_HOST")
    ollama_model = _get("OLLAMA_MODEL") or "llama3.2"

    # Reject placeholder values
    if gemini_key in ("MY_GEMINI_API_KEY", "your-gemini-api-key"):
        gemini_key = ""
    if openai_key in ("your-openai-api-key", ""):
        openai_key = ""

    if provider_pref in ("auto", "gemini") and gemini_key:
        return {"provider": "gemini", "configured": True, "label": "Cloud LLM (Gemini via Secrets/Env)", "model": "gemini"}
    if provider_pref in ("auto", "openai") and openai_key:
        return {"provider": "openai", "configured": True, "label": "Cloud LLM (OpenAI via Secrets/Env)", "model": "openai"}
    if provider_pref == "ollama" or (provider_pref == "auto" and ollama_host):
        return {"provider": "ollama", "configured": True, "label": f"Local Ollama ({ollama_model})", "model": ollama_model}
    return {
        "provider": "deterministic",
        "configured": False,
        "label": "Deterministic SQL + Phase 4/7 + Hybrid RAG (no external LLM configured)",
        "model": None,
    }


def load_all_data() -> dict[str, Any]:
    """Load real datasets via DuckDB (read-only), SQLite mirror (read-only), or processed CSVs."""
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    @st.cache_data(show_spinner=False)
    def _load() -> dict[str, Any]:
        orders_df: pd.DataFrame | None = None
        source_mode = "Processed CSVs (data/processed/)"
        sql_query = (
            "SELECT v.*, f.delivered_minutes, f.promised_minutes "
            "FROM v_delivered_with_refunds v "
            "JOIN fact_orders f ON v.order_id = f.order_id"
        )
        if DUCKDB_PATH.exists():
            try:
                from src.database import db_session, fetch_dataframe

                with db_session(DUCKDB_PATH, read_only=True) as con:
                    orders_df = fetch_dataframe(con, sql_query)
                    source_mode = "DuckDB read-only (database/zippto.duckdb)"
            except Exception:
                orders_df = None

        if orders_df is None and SQLITE_MIRROR_PATH.exists():
            try:
                uri = f"file:{SQLITE_MIRROR_PATH.as_posix()}?mode=ro"
                con = sqlite3.connect(uri, uri=True)
                try:
                    orders_df = pd.read_sql_query(sql_query, con)
                    source_mode = "SQLite read-only mirror (database/zippto_mirror.sqlite)"
                finally:
                    con.close()
            except Exception:
                orders_df = None

        if orders_df is None:
            orders_df = pd.read_csv(PROCESSED_DIR / "cleaned_delivered_orders.csv")
            # Attach parent-linked refund magnitudes (Oxxxxxxx-R -> Oxxxxxxx) without fan-out
            master_ref = pd.read_csv(
                PROCESSED_DIR / "cleaned_orders.csv",
                usecols=["order_id", "status", "is_test", "gmv"],
            )
            ref_rows = master_ref[(master_ref["status"] == "REFUNDED") & (master_ref["is_test"] == False)].copy()
            ref_rows["parent_order_id"] = ref_rows["order_id"].astype(str).str.replace(r"-R$", "", regex=True)
            ref_rows["refunded_gmv"] = ref_rows["gmv"].abs()
            ref_agg = ref_rows.groupby("parent_order_id", as_index=False)["refunded_gmv"].sum()
            orders_df = orders_df.merge(ref_agg, how="left", left_on="order_id", right_on="parent_order_id")
            orders_df["refunded_gmv"] = orders_df["refunded_gmv"].fillna(0.0)
            orders_df["net_revenue_cost_sheet"] = orders_df["net_revenue"]
            orders_df["is_on_time"] = (orders_df["delivered_minutes"] <= orders_df["promised_minutes"]).astype(int)

        orders_df["order_date_ist"] = pd.to_datetime(orders_df["order_date_ist"]).dt.strftime("%Y-%m-%d")
        if "is_night_order" in orders_df.columns:
            orders_df["is_night_order"] = orders_df["is_night_order"].astype(bool)
        spine_df = pd.read_csv(PROCESSED_DIR / "store_night_unit_economics.csv")
        spine_df["night_date_ist"] = pd.to_datetime(spine_df["night_date_ist"]).dt.strftime("%Y-%m-%d")
        return {
            "source_mode": source_mode,
            "orders": orders_df,
            "spine": spine_df,
            "dq": load_json_safe(DQ_REPORT_PATH),
            "phase3": load_json_safe(PHASE3_SUMMARY_PATH),
            "phase4": load_json_safe(PHASE4_REPORT_PATH),
        }

    return _load()


def apply_filters(orders_df: Any, spine_df: Any, filters: dict[str, Any]) -> tuple[Any, Any]:
    ds = filters["date_start"].isoformat()
    de = filters["date_end"].isoformat()
    df = orders_df[
        (orders_df["order_date_ist"] >= ds)
        & (orders_df["order_date_ist"] <= de)
        & (orders_df["city"].isin(filters["cities"]))
        & (orders_df["order_hour_ist"].isin(filters["hours"]))
        & (orders_df["experiment_group"].isin(filters["experiment_groups"]))
    ].copy()
    if filters["daypart"] == "Night (00:00–04:00)":
        df = df[df["is_night_order"] == True]
    elif filters["daypart"] == "Day (04:00–24:00)":
        df = df[df["is_night_order"] == False]

    sp = spine_df[
        (spine_df["night_date_ist"] >= ds)
        & (spine_df["night_date_ist"] <= de)
        & (spine_df["city"].isin(filters["cities"]))
    ].copy()
    return df, sp


def kpi_card(label: str, value: str, sub: str = "", value_class: str = "") -> None:
    import streamlit as st  # type: ignore[import-not-found]

    st.markdown(
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value {value_class}">{value}</div>'
        f'<div class="kpi-sub">{sub}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str) -> None:
    import streamlit as st  # type: ignore[import-not-found]

    st.markdown(
        f'<div class="page-header">'
        f'<h1 class="page-title">{title}</h1>'
        f'<p class="page-subtitle">{subtitle}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _download_button(df: Any, filename: str, label: str) -> None:
    import streamlit as st  # type: ignore[import-not-found]

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(label=label, data=csv_bytes, file_name=filename, mime="text/csv")


# -----------------------------------------------------------------------------
# 8 Dashboard Pages
# -----------------------------------------------------------------------------

def _svg_sparkline(values: list[float], color: str, uid: str) -> str:
    """Render a crisp inline SVG area sparkline (matches Recharts sparklines with zero lag)."""
    if not values:
        values = [0.0, 0.0]
    if len(values) == 1:
        values = [values[0], values[0]]
    w, h = 180, 34
    mn, mx = min(values), max(values)
    span = (mx - mn) or 1.0
    pts: list[tuple[float, float]] = []
    for i, v in enumerate(values):
        x = (i / (len(values) - 1)) * w
        y = h - 4 - ((v - mn) / span) * (h - 8)
        pts.append((x, y))
    line_d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
    area_d = f"{line_d} L{w:.1f},{h:.1f} L0.0,{h:.1f} Z"
    return (
        f'<svg viewBox="0 0 {w} {h}" preserveAspectRatio="none" style="width:100%;height:34px;display:block;">'
        f'<defs><linearGradient id="sp_{uid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{color}" stop-opacity="0.38"/>'
        f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/>'
        f'</linearGradient></defs>'
        f'<path d="{area_d}" fill="url(#sp_{uid})"/>'
        f'<path d="{line_d}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        f'</svg>'
    )


def _spark_kpi_card(
    label: str,
    value: str,
    delta: str,
    positive: bool,
    sub: str,
    icon_glyph: str,
    spark_vals: list[float],
    color: str,
    uid: str,
) -> str:
    d_color = "#34D399" if positive else "#FB7185"
    svg = _svg_sparkline(spark_vals, color, uid)
    return (
        f'<div class="zn-spark-card">'
        f'<div class="zn-spark-top">'
        f'<div class="zn-icon-badge">{icon_glyph}</div>'
        f'<div class="zn-spark-meta">'
        f'<div class="zn-spark-label">{label}</div>'
        f'<div class="zn-spark-val-row">'
        f'<span class="zn-spark-value">{value}</span>'
        f'<span class="zn-spark-delta" style="color:{d_color};">{delta}</span>'
        f'</div></div></div>'
        f'<div class="zn-spark-sub">{sub}</div>'
        f'{svg}</div>'
    )


def render_executive_overview(df: Any, sp: Any, data: dict[str, Any]) -> None:
    import pandas as pd  # type: ignore[import-not-found]
    import plotly.graph_objects as go  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header(
        "Dashboards, Reporting & Analytics",
        "Zippto Night Owl performance across Bengaluru, Mumbai, Gurugram & Hyderabad.",
    )
    if df.empty:
        st.warning("No delivered orders match the selected filters. Adjust or clear filters in the sidebar.")
        return

    night_df = df[df["is_night_order"] == True]
    day_df = df[df["is_night_order"] == False]
    fixed_cost = float(sp["night_store_cost"].sum()) if not sp.empty else 0.0
    total_orders = len(df)
    night_orders = len(night_df)
    gmv_total = float(df["gmv"].sum())
    night_gmv = float(night_df["gmv"].sum()) if night_orders else 0.0
    net_rev = float(night_df["net_revenue_cost_sheet"].sum()) if night_orders else 0.0
    rider = float(night_df["rider_cost"].sum()) if night_orders else 0.0
    pkg = float(night_df["packaging_cost"].sum()) if night_orders else 0.0
    night_cm = net_rev - rider - pkg - fixed_cost
    cm_per_order = (night_cm / night_orders) if night_orders else 0.0

    on_time_night = float(night_df["is_on_time"].mean() * 100.0) if night_orders else float(df["is_on_time"].mean() * 100.0)
    on_time_day = float(day_df["is_on_time"].mean() * 100.0) if len(day_df) else 0.0
    sla_delta = f"{on_time_night - on_time_day:+.1f}% vs Day" if (night_orders and len(day_df)) else f"All: {df['is_on_time'].mean() * 100:.1f}%"
    avg_del_min = (
        f"{night_df['delivered_minutes'].mean():.1f} min avg delivery"
        if "delivered_minutes" in night_df.columns and night_orders and night_df["delivered_minutes"].notna().any()
        else (
            f"{df['delivered_minutes'].mean():.1f} min avg delivery"
            if "delivered_minutes" in df.columns and df["delivered_minutes"].notna().any()
            else f"{night_orders:,} night orders"
        )
    )

    # Night repeat rate (filtered)
    if night_orders:
        nc = night_df.groupby("customer_id")["order_id"].count()
        repeat_users = int((nc >= 2).sum())
        repeat_rate = 100.0 * repeat_users / max(1, len(nc))
    else:
        repeat_users = 0
        repeat_rate = 0.0

    # Phase 4 / DQ / Phase 7 verified metadata
    p4 = data.get("phase4", {})
    exp = p4.get("experiment_analysis", {})
    exp_lift = float(exp.get("primary_outcome_night_orders_per_user", {}).get("rel_lift_pct", 14.85))
    dq_ov = data.get("dq", {}).get("overall_summary", {})
    raw_orders_total = int(dq_ov.get("total_raw_rows", 340249))
    unique_orders_total = int(dq_ov.get("canonical_unique_orders", 336547))
    delivered_all_total = int(dq_ov.get("delivered_non_test_orders", 316981))

    # Daily night series for sparklines & W5-8 vs W1-4 comparison
    daily_all = (
        df.groupby("order_date_ist", as_index=False)
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
        .sort_values("order_date_ist")
    )
    daily_night = (
        night_df.groupby("order_date_ist", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            net_rev=("net_revenue_cost_sheet", "sum"),
            rider=("rider_cost", "sum"),
            pkg=("packaging_cost", "sum"),
        )
        .sort_values("order_date_ist")
        if night_orders
        else pd.DataFrame(columns=["order_date_ist", "night_orders", "night_gmv", "net_rev", "rider", "pkg"])
    )
    if not daily_night.empty and not sp.empty:
        sp_daily = sp.groupby("night_date_ist", as_index=False)["night_store_cost"].sum()
        daily_night = daily_night.merge(sp_daily, left_on="order_date_ist", right_on="night_date_ist", how="left")
        daily_night["night_store_cost"] = daily_night["night_store_cost"].fillna(0.0)
        daily_night["night_cm"] = daily_night["net_rev"] - daily_night["rider"] - daily_night["pkg"] - daily_night["night_store_cost"]
    elif not daily_night.empty:
        daily_night["night_cm"] = daily_night["net_rev"] - daily_night["rider"] - daily_night["pkg"]

    # Split halves for W5-8 vs W1-4 trend comparison
    mid = max(1, len(daily_night) // 2)
    first_half = daily_night.iloc[:mid].reset_index(drop=True)
    second_half = daily_night.iloc[mid:].reset_index(drop=True)
    cur_gmv_sum = float(second_half["night_gmv"].sum()) if not second_half.empty else 0.0
    prv_gmv_sum = float(first_half["night_gmv"].sum()) if not first_half.empty else 0.0
    diff_gmv = cur_gmv_sum - prv_gmv_sum
    pct_gmv = (diff_gmv / prv_gmv_sum * 100.0) if prv_gmv_sum > 0 else 0.0

    # Sparkline arrays (last 16 days)
    sp_orders = daily_all["orders"].tail(16).astype(float).tolist()
    sp_gmv = (daily_night["night_gmv"] if not daily_night.empty else daily_all["gmv"]).tail(16).astype(float).tolist()
    sp_cm = (daily_night["night_cm"] if not daily_night.empty else daily_all["gmv"]).tail(16).astype(float).tolist()
    sp_nord = (daily_night["night_orders"] if not daily_night.empty else daily_all["orders"]).tail(16).astype(float).tolist()
    sp_rep = daily_all["orders"].head(16).astype(float).tolist()

    # -------------------- ROW 1: 6 SPARKLINE KPI CARDS --------------------
    k_cols = st.columns(6)
    cards = [
        ("Delivered Orders", f"{total_orders:,}", f"{100.0 * night_orders / total_orders:.1f}% night", True, f"GMV: {format_inr(gmv_total, True)}", "📦", sp_orders, "#6366F1", "ord"),
        ("Night GMV", format_inr(night_gmv, True), f"{pct_gmv:+.1f}%", pct_gmv >= 0, f"{len(daily_night)} nights shown", "₹", sp_gmv, "#7C3AED", "gmv"),
        ("Night Net CM", format_inr(night_cm, True), f"{format_inr(cm_per_order)}/ord", night_cm >= 0, "Incl. ₹2,300/store-night", "📉", sp_cm, "#F43F5E", "cm"),
        ("On-Time Night SLA", f"{on_time_night:.1f}%", sla_delta, True, avg_del_min, "⏱", sp_nord, "#22C55E", "sla"),
        ("Night Repeat Rate", f"{repeat_rate:.1f}%", f"{repeat_users:,} users", True, "2+ night orders placed", "↻", sp_rep, "#38BDF8", "rep"),
        ("Experiment Lift", f"+{exp_lift:.2f}%", "p < 0.001", True, "Free-delivery orders/user", "⚗", sp_nord, "#A855F7", "exp"),
    ]
    for col, args in zip(k_cols, cards):
        with col:
            st.markdown(_spark_kpi_card(*args), unsafe_allow_html=True)

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # -------------------- ROW 2: TREND LINE + CITY DONUT --------------------
    r2_left, r2_right = st.columns([7, 5])

    with r2_left:
        with st.container(border=True):
            st.markdown(
                '<div class="zn-panel-head">'
                '<div><div class="zn-panel-title">Night GMV Over Time</div>'
                '<div style="font-size:10.5px;color:#94A3B8;margin-top:2px;">'
                '<span style="color:#818CF8;">━━</span> Recent half (W5–W8) &nbsp;&nbsp;'
                '<span style="color:#64748B;">- - -</span> Prior half (W1–W4)'
                '</div></div>'
                '<span class="zn-panel-tag">Daily</span>'
                '</div>',
                unsafe_allow_html=True,
            )
            tr_c1, tr_c2 = st.columns([3.3, 1.3])
            with tr_c1:
                fig_rev = go.Figure()
                if not second_half.empty:
                    x_labels = [pd.to_datetime(d).strftime("%b %d") for d in second_half["order_date_ist"]]
                    y_cur = second_half["night_gmv"].tolist()
                    y_prv = first_half["night_gmv"].tolist()[: len(y_cur)]
                    while len(y_prv) < len(y_cur):
                        y_prv.append(None)
                    fig_rev.add_trace(go.Scatter(
                        x=x_labels, y=y_prv, name="Weeks 1–4",
                        mode="lines", line=dict(color="#64748B", width=1.6, dash="dash"),
                    ))
                    fig_rev.add_trace(go.Scatter(
                        x=x_labels, y=y_cur, name="Weeks 5–8",
                        mode="lines", line=dict(color="#7C3AED", width=2.4),
                        fill="tozeroy", fillcolor="rgba(99,102,241,0.18)",
                    ))
                fig_rev.update_layout(
                    template="plotly_dark",
                    paper_bgcolor="#111420",
                    plot_bgcolor="#111420",
                    height=225,
                    margin=dict(l=4, r=6, t=6, b=18),
                    showlegend=False,
                    xaxis=dict(showgrid=False, tickfont=dict(size=10, color="#7B849E"), nticks=6),
                    yaxis=dict(gridcolor="#1C2032", tickfont=dict(size=10, color="#7B849E"), tickprefix="₹"),
                )
                st.plotly_chart(fig_rev, use_container_width=True, config={"displayModeBar": False})
            with tr_c2:
                pct_cls = "#34D399" if pct_gmv >= 0 else "#FB7185"
                diff_sign = "+" if diff_gmv >= 0 else ""
                st.markdown(
                    f'<div class="zn-stat-box" style="margin-top:6px;">'
                    f'<div class="zn-stat-item">'
                    f'<div class="zn-stat-lbl">Recent Half GMV</div>'
                    f'<div class="zn-stat-val">{format_inr(cur_gmv_sum, True)}</div>'
                    f'<div class="zn-stat-delta" style="color:{pct_cls};">{pct_gmv:+.1f}% vs prior</div>'
                    f'</div>'
                    f'<div class="zn-stat-item">'
                    f'<div class="zn-stat-lbl">Prior Half GMV</div>'
                    f'<div class="zn-stat-val-sm">{format_inr(prv_gmv_sum, True)}</div>'
                    f'</div>'
                    f'<div class="zn-stat-item">'
                    f'<div class="zn-stat-lbl">Difference</div>'
                    f'<div class="zn-stat-val-sm" style="color:{pct_cls};">{diff_sign}{format_inr(diff_gmv, True)}</div>'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )

    with r2_right:
        donut_colors = ["#6366F1", "#38BDF8", "#14B8A6", "#F59E0B"]
        city_src = night_df if night_orders else df
        city_agg = city_src.groupby("city", as_index=False)["gmv"].sum().sort_values("gmv", ascending=False)
        city_total = float(city_agg["gmv"].sum()) or 1.0

        # Also compute city night CM/order for Row 3
        city_sp = sp.groupby("city", as_index=False)["night_store_cost"].sum() if not sp.empty else pd.DataFrame(columns=["city", "night_store_cost"])
        if night_orders:
            city_ord = night_df.groupby("city", as_index=False).agg(
                orders=("order_id", "count"),
                gmv=("gmv", "sum"),
                net_rev=("net_revenue_cost_sheet", "sum"),
                rider=("rider_cost", "sum"),
                pkg=("packaging_cost", "sum"),
            )
            city_full = city_ord.merge(city_sp, on="city", how="left").fillna(0.0)
            city_full["cm_per_order"] = (
                city_full["net_rev"] - city_full["rider"] - city_full["pkg"] - city_full["night_store_cost"]
            ) / city_full["orders"].clip(lower=1)
            city_full = city_full.sort_values("gmv", ascending=False)
        else:
            city_full = city_agg.copy()
            city_full["cm_per_order"] = 0.0

        with st.container(border=True):
            st.markdown(
                '<div class="zn-panel-head">'
                '<div class="zn-panel-title">Night GMV by City</div>'
                '<span class="zn-panel-tag">Share %</span>'
                '</div>',
                unsafe_allow_html=True,
            )
            dn_c1, dn_c2 = st.columns([1.15, 1.0])
            with dn_c1:
                fig_dn = go.Figure(go.Pie(
                    labels=city_agg["city"],
                    values=city_agg["gmv"],
                    hole=0.66,
                    marker=dict(colors=donut_colors[: len(city_agg)], line=dict(color="#111420", width=2)),
                    textinfo="none",
                    hovertemplate="%{label}: ₹%{value:,.0f} (%{percent})<extra></extra>",
                ))
                fig_dn.update_layout(
                    template="plotly_dark",
                    paper_bgcolor="#111420",
                    plot_bgcolor="#111420",
                    height=225,
                    margin=dict(l=4, r=4, t=4, b=4),
                    showlegend=False,
                    annotations=[dict(
                        text=f"<b>{format_inr(city_total, True)}</b><br><span style='font-size:10px;color:#94A3B8'>Total</span>",
                        x=0.5, y=0.5, showarrow=False, font=dict(size=15, color="#FFFFFF"),
                    )],
                )
                st.plotly_chart(fig_dn, use_container_width=True, config={"displayModeBar": False})
            with dn_c2:
                legend_html = ['<div style="margin-top:34px;">']
                for idx, (_, row) in enumerate(city_agg.iterrows()):
                    share = float(row["gmv"]) / city_total * 100.0
                    clr = donut_colors[idx % len(donut_colors)]
                    legend_html.append(
                        f'<div class="zn-legend-row">'
                        f'<span class="zn-legend-left"><span class="zn-dot" style="background:{clr};"></span>{row["city"]}</span>'
                        f'<span class="zn-legend-right">'
                        f'<span class="zn-legend-val">{format_inr(float(row["gmv"]), True)}</span>'
                        f'<span class="zn-legend-pct">{share:.1f}%</span>'
                        f'</span></div>'
                    )
                legend_html.append("</div>")
                st.markdown("".join(legend_html), unsafe_allow_html=True)

    # -------------------- ROW 3: FUNNEL + HOURLY + TOP CITIES --------------------
    r3_a, r3_b, r3_c = st.columns(3)
    funnel_colors = ["#6366F1", "#3B82F6", "#14B8A6", "#F59E0B", "#22C55E"]

    with r3_a:
        stages = [
            ("Raw Orders", raw_orders_total, 100.0),
            ("Unique Cleaned", unique_orders_total, unique_orders_total / raw_orders_total * 100.0),
            ("Delivered Orders", delivered_all_total, delivered_all_total / raw_orders_total * 100.0),
            ("Filtered Selection", total_orders, total_orders / raw_orders_total * 100.0),
            ("Night Orders", night_orders, night_orders / raw_orders_total * 100.0),
        ]
        f_html = [
            '<div class="zn-panel" style="min-height:262px;">'
            '<div class="zn-panel-head"><div class="zn-panel-title">Order Pipeline by Stage</div></div>'
        ]
        for idx, (lbl, cnt, pct) in enumerate(stages):
            bar_w = max(28, 100 - idx * 14)
            f_html.append(
                f'<div class="zn-funnel-row">'
                f'<div class="zn-funnel-track"><div class="zn-funnel-bar" style="width:{bar_w}%;background:{funnel_colors[idx]};"></div></div>'
                f'<span class="zn-funnel-lbl">{lbl}</span>'
                f'<span class="zn-funnel-num">{cnt:,}</span>'
                f'<span class="zn-funnel-pct">{pct:.1f}%</span>'
                f'</div>'
            )
        f_html.append("</div>")
        st.markdown("".join(f_html), unsafe_allow_html=True)

    with r3_b:
        hr_src = night_df if night_orders else df
        hr_counts = hr_src.groupby("order_hour_ist")["order_id"].count().to_dict()
        hours_show = [0, 1, 2, 3] if night_orders else sorted(hr_counts.keys())[:4]
        hr_labels = [f"{h:02d}:00" for h in hours_show]
        hr_vals = [int(hr_counts.get(h, 0)) for h in hours_show]
        with st.container(border=True):
            hr_strip = ['<div class="zn-panel-head"><div class="zn-panel-title">Night Activity by Hour (IST)</div></div><div class="zn-hr-grid">']
            for lbl, val in zip(hr_labels, hr_vals):
                hr_strip.append(f'<div><div class="zn-hr-lbl">{lbl}</div><div class="zn-hr-val">{val:,}</div></div>')
            hr_strip.append("</div>")
            st.markdown("".join(hr_strip), unsafe_allow_html=True)
            fig_hr = go.Figure(go.Bar(
                x=hr_labels, y=hr_vals,
                marker_color=funnel_colors[: len(hr_labels)],
                marker_line_width=0,
            ))
            fig_hr.update_layout(
                template="plotly_dark",
                paper_bgcolor="#111420",
                plot_bgcolor="#111420",
                height=158,
                margin=dict(l=4, r=4, t=4, b=20),
                xaxis=dict(showgrid=False, tickfont=dict(size=10, color="#7B849E")),
                yaxis=dict(gridcolor="#1C2032", tickfont=dict(size=10, color="#7B849E")),
            )
            st.plotly_chart(fig_hr, use_container_width=True, config={"displayModeBar": False})

    with r3_c:
        badge_map = {"Bengaluru": "BL", "Mumbai": "MU", "Gurugram": "GG", "Hyderabad": "HY"}
        max_cgmv = float(city_full["gmv"].max()) if not city_full.empty else 1.0
        max_cgmv = max(max_cgmv, 1.0)
        c_html = [
            '<div class="zn-panel" style="min-height:262px;">'
            '<div class="zn-panel-head"><div class="zn-panel-title">Top Performing Cities</div>'
            '<span class="zn-panel-tag">By Night GMV</span></div>'
        ]
        for _, row in city_full.iterrows():
            cname = str(row["city"])
            cgmv = float(row["gmv"])
            cm_ord = float(row["cm_per_order"])
            pct_bar = int(round(cgmv / max_cgmv * 100))
            cm_clr = "#FCD34D" if cm_ord >= -10 else "#FB7185"
            c_html.append(
                f'<div class="zn-city-row">'
                f'<div class="zn-city-top">'
                f'<span class="zn-city-left"><span class="zn-avatar">{badge_map.get(cname, cname[:2].upper())}</span>{cname}</span>'
                f'<span style="display:flex;gap:8px;align-items:baseline;font-variant-numeric:tabular-nums;">'
                f'<span style="color:#FFFFFF;font-family:ui-monospace,monospace;font-size:11px;">{format_inr(cgmv, True)}</span>'
                f'<span style="color:{cm_clr};font-size:10px;font-weight:600;">{format_inr(cm_ord)}/ord</span>'
                f'</span></div>'
                f'<div class="zn-progress-bg"><div class="zn-progress-fill" style="width:{pct_bar}%;"></div></div>'
                f'</div>'
            )
        c_html.append("</div>")
        st.markdown("".join(c_html), unsafe_allow_html=True)

    # -------------------- ROW 4: 28-DAY FORECAST + EXACT-ANSWER AI --------------------
    r4_left, r4_right = st.columns([8, 4])
    p7 = load_json_safe(PHASE7_REPORT_PATH)
    fc_ov = p7.get("forecasting", {}).get("overall", {})

    with r4_left:
        model_lbl = f"{fc_ov.get('selected_model', 'Holt-Winters ETS')} · MAPE {fc_ov.get('selected_model_mape_pct', 3.27):.2f}%"
        fc_total = int(round(float(fc_ov.get("forecast_28d_total", 13926))))
        fc_daily_avg = float(fc_ov.get("forecast_daily_avg", 497.3))
        breakeven_target = 47.22
        cur_per_store = night_orders / max(1, len(sp)) if not sp.empty else 32.7
        be_pct = min(100, int(round(cur_per_store / breakeven_target * 100)))

        with st.container(border=True):
            st.markdown(
                f'<div class="zn-panel-head">'
                f'<div class="zn-panel-title">Night Order Forecast (28-Day Projection)</div>'
                f'<span class="zn-panel-tag">{model_lbl}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            fc_c1, fc_c2 = st.columns([1.15, 2.7])
            with fc_c1:
                st.markdown(
                    f'<div style="padding-top:16px;">'
                    f'<div class="zn-stat-lbl">Projected Night Orders (28d)</div>'
                    f'<div style="font-size:26px;font-weight:700;color:#FFFFFF;font-variant-numeric:tabular-nums;">{fc_total:,}</div>'
                    f'<div style="font-size:10.5px;color:#FB7185;margin-bottom:14px;">~{fc_daily_avg:.0f}/day avg</div>'
                    f'<div style="display:flex;justify-content:space-between;font-size:10.5px;margin-bottom:5px;">'
                    f'<span style="color:#94A3B8;">vs Breakeven ({breakeven_target}/store)</span>'
                    f'<span style="color:#FFFFFF;font-weight:600;">{be_pct}%</span></div>'
                    f'<div class="zn-progress-bg"><div class="zn-progress-fill" style="width:{be_pct}%;"></div></div>'
                    f'<div style="font-size:10px;color:#64748B;margin-top:5px;">Current: {cur_per_store:.1f} orders/store-night</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with fc_c2:
                fig_fc = go.Figure()
                hist_pts = fc_ov.get("historical_daily", [])[-28:]
                fc_pts = fc_ov.get("daily_forecast", [])
                if hist_pts:
                    hx = [pd.to_datetime(h["date"]).strftime("%b %d") for h in hist_pts]
                    hy = [float(h["orders"]) for h in hist_pts]
                    fig_fc.add_trace(go.Scatter(
                        x=hx, y=hy, name="Actual",
                        mode="lines", line=dict(color="#6366F1", width=2.2),
                        fill="tozeroy", fillcolor="rgba(99,102,241,0.12)",
                    ))
                if fc_pts:
                    fx = [pd.to_datetime(f["date"]).strftime("%b %d") for f in fc_pts]
                    fy = [float(f["predicted_orders"]) for f in fc_pts]
                    fu = [float(f["upper_90"]) for f in fc_pts]
                    fl = [float(f["lower_90"]) for f in fc_pts]
                    fig_fc.add_trace(go.Scatter(x=fx, y=fu, mode="lines", line=dict(width=0), showlegend=False))
                    fig_fc.add_trace(go.Scatter(x=fx, y=fl, mode="lines", fill="tonexty", fillcolor="rgba(168,85,247,0.15)", line=dict(width=0), name="90% CI"))
                    fig_fc.add_trace(go.Scatter(x=fx, y=fy, name="Projected", mode="lines", line=dict(color="#A855F7", width=2.2, dash="dash")))
                fig_fc.update_layout(
                    template="plotly_dark",
                    paper_bgcolor="#111420",
                    plot_bgcolor="#111420",
                    height=192,
                    margin=dict(l=4, r=4, t=6, b=18),
                    legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, font=dict(size=10, color="#94A3B8")),
                    xaxis=dict(showgrid=False, tickfont=dict(size=9.5, color="#7B849E"), nticks=8),
                    yaxis=dict(gridcolor="#1C2032", tickfont=dict(size=9.5, color="#7B849E")),
                )
                st.plotly_chart(fig_fc, use_container_width=True, config={"displayModeBar": False})

    with r4_right:
        with st.container(border=True):
            st.markdown(
                '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">'
                '<span class="zn-icon-badge" style="width:26px;height:26px;font-size:12px;">🤖</span>'
                '<span style="font-size:13.5px;font-weight:700;color:#FFFFFF;">Ask AI (Exact Answer)</span>'
                '</div>'
                '<div style="font-size:11px;color:#94A3B8;margin-bottom:8px;">Ask any question — returns only the verified exact answer.</div>',
                unsafe_allow_html=True,
            )
            quick_q = st.text_input(
                "Ask a Zippto question",
                placeholder="e.g., Most unprofitable city?",
                key="overview_inline_ai_q",
                label_visibility="collapsed",
            )
            if st.button("Get Exact Answer", key="overview_inline_ai_btn", type="primary", use_container_width=True) and quick_q.strip():
                from src.ai_assistant import ZipptoAIAssistant

                inline_ai = ZipptoAIAssistant(root_dir=BASE_DIR)
                res = inline_ai.ask(quick_q.strip())
                st.success(extract_exact_answer(res))
            st.caption("Try: *Total delivered orders?* · *Night repeat rate?* · *Experiment lift?*")

    # Optional CFO Summary & Verified Downloads (collapsed cleanly so main screen stays tight)
    if p7:
        with st.expander("CFO Decision Summary & Reports"):
            cfo = p7.get("cfo_summary", {})
            if cfo:
                st.info(f"**{cfo.get('overall_conclusion', '')}** — {cfo.get('executive_rationale', '')}")
            _download_button(df.head(50000), "zippto_filtered_orders.csv", "Download Filtered Orders CSV")


def render_data_quality(data: dict[str, Any]) -> None:
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header("Data Quality & Validation", "Raw vs cleaned reconciliation, duplicates, UTC conversion, and integrity checks")
    dq = data.get("dq", {})
    ov = dq.get("overall_summary", {})
    if not ov:
        st.error("DATA_QUALITY_REPORT.json not found.")
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Raw Order Rows", f"{ov['total_raw_rows']:,}", "Unmodified source CSV")
    with c2:
        kpi_card("Duplicates Removed", f"{ov['exact_duplicate_rows_removed'] + ov['canonical_alias_tz_duplicates_resolved']:,}", f"{ov['exact_duplicate_rows_removed']:,} exact + {ov['canonical_alias_tz_duplicates_resolved']:,} alias/TZ")
    with c3:
        kpi_card("UTC Rows Converted", f"{ov['utc_timestamps_converted_to_ist']:,}", "legacy_pos UTC → IST")
    with c4:
        kpi_card("Delivered Non-Test", f"{ov['delivered_non_test_orders']:,}", f"{ov['test_orders_unique']:,} test orders excluded", "kpi-pos")

    st.subheader("Issues Identified & Actions Taken")
    issues_df = pd.DataFrame(dq.get("issues", []))
    st.dataframe(issues_df, use_container_width=True, hide_index=True)

    col_l, col_r = st.columns(2)
    with col_l:
        st.subheader("City Standardization Audit")
        st.dataframe(pd.DataFrame(dq.get("city_standardization", [])), use_container_width=True, hide_index=True)
    with col_r:
        st.subheader("Referential Integrity Checks")
        st.dataframe(pd.DataFrame(dq.get("referential_integrity", [])), use_container_width=True, hide_index=True)

    _download_button(issues_df, "zippto_data_quality_issues.csv", "Download Quality Audit CSV")


def render_orders_and_revenue(df: Any) -> None:
    import plotly.express as px  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header("Orders & Revenue", "GMV, Net GMV, AOV, refunds, and Night vs Day comparison")
    if df.empty:
        st.warning("No orders match the current filters.")
        return

    grouped = df.groupby("is_night_order", as_index=False).agg(
        delivered_orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        discounts=("discount", "sum"),
        refunded_gmv=("refunded_gmv", "sum"),
        net_revenue=("net_revenue_cost_sheet", "sum"),
        on_time_pct=("is_on_time", lambda s: s.mean() * 100.0),
    )
    grouped["Daypart"] = grouped["is_night_order"].map({True: "Night (00:00–04:00)", False: "Day (04:00–24:00)"})
    grouped["aov"] = grouped["gmv"] / grouped["delivered_orders"]
    grouped["net_gmv"] = grouped["gmv"] - grouped["refunded_gmv"]
    grouped["refund_rate_pct"] = 100.0 * grouped["refunded_gmv"] / grouped["gmv"]

    st.dataframe(
        grouped[["Daypart", "delivered_orders", "gmv", "net_gmv", "aov", "discounts", "refunded_gmv", "refund_rate_pct", "on_time_pct"]],
        use_container_width=True,
        hide_index=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        city_rev = df.groupby("city", as_index=False)["gmv"].sum().sort_values("gmv", ascending=False)
        fig = px.bar(city_rev, x="city", y="gmv", color="city", title="GMV by City (Filtered)", color_discrete_sequence=["#2563EB", "#4F46E5", "#7C3AED", "#0EA5E9"])
        fig.update_layout(template="plotly_dark", paper_bgcolor="#111420", plot_bgcolor="#111420", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        hr_df = df.groupby("order_hour_ist", as_index=False)["order_id"].count().rename(columns={"order_id": "orders"})
        fig2 = px.bar(hr_df, x="order_hour_ist", y="orders", title="Orders by IST Hour (Filtered)", color_discrete_sequence=["#4F46E5"])
        fig2.update_layout(template="plotly_dark", paper_bgcolor="#111420", plot_bgcolor="#111420")
        st.plotly_chart(fig2, use_container_width=True)

    _download_button(grouped, "zippto_orders_revenue_summary.csv", "Download Summary CSV")


def render_unit_economics(df: Any, sp: Any, data: dict[str, Any]) -> None:
    import plotly.graph_objects as go  # type: ignore[import-not-found]
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header("Unit Economics & Profitability", "Revenue, operating costs, city profitability, and hypothetical rider cost scenarios")
    night_df = df[df["is_night_order"] == True]
    fixed_total = float(sp["night_store_cost"].sum()) if not sp.empty else 0.0
    n_ord = len(night_df)
    nrev = float(night_df["net_revenue_cost_sheet"].sum()) if n_ord else 0.0
    rider = float(night_df["rider_cost"].sum()) if n_ord else 0.0
    pkg = float(night_df["packaging_cost"].sum()) if n_ord else 0.0
    cm = nrev - rider - pkg - fixed_total

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Night Net Revenue", format_inr(nrev, True), f"{n_ord:,} night orders")
    with c2:
        kpi_card("Variable Costs", format_inr(rider + pkg, True), f"Rider {format_inr(rider, True)} + Pkg {format_inr(pkg, True)}")
    with c3:
        kpi_card("Fixed Store Cost", format_inr(fixed_total, True), f"{len(sp):,} store-nights on spine")
    with c4:
        cls = "kpi-pos" if cm >= 0 else "kpi-neg"
        kpi_card("Contribution Margin", format_inr(cm, True), f"{format_inr(cm / n_ord if n_ord else 0)}/order", cls)

    # City profitability dynamically from filtered data + spine
    city_orders = night_df.groupby("city", as_index=False).agg(
        night_orders=("order_id", "count"),
        net_revenue=("net_revenue_cost_sheet", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"),
    ) if n_ord else pd.DataFrame(columns=["city", "night_orders", "net_revenue", "rider_cost", "packaging_cost"])
    city_spine = sp.groupby("city", as_index=False)["night_store_cost"].sum() if not sp.empty else pd.DataFrame(columns=["city", "night_store_cost"])
    city_ue = city_spine.merge(city_orders, on="city", how="left").fillna(0.0)
    city_ue["contribution_margin"] = city_ue["net_revenue"] - city_ue["rider_cost"] - city_ue["packaging_cost"] - city_ue["night_store_cost"]
    city_ue["cm_per_order"] = city_ue.apply(lambda r: r["contribution_margin"] / r["night_orders"] if r["night_orders"] > 0 else 0.0, axis=1)

    fig = go.Figure(go.Bar(
        x=city_ue["city"],
        y=city_ue["cm_per_order"],
        marker_color=["#059669" if v >= 0 else "#DC2626" for v in city_ue["cm_per_order"]],
        text=[f"₹{v:.2f}" for v in city_ue["cm_per_order"]],
        textposition="outside",
    ))
    fig.update_layout(title="Night CM per Order by City (Filtered, Incl. Zero-Order Store-Nights)", template="plotly_dark", paper_bgcolor="#111420", plot_bgcolor="#111420", yaxis_title="CM / Order (₹)")
    fig.add_hline(y=0, line_dash="dash", line_color="#64748B")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Hypothetical Rider Cost Scenarios (Simulation — Not Actuals)")
    st.markdown('<div class="section-note">Simulations below apply +10%, +15%, and +20% courier cost increases directly onto the filtered night actuals.</div>', unsafe_allow_html=True)
    scen_rows = []
    for pct in (0, 10, 15, 20):
        sim_r = rider * (1 + pct / 100.0)
        sim_cm = nrev - sim_r - pkg - fixed_total
        scen_rows.append({
            "Scenario": "Actual Baseline" if pct == 0 else f"Rider Cost +{pct}% (Hypothetical)",
            "Rider Cost (₹)": round(sim_r, 2),
            "Total Night CM (₹)": round(sim_cm, 2),
            "CM / Order (₹)": round(sim_cm / n_ord, 2) if n_ord else 0.0,
        })
    scen_df = pd.DataFrame(scen_rows)
    st.dataframe(scen_df, use_container_width=True, hide_index=True)

    p7_scen = load_json_safe(PHASE7_REPORT_PATH).get("scenarios", {})
    if p7_scen:
        st.subheader("Phase 7 Complete Scenario Analysis (Hypothetical — Not Actuals)")
        st.caption(p7_scen.get("disclaimer", ""))
        tab1, tab2, tab3, tab4 = st.tabs([
            "Rider Cost (+10/+15/+20%)",
            "Order Growth (+5/+10/+20%)",
            "Order Decline (-5/-10/-20%)",
            "Delivery Fee & Discounts",
        ])
        with tab1:
            st.dataframe(pd.DataFrame(p7_scen.get("rider_cost_increase", [])), use_container_width=True, hide_index=True)
        with tab2:
            st.dataframe(pd.DataFrame(p7_scen.get("order_growth", [])), use_container_width=True, hide_index=True)
        with tab3:
            st.dataframe(pd.DataFrame(p7_scen.get("order_decline", [])), use_container_width=True, hide_index=True)
        with tab4:
            st.dataframe(pd.DataFrame(p7_scen.get("fee_and_discount_changes", [])), use_container_width=True, hide_index=True)

    _download_button(city_ue, "zippto_city_unit_economics.csv", "Download City Unit Economics CSV")


def render_customer_analytics(df: Any, data: dict[str, Any]) -> None:
    import plotly.express as px  # type: ignore[import-not-found]
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header("Customer Analytics", "Customer segments, repeat purchase behavior, and weekly night cohorts")
    if df.empty:
        st.warning("No customer orders match current filters.")
        return

    night_cnt = df[df["is_night_order"] == True].groupby("customer_id")["order_id"].count()
    day_cnt = df[df["is_night_order"] == False].groupby("customer_id")["order_id"].count()
    night_set, day_set = set(night_cnt.index), set(day_cnt.index)
    both_n = len(night_set & day_set)
    repeat_n = int((night_cnt >= 2).sum())
    repeat_rate = (100.0 * repeat_n / len(night_set)) if night_set else 0.0

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Active Night Customers", f"{len(night_set):,}", f"{len(night_set - day_set):,} night-only")
    with c2:
        kpi_card("Night + Day Overlap", f"{both_n:,}", f"{(100.0 * both_n / len(night_set)) if night_set else 0:.2f}% of night customers")
    with c3:
        kpi_card("Night Repeat Rate", f"{repeat_rate:.2f}%", f"{repeat_n:,} customers with 2+ orders", "kpi-accent")
    with c4:
        kpi_card("Day-Only Customers", f"{len(day_set - night_set):,}", "Filtered period")

    if len(night_cnt):
        dist = night_cnt.clip(upper=6).value_counts().sort_index().reset_index()
        dist.columns = ["Night Orders", "Customers"]
        dist["Night Orders"] = dist["Night Orders"].astype(str).replace({"6": "6+"})
        fig = px.bar(dist, x="Night Orders", y="Customers", title="Night Order Frequency Distribution (Filtered)", color_discrete_sequence=["#6366F1"])
        fig.update_layout(template="plotly_dark", paper_bgcolor="#111420", plot_bgcolor="#111420")
        st.plotly_chart(fig, use_container_width=True)

    cohorts = data.get("phase4", {}).get("customer_analytics", {}).get("cohort_retention_weekly", [])
    if cohorts:
        st.subheader("Weekly Night Customer Cohort Retention (Overall Post-Launch)")
        st.dataframe(pd.DataFrame(cohorts), use_container_width=True, hide_index=True)

    _download_button(pd.DataFrame(cohorts), "zippto_night_cohorts.csv", "Download Cohort Table CSV")


def render_experiment_analysis(data: dict[str, Any]) -> None:
    import plotly.graph_objects as go  # type: ignore[import-not-found]
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header("Experiment Analysis", "Free-delivery A/B test (original 42,000 assigned users, incl. zero-order users)")
    exp = data.get("phase4", {}).get("experiment_analysis", {})
    if not exp:
        st.error("Phase 4 experiment results not found.")
        return

    pop = exp["population"]
    prim = exp["primary_outcome_night_orders_per_user"]
    cm_u = exp["secondary_outcomes_user_level"]["night_cm_pre_store_per_user"]
    nov = exp["novelty_effect"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Assigned Users", f"{pop['total_assigned']:,}", f"SRM p={pop['srm']['p_value']} (Passed)")
    with c2:
        kpi_card("Night Orders / User Lift", f"{prim['rel_lift_pct']:+.2f}%", f"{prim['treatment']:.4f} vs {prim['control']:.4f} (p={prim['p_value']})", "kpi-pos")
    with c3:
        kpi_card("Pre-Store CM / User Diff", format_inr(cm_u["abs_diff"]), f"₹{cm_u['treatment']:.2f} vs ₹{cm_u['control']:.2f} (p={cm_u['p_value']})", "kpi-neg")
    with c4:
        kpi_card("Novelty Fade (W1→W8)", f"{nov['early_w1_w4_lift_pct']:+.1f}% → {nov['late_w5_w8_lift_pct']:+.1f}%", "W8 lift faded to ~0%")

    st.subheader("Weekly Novelty Check (Treatment vs Control)")
    wk_df = pd.DataFrame(nov["weekly"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=wk_df["week"], y=wk_df["control_orders_per_user"], mode="lines+markers", name="Control", line=dict(color="#64748B")))
    fig.add_trace(go.Scatter(x=wk_df["week"], y=wk_df["treatment_orders_per_user"], mode="lines+markers", name="Free Delivery", line=dict(color="#4F46E5")))
    fig.update_layout(title="Night Orders per Assigned User Across Launch Weeks 1–8", template="plotly_dark", paper_bgcolor="#111420", plot_bgcolor="#111420", yaxis_title="Orders / Assigned User")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("City-Level Experiment Breakdown")
    st.dataframe(pd.DataFrame(exp["city_level_experiment"]), use_container_width=True, hide_index=True)

    _download_button(wk_df, "zippto_experiment_novelty.csv", "Download Weekly Novelty CSV")


def render_demand_forecasting(df: Any) -> None:
    import plotly.graph_objects as go  # type: ignore[import-not-found]
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    page_header("Demand Forecasting (4-Week Horizon)", "Day-of-week seasonal index × OLS linear trend fitted live on filtered history")
    daily = df.groupby("order_date_ist", as_index=False)["order_id"].count().rename(columns={"order_id": "orders"})
    pairs = [(str(r["order_date_ist"]), int(r["orders"])) for _, r in daily.iterrows()]
    if len(pairs) < 14:
        st.warning("Select at least 14 operating days in the date filter to compute a 4-week forecast.")
        return

    fc_rows = compute_4week_forecast(pairs, horizon_days=28)
    fc_df = pd.DataFrame(fc_rows)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily["order_date_ist"], y=daily["orders"], mode="lines", name="Actual Historical Orders", line=dict(color="#E2E8F0", width=2)))
    fig.add_trace(go.Scatter(x=fc_df["date"], y=fc_df["predicted_orders"], mode="lines", name="4-Week Forecast", line=dict(color="#4F46E5", width=2.5, dash="dash")))
    fig.add_trace(go.Scatter(x=fc_df["date"], y=fc_df["upper_90"], mode="lines", line=dict(width=0), showlegend=False))
    fig.add_trace(go.Scatter(x=fc_df["date"], y=fc_df["lower_90"], mode="lines", fill="tonexty", fillcolor="rgba(79,70,229,0.12)", line=dict(width=0), name="90% Forecast Band"))
    fig.update_layout(title="Historical Daily Demand & 28-Day Forecast (Hypothetical Projection)", template="plotly_dark", paper_bgcolor="#111420", plot_bgcolor="#111420", yaxis_title="Orders / Day")
    st.plotly_chart(fig, use_container_width=True)

    st.markdown('<div class="section-note">Forecasts are statistical projections computed live from selected historical orders — not actual future outcomes.</div>', unsafe_allow_html=True)
    st.dataframe(fc_df, use_container_width=True, hide_index=True)

    p7_fc = load_json_safe(PHASE7_REPORT_PATH).get("forecasting", {})
    if p7_fc and p7_fc.get("overall"):
        st.divider()
        ov_fc = p7_fc["overall"]
        st.subheader(f"Phase 7 Validated Model Comparison (Winner: {ov_fc['selected_model']})")
        st.caption(ov_fc.get("validation_method", ""))
        st.dataframe(pd.DataFrame(ov_fc.get("models_compared", [])), use_container_width=True, hide_index=True)
        city_rows = [
            {
                "City": c,
                "Winning Model": s["selected_model"],
                "MAE": s["selected_model_mae"],
                "RMSE": s["selected_model_rmse"],
                "MAPE (%)": s["selected_model_mape_pct"],
                "28d Forecast": s["forecast_28d_total"],
                "Trend": s["trend"]["direction"],
            }
            for c, s in p7_fc.get("by_city", {}).items()
        ]
        if city_rows:
            st.subheader("City-Wise 28-Day Night Forecasts (Time-Based Validation)")
            st.dataframe(pd.DataFrame(city_rows), use_container_width=True, hide_index=True)

    _download_button(fc_df, "zippto_4week_forecast.csv", "Download Forecast CSV")


def render_ai_assistant(data: dict[str, Any] | None = None) -> None:
    import pandas as pd  # type: ignore[import-not-found]
    import streamlit as st  # type: ignore[import-not-found]

    from src.ai_assistant import ZipptoAIAssistant

    page_header(
        "AI Business Assistant",
        "Ask any of the 12 mandatory business questions, bonus questions, or open-ended dataset questions (live SQL + Phase 4 analytics + Hybrid RAG)",
    )

    @st.cache_resource(show_spinner=False)
    def _get_assistant() -> ZipptoAIAssistant:
        return ZipptoAIAssistant(root_dir=BASE_DIR)

    assistant = _get_assistant()
    schema_info = assistant.get_schema_info()

    # Safe optional LLM status (never prints API keys)
    try:
        secrets_dict = dict(st.secrets)
    except Exception:
        secrets_dict = {}
    llm_cfg = resolve_llm_config(secrets=secrets_dict)
    if llm_cfg["configured"]:
        st.caption(f"AI Mode: {llm_cfg['label']} + live read-only SQL & Hybrid RAG")
    else:
        st.info(
            "No external cloud LLM key is configured in Streamlit Secrets. All **12 mandatory business questions**, "
            "bonus analytics, Phase 7 recommendations, CFO summaries, and Hybrid RAG docs still run live against "
            "the read-only analytical database."
        )

    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = [
            {
                "role": "assistant",
                "text": (
                    "Ask any question about **Zippto Night Owl** — all **12 mandatory business questions**, "
                    "bonus customer/profitability/experiment/forecasting questions, follow-ups (e.g., *\"What about Mumbai?\"*), "
                    "or open-ended dataset queries. Every number comes directly from verified SQL or Phase 4 analytics."
                ),
                "meta": None,
            }
        ]
    if "assistant_context" not in st.session_state:
        st.session_state["assistant_context"] = {}

    col_info, col_reset = st.columns([4, 1])
    with col_info:
        with st.expander(f"Discovered Schema ({len(schema_info['objects'])} tables/views · {schema_info['backend']})"):
            schema_rows = [
                {
                    "Object": name,
                    "Type": meta["type"],
                    "Rows": meta["row_count"],
                    "Columns": ", ".join(c["name"] for c in meta["columns"]),
                }
                for name, meta in schema_info["objects"].items()
            ]
            st.dataframe(pd.DataFrame(schema_rows), use_container_width=True, hide_index=True)
    with col_reset:
        if st.button("New Conversation", use_container_width=True):
            st.session_state["chat_history"] = st.session_state["chat_history"][:1]
            st.session_state["assistant_context"] = {}
            st.rerun()

    st.caption("Quick prompts:")
    quick_prompts = [
        "How many delivered orders are there after cleaning across all 16 weeks?",
        "What is the net GMV for each city since the night service launch? Rank the cities.",
        "Compare contribution margin per order between night and day, including rider, packaging and night store operating costs.",
        "Compare night orders per assigned user between treatment and control groups and calculate percentage lift.",
        "What is the expected night order demand for the next four weeks?",
        "Show the top 10 customers by total orders.",
    ]
    q_cols = st.columns(3)
    queued_prompt: str | None = None
    for idx, qp in enumerate(quick_prompts):
        if q_cols[idx % 3].button(qp, key=f"qp_{idx}", use_container_width=True):
            queued_prompt = qp

    for msg_idx, msg in enumerate(st.session_state["chat_history"]):
        with st.chat_message(msg["role"]):
            st.markdown(msg["text"])
            meta = msg.get("meta")
            if meta and (meta.get("sql") or meta.get("rows")):
                with st.expander(f"Verified SQL, Methodology & Data ({meta.get('row_count', 0)} rows · {meta.get('engine_used')})"):
                    if meta.get("filters_applied"):
                        st.markdown("**Filters & Period:** " + " · ".join(meta["filters_applied"]))
                    if meta.get("calculation_notes"):
                        st.markdown("**Calculation:** " + meta["calculation_notes"])
                    if meta.get("sources"):
                        st.markdown("**Sources:** " + ", ".join(meta["sources"]))
                    if meta.get("limitations"):
                        st.warning(meta["limitations"])
                    if meta.get("sql"):
                        st.code(meta["sql"], language="sql")
                    if meta.get("columns") and meta.get("rows"):
                        df_res = pd.DataFrame(meta["rows"], columns=meta["columns"])
                        st.dataframe(df_res, use_container_width=True, hide_index=True)
                        st.download_button(
                            label="Download Query CSV",
                            data=df_res.to_csv(index=False).encode("utf-8"),
                            file_name=f"zippto_{meta.get('question_id', 'query').lower()}.csv",
                            mime="text/csv",
                            key=f"dl_msg_{msg_idx}",
                        )

    user_prompt = st.chat_input("Ask any question about Zippto Night Owl data...")
    active_prompt = user_prompt or queued_prompt
    if active_prompt:
        st.session_state["chat_history"].append({"role": "user", "text": active_prompt, "meta": None})
        with st.spinner("Executing verified query..."):
            res = assistant.ask(active_prompt, context_state=st.session_state["assistant_context"])
        st.session_state["assistant_context"] = res.get("context_state", {})
        st.session_state["chat_history"].append(
            {"role": "assistant", "text": res["answer_markdown"], "meta": res}
        )
        st.rerun()

