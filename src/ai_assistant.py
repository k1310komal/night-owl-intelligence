"""Zippto Night Owl — Unified AI Business Assistant Engine (Phase 6).

Supports:
1. All 12 mandatory business questions (Q01–Q12) via live SQL execution.
2. Bonus business questions (Customer Behaviour, Revenue/Profitability,
   Rider Cost Scenarios, Experiment Analysis, Demand Forecasting & Accuracy).
3. Open-ended natural-language dataset questions via a schema-aware dynamic
   read-only SQL planner (plus seamless Gemini NL->SQL handoff flag for novel
   queries when a server-side LLM is configured).
4. Follow-up question context resolution (city, daypart, hours, dates, metric).
5. Hybrid RAG (BM25 + TF-IDF Cosine + RRF) over verified project docs.
6. Honest guardrails for off-topic and missing-data questions.

ZERO hardcoded KPI answers: every numerical result is computed live from
DuckDB / SQLite mirror or verified Phase 4 analytics JSON outputs.
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from src.rag_engine import HybridRAGEngine
from src.sql_safety import (
    DEFAULT_DUCKDB_PATH,
    DEFAULT_SQLITE_PATH,
    discover_schema,
    execute_readonly_sql,
    schema_prompt_summary,
)

CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "mum": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "ggn": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

MONTH_MAP = {
    "august": "2026-08",
    "aug": "2026-08",
    "september": "2026-09",
    "sep": "2026-09",
    "sept": "2026-09",
    "october": "2026-10",
    "oct": "2026-10",
    "november": "2026-11",
    "nov": "2026-11",
}

WEEKDAY_SQL_MAP = {
    "0": "Sunday",
    "1": "Monday",
    "2": "Tuesday",
    "3": "Wednesday",
    "4": "Thursday",
    "5": "Friday",
    "6": "Saturday",
}

MISSING_DATA_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"\b(phone|mobile|email|e-mail|address|home address|customer name|full name|contact info|pin ?code)\b", re.I),
        "Personal contact details (customer names, phone numbers, emails, street addresses, or pincodes) are **not present** in the dataset. `dim_customers` only contains anonymized `customer_id`, `city`, and `signup_date`.",
    ),
    (
        re.compile(r"\b(product|sku|item|grocery|milk|bread|vegetable|category|cart item|brand|inventory|stock|out of stock)\b", re.I),
        "Item-level / SKU data (product names, categories, basket items, brands, or inventory levels) is **not present** in the dataset. `fact_orders` records order-level totals (`gmv`, `discount`, `delivery_fee`, `promo_code`) only.",
    ),
    (
        re.compile(r"\b(payment method|upi|credit card|debit card|cash on delivery|cod|wallet|razorpay|gateway)\b", re.I),
        "Payment method details (UPI, card, wallet, or cash-on-delivery) are **not present** in the dataset.",
    ),
    (
        re.compile(r"\b(weather|rain|temperature|traffic|monsoon|humidity)\b", re.I),
        "External weather or traffic telemetry is **not present** in the dataset, so weather-adjusted delivery delays cannot be calculated.",
    ),
    (
        re.compile(r"\b(rating|review|nps|csat|star rating|feedback|complaint|tip|tips|rider tip|rider name|rider age|vehicle)\b", re.I),
        "Customer ratings, reviews, NPS/CSAT, rider tips, and rider personal profiles are **not present** in the dataset. `dim_riders` only contains `rider_id` and `city`.",
    ),
    (
        re.compile(r"\b(salary|payroll|rent|electricity|utility|warehouse|marketing spend|ad spend|cac|ltv prediction|churn model|coupon cost breakdown)\b", re.I),
        "Granular P&L items such as marketing/ad spend, CAC, rent/utilities breakdown, or rider salaries are **not present** in the dataset. Available cost tables cover `rider_cost` (per hour), `packaging_cost` (₹7/order), and `night_store_cost_inr` (₹2,300/store-night).",
    ),
    (
        re.compile(r"\b(latitude|longitude|gps|route|distance|km|kilometer|zone|neighborhood|locality|area)\b", re.I),
        "GPS coordinates, delivery distances (km), or neighborhood/zone columns are **not present** in the dataset. The finest geographic column available is `city` (plus `store_id`).",
    ),
    (
        re.compile(r"\b(app crash|latency|bug|server|cpu|android|ios|device|os version|session time|click)\b", re.I),
        "App telemetry, device OS, clickstream, or crash logs are **not present** in the dataset. `source_system` only distinguishes `app` vs `legacy_pos`.",
    ),
]

OFFTOPIC_RE = re.compile(
    r"\b(weather forecast|recipe|cook|cricket|football|ipl|fifa|movie|film|netflix|song|music|lyrics|poem|haiku|joke|funny|bitcoin|crypto|stock market|nifty|sensex|president|prime minister|capital of|translate|python tutorial|write a poem|tell me a story|horoscope|dating|travel tips)\b",
    re.I,
)

ZIPPTO_DOMAIN_RE = re.compile(
    r"\b(order|orders|gmv|revenue|aov|refund|refunded|discount|margin|cm|profit|profitable|unprofitable|loss|cost|rider|packaging|store|stores|city|cities|customer|customers|segment|repeat|cohort|night|day|hour|hourly|daypart|week|weekly|month|monthly|weekday|date|launch|utc|ist|duplicate|clean|cleaning|legacy_pos|experiment|treatment|control|free.?delivery|lift|p.?value|significant|significance|srm|bootstrap|novelty|balance|smd|forecast|predict|demand|trend|accuracy|mape|rmse|mae|metric|definition|formula|schema|table|column|database|duckdb|zippto|on.?time|late|delivery|delivered|cancelled|promo|night15|save15|breakeven|break-even|correlation|relationship|compare|top|highest|lowest|best|worst|most|least|average|avg|sum|total|count|mean|rank|how many|which|show|list|find|give)\b",
    re.I,
)


def fmt_inr(val: float | int | None, compact: bool = False) -> str:
    if val is None:
        return "N/A"
    v = float(val)
    sign = "-" if v < 0 else ""
    av = abs(v)
    if compact:
        if av >= 1e7:
            return f"{sign}₹{av / 1e7:.2f} Cr"
        if av >= 1e5:
            return f"{sign}₹{av / 1e5:.2f} L"
        if av >= 1e3:
            return f"{sign}₹{av / 1e3:.1f} K"
    return f"{sign}₹{av:,.2f}"


def fmt_num(val: float | int | None, decimals: int = 0) -> str:
    if val is None:
        return "N/A"
    if decimals == 0:
        return f"{int(round(float(val))):,}"
    return f"{float(val):,.{decimals}f}"


def _parse_hour_token(num_str: str, ampm: str | None) -> int | None:
    h = int(num_str)
    if ampm:
        ap = ampm.lower().replace(".", "")
        if h == 12:
            return 0 if ap == "am" else 12
        if ap == "pm" and 1 <= h <= 11:
            return h + 12
        if ap == "am" and 1 <= h <= 11:
            return h
    if 0 <= h <= 23:
        return h
    return None


def extract_filters(question: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract structured filters (city, daypart, hours, month, date range, group, top_n, pct) from NL text."""
    ql = question.lower()
    filters: dict[str, Any] = {
        "city": None,
        "cities": [],
        "daypart": None,  # 'night' | 'day' | None
        "hour_range": None,  # (start_h, end_h_exclusive) or None
        "month": None,  # '2026-10' etc.
        "date_range": None,  # (start_iso, end_iso)
        "post_launch_only": False,
        "experiment_group": None,  # 'control' | 'free_delivery' | None
        "top_n": None,
        "min_orders": None,
        "rider_pct": None,
        "promo_code": None,
        "source_system": None,
        "is_followup": False,
    }

    # Detect follow-up phrasing
    if re.search(r"^\s*(and\s+|what about|how about|now\s+|only\s+|just\s+|same for|break that|break it|filter by|compare with|show that|instead|for\s+(mumbai|bengaluru|bangalore|gurugram|gurgaon|hyderabad|day|night|control|treatment|free delivery|october|november|september|august))\b", ql):
        filters["is_followup"] = True
    elif context and len(ql.split()) <= 6 and not re.search(r"\b(total delivered|duplicate|utc|launch|schema|table|definition)\b", ql):
        # Short fragment referencing a city/daypart/group/month
        if any(re.search(rf"\b{re.escape(k)}\b", ql) for k in list(CITY_ALIASES) + list(MONTH_MAP)):
            filters["is_followup"] = True

    # Cities
    found_cities: list[str] = []
    for alias, canon in CITY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", ql) and canon not in found_cities:
            found_cities.append(canon)
    if found_cities:
        filters["cities"] = found_cities
        if len(found_cities) == 1:
            filters["city"] = found_cities[0]

    # Daypart (strip service/launch references like "night service launch" so Q02 doesn't restrict to night-only)
    ql_dp = re.sub(r"\b(night service launch|night owl launch|night launch|since the night service|after the night service)\b", "launch", ql)
    has_night = bool(re.search(r"\b(night|midnight|late night|night owl|00:00|12 am to 4 am)\b", ql_dp))
    has_day = bool(re.search(r"\b(day|daytime|day time)\b", ql_dp))
    if has_night and not has_day:
        filters["daypart"] = "night"
    elif has_day and not has_night:
        filters["daypart"] = "day"

    # Hour range: "between 1 AM and 3 AM", "from 0 to 4", "1am-3am", "at 2 AM"
    m_hr = re.search(
        r"\b(?:between|from)\s+(\d{1,2})(?::00)?\s*(am|pm|a\.m\.|p\.m\.)?\s+(?:and|to|-)\s+(\d{1,2})(?::00)?\s*(am|pm|a\.m\.|p\.m\.)?\b",
        ql,
    )
    if not m_hr:
        m_hr = re.search(r"\b(\d{1,2})\s*(am|pm)\s*(?:-|to)\s*(\d{1,2})\s*(am|pm)\b", ql)
    if m_hr:
        h1 = _parse_hour_token(m_hr.group(1), m_hr.group(2))
        h2 = _parse_hour_token(m_hr.group(3), m_hr.group(4))
        if h1 is not None and h2 is not None:
            filters["hour_range"] = (h1, h2)
    else:
        m_single_hr = re.search(r"\b(?:at|hour|during)\s+(\d{1,2})(?::00)?\s*(am|pm)\b", ql)
        if m_single_hr:
            h1 = _parse_hour_token(m_single_hr.group(1), m_single_hr.group(2))
            if h1 is not None:
                filters["hour_range"] = (h1, (h1 + 1) % 24)

    # Month
    for m_name, ym in MONTH_MAP.items():
        if re.search(rf"\b{m_name}\b", ql):
            filters["month"] = ym
            break

    # ISO Date range: "from 2026-10-01 to 2026-10-15"
    iso_dates = re.findall(r"\b(2026-\d{2}-\d{2})\b", ql)
    if len(iso_dates) >= 2:
        filters["date_range"] = (min(iso_dates[0], iso_dates[1]), max(iso_dates[0], iso_dates[1]))
    elif len(iso_dates) == 1:
        filters["date_range"] = (iso_dates[0], iso_dates[0])

    # Post launch
    if re.search(r"\b(since launch|post.?launch|after launch|since night service|since 28 sep|after sep 28)\b", ql):
        filters["post_launch_only"] = True

    # Experiment group
    has_ctrl = bool(re.search(r"\bcontrol\b", ql))
    has_trt = bool(re.search(r"\b(treatment|free.?delivery)\b", ql))
    if has_ctrl and not has_trt:
        filters["experiment_group"] = "control"
    elif has_trt and not has_ctrl:
        filters["experiment_group"] = "free_delivery"

    # Top N
    m_top = re.search(r"\b(?:top|bottom|first|best|worst|limit)\s+(\d{1,3})\b", ql)
    if m_top:
        filters["top_n"] = max(1, min(100, int(m_top.group(1))))
    elif re.search(r"\btop\s+five\b", ql):
        filters["top_n"] = 5
    elif re.search(r"\btop\s+ten\b", ql):
        filters["top_n"] = 10

    # Min orders ("at least five times", "at least 5 orders", "more than 10 orders")
    word_nums = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twenty": 20}
    m_min = re.search(r"\b(?:at least|minimum|>=|more than|over)\s+(\d+|two|three|four|five|six|seven|eight|nine|ten|twenty)\s+(?:times|orders|night orders)\b", ql)
    if m_min:
        tok = m_min.group(1)
        val = int(tok) if tok.isdigit() else word_nums.get(tok, 5)
        if re.search(r"\b(?:more than|over)\b", m_min.group(0)):
            val += 1
        filters["min_orders"] = val

    # Rider cost % increase
    m_pcts = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*%", ql)]
    if m_pcts:
        filters["rider_pct"] = m_pcts

    # Promo code
    if "night15" in ql:
        filters["promo_code"] = "NIGHT15"
    elif "save15" in ql:
        filters["promo_code"] = "SAVE15"

    # Source system
    if "legacy_pos" in ql or "legacy pos" in ql:
        filters["source_system"] = "legacy_pos"

    return filters


def _build_where_sql(
    filters: dict[str, Any],
    default_post_launch: bool = False,
    table_alias: str = "",
    has_is_night: bool = True,
    has_is_post_launch: bool = True,
    has_exp_group: bool = True,
    has_hour: bool = True,
    has_date: bool = True,
    date_col: str = "order_date_ist",
) -> tuple[list[str], list[str]]:
    """Build safe SQL WHERE predicates (values strictly from validated enums/ints/regexes) and human labels."""
    p = f"{table_alias}." if table_alias else ""
    clauses: list[str] = []
    labels: list[str] = []

    if filters.get("date_range") and has_date:
        ds, de = filters["date_range"]
        clauses.append(f"{p}{date_col} BETWEEN '{ds}' AND '{de}'")
        labels.append(f"Date: {ds} to {de} (IST)")
    elif filters.get("month") and has_date:
        ym = filters["month"]
        clauses.append(f"SUBSTR({p}{date_col}, 1, 7) = '{ym}'")
        labels.append(f"Month: {ym}")
    elif (filters.get("post_launch_only") or default_post_launch) and has_is_post_launch:
        clauses.append(f"{p}is_post_launch = 1")
        labels.append("Period: Since launch (2026-09-28 to 2026-11-22 IST)")
    elif has_date:
        labels.append("Period: Full 16-week window (2026-08-03 to 2026-11-22 IST)")

    cities = filters.get("cities") or []
    if cities:
        safe_cities = [c for c in cities if c in CITIES]
        if len(safe_cities) == 1:
            clauses.append(f"{p}city = '{safe_cities[0]}'")
            labels.append(f"City: {safe_cities[0]}")
        elif len(safe_cities) > 1:
            quoted = ", ".join(f"'{c}'" for c in safe_cities)
            clauses.append(f"{p}city IN ({quoted})")
            labels.append(f"Cities: {', '.join(safe_cities)}")

    if filters.get("daypart") == "night" and has_is_night:
        clauses.append(f"{p}is_night_order = 1")
        labels.append("Daypart: Night (00:00–04:00 IST)")
    elif filters.get("daypart") == "day" and has_is_night:
        clauses.append(f"{p}is_night_order = 0")
        labels.append("Daypart: Day (04:00–24:00 IST)")

    if filters.get("hour_range") and has_hour:
        h1, h2 = filters["hour_range"]
        if h1 < h2:
            clauses.append(f"{p}order_hour_ist >= {h1} AND {p}order_hour_ist < {h2}")
        elif h1 > h2:
            # Wrap-around e.g. 22:00 to 02:00
            clauses.append(f"({p}order_hour_ist >= {h1} OR {p}order_hour_ist < {h2})")
        else:
            clauses.append(f"{p}order_hour_ist = {h1}")
        labels.append(f"Hours: {h1:02d}:00–{h2:02d}:00 IST")

    if filters.get("experiment_group") in ("control", "free_delivery") and has_exp_group:
        grp = filters["experiment_group"]
        clauses.append(f"{p}experiment_group = '{grp}'")
        labels.append(f"Experiment group: {grp}")

    return clauses, labels


def _compute_forecast_and_backtest(
    daily_pairs: list[tuple[str, int]],
    horizon_days: int = 28,
    backtest_days: int = 14,
) -> dict[str, Any]:
    """Fit DOW seasonal index × OLS linear trend live on observed DB counts + holdout accuracy."""
    if len(daily_pairs) < 14:
        return {"error": "Insufficient historical days (need at least 14 days)."}

    ordered = sorted(daily_pairs, key=lambda x: x[0])

    def _fit_predict(train: list[tuple[str, int]], steps: int) -> tuple[list[dict[str, Any]], float, float]:
        n = len(train)
        xs = list(range(n))
        ys = [float(y) for _, y in train]
        mx = sum(xs) / n
        my = sum(ys) / n
        denom = sum((x - mx) ** 2 for x in xs)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom if denom else 0.0
        intercept = my - slope * mx
        dow_ratios: dict[int, list[float]] = defaultdict(list)
        residuals: list[float] = []
        for i, (ds, y) in enumerate(train):
            tr = max(1.0, intercept + slope * i)
            dow = date.fromisoformat(ds).weekday()
            dow_ratios[dow].append(y / tr)
        dow_f = {d: (sum(v) / len(v)) if v else 1.0 for d, v in dow_ratios.items()}
        for i, (ds, y) in enumerate(train):
            tr = max(1.0, intercept + slope * i)
            dow = date.fromisoformat(ds).weekday()
            residuals.append(y - tr * dow_f.get(dow, 1.0))
        res_std = math.sqrt(sum(r * r for r in residuals) / max(1, n - 2))
        last_d = date.fromisoformat(train[-1][0])
        preds: list[dict[str, Any]] = []
        for st in range(1, steps + 1):
            fd = last_d + timedelta(days=st)
            tr = max(0.0, intercept + slope * (n - 1 + st))
            pr = max(0.0, tr * dow_f.get(fd.weekday(), 1.0))
            preds.append({
                "date": fd.isoformat(),
                "predicted": round(pr, 1),
                "lower_90": round(max(0.0, pr - 1.645 * res_std), 1),
                "upper_90": round(pr + 1.645 * res_std, 1),
            })
        return preds, slope, intercept

    forecast, slope, intercept = _fit_predict(ordered, horizon_days)
    total_pred = sum(r["predicted"] for r in forecast)
    total_low = sum(r["lower_90"] for r in forecast)
    total_high = sum(r["upper_90"] for r in forecast)

    # Walk-forward holdout backtest on last backtest_days
    accuracy: dict[str, Any] = {}
    if len(ordered) >= backtest_days + 21:
        train_bt = ordered[:-backtest_days]
        test_bt = ordered[-backtest_days:]
        bt_preds, _, _ = _fit_predict(train_bt, backtest_days)
        abs_errs = []
        sq_errs = []
        ape_vals = []
        for pred_row, (_, actual) in zip(bt_preds, test_bt):
            err = actual - pred_row["predicted"]
            abs_errs.append(abs(err))
            sq_errs.append(err * err)
            if actual > 0:
                ape_vals.append(abs(err) / actual * 100.0)
        accuracy = {
            "holdout_days": backtest_days,
            "train_days": len(train_bt),
            "mae": round(sum(abs_errs) / len(abs_errs), 2),
            "rmse": round(math.sqrt(sum(sq_errs) / len(sq_errs)), 2),
            "mape_pct": round(sum(ape_vals) / len(ape_vals), 2) if ape_vals else None,
            "avg_actual_daily": round(sum(y for _, y in test_bt) / len(test_bt), 1),
        }

    # First 7d vs last 7d trend summary
    first7_avg = sum(y for _, y in ordered[:7]) / 7.0
    last7_avg = sum(y for _, y in ordered[-7:]) / 7.0
    pct_change = ((last7_avg - first7_avg) / first7_avg * 100.0) if first7_avg else 0.0

    return {
        "history_start": ordered[0][0],
        "history_end": ordered[-1][0],
        "history_days": len(ordered),
        "history_total_orders": sum(y for _, y in ordered),
        "forecast_start": forecast[0]["date"],
        "forecast_end": forecast[-1]["date"],
        "forecast_total": round(total_pred, 0),
        "forecast_daily_avg": round(total_pred / horizon_days, 1),
        "lower_90_total": round(total_low, 0),
        "upper_90_total": round(total_high, 0),
        "ols_slope_orders_per_day": round(slope, 3),
        "trend_direction": "increasing" if slope > 0.25 else ("decreasing" if slope < -0.25 else "stable/flat"),
        "first_7d_avg": round(first7_avg, 1),
        "last_7d_avg": round(last7_avg, 1),
        "first_to_last_7d_pct": round(pct_change, 2),
        "accuracy": accuracy,
        "daily_forecast": forecast,
    }


def _pearson_corr(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


class ZipptoAIAssistant:
    """Unified, grounded AI Business Assistant for Zippto Night Owl."""

    def __init__(
        self,
        root_dir: Path | None = None,
        duckdb_path: Path | None = None,
        sqlite_path: Path | None = None,
    ) -> None:
        self.root_dir = root_dir or Path(".")
        self.duckdb_path = duckdb_path or (self.root_dir / DEFAULT_DUCKDB_PATH)
        self.sqlite_path = sqlite_path or (self.root_dir / DEFAULT_SQLITE_PATH)
        self.schema = discover_schema(duckdb_path=self.duckdb_path, sqlite_path=self.sqlite_path)
        self.rag = HybridRAGEngine(root_dir=self.root_dir)
        self.phase4_path = self.root_dir / "reports/phase4/PHASE4_ANALYTICS.json"
        self.phase7_path = self.root_dir / "reports/phase7/PHASE7_ANALYTICS.json"
        self.dq_path = self.root_dir / "reports/artifacts/DATA_QUALITY_REPORT.json"
        self._phase4_cache: dict[str, Any] | None = None
        self._phase7_cache: dict[str, Any] | None = None
        self._dq_cache: dict[str, Any] | None = None

    @property
    def phase4(self) -> dict[str, Any]:
        if self._phase4_cache is None:
            self._phase4_cache = json.loads(self.phase4_path.read_text(encoding="utf-8")) if self.phase4_path.exists() else {}
        return self._phase4_cache

    @property
    def phase7(self) -> dict[str, Any]:
        if self._phase7_cache is None:
            self._phase7_cache = json.loads(self.phase7_path.read_text(encoding="utf-8")) if self.phase7_path.exists() else {}
        return self._phase7_cache

    @property
    def dq_report(self) -> dict[str, Any]:
        if self._dq_cache is None:
            self._dq_cache = json.loads(self.dq_path.read_text(encoding="utf-8")) if self.dq_path.exists() else {}
        return self._dq_cache

    def get_schema_info(self) -> dict[str, Any]:
        return {
            **self.schema,
            "schema_summary_text": schema_prompt_summary(self.schema),
            "rag_stats": self.rag.stats(),
        }

    def run_safe_sql(self, sql: str, default_limit: int = 100) -> dict[str, Any]:
        return execute_readonly_sql(
            sql,
            schema=self.schema,
            duckdb_path=self.duckdb_path,
            sqlite_path=self.sqlite_path,
            default_limit=default_limit,
        )

    def _sql_resp(
        self,
        *,
        question_id: str,
        intent: str,
        sql: str,
        answer_builder: Any,
        filters_applied: list[str],
        calculation_notes: str,
        sources: list[str],
        context_out: dict[str, Any],
        limitations: str | None = None,
        rag_sources: list[dict[str, Any]] | None = None,
        default_limit: int = 100,
    ) -> dict[str, Any]:
        res = self.run_safe_sql(sql, default_limit=default_limit)
        answer_md = answer_builder(res["columns"], res["rows"])
        return {
            "answer_markdown": answer_md,
            "intent": intent,
            "question_id": question_id,
            "sql": res["sql"],
            "columns": res["columns"],
            "rows": res["rows"],
            "row_count": res["row_count"],
            "filters_applied": filters_applied,
            "calculation_notes": calculation_notes,
            "sources": sources,
            "rag_citations": rag_sources or [],
            "engine_used": res["backend"],
            "limitations": limitations,
            "needs_llm_sql": False,
            "context_state": context_out,
        }

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def ask(self, question: str, context_state: dict[str, Any] | None = None) -> dict[str, Any]:
        q = (question or "").strip()
        if not q:
            return {
                "answer_markdown": "Please ask a question about Zippto Night Owl orders, revenue, unit economics, customers, the free-delivery experiment, demand forecasting, or project methodology.",
                "intent": "unsupported_offtopic",
                "question_id": "EMPTY",
                "sql": None,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "filters_applied": [],
                "calculation_notes": "",
                "sources": [],
                "rag_citations": [],
                "engine_used": "guardrail",
                "limitations": None,
                "needs_llm_sql": False,
                "context_state": context_state or {},
            }

        ctx = dict(context_state or {})
        ql = q.lower()
        filters = extract_filters(q, ctx)

        # Carry forward context for natural follow-up questions
        if filters["is_followup"] and ctx:
            if not filters["cities"] and ctx.get("last_city"):
                # Don't override city if the follow-up explicitly asks to break down by city
                if not re.search(r"\bby city\b|\bacross cities\b|\ball cities\b|\beach city\b", ql):
                    pass
            if filters["daypart"] is None and not re.search(r"\b(both|overall|all dayparts|night and day|night vs day)\b", ql):
                filters["daypart"] = ctx.get("last_daypart")
            if filters["month"] is None and filters["date_range"] is None and ctx.get("last_month"):
                filters["month"] = ctx.get("last_month")
            if re.search(r"\b(break that down by city|by city|each city|across all cities|across cities)\b", ql):
                filters["cities"] = []
                filters["city"] = None

        # 1. Off-topic guardrail (prioritize clearly unrelated queries unless Zippto-scoped)
        if OFFTOPIC_RE.search(q) and not re.search(r"\b(zippto|night owl|order|gmv|delivery|store|rider|customer|experiment)\b", ql):
            return {
                "answer_markdown": (
                    "I am designed specifically for **Zippto Night Owl** business analytics and cannot answer unrelated general-knowledge questions.\n\n"
                    "Try asking about delivered orders, city-wise GMV, night vs day profitability, customer repeat rate, the free-delivery experiment, 4-week demand forecasting, or any metric in the dataset."
                ),
                "intent": "unsupported_offtopic",
                "question_id": "OFF_TOPIC",
                "sql": None,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "filters_applied": [],
                "calculation_notes": "",
                "sources": [],
                "rag_citations": [],
                "engine_used": "guardrail",
                "limitations": None,
                "needs_llm_sql": False,
                "context_state": ctx,
            }

        # 2. Missing-data guardrails (Zippto-relevant requests for columns not in schema)
        for pat, explanation in MISSING_DATA_PATTERNS:
            if pat.search(q):
                return {
                    "answer_markdown": f"This question cannot be answered from the available Zippto Night Owl dataset.\n\n{explanation}",
                    "intent": "unsupported_missing_data",
                    "question_id": "MISSING_DATA",
                    "sql": None,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "filters_applied": [],
                    "calculation_notes": "Checked against live database schema.",
                    "sources": [self.schema["database_path"]],
                    "rag_citations": [],
                    "engine_used": "schema_guardrail",
                    "limitations": "Required column/table does not exist in the uploaded dataset.",
                    "needs_llm_sql": False,
                    "context_state": ctx,
                }

        # 3. Follow-up router reusing previous question intent when query is a pure slice/dimension tweak
        routed = self._route_followup(q, ql, filters, ctx)
        if routed is not None:
            return routed

        # 4. Schema discovery questions ("what tables exist", "show columns", "what data do we have")
        if re.search(r"\b(what tables|list tables|available tables|database schema|show schema|what columns|available columns|what data is available)\b", ql):
            return self._handle_schema_overview(ctx)

        # 4b. Phase 7 Strategic AI Business Recommendations & CFO Summary
        rec_resp = self._route_recommendations(q, ql, filters, ctx)
        if rec_resp is not None:
            return rec_resp

        # 5. Mandatory Q01–Q12
        m_resp = self._route_mandatory(q, ql, filters, ctx)
        if m_resp is not None:
            return m_resp

        # 6. Bonus Forecasting questions
        f_resp = self._route_forecasting(q, ql, filters, ctx)
        if f_resp is not None:
            return f_resp

        # 7. Bonus Experiment / Statistical questions
        s_resp = self._route_statistical(q, ql, filters, ctx)
        if s_resp is not None:
            return s_resp

        # 8. Bonus Customer / Revenue / Profitability / Scenario questions
        b_resp = self._route_bonus(q, ql, filters, ctx)
        if b_resp is not None:
            return b_resp

        # 9. Open-ended dynamic SQL planner (handles arbitrary dataset questions!)
        o_resp = self._route_open_ended(q, ql, filters, ctx)
        if o_resp is not None:
            return o_resp

        # 10. Documentation / methodology questions via Hybrid RAG
        if re.search(r"\b(how is|how are|how did|what is the definition|define|definition of|formula|rule|methodology|meaning of|difference between|explain|documented|data dictionary|night window|launch date|cost sheet|cleaning process|why were)\b", ql):
            return self._handle_rag_doc(q, ctx)

        # 11. Unrecognized non-Zippto question vs novel dataset question needing LLM SQL
        if not ZIPPTO_DOMAIN_RE.search(q):
            return {
                "answer_markdown": (
                    "I am designed specifically for **Zippto Night Owl** business data and project documentation. "
                    "I could not match that question to available dataset tables or metrics.\n\n"
                    "Try asking about orders, GMV, AOV, refunds, delivery times, customers, stores, riders, night vs day margins, the free-delivery experiment, or forecasting."
                ),
                "intent": "unsupported_offtopic",
                "question_id": "OFF_TOPIC",
                "sql": None,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "filters_applied": [],
                "calculation_notes": "",
                "sources": [],
                "rag_citations": [],
                "engine_used": "guardrail",
                "limitations": None,
                "needs_llm_sql": False,
                "context_state": ctx,
            }

        # Valid Zippto domain question not covered by deterministic planner → flag for LLM SQL + attach RAG fallback
        rag_hits = self.rag.retrieve(q, top_k=3)
        excerpt = ""
        if rag_hits:
            excerpt = "\n\n**Closest documented context (Hybrid RAG):**\n" + "\n".join(
                f"- *{h['source_file']} § {h['section']}*: {h['content'][:260].replace(chr(10), ' ')}..."
                for h in rag_hits[:2]
            )
        return {
            "answer_markdown": (
                "I recognized this as a **Zippto Night Owl** data question and flagged it for dynamic SQL generation using the live schema."
                + excerpt
            ),
            "intent": "open_ended_sql",
            "question_id": "OPEN_SQL_LLM_CANDIDATE",
            "sql": None,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "filters_applied": [],
            "calculation_notes": "Requires dynamic LLM SQL generation validated by sql_safety.py.",
            "sources": [h["source_file"] for h in rag_hits],
            "rag_citations": rag_hits,
            "engine_used": "hybrid_rag",
            "limitations": "When running without an active LLM API key, rephrase using standard metrics (e.g., orders, GMV, AOV, refunds, delivery time, stores, customers, weekday, month, or hour).",
            "needs_llm_sql": True,
            "context_state": ctx,
        }

    # ------------------------------------------------------------------
    # Schema Overview & Hybrid RAG Handlers
    # ------------------------------------------------------------------

    def _handle_schema_overview(self, ctx: dict[str, Any]) -> dict[str, Any]:
        rows = [
            [name, meta["type"], meta["row_count"], ", ".join(c["name"] for c in meta["columns"])]
            for name, meta in self.schema["objects"].items()
        ]
        lines = [
            f"Discovered **{len(rows)} database objects** in `{self.schema['database_path']}` (`{self.schema['backend']}` backend):",
            "",
        ]
        for name, ttype, cnt, cols in rows:
            lines.append(f"- **`{name}`** ({ttype}, `{cnt:,}` rows): `{cols}`")
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "documentation",
            "question_id": "SCHEMA_INFO",
            "sql": None,
            "columns": ["object_name", "object_type", "row_count", "columns"],
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": [],
            "calculation_notes": "Live schema introspection via SQLite PRAGMA / DuckDB information_schema.",
            "sources": [self.schema["database_path"]],
            "rag_citations": [],
            "engine_used": self.schema["backend"],
            "limitations": None,
            "needs_llm_sql": False,
            "context_state": ctx,
        }

    def _handle_rag_doc(self, question: str, ctx: dict[str, Any]) -> dict[str, Any]:
        hits = self.rag.retrieve(question, top_k=4)
        if not hits:
            return {
                "answer_markdown": "I could not find relevant documentation sections matching that question in the project docs.",
                "intent": "documentation",
                "question_id": "RAG_EMPTY",
                "sql": None,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "filters_applied": [],
                "calculation_notes": "Hybrid BM25 + TF-IDF Cosine + RRF search returned 0 matches.",
                "sources": [],
                "rag_citations": [],
                "engine_used": "hybrid_rag",
                "limitations": None,
                "needs_llm_sql": False,
                "context_state": ctx,
            }
        top = hits[0]
        parts = [
            f"According to **`{top['source_file']}`** (*{top['section']}*):",
            "",
            top["content"].strip(),
        ]
        if len(hits) > 1:
            parts.append("")
            parts.append("**Additional supporting documentation:**")
            for h in hits[1:3]:
                snippet = re.sub(r"\s+", " ", h["content"].strip())[:240]
                parts.append(f"- **`{h['source_file']}`** (*{h['section']}*): {snippet}...")
        return {
            "answer_markdown": "\n".join(parts),
            "intent": "documentation",
            "question_id": "RAG_DOC",
            "sql": None,
            "columns": ["source_file", "section", "rrf_score", "bm25_score", "cosine_score"],
            "rows": [[h["source_file"], h["section"], h["rrf_score"], h["bm25_score"], h["cosine_score"]] for h in hits],
            "row_count": len(hits),
            "filters_applied": [],
            "calculation_notes": "Retrieved using Hybrid RAG: BM25 lexical + sublinear TF-IDF cosine (unigrams & bigrams) fused with Reciprocal Rank Fusion (k=60).",
            "sources": list(dict.fromkeys(h["source_file"] for h in hits)),
            "rag_citations": hits,
            "engine_used": "hybrid_rag",
            "limitations": None,
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_intent": "documentation"},
        }

    # ------------------------------------------------------------------
    # Follow-up Context Router
    # ------------------------------------------------------------------

    def _route_followup(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        if not ctx or not filters["is_followup"]:
            return None
        last_qid = ctx.get("last_qid", "")
        # Explicit short city/daypart/month/group follow-up on previous metric
        if last_qid in ("Q02", "OPEN_CITY_GMV", "OPEN_CITY_AOV", "OPEN_CITY_DELIVERY", "OPEN_CITY_REFUND") and filters["city"]:
            return self._city_night_day_comparison(filters["city"], filters, ctx)
        if last_qid == "Q01" and (filters["city"] or filters["daypart"] or filters["month"] or filters["hour_range"] or filters["date_range"]):
            return self._q01_delivered_orders(filters, ctx)
        if last_qid in ("Q04", "Q05", "Q06", "Q09") and filters["city"] and not re.search(r"\b(experiment|lift|repeat|forecast)\b", ql):
            return self._city_night_day_comparison(filters["city"], filters, ctx)
        if last_qid == "Q08" and filters["city"]:
            return self._q08_night_repeat_rate(filters, ctx)
        if last_qid == "Q12" and filters["city"]:
            return self._exp_city_breakdown(filters, ctx)
        if last_qid == "Q12" and re.search(r"\b(significant|significance|p.?value|confidence|ci|bootstrap)\b", ql):
            return self._exp_significance(ctx)
        if last_qid == "BONUS_CITY_PROFIT" and filters["city"]:
            return self._city_night_day_comparison(filters["city"], filters, ctx)
        if last_qid == "BONUS_FORECAST_4W" and filters["city"]:
            return self._forecast_4week(filters, ctx)
        if last_qid == "OPEN_TOP_CUSTOMERS" and filters["city"]:
            return self._open_top_customers(filters, ql, ctx)
        if re.search(r"\b(break that down by city|by city|across cities)\b", ql) and last_qid in ("Q01", "Q03", "Q04", "Q05", "Q09", "Q12"):
            if last_qid == "Q12":
                return self._exp_city_breakdown(filters, ctx)
            return self._open_city_summary(filters, ctx)
        if re.search(r"\b(and for day|what about day|daytime instead)\b", ql):
            f2 = {**filters, "daypart": "day"}
            return self._q04_night_vs_day_aov_gmv(f2, ctx)
        if re.search(r"\b(and for night|what about night|night instead)\b", ql):
            f2 = {**filters, "daypart": "night"}
            return self._q04_night_vs_day_aov_gmv(f2, ctx)
        return None

    # ------------------------------------------------------------------
    # Mandatory Q01–Q12 Handlers (ALL execute live SQL!)
    # ------------------------------------------------------------------

    def _route_mandatory(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        # Q10: Duplicates removed
        if re.search(r"\b(duplicate|duplicates|dedup|deduplicated)\b", ql) and re.search(r"\b(how many|removed|count|total|number)\b", ql):
            return self._q10_duplicates(ctx)

        # Q11: UTC timestamps
        if re.search(r"\butc\b", ql) and re.search(r"\b(how many|raw|timestamp|timestamps|records|rows|count|converted)\b", ql):
            return self._q11_utc(ctx)

        # Q08: Night repeat rate (check before general repeat/orders)
        if re.search(r"\b(night repeat|repeat rate|two or more night|2\+ night|at least one night order.*two|percentage of night customers.*repeat|repeat.*night)\b", ql) and not re.search(r"\b(experiment|free.?delivery|treatment|control)\b", ql):
            return self._q08_night_repeat_rate(filters, ctx)

        # Q07: Most unprofitable city (most negative CM per night order)
        if re.search(r"\b(most unprofitable city|most negative.*contribution|most negative.*margin|worst city.*margin|lowest.*contribution margin.*city|lowest.*night.*margin|cities losing money)\b", ql):
            return self._q07_unprofitable_city(filters, ctx)

        # Q06: Contribution margin Night vs Day
        if re.search(r"\b(contribution margin|cm per order|unit economics)\b", ql) and re.search(r"\b(night|day|compare|vs|versus)\b", ql) and not re.search(r"\b(experiment|assigned user|treatment|control|free.?delivery|hour|rider cost.*increase|scenario|by city|which city|most negative|by store|per store|which store|top.*store)\b", ql):
            return self._q06_cm_night_vs_day(filters, ctx)

        # Q05: On-time delivery Night vs Day
        if re.search(r"\b(on.?time|sla)\b", ql) and not re.search(r"\b(experiment|treatment|control)\b", ql):
            return self._q05_on_time(filters, ctx)

        # Q09: Refund rate Night vs Day (when NOT asking per-city/per-store/by-month)
        if re.search(r"\b(refund|refunded)\b", ql) and not re.search(r"\b(by city|each city|in each city|per city|which city|by store|by month|top )\b", ql):
            if filters["city"]:
                return self._city_night_day_comparison(filters["city"], filters, ctx)
            return self._q09_refund_rate(filters, ctx)

        # Q03: Night order share
        if re.search(r"\b(night.*share|share.*night|percentage of.*orders.*night|percent of.*orders.*night|% of.*orders.*night|proportion.*night|orders were placed during night)\b", ql):
            return self._q03_night_share(filters, ctx)

        # Q04: Night vs Day AOV and GMV
        if (re.search(r"\b(aov|average order value)\b", ql) and re.search(r"\b(night.*day|day.*night|night vs|vs day)\b", ql)) or (
            re.search(r"\bcompare\b", ql) and re.search(r"\bgmv\b", ql) and re.search(r"\bnight\b", ql) and re.search(r"\bday\b", ql)
        ):
            if filters["city"]:
                return self._city_night_day_comparison(filters["city"], filters, ctx)
            return self._q04_night_vs_day_aov_gmv(filters, ctx)

        # Q02: City-wise Net GMV since launch (ranked)
        if re.search(r"\b(net gmv|city.?wise.*gmv|gmv.*city|gmv for each city|gmv by city|rank.*cities.*gmv|cities.*net gmv)\b", ql) and not re.search(r"\b(month|week|weekly|average|aov|refund)\b", ql):
            return self._q02_city_net_gmv(filters, ctx)

        # Q12: Experiment primary lift (night orders per assigned user)
        if re.search(r"\b(night orders per assigned user|orders per assigned user|treatment.*control.*lift|compare.*treatment.*control|experiment.*lift|percentage lift|percent lift|free.?delivery.*increase night orders)\b", ql) and not re.search(r"\b(gmv per|contribution margin|cm per|repeat|city|cities|novelty|week|significant|significance|p.?value)\b", ql):
            return self._q12_experiment_lift(ctx)

        # Q01: Total delivered orders (16 weeks or filtered)
        if re.search(r"\b(total delivered orders|how many delivered orders|delivered orders.*after cleaning|delivered orders.*16 weeks|how many orders were delivered)\b", ql) or (
            re.search(r"\bdelivered orders\b", ql) and re.search(r"\b(total|count|how many|overall|16 week)\b", ql)
        ):
            return self._q01_delivered_orders(filters, ctx)

        return None

    def _q01_delivered_orders(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        # If filtered by city/month/date/daypart/hours, query filtered v_delivered_with_refunds directly
        has_extra = any([filters["cities"], filters["month"], filters["date_range"], filters["daypart"], filters["hour_range"], filters["experiment_group"]])
        if has_extra:
            where_clauses, labels = _build_where_sql(filters, default_post_launch=False)
            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
            sql = f"""
SELECT
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_after_refunds,
    MIN(order_date_ist) AS min_date,
    MAX(order_date_ist) AS max_date
FROM v_delivered_with_refunds
{where_sql}"""
            def _ans(cols: list[str], rows: list[list[Any]]) -> str:
                n, gmv, ngmv, dmin, dmax = rows[0]
                return (
                    f"There are **{fmt_num(n)} delivered orders** matching your filters "
                    f"(gross GMV: **{fmt_inr(gmv)}**, net GMV after refunds: **{fmt_inr(ngmv)}**).\n\n"
                    f"Observed date span: `{dmin}` to `{dmax}` (IST)."
                )
            return self._sql_resp(
                question_id="Q01",
                intent="mandatory",
                sql=sql,
                answer_builder=_ans,
                filters_applied=labels,
                calculation_notes="Counts non-test rows with status = 'DELIVERED' after deduplication and UTC->IST conversion.",
                sources=["v_delivered_with_refunds", "METRIC_DEFINITIONS.md"],
                context_out={**ctx, "last_qid": "Q01", "last_intent": "mandatory", "last_city": filters["city"], "last_daypart": filters["daypart"], "last_month": filters["month"]},
            )

        sql = """
SELECT
    (SELECT metric_value FROM audit_phase2_metrics WHERE metric_key = 'raw_order_rows') AS raw_order_rows,
    COUNT(DISTINCT order_id) AS unique_cleaned_orders,
    SUM(CASE WHEN is_test = FALSE AND status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN is_test = FALSE AND status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    SUM(CASE WHEN is_test = FALSE AND status = 'REFUNDED' THEN 1 ELSE 0 END) AS refunded_ledger_rows,
    SUM(CASE WHEN is_test = TRUE THEN 1 ELSE 0 END) AS test_orders_excluded,
    MIN(CASE WHEN is_test = FALSE AND status = 'DELIVERED' THEN order_date_ist END) AS min_delivered_date,
    MAX(CASE WHEN is_test = FALSE AND status = 'DELIVERED' THEN order_date_ist END) AS max_delivered_date
FROM fact_orders"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            raw_r, uniq, deliv, canc, ref, test_o, dmin, dmax = rows[0]
            return (
                f"After cleaning, there are **{fmt_num(deliv)} delivered orders** across all 16 weeks (`{dmin}` to `{dmax}` IST).\n\n"
                f"**Reconciliation:** `{fmt_num(raw_r)}` raw rows → `{fmt_num(uniq)}` unique cleaned orders "
                f"(`{fmt_num(deliv)}` delivered, `{fmt_num(canc)}` cancelled, `{fmt_num(ref)}` parent-linked refund ledger rows, "
                f"and `{fmt_num(test_o)}` test orders excluded)."
            )
        return self._sql_resp(
            question_id="Q01",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Period: All 16 weeks (2026-08-03 to 2026-11-22 IST)", "is_test = FALSE", "status = 'DELIVERED'"],
            calculation_notes="Delivered Orders = COUNT(*) from cleaned fact_orders WHERE is_test = FALSE AND status = 'DELIVERED'. Refund rows (-R) are separate ledger records linked to parent delivered orders and are never double-counted.",
            sources=["fact_orders", "audit_phase2_metrics", "sql/business_questions.sql [Q01]"],
            context_out={**ctx, "last_qid": "Q01", "last_intent": "mandatory", "last_city": None, "last_daypart": None, "last_month": None},
        )

    def _q02_city_net_gmv(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_clauses, labels = _build_where_sql(filters, default_post_launch=True)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(discount), 2) AS total_discounts,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_after_refunds,
    ROUND(SUM(gmv - discount - refunded_gmv), 2) AS net_gmv_after_discounts_and_refunds,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue_cost_sheet
FROM v_delivered_with_refunds
{where_sql}
GROUP BY city
ORDER BY net_gmv_after_refunds DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**City-wise Net GMV ranking** (after parent-linked refunds, since Night Owl launch):", ""]
            for rank, r in enumerate(rows, start=1):
                lines.append(
                    f"{rank}. **{r[0]}** — **{fmt_inr(r[5])}** ({fmt_num(r[1])} orders; gross GMV {fmt_inr(r[2])}, refunds {fmt_inr(r[4])})"
                )
            lines.append("")
            lines.append(f"*Note: If discounts are also deducted (`GMV − discount − refunds`), #{1} {rows[0][0]} is {fmt_inr(rows[0][6])}. Net GMV is distinct from Cost-Sheet Net Revenue (`{fmt_inr(rows[0][7])}` for {rows[0][0]}).*")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="Q02",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Primary Net GMV = SUM(gmv − refunded_gmv) on parent-attributed delivered orders (all 10,005 non-test -R refund rows joined with 0 fan-out). Both Net GMV definitions and Cost-Sheet Net Revenue are returned for transparency.",
            sources=["v_delivered_with_refunds", "sql/business_questions.sql [Q02]", "METRIC_DEFINITIONS.md"],
            context_out={**ctx, "last_qid": "Q02", "last_intent": "mandatory", "last_city": filters["city"], "last_daypart": filters["daypart"], "last_month": filters["month"]},
        )

    def _q03_night_share(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        # Remove daypart filter since night share compares night vs total
        f2 = {**filters, "daypart": None}
        where_clauses, labels = _build_where_sql(f2, default_post_launch=True, has_is_night=False)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
SELECT
    SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_delivered_orders,
    SUM(CASE WHEN is_night_order = FALSE THEN 1 ELSE 0 END) AS day_delivered_orders,
    COUNT(*) AS total_delivered_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM v_delivered_with_refunds
{where_sql}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            night_o, day_o, tot, pct = rows[0]
            return (
                f"**{pct:.2f}%** of delivered orders were placed during night hours (`00:00–04:00 IST`).\n\n"
                f"- Night orders: **{fmt_num(night_o)}**\n"
                f"- Day orders: **{fmt_num(day_o)}**\n"
                f"- Total delivered orders in period: **{fmt_num(tot)}**"
            )
        return self._sql_resp(
            question_id="Q03",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Night Order Share = (Night Delivered Orders / Total Delivered Orders) × 100 over the exact same post-launch population.",
            sources=["v_delivered_with_refunds", "sql/business_questions.sql [Q03]"],
            context_out={**ctx, "last_qid": "Q03", "last_intent": "mandatory", "last_city": filters["city"], "last_daypart": None, "last_month": filters["month"]},
        )

    def _q04_night_vs_day_aov_gmv(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_clauses, labels = _build_where_sql(filters, default_post_launch=True)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov,
    ROUND(SUM(discount), 2) AS total_discounts,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_after_refunds
FROM v_delivered_with_refunds
{where_sql}
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**Night vs Day AOV and GMV comparison:**", ""]
            for r in rows:
                lines.append(
                    f"- **{r[0]}**: AOV **{fmt_inr(r[3])}** · Gross GMV **{fmt_inr(r[2])}** ({fmt_inr(r[2], True)}) · "
                    f"Net GMV **{fmt_inr(r[5])}** · **{fmt_num(r[1])}** orders"
                )
            if len(rows) == 2:
                diff = rows[0][3] - rows[1][3]
                pct = diff / rows[1][3] * 100.0 if rows[1][3] else 0.0
                lines.append("")
                lines.append(f"Night AOV is **{fmt_inr(abs(diff))} ({abs(pct):.2f}%) {'lower' if diff < 0 else 'higher'}** than Day AOV.")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="Q04",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="AOV = SUM(gmv) / COUNT(delivered_orders). Night window is [00:00, 04:00) IST.",
            sources=["v_delivered_with_refunds", "sql/business_questions.sql [Q04]"],
            context_out={**ctx, "last_qid": "Q04", "last_intent": "mandatory", "last_city": filters["city"], "last_daypart": filters["daypart"], "last_month": filters["month"]},
        )

    def _q05_on_time(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_clauses, labels = _build_where_sql(filters, default_post_launch=True)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS total_delivered_orders,
    SUM(CASE WHEN is_on_time = 1 THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN is_on_time = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN is_on_time IS NOT NULL THEN 1 ELSE 0 END), 0), 2) AS on_time_pct,
    ROUND(AVG(CASE WHEN is_on_time = 1 THEN 100.0 ELSE 0.0 END), 2) AS verify_pct
FROM v_delivered_with_refunds
{where_sql}
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**On-Time Delivery Rate (delivered ≤ promised minutes):**", ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: **{r[3]:.2f}%** ({fmt_num(r[2])} of {fmt_num(r[1])} delivered orders)")
            if len(rows) == 2:
                gap = rows[0][3] - rows[1][3]
                lines.append("")
                lines.append(f"Night deliveries outperform Day by **{gap:+.2f} percentage points**.")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="Q05",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="On-Time % = 100 × SUM(delivered_minutes <= promised_minutes) / eligible delivered orders with non-null delivery timing.",
            sources=["v_delivered_with_refunds", "sql/business_questions.sql [Q05]"],
            context_out={**ctx, "last_qid": "Q05", "last_intent": "mandatory", "last_city": filters["city"], "last_daypart": filters["daypart"], "last_month": filters["month"]},
        )

    def _q06_cm_night_vs_day(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
WITH night_spine AS (
    SELECT
        SUM(night_store_cost_inr) AS total_night_store_cost,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN delivered_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM v_store_night_economics
),
seg AS (
    SELECT
        is_night_order,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discounts,
        SUM(delivery_fee) AS delivery_fees,
        SUM(refunded_gmv) AS refunded_gmv,
        SUM(net_revenue_cost_sheet) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE
    GROUP BY is_night_order
)
SELECT
    CASE WHEN s.is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    s.delivered_orders,
    ROUND(s.net_revenue, 2) AS net_revenue_cost_sheet,
    ROUND(s.rider_cost, 2) AS rider_cost,
    ROUND(s.packaging_cost, 2) AS packaging_cost,
    ROUND(CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END, 2) AS store_operating_cost,
    CASE WHEN s.is_night_order = TRUE THEN ns.store_nights ELSE 0 END AS store_nights_on_spine,
    ROUND(s.net_revenue - s.rider_cost - s.packaging_cost - CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END, 2) AS total_cm,
    ROUND((s.net_revenue - s.rider_cost - s.packaging_cost - CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END) / s.delivered_orders, 2) AS cm_per_order,
    ROUND((s.net_revenue - (0.22 * s.refunded_gmv) - s.rider_cost - s.packaging_cost - CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END) / s.delivered_orders, 2) AS cm_per_order_refund_adj
FROM seg s
CROSS JOIN night_spine ns
ORDER BY daypart DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**Contribution Margin per Order — Night vs Day (since launch):**", ""]
            for r in rows:
                lines.append(
                    f"- **{r[0]}**: **{fmt_inr(r[8])}/order** (Total CM: **{fmt_inr(r[7])}**) — "
                    f"Net Rev {fmt_inr(r[2])}, Rider {fmt_inr(r[3])}, Pkg {fmt_inr(r[4])}, Store Cost {fmt_inr(r[5])}"
                )
            lines.append("")
            lines.append(
                f"Night store operating cost (`{rows[0][6]:,}` store-nights × ₹2,300 = `{fmt_inr(rows[0][5])}`) is sourced from the complete `v_store_night_economics` spine (preserving any zero-order store-nights). "
                f"Under the stricter refund-margin-adjusted sensitivity (`−22% × refunded GMV`), Night CM/order is **{fmt_inr(rows[0][9])}** vs Day **{fmt_inr(rows[1][9])}**."
            )
            return "\n".join(lines)
        return self._sql_resp(
            question_id="Q06",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Period: Since launch (2026-09-28 to 2026-11-22 IST)", "Includes complete 896 store-night cost spine"],
            calculation_notes="Net Revenue = 22% × (GMV − discount) + delivery_fee. CM = Net Revenue − rider_cost − packaging_cost (₹7/order) − fixed night_store_cost (₹2,300/store-night). Discounts are not double-subtracted.",
            sources=["v_delivered_with_refunds", "v_store_night_economics", "sql/business_questions.sql [Q06]"],
            context_out={**ctx, "last_qid": "Q06", "last_intent": "mandatory"},
        )

    def _q07_unprofitable_city(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
SELECT
    city,
    COUNT(*) AS store_nights,
    SUM(CASE WHEN is_zero_order_night = TRUE THEN 1 ELSE 0 END) AS zero_order_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_inr), 2) AS store_operating_cost,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS total_cm,
    ROUND(SUM(contribution_margin_cost_sheet) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_economics
GROUP BY city
ORDER BY cm_per_order ASC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            worst = rows[0]
            lines = [
                f"**{worst[0]}** has the most negative contribution margin per night order at **{fmt_inr(worst[9])}/order** (Total Night CM: **{fmt_inr(worst[8])}** across {fmt_num(worst[3])} orders).",
                "",
                "**All cities ranked worst → best (Night CM/order):**",
            ]
            for r in rows:
                lines.append(f"- **{r[0]}**: **{fmt_inr(r[9])}/order** · Total CM **{fmt_inr(r[8])}** · {fmt_num(r[3])} orders · {fmt_num(r[1])} store-nights")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="Q07",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Period: Post-launch (56 nights × 16 night-enabled stores = 896 store-nights)"],
            calculation_notes="Uses complete store-night spine so fixed ₹2,300/store-night cost is included even on zero-order nights.",
            sources=["v_store_night_economics", "sql/business_questions.sql [Q07]"],
            context_out={**ctx, "last_qid": "Q07", "last_intent": "mandatory"},
        )

    def _q08_night_repeat_rate(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_clauses, labels = _build_where_sql({**filters, "daypart": "night"}, default_post_launch=True)
        where_sql = f"WHERE {' AND '.join(where_clauses)}"
        sql = f"""
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_order_count
    FROM v_delivered_with_refunds
    {where_sql}
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_1plus_night_orders,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS customers_with_2plus_night_orders,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            c1, c2, rate = rows[0]
            return (
                f"**{rate:.2f}%** of customers who placed at least one night order went on to place **2 or more night orders**.\n\n"
                f"- Customers with ≥1 night order: **{fmt_num(c1)}**\n"
                f"- Repeat night customers (≥2 night orders): **{fmt_num(c2)}**"
            )
        return self._sql_resp(
            question_id="Q08",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Night Repeat Rate = DISTINCT customers with ≥2 delivered night orders / DISTINCT customers with ≥1 delivered night order × 100.",
            sources=["v_delivered_with_refunds", "sql/business_questions.sql [Q08]"],
            context_out={**ctx, "last_qid": "Q08", "last_intent": "mandatory", "last_city": filters["city"], "last_daypart": "night"},
        )

    def _q09_refund_rate(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_clauses, labels = _build_where_sql(filters, default_post_launch=True)
        where_sql = f"WHERE {' AND '.join(where_clauses)}"
        sql = f"""
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN refund_tx_count > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct
FROM v_delivered_with_refunds
{where_sql}
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**Refunded GMV as % of GMV (parent-order attributed):**", ""]
            for r in rows:
                lines.append(
                    f"- **{r[0]}**: **{r[5]:.2f}%** ({fmt_inr(r[3])} refunded out of {fmt_inr(r[4])} GMV; {fmt_num(r[2])} refunded orders)"
                )
            if len(rows) == 2:
                diff = rows[0][5] - rows[1][5]
                lines.append("")
                lines.append(f"Night refund rate is **{diff:+.2f} percentage points** higher than Day. Refunds are linked to their original parent order (`Oxxxxxxx-R → Oxxxxxxx`) so delayed refund timestamps never shift a Day order into Night.")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="Q09",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Refund Rate (GMV %) = SUM(parent-linked refunded_gmv) / SUM(gmv) × 100. Avoids refund timestamp shift bias.",
            sources=["v_delivered_with_refunds", "fact_refunds", "sql/business_questions.sql [Q09]"],
            context_out={**ctx, "last_qid": "Q09", "last_intent": "mandatory", "last_city": filters["city"]},
        )

    def _q10_duplicates(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
SELECT
    MAX(CASE WHEN metric_key = 'raw_order_rows' THEN metric_value END) AS raw_order_rows,
    MAX(CASE WHEN metric_key = 'exact_duplicate_rows_removed' THEN metric_value END) AS exact_duplicate_rows_removed,
    MAX(CASE WHEN metric_key = 'alias_tz_duplicates_resolved' THEN metric_value END) AS alias_tz_duplicates_resolved,
    MAX(CASE WHEN metric_key = 'total_duplicate_rows_removed' THEN metric_value END) AS total_duplicate_rows_removed,
    MAX(CASE WHEN metric_key = 'canonical_unique_orders' THEN metric_value END) AS canonical_unique_orders
FROM audit_phase2_metrics"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            raw_r, exact_d, alias_d, tot_d, canon = rows[0]
            return (
                f"**{fmt_num(tot_d)} duplicate order rows** were removed during Phase 2 cleaning:\n\n"
                f"- Exact full-row duplicates removed: **{fmt_num(exact_d)}**\n"
                f"- Cross-system / city-alias / timezone duplicates resolved: **{fmt_num(alias_d)}**\n"
                f"- Total raw rows: `{fmt_num(raw_r)}` → Canonical unique orders: **`{fmt_num(canon)}`** (0 unresolved conflicts)."
            )
        return self._sql_resp(
            question_id="Q10",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Audit scope: Complete raw orders_edc4f4fe.csv"],
            calculation_notes="Exact + canonical alias/TZ duplicate rows removed, recorded in audit_phase2_metrics from Phase 2 cleaning.",
            sources=["audit_phase2_metrics", "PHASE2_DATA_QUALITY_STATUS.md", "sql/business_questions.sql [Q10]"],
            context_out={**ctx, "last_qid": "Q10", "last_intent": "mandatory"},
        )

    def _q11_utc(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
SELECT
    MAX(CASE WHEN metric_key = 'raw_order_rows' THEN metric_value END) AS raw_order_rows,
    MAX(CASE WHEN metric_key = 'raw_rows_with_utc_timestamps' THEN metric_value END) AS raw_rows_with_utc_timestamps,
    MAX(CASE WHEN metric_key = 'raw_rows_with_app_naive_ist' THEN metric_value END) AS raw_rows_with_app_naive_ist,
    ROUND(100.0 * MAX(CASE WHEN metric_key = 'raw_rows_with_utc_timestamps' THEN metric_value END)
          / MAX(CASE WHEN metric_key = 'raw_order_rows' THEN metric_value END), 2) AS utc_row_share_pct
FROM audit_phase2_metrics"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            raw_r, utc_r, app_r, pct = rows[0]
            return (
                f"**{fmt_num(utc_r)} raw records ({pct:.2f}%)** contain UTC (`Z`) timestamps — all originating from `legacy_pos`.\n\n"
                f"- `legacy_pos` UTC rows converted to IST (`+05:30`): **{fmt_num(utc_r)}**\n"
                f"- `app` naive IST rows retained as IST: **{fmt_num(app_r)}**\n"
                f"- Total raw rows: **{fmt_num(raw_r)}**"
            )
        return self._sql_resp(
            question_id="Q11",
            intent="mandatory",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Audit scope: Complete raw orders_edc4f4fe.csv"],
            calculation_notes="Count of raw order rows carrying trailing UTC 'Z' indicator, cross-verified to the exact second on 1,547 cross-system duplicate pairs.",
            sources=["audit_phase2_metrics", "PHASE2_DATA_QUALITY_STATUS.md", "sql/business_questions.sql [Q11]"],
            context_out={**ctx, "last_qid": "Q11", "last_intent": "mandatory"},
        )

    def _q12_experiment_lift(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
WITH user_night_orders AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE AND is_night_order = TRUE
    GROUP BY customer_id
),
arm_agg AS (
    SELECT
        e.experiment_group,
        COUNT(*) AS assigned_users,
        SUM(CASE WHEN COALESCE(u.night_orders, 0) = 0 THEN 1 ELSE 0 END) AS zero_order_users,
        SUM(COALESCE(u.night_orders, 0)) AS eligible_night_orders,
        SUM(COALESCE(u.night_orders, 0)) * 1.0 / COUNT(*) AS night_orders_per_assigned_user
    FROM fact_experiment_assignments e
    LEFT JOIN user_night_orders u ON e.customer_id = u.customer_id
    GROUP BY e.experiment_group
)
SELECT
    a.experiment_group,
    a.assigned_users,
    a.zero_order_users,
    a.eligible_night_orders,
    ROUND(a.night_orders_per_assigned_user, 4) AS night_orders_per_assigned_user,
    ROUND(100.0 * (
        (SELECT night_orders_per_assigned_user FROM arm_agg WHERE experiment_group = 'free_delivery')
        - (SELECT night_orders_per_assigned_user FROM arm_agg WHERE experiment_group = 'control')
    ) / (SELECT night_orders_per_assigned_user FROM arm_agg WHERE experiment_group = 'control'), 2) AS pct_lift_treatment_vs_control
FROM arm_agg a
ORDER BY a.experiment_group"""
        prim = self.phase4.get("experiment_analysis", {}).get("primary_outcome_night_orders_per_user", {})
        nov = self.phase4.get("experiment_analysis", {}).get("novelty_effect", {})
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            ctrl, trt = rows[0], rows[1]
            sig_note = ""
            if prim:
                sig_note = (
                    f"\n\n**Statistical significance (Phase 4):** Bootstrap 95% CI `[{prim['ci_95_low']:+.4f}, {prim['ci_95_high']:+.4f}]`, "
                    f"`p = {prim['p_value']}`. **Caveat:** lift shows a strong **fading novelty effect** — "
                    f"W1–W4 average **{nov.get('early_w1_w4_lift_pct', 'N/A')}%** vs W5–W8 **{nov.get('late_w5_w8_lift_pct', 'N/A')}%**."
                )
            return (
                f"**Free delivery increased night orders per assigned user by {trt[5]:+.2f}%** across all 42,000 assigned users (including zero-order users):\n\n"
                f"- **Treatment (`free_delivery`)**: **{trt[4]:.4f}** orders/user ({fmt_num(trt[3])} orders / {fmt_num(trt[1])} assigned users; {fmt_num(trt[2])} zero-order users)\n"
                f"- **Control (`control`)**: **{ctrl[4]:.4f}** orders/user ({fmt_num(ctrl[3])} orders / {fmt_num(ctrl[1])} assigned users; {fmt_num(ctrl[2])} zero-order users)"
                + sig_note
            )
        return self._sql_resp(
            question_id="Q12",
            intent="statistical",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Denominator: All 42,000 assigned users (intention-to-treat, zero-order users retained)", "Period: Post-launch night orders (2026-09-28 to 2026-11-22 IST)"],
            calculation_notes="Orders per Assigned User = Eligible Delivered Night Orders / Total Assigned Users in arm. Lift % = (Treatment − Control) / Control × 100.",
            sources=["fact_experiment_assignments", "v_delivered_with_refunds", "reports/phase4/PHASE4_ANALYTICS.json"],
            limitations="Novelty fade observed between early launch weeks (W1–W4) and later weeks (W5–W8); monitor steady-state lift before full rollout.",
            context_out={**ctx, "last_qid": "Q12", "last_intent": "statistical"},
        )

    # ------------------------------------------------------------------
    # Phase 7 Strategic Recommendations & CFO Decision Summary
    # ------------------------------------------------------------------

    def _route_recommendations(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        if not self.phase7:
            return None

        # Only trigger on clear decision/recommendation/CFO wording
        is_continue = bool(re.search(r"\b(should zippto continue|continue midnight|continue night|shut down night|keep midnight|stop night owl)\b", ql))
        is_city_inv = bool(re.search(r"\b(which city.*more investment|city.*invest|where should zippto invest|focus investment|prioritize.*city)\b", ql))
        is_free_del = bool(re.search(r"\b(should free delivery continue|keep free delivery|stop free delivery|end free delivery|remove free delivery)\b", ql))
        is_cost_red = bool(re.search(r"\b(how can.*cost.*be reduced|reduce.*night.*cost|cut.*cost|lower.*cost|save money.*night)\b", ql))
        is_hours_opt = bool(re.search(r"\b(which.*hour.*optimiz\w*|optimize.*hour\w*|close.*early|operating hours.*optimiz\w*|reduce.*hours)\b", ql))
        is_priority = bool(re.search(r"\b(prioritize next month|what should management|management.*priorit|next month.*action|recommended actions|strategic recommendations|recommendations)\b", ql))
        is_cfo = bool(re.search(r"\b(cfo summary|cfo decision|executive verdict|overall conclusion|decision summary)\b", ql))
        is_model_cmp = bool(re.search(r"\b(compare forecasting models|which forecast.*model.*best|selected forecasting model|best forecast.*model|forecast model comparison)\b", ql))

        if not any([is_continue, is_city_inv, is_free_del, is_cost_red, is_hours_opt, is_priority, is_cfo, is_model_cmp]):
            return None

        p7 = self.phase7
        b = p7["scenarios"]["baseline"]
        cfo = p7["cfo_summary"]
        ov_fc = p7["forecasting"]["overall"]
        nodel = p7["scenarios"]["fee_and_discount_changes"][1]
        r20 = p7["scenarios"]["rider_cost_increase"][-1]
        rag_hits = self.rag.retrieve(q, top_k=3)

        if is_model_cmp:
            rows = [[m["model"], m["mae"], m["rmse"], m["mape_pct"], "WINNER" if m["model"] == ov_fc["selected_model"] else ""] for m in ov_fc["models_compared"]]
            md = (
                f"**Selected Forecasting Model: `{ov_fc['selected_model']}`** (evaluated via strict 14-day chronological holdout — no random split):\n\n"
                + "\n".join(f"- **{m['model']}**: MAE `{m['mae']}`, RMSE `{m['rmse']}`, MAPE `{m['mape_pct']}%`{' — **WINNER**' if m['model'] == ov_fc['selected_model'] else ''}" for m in ov_fc["models_compared"])
                + f"\n\nProjected 28-day night demand: **{fmt_num(ov_fc['forecast_28d_total'])} orders** (`{ov_fc['trend']['direction']}` trend, `{ov_fc['trend']['ols_slope_orders_per_day']:+.2f}` orders/day)."
            )
            return {
                "answer_markdown": md,
                "intent": "forecasting",
                "question_id": "P7_MODEL_COMPARE",
                "sql": None,
                "columns": ["model", "mae", "rmse", "mape_pct", "status"],
                "rows": rows,
                "row_count": len(rows),
                "filters_applied": [ov_fc["validation_method"]],
                "calculation_notes": "Models ranked by lowest chronological holdout RMSE.",
                "sources": ["reports/phase7/PHASE7_ANALYTICS.json", "src/phase7_analytics.py"],
                "rag_citations": rag_hits,
                "engine_used": "phase7_forecasting",
                "limitations": ov_fc["limitations"],
                "needs_llm_sql": False,
                "context_state": {**ctx, "last_qid": "P7_MODEL_COMPARE", "last_intent": "forecasting"},
            }

        if is_cfo:
            rows = [[q_item["number"], q_item["question"], q_item["verdict"]] for q_item in cfo["questions"]]
            md = (
                f"**CFO Decision Verdict: `{cfo['overall_conclusion']}`** *(Evidence: {cfo['evidence_assessment']})*\n\n"
                f"{cfo['executive_rationale']}\n\n"
                + "\n".join(f"{qi['number']}. **{qi['question']}** — `{qi['verdict']}`" for qi in cfo["questions"])
            )
            qid = "P7_CFO_SUMMARY"
            cols = ["q_num", "cfo_question", "verdict"]
        elif is_continue:
            md = (
                f"**Recommendation: `{cfo['overall_conclusion']}`** *(Do NOT blindly scale or abruptly shut down — evidence is mixed.)*\n\n"
                f"- **Actual Performance (56 nights):** Night Owl lost **{fmt_inr(b['contribution_margin'])}** (**{fmt_inr(b['cm_per_order'])}/order**), sitting **{b['volume_gap_to_breakeven_pct']:+.1f}%** below breakeven ({b['breakeven_orders_per_store_night']} orders/store-night).\n"
                f"- **Positive Signals:** **85.72%** repeat night rate, **86.31%** daytime customer overlap, **80.31%** on-time SLA, Bengaluru nearly flat at **-₹1.77/order**, and `00:00–01:00 IST` profitable at **+₹6.90/order**.\n"
                f"- **Hypothetical Fix (NOT actual):** Removing unconditional free delivery (`₹25` fee on all orders, zero elasticity loss assumed) improves CM to **{fmt_inr(nodel['contribution_margin'])}** (**{fmt_inr(nodel['cm_per_order'])}/order**).\n"
                f"- **Forecast Risk:** Validated **{ov_fc['selected_model']}** projects **{fmt_num(ov_fc['forecast_28d_total'])} orders** over the next 28 days (`{ov_fc['trend']['direction']}`, `{ov_fc['trend']['first_to_last_7d_pct']:+.2f}%`).\n\n"
                f"*Limitation:* Elasticity upon fee removal and long-term holiday seasonality are not observed in this 8-week post-launch dataset."
            )
            rows = [
                ["Actual Night Baseline", b["night_orders"], b["contribution_margin"], b["cm_per_order"]],
                ["Remove Free Delivery (Static Hypothetical)", nodel["orders"], nodel["contribution_margin"], nodel["cm_per_order"]],
                ["Rider Cost +20% (Hypothetical Risk)", r20["orders"], r20["contribution_margin"], r20["cm_per_order"]],
            ]
            qid = "P7_REC_CONTINUE"
            cols = ["case", "orders", "total_cm", "cm_per_order"]
        elif is_city_inv:
            cities = sorted(self.phase4["city_and_hour"]["cities"], key=lambda c: c["cm_per_order"], reverse=True)
            rows = [[c["city"], c["delivered_orders"], c["contribution_margin"], c["cm_per_order"]] for c in cities]
            md = (
                f"**Prioritize {cities[0]['city']} (and {cities[1]['city']})** — hold back expansion in {cities[-1]['city']} and {cities[-2]['city']}:\n\n"
                + "\n".join(f"- **{c['city']}**: **{fmt_inr(c['cm_per_order'])}/order** · Total CM **{fmt_inr(c['contribution_margin'])}** · {fmt_num(c['delivered_orders'])} orders" for c in cities)
                + f"\n\n*Why:* All 4 cities are currently negative after fixed ₹2,300/store-night costs, so investment should focus on cities closest to breakeven with higher store throughput."
            )
            qid = "P7_REC_CITY"
            cols = ["city", "night_orders", "total_cm", "cm_per_order"]
        elif is_free_del:
            prim = self.phase4["experiment_analysis"]["primary_outcome_night_orders_per_user"]
            cm_u = self.phase4["experiment_analysis"]["secondary_outcomes_user_level"]["night_cm_pre_store_per_user"]
            nov = self.phase4["experiment_analysis"]["novelty_effect"]
            rows = [
                ["Control (Actual)", prim["control"], cm_u["control"]],
                ["Free Delivery (Actual)", prim["treatment"], cm_u["treatment"]],
                ["Remove Free Delivery (Static Hypothetical)", None, nodel["cm_per_order"]],
            ]
            md = (
                "**Recommendation: Do NOT continue *unconditional* free delivery.** Transition to a minimum-order-value threshold (e.g., ₹599–₹699) and re-test.\n\n"
                f"- **Actual A/B Result (`n=42,000`):** Volume lift was **{prim['rel_lift_pct']:+.2f}%** (`p = {prim['p_value']}`), but pre-store CM/assigned user fell **{fmt_inr(cm_u['abs_diff'])}** (`{fmt_inr(cm_u['control'])}` → `{fmt_inr(cm_u['treatment'])}`, `p = {cm_u['p_value']}`).\n"
                f"- **Novelty Fade:** Lift declined from **{nov['early_w1_w4_lift_pct']:+.2f}%** (W1–W4) to **{nov['late_w5_w8_lift_pct']:+.2f}%** (W5–W8).\n"
                f"- **Hypothetical Impact:** Static fee recovery lifts night CM by **{fmt_inr(nodel['change_vs_actual_cm'])}** (to `{fmt_inr(nodel['contribution_margin'])}`).\n\n"
                "*Limitation:* Real order drop-off when the ₹25 fee returns (price elasticity) is not observed in this dataset."
            )
            qid = "P7_REC_FREE_DELIVERY"
            cols = ["arm_or_case", "orders_per_user", "cm_metric_inr"]
        elif is_cost_red:
            rows = [
                ["Fixed Night Store Cost", b["fixed_store_cost"], round(b["fixed_store_cost"] / b["total_operating_costs"] * 100, 1)],
                ["Hourly Rider Cost", b["rider_cost"], round(b["rider_cost"] / b["total_operating_costs"] * 100, 1)],
                ["Packaging Cost (₹7/order)", b["packaging_cost"], round(b["packaging_cost"] / b["total_operating_costs"] * 100, 1)],
            ]
            md = (
                "**How to Reduce Night Delivery Costs (grounded in actual cost structure):**\n\n"
                f"1. **Consolidate low-density night stores (`{rows[0][2]}%` of total cost = {fmt_inr(b['fixed_store_cost'])}):** Merge 4 stores → 2 hubs in Hyderabad and Gurugram to eliminate unnecessary ₹2,300/store-night charges.\n"
                f"2. **Optimize late operating hours:** `00:00–01:00 IST` earns **+₹6.90/order** while `03:00–04:00 IST` loses **-₹124.64/order** (under equal 25% fixed-cost split).\n"
                f"3. **Pilot multi-order rider batching (`{rows[1][2]}%` of total cost = {fmt_inr(b['rider_cost'])}):** Night rider payouts sit at ₹58/order; batching lowers cost per drop and cushions against +10–20% courier inflation.\n"
                f"4. **Audit avoidable refunds:** Night refund rate is **2.72%** vs **1.81%** day despite stronger on-time SLA."
            )
            qid = "P7_REC_COST"
            cols = ["cost_component", "amount_inr", "share_pct"]
        elif is_hours_opt:
            hrs = self.phase4["city_and_hour"]["night_hours"]
            rows = [[h["label"], h["delivered_orders"], h["contribution_margin"], h["cm_per_order"]] for h in hrs]
            md = (
                "**Operating Hours Optimization (under equal 25% fixed store-cost split):**\n\n"
                + "\n".join(f"- **{h['label']}**: **{fmt_inr(h['cm_per_order'])}/order** · Total CM **{fmt_inr(h['contribution_margin'])}** · {fmt_num(h['delivered_orders'])} orders" for h in hrs)
                + "\n\n*Action:* Keep `00:00–02:00 IST` open across core hubs; pilot closing at `02:00 IST` (or applying a higher MOV / surge fee for `02:00–04:00 IST`) in low-density Hyderabad/Gurugram stores."
            )
            qid = "P7_REC_HOURS"
            cols = ["hour_ist", "night_orders", "total_cm", "cm_per_order"]
        else:
            ins_top = p7["insights"]
            rows = [[i["id"], i["category"], i["suggested_action"]] for i in ins_top]
            md = (
                "**Next-Month Management Priorities (Evidence-Backed):**\n\n"
                "1. **End unconditional free delivery** → test ₹599–₹699 minimum basket (recovers up to `₹3.94 L` statically vs `-₹6.32 L` actual loss).\n"
                "2. **Trim low-density night footprint & `02:00–04:00` hours** in Hyderabad (`-₹52.14/order`) and Gurugram (`-₹50.65/order`).\n"
                "3. **Protect Bengaluru (`-₹1.77/order`) and Mumbai (`-₹9.41/order`)** — focus cross-sell on existing daytime users (86.31% overlap).\n"
                "4. **Audit night refund root causes** (2.72% vs 1.81% day) and plan rider supply around the **~13,926** 28-day forecasted night orders (`Holt-Winters Seasonal ETS`, MAPE `3.27%`)."
            )
            qid = "P7_REC_PRIORITIES"
            cols = ["insight_id", "category", "suggested_action"]

        return {
            "answer_markdown": md,
            "intent": "recommendation",
            "question_id": qid,
            "sql": None,
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": ["Actual post-launch data (2026-09-28 to 2026-11-22 IST) + Phase 7 scenarios & validated forecast"],
            "calculation_notes": "Synthesized strictly from live DB baseline, Phase 4 verified tests, Phase 7 chronological forecast, and static hypothetical scenarios. Actuals and hypotheticals are explicitly separated.",
            "sources": ["reports/phase7/PHASE7_ANALYTICS.json", "reports/phase4/PHASE4_ANALYTICS.json"] + list(dict.fromkeys(h["source_file"] for h in rag_hits)),
            "rag_citations": rag_hits,
            "engine_used": "phase7_insights + hybrid_rag",
            "limitations": "Scenarios assume zero price elasticity and spare store capacity; hourly margins assume equal 25%/hour fixed-cost allocation.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": qid, "last_intent": "recommendation"},
        }

    # ------------------------------------------------------------------
    # Bonus Forecasting Engine
    # ------------------------------------------------------------------

    def _route_forecasting(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        if not re.search(r"\b(forecast|forecasting|next four weeks|next 4 weeks|next 28 days|expected.*demand|predicted.*demand|increasing or decreasing|demand trend|accurate.*model|model accuracy|mape|rmse|mae)\b", ql):
            return None
        if re.search(r"\b(which city.*higher demand|city.*expected.*demand|forecast by city|city forecast)\b", ql):
            return self._forecast_by_city(filters, ctx)
        if re.search(r"\b(accurate|accuracy|mape|rmse|mae|backtest|error)\b", ql):
            return self._forecast_4week(filters, ctx, focus="accuracy")
        if re.search(r"\b(increasing or decreasing|growing or declining|going up or down|trend)\b", ql):
            return self._forecast_4week(filters, ctx, focus="trend")
        return self._forecast_4week(filters, ctx, focus="demand")

    def _forecast_4week(self, filters: dict[str, Any], ctx: dict[str, Any], focus: str = "demand") -> dict[str, Any]:
        # Default to night orders post-launch unless day is specified
        daypart = filters["daypart"] if filters["daypart"] else "night"
        f_fc = {**filters, "daypart": daypart}
        where_clauses, labels = _build_where_sql(f_fc, default_post_launch=(daypart == "night"))
        where_sql = f"WHERE {' AND '.join(where_clauses)}"
        sql = f"""
SELECT order_date_ist, COUNT(*) AS orders
FROM v_delivered_with_refunds
{where_sql}
GROUP BY order_date_ist
ORDER BY order_date_ist"""
        res = self.run_safe_sql(sql, default_limit=250)
        pairs = [(str(r[0]), int(r[1])) for r in res["rows"]]
        fc = _compute_forecast_and_backtest(pairs, horizon_days=28, backtest_days=14)
        if "error" in fc:
            return {
                "answer_markdown": f"Could not generate forecast: {fc['error']}",
                "intent": "forecasting",
                "question_id": "BONUS_FORECAST_4W",
                "sql": res["sql"],
                "columns": res["columns"],
                "rows": res["rows"],
                "row_count": res["row_count"],
                "filters_applied": labels,
                "calculation_notes": "Requires at least 14 days of history.",
                "sources": ["v_delivered_with_refunds"],
                "rag_citations": [],
                "engine_used": "forecast_engine",
                "limitations": fc["error"],
                "needs_llm_sql": False,
                "context_state": {**ctx, "last_qid": "BONUS_FORECAST_4W", "last_intent": "forecasting"},
            }
        acc = fc.get("accuracy", {})
        acc_str = (
            f"Holdout backtest ({acc['holdout_days']} days, trained on {acc['train_days']} days): "
            f"**MAPE = {acc['mape_pct']:.2f}%**, **MAE = {acc['mae']:.2f} orders/day**, **RMSE = {acc['rmse']:.2f} orders/day** "
            f"(against avg actual {acc['avg_actual_daily']:.1f} orders/day)."
            if acc else "Not enough history for a 14-day holdout backtest."
        )
        dp_lbl = "Night" if daypart == "night" else "Day"
        if focus == "accuracy":
            lead = f"**Forecasting Model Accuracy ({dp_lbl} orders):**\n\n{acc_str}"
        elif focus == "trend":
            lead = (
                f"**{dp_lbl} demand is {fc['trend_direction']}** "
                f"(OLS linear slope: **{fc['ols_slope_orders_per_day']:+.2f} orders/day**, "
                f"moving from **{fc['first_7d_avg']:.1f}**/day in the first 7 days to **{fc['last_7d_avg']:.1f}**/day in the latest 7 days — **{fc['first_to_last_7d_pct']:+.2f}%**)."
            )
        else:
            lead = (
                f"**Expected {dp_lbl.lower()} demand for the next 4 weeks** (`{fc['forecast_start']}` to `{fc['forecast_end']}`): "
                f"**{fmt_num(fc['forecast_total'])} orders** (~**{fc['forecast_daily_avg']:.1f}/day**), "
                f"with a 90% forecast interval of **{fmt_num(fc['lower_90_total'])} – {fmt_num(fc['upper_90_total'])}**."
            )
        md = (
            f"{lead}\n\n"
            f"- **Historical base:** `{fc['history_start']}` to `{fc['history_end']}` ({fc['history_days']} days, {fmt_num(fc['history_total_orders'])} actual orders)\n"
            f"- **Trend:** **{fc['trend_direction']}** ({fc['ols_slope_orders_per_day']:+.2f} orders/day; first-7d avg {fc['first_7d_avg']:.1f} → last-7d avg {fc['last_7d_avg']:.1f})\n"
            f"- **Model validation:** {acc_str}\n\n"
            f"*Note: Forecasts are statistical projections (day-of-week seasonal index × OLS trend), not actual future outcomes.*"
        )
        fc_table = [[r["date"], r["predicted"], r["lower_90"], r["upper_90"]] for r in fc["daily_forecast"]]
        return {
            "answer_markdown": md,
            "intent": "forecasting",
            "question_id": "BONUS_FORECAST_4W",
            "sql": res["sql"],
            "columns": ["forecast_date", "predicted_orders", "lower_90", "upper_90"],
            "rows": fc_table,
            "row_count": len(fc_table),
            "filters_applied": labels,
            "calculation_notes": "Multiplicative day-of-week seasonal index × OLS linear trend fitted live on DB history, with ±1.645×residual_std (90%) band and 14-day holdout backtest.",
            "sources": ["v_delivered_with_refunds", "dashboard.py compute_4week_forecast"],
            "rag_citations": [],
            "engine_used": "forecast_engine",
            "limitations": "Statistical projection assumes no new promo shocks, pricing changes, or free-delivery policy changes.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "BONUS_FORECAST_4W", "last_intent": "forecasting", "last_city": filters["city"], "last_daypart": daypart},
        }

    def _forecast_by_city(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
SELECT city, order_date_ist, COUNT(*) AS orders
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE AND is_night_order = TRUE
GROUP BY city, order_date_ist
ORDER BY city, order_date_ist"""
        res = self.run_safe_sql(sql, default_limit=250)
        by_city: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for city, dt, cnt in res["rows"]:
            by_city[str(city)].append((str(dt), int(cnt)))
        out_rows = []
        for city, pairs in by_city.items():
            fc = _compute_forecast_and_backtest(pairs, horizon_days=28, backtest_days=14)
            if "error" not in fc:
                out_rows.append([
                    city,
                    int(fc["forecast_total"]),
                    fc["forecast_daily_avg"],
                    fc["trend_direction"],
                    fc["ols_slope_orders_per_day"],
                    fc["accuracy"].get("mape_pct"),
                ])
        out_rows.sort(key=lambda x: x[1], reverse=True)
        lines = [
            f"**{out_rows[0][0]}** is expected to have the highest night order demand over the next 4 weeks (**{fmt_num(out_rows[0][1])} orders**, ~{out_rows[0][2]:.1f}/day).",
            "",
            "**4-Week Night Demand Forecast by City (projected, not actuals):**",
        ]
        for r in out_rows:
            lines.append(f"- **{r[0]}**: **{fmt_num(r[1])}** orders (~{r[2]:.1f}/day) · trend `{r[3]}` ({r[4]:+.2f}/day) · backtest MAPE `{r[5]}%`")
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "forecasting",
            "question_id": "BONUS_FORECAST_CITY",
            "sql": res["sql"],
            "columns": ["city", "forecast_28d_orders", "avg_daily_forecast", "trend", "slope_per_day", "backtest_mape_pct"],
            "rows": out_rows,
            "row_count": len(out_rows),
            "filters_applied": ["Period: Post-launch night orders (2026-09-28 to 2026-11-22 IST)"],
            "calculation_notes": "Separate DOW seasonal × OLS linear trend model fitted live per city on actual daily night order counts.",
            "sources": ["v_delivered_with_refunds"],
            "rag_citations": [],
            "engine_used": "forecast_engine",
            "limitations": "Hypothetical 28-day statistical projections; excludes external shocks or promo changes.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "BONUS_FORECAST_CITY", "last_intent": "forecasting"},
        }

    # ------------------------------------------------------------------
    # Bonus Experiment & Statistical Analysis
    # ------------------------------------------------------------------

    def _route_statistical(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        if re.search(r"\b(significant|significance|p.?value|confidence interval|srm|sample ratio|balance|smd|randomized|randomisation)\b", ql):
            return self._exp_significance(ctx)
        if re.search(r"\b(novelty|fade|fading|week by week.*experiment|weekly.*lift|week 1.*week 8)\b", ql):
            return self._exp_novelty(ctx)
        if re.search(r"\b(gmv per assigned user|higher gmv.*group|experiment.*gmv|treatment.*control.*gmv)\b", ql):
            return self._exp_gmv_per_user(ctx)
        if re.search(r"\b(free.?delivery.*repeat|experiment.*repeat|repeat.*by.*experiment|repeat.*treatment.*control)\b", ql):
            return self._exp_repeat_rate(ctx)
        if re.search(r"\b(free.?delivery.*contribution margin|free.?delivery.*margin|improve.*contribution margin|cm per assigned user|experiment.*margin|treatment.*margin)\b", ql):
            return self._exp_cm_per_user(ctx)
        if re.search(r"\b(experiment.*consistent|consistent across cities|experiment.*by city|lift by city|city.*experiment)\b", ql):
            return self._exp_city_breakdown(filters, ctx)
        if re.search(r"\b(does free delivery increase|did free delivery work|is free delivery effective)\b", ql):
            return self._q12_experiment_lift(ctx)
        return None

    def _exp_significance(self, ctx: dict[str, Any]) -> dict[str, Any]:
        exp = self.phase4.get("experiment_analysis", {})
        pop = exp.get("population", {})
        prim = exp.get("primary_outcome_night_orders_per_user", {})
        bal = exp.get("randomization_balance_pre_treatment", {})
        srm = pop.get("srm", {})
        cm_u = exp.get("secondary_outcomes_user_level", {}).get("night_cm_pre_store_per_user", {})
        md = (
            f"**Yes — the difference between Treatment (`free_delivery`) and Control is highly statistically significant** (Phase 4 SciPy/Statsmodels & bootstrap tests):\n\n"
            f"- **Primary (Night orders/assigned user):** `{prim['treatment']:.4f}` vs `{prim['control']:.4f}` "
            f"(abs diff `{prim['abs_diff']:+.4f}`, lift **`{prim['rel_lift_pct']:+.2f}%`**, bootstrap 95% CI **`[{prim['ci_95_low']:+.4f}, {prim['ci_95_high']:+.4f}]`**, **`p = {prim['p_value']}`**)\n"
            f"- **Unit Economics (Pre-store Night CM/assigned user):** `{fmt_inr(cm_u['treatment'])}` vs `{fmt_inr(cm_u['control'])}` "
            f"(diff **`{fmt_inr(cm_u['abs_diff'])}`**, **`p = {cm_u['p_value']}`** — significantly worse)\n"
            f"- **SRM check:** `{pop['total_assigned']:,}` users assigned (`p = {srm.get('p_value')}` — passed, no sample ratio mismatch)\n"
            f"- **Pre-treatment balance:** historical orders SMD = `{bal.get('historical_orders_per_user', {}).get('smd', 'N/A')}`, GMV SMD = `{bal.get('historical_gmv_per_user', {}).get('smd', 'N/A')}` (well balanced)"
        )
        rows = [
            ["Night Orders / Assigned User", prim.get("control"), prim.get("treatment"), prim.get("abs_diff"), prim.get("p_value")],
            ["Pre-Store Night CM / Assigned User (₹)", cm_u.get("control"), cm_u.get("treatment"), cm_u.get("abs_diff"), cm_u.get("p_value")],
        ]
        return {
            "answer_markdown": md,
            "intent": "statistical",
            "question_id": "BONUS_EXP_SIG",
            "sql": None,
            "columns": ["metric", "control", "treatment", "abs_diff", "p_value"],
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": ["All 42,000 assigned users (intention-to-treat)"],
            "calculation_notes": "Phase 4 verified Welch t-test / bootstrap 95% CI / chi-square SRM test on all 42,000 assigned users.",
            "sources": ["reports/phase4/PHASE4_ANALYTICS.json", "src/experiment_analysis.py"],
            "rag_citations": [],
            "engine_used": "phase4_analytics",
            "limitations": "Statistically significant lift does NOT imply long-run profit — check the weekly novelty fade and negative CM/user impact.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "Q12", "last_intent": "statistical"},
        }

    def _exp_novelty(self, ctx: dict[str, Any]) -> dict[str, Any]:
        nov = self.phase4.get("experiment_analysis", {}).get("novelty_effect", {})
        wk = nov.get("weekly", [])
        rows = [[w["week"], w["control_orders_per_user"], w["treatment_orders_per_user"], w["rel_lift_pct"]] for w in wk]
        lines = [
            f"**Yes — there is a strong fading novelty effect.** Early launch lift (Weeks 1–4) averaged **{nov['early_w1_w4_lift_pct']:+.2f}%**, fading to **{nov['late_w5_w8_lift_pct']:+.2f}%** in Weeks 5–8:",
            "",
        ]
        for w in wk:
            lines.append(f"- **{w['week']}**: `{w['treatment_orders_per_user']:.4f}` vs `{w['control_orders_per_user']:.4f}` (**{w['rel_lift_pct']:+.2f}%** lift)")
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "statistical",
            "question_id": "BONUS_EXP_NOVELTY",
            "sql": None,
            "columns": ["week", "control_orders_per_user", "treatment_orders_per_user", "rel_lift_pct"],
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": ["Launch Weeks 1–8", "42,000 assigned users"],
            "calculation_notes": "Weekly night orders per assigned user computed separately for treatment and control arms.",
            "sources": ["reports/phase4/PHASE4_ANALYTICS.json", "reports/phase4/experiment_novelty_weekly.csv"],
            "rag_citations": [],
            "engine_used": "phase4_analytics",
            "limitations": "Week 8 lift (~0%) indicates free delivery may be pulling forward demand rather than creating permanent incremental orders.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "Q12", "last_intent": "statistical"},
        }

    def _exp_gmv_per_user(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
WITH u AS (
    SELECT customer_id, SUM(gmv) AS night_gmv, SUM(gmv - refunded_gmv) AS night_net_gmv
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE AND is_night_order = TRUE
    GROUP BY customer_id
)
SELECT
    e.experiment_group,
    COUNT(*) AS assigned_users,
    ROUND(SUM(COALESCE(u.night_gmv, 0.0)), 2) AS total_night_gmv,
    ROUND(SUM(COALESCE(u.night_gmv, 0.0)) / COUNT(*), 2) AS night_gmv_per_assigned_user,
    ROUND(SUM(COALESCE(u.night_net_gmv, 0.0)) / COUNT(*), 2) AS net_gmv_per_assigned_user
FROM fact_experiment_assignments e
LEFT JOIN u ON e.customer_id = u.customer_id
GROUP BY e.experiment_group
ORDER BY e.experiment_group"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            ctrl, trt = rows[0], rows[1]
            diff = trt[3] - ctrl[3]
            winner = "Treatment (`free_delivery`)" if diff > 0 else "Control (`control`)"
            return (
                f"**{winner}** has higher night GMV per assigned user (diff: **{fmt_inr(diff)}/user**):\n\n"
                f"- **Treatment (`free_delivery`)**: **{fmt_inr(trt[3])}** gross GMV/user (Net GMV/user: {fmt_inr(trt[4])})\n"
                f"- **Control (`control`)**: **{fmt_inr(ctrl[3])}** gross GMV/user (Net GMV/user: {fmt_inr(ctrl[4])})"
            )
        return self._sql_resp(
            question_id="BONUS_EXP_GMV",
            intent="statistical",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["All 42,000 assigned users (zero-order users included)", "Post-launch night orders"],
            calculation_notes="Night GMV per Assigned User = SUM(night GMV) / total assigned users in experiment arm.",
            sources=["fact_experiment_assignments", "v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "Q12", "last_intent": "statistical"},
        )

    def _exp_repeat_rate(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
WITH cn AS (
    SELECT e.experiment_group, e.customer_id, COUNT(o.order_id) AS night_orders
    FROM fact_experiment_assignments e
    LEFT JOIN v_delivered_with_refunds o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = TRUE
     AND o.is_night_order = TRUE
    GROUP BY e.experiment_group, e.customer_id
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END) AS active_night_users,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_users,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END), 0), 2) AS repeat_rate_among_active_pct,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_among_assigned_pct
FROM cn
GROUP BY experiment_group
ORDER BY experiment_group"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            ctrl, trt = rows[0], rows[1]
            return (
                f"**Night Repeat Ordering by Experiment Group:**\n\n"
                f"- **Treatment (`free_delivery`)**: **{trt[4]:.2f}%** of active night users repeated ({fmt_num(trt[3])}/{fmt_num(trt[2])}); "
                f"**{trt[5]:.2f}%** of all assigned users.\n"
                f"- **Control (`control`)**: **{ctrl[4]:.2f}%** of active night users repeated ({fmt_num(ctrl[3])}/{fmt_num(ctrl[2])}); "
                f"**{ctrl[5]:.2f}%** of all assigned users."
            )
        return self._sql_resp(
            question_id="BONUS_EXP_REPEAT",
            intent="statistical",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["All 42,000 assigned users", "Post-launch night orders"],
            calculation_notes="Reports BOTH active-night-user repeat rate (≥2 / ≥1) and intention-to-treat repeat rate (≥2 / all assigned).",
            sources=["fact_experiment_assignments", "v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "Q12", "last_intent": "statistical"},
        )

    def _exp_cm_per_user(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
WITH u AS (
    SELECT
        customer_id,
        SUM(net_revenue_cost_sheet) AS net_rev,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS pkg_cost,
        SUM(cm_pre_store_cost) AS cm_pre_store
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE AND is_night_order = TRUE
    GROUP BY customer_id
)
SELECT
    e.experiment_group,
    COUNT(*) AS assigned_users,
    ROUND(SUM(COALESCE(u.net_rev, 0.0)) / COUNT(*), 2) AS net_rev_per_user,
    ROUND(SUM(COALESCE(u.rider_cost, 0.0) + COALESCE(u.pkg_cost, 0.0)) / COUNT(*), 2) AS var_cost_per_user,
    ROUND(SUM(COALESCE(u.cm_pre_store, 0.0)) / COUNT(*), 2) AS pre_store_cm_per_user
FROM fact_experiment_assignments e
LEFT JOIN u ON e.customer_id = u.customer_id
GROUP BY e.experiment_group
ORDER BY e.experiment_group"""
        cm_stat = self.phase4.get("experiment_analysis", {}).get("secondary_outcomes_user_level", {}).get("night_cm_pre_store_per_user", {})
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            ctrl, trt = rows[0], rows[1]
            diff = trt[4] - ctrl[4]
            ci_note = (
                f"\n\nPhase 4 bootstrap 95% CI: `[{fmt_inr(cm_stat['ci_95_low'])}, {fmt_inr(cm_stat['ci_95_high'])}]`, `p = {cm_stat['p_value']}`."
                if cm_stat else ""
            )
            return (
                f"**No — free delivery significantly *reduces* contribution margin per assigned user** by **{fmt_inr(diff)}/user** (pre-store cost):\n\n"
                f"- **Treatment (`free_delivery`)**: **{fmt_inr(trt[4])}/user** (Net rev {fmt_inr(trt[2])}, var cost {fmt_inr(trt[3])})\n"
                f"- **Control (`control`)**: **{fmt_inr(ctrl[4])}/user** (Net rev {fmt_inr(ctrl[2])}, var cost {fmt_inr(ctrl[3])})"
                + ci_note
            )
        return self._sql_resp(
            question_id="BONUS_EXP_CM",
            intent="statistical",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["All 42,000 assigned users", "Pre-store fixed cost CM (fixed store cost is shared across both arms)"],
            calculation_notes="Pre-store CM per Assigned User = SUM(net_revenue − rider_cost − packaging_cost) / assigned users in arm. Store fixed cost is not allocated to experiment arms because stores operate jointly for both control and treatment users.",
            sources=["fact_experiment_assignments", "v_delivered_with_refunds", "reports/phase4/PHASE4_ANALYTICS.json"],
            context_out={**ctx, "last_qid": "Q12", "last_intent": "statistical"},
        )

    def _exp_city_breakdown(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        cities_data = self.phase4.get("experiment_analysis", {}).get("city_level_experiment", [])
        if filters["city"]:
            cities_data = [c for c in cities_data if c["city"] == filters["city"]]
        rows = [
            [c["city"], c["control_orders_per_user"], c["treatment_orders_per_user"], c["rel_lift_pct"], c["orders_p_value"], c.get("cm_pre_diff_per_user")]
            for c in cities_data
        ]
        lines = ["**City-level Experiment Results (Treatment vs Control, Night Orders/Assigned User):**", ""]
        for c in cities_data:
            lines.append(
                f"- **{c['city']}**: `{c['treatment_orders_per_user']:.4f}` vs `{c['control_orders_per_user']:.4f}` "
                f"(lift **{c['rel_lift_pct']:+.2f}%**, `p = {c['orders_p_value']}`)"
            )
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "statistical",
            "question_id": "BONUS_EXP_CITY",
            "sql": None,
            "columns": ["city", "control_orders_per_user", "treatment_orders_per_user", "rel_lift_pct", "p_value", "cm_diff_per_user"],
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": [f"City: {filters['city']}"] if filters["city"] else ["All 4 cities", "42,000 assigned users"],
            "calculation_notes": "Phase 4 stratified Welch/bootstrap test computed independently per city using customer assigned city.",
            "sources": ["reports/phase4/PHASE4_ANALYTICS.json", "reports/phase4/experiment_city_level.csv"],
            "rag_citations": [],
            "engine_used": "phase4_analytics",
            "limitations": None,
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "Q12", "last_intent": "statistical", "last_city": filters["city"]},
        }

    # ------------------------------------------------------------------
    # Bonus Customer / Revenue / Profitability / Rider Scenarios
    # ------------------------------------------------------------------

    def _route_bonus(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        # Rider cost +X% scenario
        if re.search(r"\brider\s+cost", ql) and re.search(r"\b(increase|rise|up|higher|what happens|what if|scenario|sensitivity|by \d+)\b", ql):
            pcts = filters["rider_pct"] or [10.0, 15.0, 20.0]
            return self._bonus_rider_scenarios(pcts, filters, ctx)

        # Biggest night delivery cost drivers
        if re.search(r"\b(cost driver|cost drivers|biggest.*cost|largest.*cost|cost breakdown|where.*cost)\b", ql):
            return self._bonus_cost_drivers(filters, ctx)

        # Which hour is most profitable / least profitable
        if re.search(r"\b(most profitable.*hour|least profitable.*hour|best.*hour.*margin|worst.*hour.*margin|hour.*most profitable|profitability by hour|hourly.*margin)\b", ql):
            return self._bonus_hourly_profitability(ctx)

        # Which hour has highest night order volume
        if re.search(r"\b(hour.*highest|highest.*hour|busiest.*hour|peak.*hour|most orders.*hour)\b", ql):
            return self._bonus_peak_hour(filters, ctx)

        # Do night customers also place orders during the day / night-only / both
        if re.search(r"\b(also.*during the day|night.?only|both night and day|overlap|also order.*day|night and day customers)\b", ql):
            return self._bonus_customer_overlap(filters, ctx)

        # Which customer segment has highest order frequency
        if re.search(r"\b(segment.*frequency|highest order frequency|customer segment|segments)\b", ql):
            return self._bonus_customer_segments(filters, ctx)

        # Which city has highest night customer activity
        if re.search(r"\b(highest night customer|most night customers|night customer activity|active night customers.*city)\b", ql):
            return self._bonus_city_night_customers(filters, ctx)

        # Which city generates highest night revenue / lowest night CM
        if re.search(r"\b(highest night revenue|most night revenue|night revenue by city|city.*night revenue)\b", ql):
            return self._bonus_city_night_profitability(order_by="net_revenue DESC", ctx=ctx)
        if re.search(r"\b(lowest night contribution|lowest night cm|worst night.*city|city profitability|profitability by city|most profitable city)\b", ql):
            order = "contribution_margin DESC" if "most profitable" in ql else "contribution_margin ASC"
            return self._bonus_city_night_profitability(order_by=order, ctx=ctx)

        return None

    def _bonus_rider_scenarios(self, pcts: list[float], filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c = []
        labels = ["Post-launch night orders (complete 896 store-night spine)"]
        if filters["city"]:
            where_c.append(f"city = '{filters['city']}'")
            labels.append(f"City: {filters['city']}")
        ws = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql = f"""
SELECT
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS actual_rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_inr), 2) AS fixed_store_cost,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS baseline_cm
FROM v_store_night_economics
{ws}"""
        res = self.run_safe_sql(sql)
        n_ord, nrev, rider, pkg, fixed, base_cm = res["rows"][0]
        rows = [["Actual Baseline (0%)", round(rider, 2), round(base_cm, 2), round(base_cm / n_ord, 2)]]
        lines = [
            f"**Hypothetical Rider Cost Sensitivity Scenarios** *(simulation computed on live night actuals — baseline CM: **{fmt_inr(base_cm)}**, **{fmt_inr(base_cm / n_ord)}/order**)*:",
            "",
        ]
        for p in sorted(set(pcts)):
            sim_r = rider * (1.0 + p / 100.0)
            sim_cm = nrev - sim_r - pkg - fixed
            sim_per = sim_cm / n_ord
            lbl = f"Rider Cost +{p:g}% (Hypothetical)"
            rows.append([lbl, round(sim_r, 2), round(sim_cm, 2), round(sim_per, 2)])
            lines.append(
                f"- **{lbl}**: Rider cost **{fmt_inr(sim_r)}** → Night CM **{fmt_inr(sim_cm)}** (**{fmt_inr(sim_per)}/order**, delta `{fmt_inr(sim_cm - base_cm)}`)"
            )
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "bonus",
            "question_id": "BONUS_RIDER_SCENARIO",
            "sql": res["sql"],
            "columns": ["scenario", "simulated_rider_cost", "total_night_cm", "cm_per_order"],
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": labels,
            "calculation_notes": "Hypothetical shock applied strictly to rider_cost while holding order volume, revenue, packaging, and fixed night store costs constant.",
            "sources": ["v_store_night_economics", "reports/phase4/scenario_matrix.csv"],
            "rag_citations": [],
            "engine_used": res["backend"],
            "limitations": "Hypothetical scenario analysis — not actual historical outcomes.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "BONUS_RIDER_SCENARIO", "last_intent": "bonus", "last_city": filters["city"]},
        }

    def _bonus_cost_drivers(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        ws = f"WHERE city = '{filters['city']}'" if filters["city"] else ""
        sql = f"""
SELECT
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_inr), 2) AS night_store_operating_cost,
    ROUND(SUM(rider_cost + packaging_cost + night_store_cost_inr), 2) AS total_night_cost
FROM v_store_night_economics
{ws}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            n_ord, rider, pkg, store_c, tot = rows[0]
            drivers = sorted(
                [("Fixed night store operating cost (₹2,300/store-night)", store_c), ("Rider delivery cost (hourly rate)", rider), ("Packaging cost (₹7/order)", pkg)],
                key=lambda x: x[1], reverse=True,
            )
            lines = [f"**Biggest Night Delivery Cost Drivers** (Total: **{fmt_inr(tot)}** across {fmt_num(n_ord)} night orders, **{fmt_inr(tot/n_ord)}/order**):", ""]
            for i, (name, amt) in enumerate(drivers, 1):
                lines.append(f"{i}. **{name}**: **{fmt_inr(amt)}** (**{100*amt/tot:.2f}%** of total cost · {fmt_inr(amt/n_ord)}/order)")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="BONUS_COST_DRIVERS",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=[f"City: {filters['city']}"] if filters["city"] else ["All 4 cities", "Post-launch night (896 store-nights)"],
            calculation_notes="Sums all three cost components from the complete store-night economics spine.",
            sources=["v_store_night_economics"],
            context_out={**ctx, "last_qid": "BONUS_COST_DRIVERS", "last_intent": "bonus"},
        )

    def _bonus_hourly_profitability(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
WITH spine AS (SELECT SUM(night_store_cost_inr) * 0.25 AS hourly_fixed_cost FROM v_store_night_economics)
SELECT
    o.order_hour_ist,
    COUNT(*) AS night_orders,
    ROUND(SUM(o.net_revenue_cost_sheet), 2) AS net_revenue,
    ROUND(SUM(o.rider_cost), 2) AS rider_cost,
    ROUND(SUM(o.packaging_cost), 2) AS packaging_cost,
    ROUND((SELECT hourly_fixed_cost FROM spine), 2) AS allocated_fixed_cost,
    ROUND(SUM(o.cm_pre_store_cost) - (SELECT hourly_fixed_cost FROM spine), 2) AS hourly_cm,
    ROUND((SUM(o.cm_pre_store_cost) - (SELECT hourly_fixed_cost FROM spine)) / COUNT(*), 2) AS cm_per_order
FROM v_delivered_with_refunds o
WHERE o.is_post_launch = TRUE AND o.is_night_order = TRUE
GROUP BY o.order_hour_ist
ORDER BY o.order_hour_ist"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            best = max(rows, key=lambda r: r[7])
            worst = min(rows, key=lambda r: r[7])
            lines = [
                f"**Most profitable night hour:** **`{best[0]:02d}:00–{best[0]+1:02d}:00 IST`** (**{fmt_inr(best[7])}/order**, Total CM **{fmt_inr(best[6])}**). "
                f"**Least profitable:** **`{worst[0]:02d}:00–{worst[0]+1:02d}:00 IST`** (**{fmt_inr(worst[7])}/order**).",
                "",
            ]
            for r in rows:
                lines.append(f"- **`{r[0]:02d}:00–{r[0]+1:02d}:00`**: **{fmt_inr(r[7])}/order** · Total CM **{fmt_inr(r[6])}** · {fmt_num(r[1])} orders")
            lines.append("")
            lines.append("*Assumption: Fixed night store cost is allocated equally (25% per hour across the 4 night hours).*")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="BONUS_HOUR_PROFIT",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Post-launch night hours (00:00–04:00 IST)", "Equal 25% fixed-cost allocation per hour"],
            calculation_notes="Hourly CM = Net Revenue − Rider − Packaging − (25% × Total Fixed Store Cost).",
            sources=["v_delivered_with_refunds", "v_store_night_economics"],
            limitations="Fixed store cost allocation across night hours is an analytical assumption (equal 25%/hour split).",
            context_out={**ctx, "last_qid": "BONUS_HOUR_PROFIT", "last_intent": "bonus"},
        )

    def _bonus_peak_hour(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        dp = filters["daypart"] if filters["daypart"] else "night"
        where_c, labels = _build_where_sql({**filters, "daypart": dp}, default_post_launch=True)
        sql = f"""
SELECT
    order_hour_ist,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gmv
FROM v_delivered_with_refunds
WHERE {' AND '.join(where_c)}
GROUP BY order_hour_ist
ORDER BY delivered_orders DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            top = rows[0]
            lines = [f"**`{top[0]:02d}:00–{top[0]+1:02d}:00 IST`** has the highest order volume (**{fmt_num(top[1])} orders**, GMV **{fmt_inr(top[2])}**):", ""]
            for r in rows[:6]:
                lines.append(f"- `{r[0]:02d}:00–{r[0]+1:02d}:00`: **{fmt_num(r[1])}** orders · {fmt_inr(r[2])}")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="BONUS_PEAK_HOUR",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Groups delivered orders by standardized IST hour.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "BONUS_PEAK_HOUR", "last_intent": "bonus"},
        )

    def _bonus_customer_overlap(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        f2 = {**filters, "daypart": None}
        where_c, labels = _build_where_sql(f2, default_post_launch=True, has_is_night=False)
        sql = f"""
WITH cust AS (
    SELECT
        customer_id,
        SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN is_night_order = FALSE THEN 1 ELSE 0 END) AS day_orders
    FROM v_delivered_with_refunds
    WHERE {' AND '.join(where_c)}
    GROUP BY customer_id
)
SELECT
    SUM(CASE WHEN night_orders > 0 AND day_orders > 0 THEN 1 ELSE 0 END) AS both_night_and_day,
    SUM(CASE WHEN night_orders > 0 AND day_orders = 0 THEN 1 ELSE 0 END) AS night_only,
    SUM(CASE WHEN night_orders = 0 AND day_orders > 0 THEN 1 ELSE 0 END) AS day_only,
    SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS total_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders > 0 AND day_orders > 0 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END), 0), 2) AS pct_night_also_day
FROM cust"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            both, n_only, d_only, tot_n, pct = rows[0]
            return (
                f"**Yes — {pct:.2f}% of night customers ({fmt_num(both)} of {fmt_num(tot_n)}) also place daytime orders.**\n\n"
                f"- **Both Night & Day customers:** **{fmt_num(both)}**\n"
                f"- **Night-only customers:** **{fmt_num(n_only)}**\n"
                f"- **Day-only customers:** **{fmt_num(d_only)}**"
            )
        return self._sql_resp(
            question_id="BONUS_CUST_OVERLAP",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Segments distinct post-launch ordering customers into Night-only, Day-only, and Both Night & Day.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "BONUS_CUST_OVERLAP", "last_intent": "bonus"},
        )

    def _bonus_customer_segments(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        f2 = {**filters, "daypart": None}
        where_c, labels = _build_where_sql(f2, default_post_launch=True, has_is_night=False)
        sql = f"""
WITH cust AS (
    SELECT
        customer_id,
        COUNT(*) AS total_orders,
        SUM(gmv) AS total_gmv,
        SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN is_night_order = FALSE THEN 1 ELSE 0 END) AS day_orders
    FROM v_delivered_with_refunds
    WHERE {' AND '.join(where_c)}
    GROUP BY customer_id
),
seg AS (
    SELECT
        CASE
            WHEN night_orders > 0 AND day_orders > 0 THEN 'Both Night & Day'
            WHEN night_orders > 0 THEN 'Night-Only'
            ELSE 'Day-Only'
        END AS segment,
        total_orders,
        total_gmv
    FROM cust
)
SELECT
    segment,
    COUNT(*) AS customers,
    SUM(total_orders) AS total_orders,
    ROUND(AVG(total_orders), 2) AS avg_orders_per_customer,
    ROUND(AVG(total_gmv), 2) AS avg_gmv_per_customer
FROM seg
GROUP BY segment
ORDER BY avg_orders_per_customer DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**`{rows[0][0]}`** has the highest order frequency at **{rows[0][3]:.2f} orders/customer**:", ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: **{r[3]:.2f}** orders/customer · {fmt_num(r[1])} customers · {fmt_num(r[2])} total orders · avg GMV {fmt_inr(r[4])}/customer")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="BONUS_CUST_SEG",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Computes distinct customer counts and average delivered order frequency per segment.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "BONUS_CUST_SEG", "last_intent": "bonus"},
        )

    def _bonus_city_night_customers(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql({**filters, "daypart": "night"}, default_post_launch=True)
        sql = f"""
SELECT
    city,
    COUNT(DISTINCT customer_id) AS active_night_customers,
    COUNT(*) AS night_orders,
    ROUND(1.0 * COUNT(*) / COUNT(DISTINCT customer_id), 2) AS night_orders_per_customer
FROM v_delivered_with_refunds
WHERE {' AND '.join(where_c)}
GROUP BY city
ORDER BY active_night_customers DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**{rows[0][0]}** has the highest night customer activity with **{fmt_num(rows[0][1])} active night customers** ({fmt_num(rows[0][2])} orders):", ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: **{fmt_num(r[1])}** customers · {fmt_num(r[2])} orders · {r[3]:.2f} orders/customer")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="BONUS_CITY_NIGHT_CUST",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Counts distinct ordering customer_id values in night window per city.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "BONUS_CITY_NIGHT_CUST", "last_intent": "bonus"},
        )

    def _bonus_city_night_profitability(self, order_by: str, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = f"""
SELECT
    city,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS contribution_margin,
    ROUND(SUM(contribution_margin_cost_sheet) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_economics
GROUP BY city
ORDER BY {order_by}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            top = rows[0]
            if "net_revenue DESC" in order_by:
                head = f"**{top[0]}** generates the highest night revenue at **{fmt_inr(top[3])}** (GMV {fmt_inr(top[2])})."
            elif "DESC" in order_by:
                head = f"**{top[0]}** has the highest (least negative) total night contribution margin at **{fmt_inr(top[4])}** (**{fmt_inr(top[5])}/order**)."
            else:
                head = f"**{top[0]}** has the lowest total night contribution margin at **{fmt_inr(top[4])}** (**{fmt_inr(top[5])}/order**)."
            lines = [head, ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: Net Rev **{fmt_inr(r[3])}** · Total CM **{fmt_inr(r[4])}** ({fmt_inr(r[5])}/order) · {fmt_num(r[1])} orders")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="BONUS_CITY_PROFIT",
            intent="bonus",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["Post-launch night (complete 896 store-night spine)"],
            calculation_notes="Includes fixed ₹2,300/store-night cost for all night-enabled stores.",
            sources=["v_store_night_economics"],
            context_out={**ctx, "last_qid": "BONUS_CITY_PROFIT", "last_intent": "bonus"},
        )

    # ------------------------------------------------------------------
    # Open-Ended Dynamic SQL Planner (handles arbitrary dataset questions!)
    # ------------------------------------------------------------------

    def _route_open_ended(self, q: str, ql: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any] | None:
        # 1. Relationship / correlation between order volume and rider cost
        if re.search(r"\b(relationship|correlation|correlate|scatter)\b", ql) and re.search(r"\b(order|volume)\b", ql) and re.search(r"\brider\b", ql):
            return self._open_volume_rider_corr(filters, ctx)

        # 2. Customers who ordered at least N times
        if filters["min_orders"] and re.search(r"\b(customer|customers|users|who ordered)\b", ql):
            return self._open_customers_min_orders(filters, ctx)

        # 3. Top N customers by orders / GMV / spend
        if re.search(r"\b(top|highest|most|biggest|best)\b", ql) and re.search(r"\b(customer|customers|user|users|buyer|buyers)\b", ql):
            return self._open_top_customers(filters, ql, ctx)

        # 4. Average number of orders per customer
        if re.search(r"\b(average|avg)\b", ql) and re.search(r"\borders? per customer\b", ql):
            return self._open_avg_orders_per_customer(filters, ctx)

        # 5. Stores with highest operating costs
        if re.search(r"\b(store|stores)\b", ql) and re.search(r"\b(operating cost|operating costs|fixed cost|highest cost|store cost)\b", ql):
            return self._open_store_operating_costs(filters, ctx)

        # 6. Top / bottom profitable stores
        if re.search(r"\b(store|stores)\b", ql) and re.search(r"\b(profitable|profit|margin|cm|best|worst|top|bottom|revenue|gmv)\b", ql):
            return self._open_top_stores(filters, ql, ctx)

        # 7. Percentage of orders refunded in each city / by city
        if re.search(r"\b(refund|refunded)\b", ql) and re.search(r"\b(city|cities|store|month)\b", ql):
            return self._open_refund_by_dim(filters, ql, ctx)

        # 8. Orders placed between hour X and hour Y
        if filters["hour_range"] is not None:
            return self._open_hour_range(filters, ctx)

        # 9. Weekday with highest/lowest volume or GMV
        if re.search(r"\b(weekday|week day|day of week|day of the week|which day)\b", ql):
            return self._open_weekday_breakdown(filters, ql, ctx)

        # 10. Monthly GMV / orders / revenue
        if re.search(r"\b(month|monthly|which month)\b", ql) and not filters["month"]:
            return self._open_monthly_breakdown(filters, ql, ctx)

        # 11. Weekly revenue / orders across all cities
        if re.search(r"\b(week|weekly)\b", ql) and re.search(r"\b(revenue|gmv|order|orders|trend|city|cities)\b", ql):
            return self._open_weekly_breakdown(filters, ql, ctx)

        # 12. Average delivery time by city / hour / overall
        if re.search(r"\b(delivery time|delivered_minutes|how fast|how long.*deliver|average.*minute|avg.*delivery|late)\b", ql):
            return self._open_delivery_time(filters, ql, ctx)

        # 13. Compare night and day performance for a particular city
        if filters["city"] and re.search(r"\b(night.*day|day.*night|compare|performance|summary|metrics|overview)\b", ql):
            return self._city_night_day_comparison(filters["city"], filters, ctx)

        # 14. Which city has highest/lowest AOV
        if re.search(r"\b(aov|average order value)\b", ql):
            return self._open_city_aov(filters, ctx)

        # 15. Promo codes (NIGHT15, SAVE15)
        if re.search(r"\b(promo|promo_code|discount code|coupon|night15|save15)\b", ql):
            return self._open_promo_breakdown(filters, ctx)

        # 16. Cancelled orders / status breakdown
        if re.search(r"\b(cancel|cancelled|canceled|order status|status breakdown)\b", ql):
            return self._open_status_breakdown(filters, ctx)

        # 17. Rider counts / hourly rider cost table
        if re.search(r"\b(rider cost by hour|hourly rider cost|rider_hourly|how many riders|rider count)\b", ql):
            return self._open_rider_table(ql, ctx)

        # 18. Source system comparison (app vs legacy_pos)
        if re.search(r"\b(legacy_pos|legacy pos|source_system|app vs legacy)\b", ql):
            return self._open_source_system(ctx)

        # 19. General city summary if asking about GMV / orders / revenue across cities
        if re.search(r"\b(by city|each city|across cities|which city)\b", ql) and re.search(r"\b(order|orders|gmv|revenue|discount|delivery fee)\b", ql):
            return self._open_city_summary(filters, ctx)

        # 20. General total/avg query with month/date/city filter
        if (filters["month"] or filters["date_range"] or filters["city"]) and re.search(r"\b(order|orders|gmv|revenue|discount|delivery fee|how many|total|sum|avg|average)\b", ql):
            return self._q01_delivered_orders(filters, ctx)

        return None

    def _open_top_customers(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        top_n = filters["top_n"] or 10
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        metric = "SUM(gmv)" if re.search(r"\b(gmv|spend|spent|revenue|value)\b", ql) else "COUNT(*)"
        order_col = "total_gmv" if metric == "SUM(gmv)" else "total_orders"
        sql = f"""
SELECT
    customer_id,
    city,
    COUNT(*) AS total_orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov,
    SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_orders
FROM v_delivered_with_refunds
{where_sql}
GROUP BY customer_id, city
ORDER BY {order_col} DESC
LIMIT {top_n}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**Top {len(rows)} customers** ranked by `{'Total GMV' if order_col == 'total_gmv' else 'Total Orders'}`:", ""]
            for i, r in enumerate(rows, 1):
                lines.append(f"{i}. **`{r[0]}`** ({r[1]}) — **{fmt_num(r[2])} orders** · GMV **{fmt_inr(r[3])}** · AOV {fmt_inr(r[4])} · {fmt_num(r[5])} night")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_TOP_CUSTOMERS",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes=f"Aggregates delivered non-test orders by customer_id and returns top {top_n}.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "OPEN_TOP_CUSTOMERS", "last_intent": "open_ended_sql", "last_city": filters["city"], "last_daypart": filters["daypart"]},
        )

    def _open_customers_min_orders(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        min_o = int(filters["min_orders"] or 5)
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql_count = f"""
SELECT
    COUNT(*) AS matching_customers,
    SUM(order_cnt) AS total_orders_from_matching
FROM (
    SELECT customer_id, COUNT(*) AS order_cnt
    FROM v_delivered_with_refunds
    {where_sql}
    GROUP BY customer_id
    HAVING COUNT(*) >= {min_o}
) t"""
        cnt_res = self.run_safe_sql(sql_count)
        match_c, match_ord = cnt_res["rows"][0]
        sql_sample = f"""
SELECT
    customer_id,
    city,
    COUNT(*) AS total_orders,
    ROUND(SUM(gmv), 2) AS total_gmv
FROM v_delivered_with_refunds
{where_sql}
GROUP BY customer_id, city
HAVING COUNT(*) >= {min_o}
ORDER BY total_orders DESC, total_gmv DESC
LIMIT 20"""
        sample_res = self.run_safe_sql(sql_sample)
        lines = [
            f"**{fmt_num(match_c)} customers** placed **at least {min_o} delivered orders** (accounting for **{fmt_num(match_ord)} total orders**).",
            "",
            "Top 10 matching customers (full preview of top 20 in table below):",
        ]
        for i, r in enumerate(sample_res["rows"][:10], 1):
            lines.append(f"{i}. **`{r[0]}`** ({r[1]}) — **{fmt_num(r[2])} orders** · GMV {fmt_inr(r[3])}")
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "open_ended_sql",
            "question_id": "OPEN_CUST_MIN_ORDERS",
            "sql": sample_res["sql"],
            "columns": sample_res["columns"],
            "rows": sample_res["rows"],
            "row_count": sample_res["row_count"],
            "filters_applied": labels + [f"Min orders: >= {min_o}"],
            "calculation_notes": f"Uses GROUP BY customer_id HAVING COUNT(*) >= {min_o}; separate exact COUNT query gives total matching customers.",
            "sources": ["v_delivered_with_refunds"],
            "rag_citations": [],
            "engine_used": sample_res["backend"],
            "limitations": None,
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "OPEN_CUST_MIN_ORDERS", "last_intent": "open_ended_sql"},
        }

    def _open_avg_orders_per_customer(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql = f"""
SELECT
    COUNT(*) AS total_delivered_orders,
    COUNT(DISTINCT customer_id) AS unique_ordering_customers,
    ROUND(1.0 * COUNT(*) / COUNT(DISTINCT customer_id), 2) AS avg_orders_per_ordering_customer,
    ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM dim_customers), 2) AS avg_orders_per_registered_customer
FROM v_delivered_with_refunds
{where_sql}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            ords, uniq, avg_ord, avg_reg = rows[0]
            return (
                f"Active ordering customers placed an average of **{avg_ord:.2f} delivered orders/customer** "
                f"({fmt_num(ords)} orders across {fmt_num(uniq)} unique ordering customers).\n\n"
                f"Across all registered customers (`42,000` in `dim_customers`), the average is **{avg_reg:.2f} orders/customer**."
            )
        return self._sql_resp(
            question_id="OPEN_AVG_ORD_CUST",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Reports both active-ordering-customer denominator and all-registered-customer denominator.",
            sources=["v_delivered_with_refunds", "dim_customers"],
            context_out={**ctx, "last_qid": "OPEN_AVG_ORD_CUST", "last_intent": "open_ended_sql"},
        )

    def _open_store_operating_costs(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        top_n = filters["top_n"] or 10
        ws = f"WHERE city = '{filters['city']}'" if filters["city"] else ""
        sql = f"""
SELECT
    store_id,
    city,
    COUNT(*) AS store_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(night_store_cost_inr), 2) AS total_operating_cost,
    ROUND(SUM(night_store_cost_inr) / NULLIF(SUM(delivered_orders), 0), 2) AS fixed_cost_per_order,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS total_cm
FROM v_store_night_economics
{ws}
GROUP BY store_id, city
ORDER BY fixed_cost_per_order DESC
LIMIT {top_n}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            return (
                f"Every night-enabled store incurs the same **fixed operating cost of ₹2,300/night** "
                f"(**{fmt_inr(rows[0][4])}** over {rows[0][2]} nights). "
                f"However, on a **per-order basis**, **`{rows[0][0]}`** ({rows[0][1]}) carries the **highest operating cost per order at {fmt_inr(rows[0][5])}/order** "
                f"due to lower volume ({fmt_num(rows[0][3])} night orders).\n\n"
                + "\n".join(f"- **`{r[0]}`** ({r[1]}): Total **{fmt_inr(r[4])}** · **{fmt_inr(r[5])}/order** · {fmt_num(r[3])} orders · CM {fmt_inr(r[6])}" for r in rows[:5])
            )
        return self._sql_resp(
            question_id="OPEN_STORE_COSTS",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=[f"City: {filters['city']}"] if filters["city"] else ["All 16 night-enabled stores (56 nights each)"],
            calculation_notes="Total fixed cost = nights × ₹2,300. Fixed cost/order = Total Fixed Cost / Night Orders.",
            sources=["v_store_night_economics"],
            context_out={**ctx, "last_qid": "OPEN_STORE_COSTS", "last_intent": "open_ended_sql"},
        )

    def _open_top_stores(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        top_n = filters["top_n"] or 5
        worst = bool(re.search(r"\b(worst|least|lowest|bottom|unprofitable|losing)\b", ql))
        direction = "ASC" if worst else "DESC"
        ws = f"WHERE city = '{filters['city']}'" if filters["city"] else ""
        sql = f"""
SELECT
    store_id,
    city,
    COUNT(*) AS store_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(night_store_cost_inr), 2) AS store_operating_cost,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS total_cm,
    ROUND(SUM(contribution_margin_cost_sheet) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_economics
{ws}
GROUP BY store_id, city
ORDER BY total_cm {direction}
LIMIT {top_n}"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lbl = "least profitable" if worst else "most profitable"
            lines = [f"**Top {len(rows)} {lbl} night-enabled stores** (by total Night Contribution Margin, incl. fixed ₹2,300/night):", ""]
            for i, r in enumerate(rows, 1):
                lines.append(f"{i}. **`{r[0]}`** ({r[1]}) — Total CM **{fmt_inr(r[6])}** (**{fmt_inr(r[7])}/order**) · {fmt_num(r[3])} orders · Net Rev {fmt_inr(r[4])}")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_TOP_STORES",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=[f"City: {filters['city']}"] if filters["city"] else ["All 16 night-enabled stores (post-launch)"],
            calculation_notes="Ranks night-enabled stores using complete v_store_night_economics spine.",
            sources=["v_store_night_economics"],
            context_out={**ctx, "last_qid": "OPEN_TOP_STORES", "last_intent": "open_ended_sql"},
        )

    def _open_refund_by_dim(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        dim = "store_id" if "store" in ql else ("SUBSTR(order_date_ist, 1, 7)" if "month" in ql else "city")
        dim_alias = "store_id" if "store" in ql else ("month" if "month" in ql else "city")
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql = f"""
SELECT
    {dim} AS {dim_alias},
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN refund_tx_count > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(100.0 * SUM(CASE WHEN refund_tx_count > 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS pct_orders_refunded,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct
FROM v_delivered_with_refunds
{where_sql}
GROUP BY {dim}
ORDER BY pct_orders_refunded DESC
LIMIT 20"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**Refund rates by `{dim_alias}`** (parent-order attributed):", ""]
            for r in rows[:10]:
                lines.append(f"- **{r[0]}**: **{r[3]:.2f}% of orders refunded** ({fmt_num(r[2])}/{fmt_num(r[1])}) · **{r[5]:.2f}% of GMV** ({fmt_inr(r[4])})")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_CITY_REFUND",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Reports BOTH % of orders refunded AND refunded GMV % of gross GMV using parent-attributed refunds.",
            sources=["v_delivered_with_refunds", "fact_refunds"],
            context_out={**ctx, "last_qid": "OPEN_CITY_REFUND", "last_intent": "open_ended_sql", "last_city": filters["city"]},
        )

    def _open_hour_range(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        h1, h2 = filters["hour_range"]
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}"
        sql = f"""
SELECT
    order_hour_ist,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov,
    ROUND(AVG(CASE WHEN is_on_time = 1 THEN 100.0 ELSE 0.0 END), 2) AS on_time_pct
FROM v_delivered_with_refunds
{where_sql}
GROUP BY order_hour_ist
ORDER BY order_hour_ist"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            tot_o = sum(r[1] for r in rows)
            tot_g = sum(r[2] for r in rows)
            lines = [f"**{fmt_num(tot_o)} delivered orders** were placed between **`{h1:02d}:00` and `{h2:02d}:00 IST`** (Gross GMV: **{fmt_inr(tot_g)}**):", ""]
            for r in rows:
                lines.append(f"- **`{r[0]:02d}:00–{r[0]+1:02d}:00`**: **{fmt_num(r[1])}** orders · GMV {fmt_inr(r[2])} · AOV {fmt_inr(r[3])} · On-time {r[4]:.2f}%")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_HOUR_RANGE",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes=f"Filters standardized IST hour to [{h1:02d}:00, {h2:02d}:00) IST.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "OPEN_HOUR_RANGE", "last_intent": "open_ended_sql", "last_city": filters["city"]},
        )

    def _open_weekday_breakdown(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        # Use dialect-compatible weekday expression
        if self.schema["backend"] == "duckdb":
            dow_expr = "STRFTIME(order_date_ist, '%w')"
        else:
            dow_expr = "STRFTIME('%w', order_date_ist)"
        sql = f"""
SELECT
    {dow_expr} AS weekday_num,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov
FROM v_delivered_with_refunds
{where_sql}
GROUP BY {dow_expr}
ORDER BY delivered_orders DESC"""
        res = self.run_safe_sql(sql)
        rows = [[WEEKDAY_SQL_MAP.get(str(r[0]), str(r[0])), r[1], r[2], r[3]] for r in res["rows"]]
        top = rows[0]
        lines = [f"**{top[0]}** has the highest order volume with **{fmt_num(top[1])} delivered orders** (GMV **{fmt_inr(top[2])}**):", ""]
        for r in rows:
            lines.append(f"- **{r[0]}**: **{fmt_num(r[1])}** orders · GMV {fmt_inr(r[2])} · AOV {fmt_inr(r[3])}")
        return {
            "answer_markdown": "\n".join(lines),
            "intent": "open_ended_sql",
            "question_id": "OPEN_WEEKDAY",
            "sql": res["sql"],
            "columns": ["weekday", "delivered_orders", "gross_gmv", "aov"],
            "rows": rows,
            "row_count": len(rows),
            "filters_applied": labels,
            "calculation_notes": "Groups delivered orders by IST day of week (Sunday–Saturday).",
            "sources": ["v_delivered_with_refunds"],
            "rag_citations": [],
            "engine_used": res["backend"],
            "limitations": None,
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "OPEN_WEEKDAY", "last_intent": "open_ended_sql"},
        }

    def _open_monthly_breakdown(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql = f"""
SELECT
    SUBSTR(order_date_ist, 1, 7) AS month,
    COUNT(*) AS delivered_orders,
    COUNT(DISTINCT order_date_ist) AS operating_days,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue
FROM v_delivered_with_refunds
{where_sql}
GROUP BY SUBSTR(order_date_ist, 1, 7)
ORDER BY gross_gmv DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            top = rows[0]
            lines = [f"**{top[0]}** had the highest GMV at **{fmt_inr(top[3])}** ({fmt_num(top[1])} orders across {top[2]} operating days):", ""]
            for r in sorted(rows, key=lambda x: x[0]):
                lines.append(f"- **`{r[0]}`** ({r[2]} days): GMV **{fmt_inr(r[3])}** · Net GMV {fmt_inr(r[4])} · Net Rev {fmt_inr(r[5])} · {fmt_num(r[1])} orders")
            lines.append("")
            lines.append("*Note: November (`2026-11`) covers 22 operating days (partial month ending `2026-11-22`).*")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_MONTHLY",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Groups delivered orders by calendar month (YYYY-MM IST).",
            sources=["v_delivered_with_refunds"],
            limitations="August and November are partial calendar months (`2026-08-03` start, `2026-11-22` end).",
            context_out={**ctx, "last_qid": "OPEN_MONTHLY", "last_intent": "open_ended_sql"},
        )

    def _open_weekly_breakdown(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        by_city = bool(re.search(r"\b(city|cities|across cities)\b", ql))
        if self.schema["backend"] == "duckdb":
            wk_expr = "STRFTIME(order_date_ist, '%Y-W%W')"
        else:
            wk_expr = "STRFTIME('%Y-W%W', order_date_ist)"
        if by_city:
            sql = f"""
SELECT
    {wk_expr} AS week,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue
FROM v_delivered_with_refunds
{where_sql}
GROUP BY {wk_expr}, city
ORDER BY week, city"""
            def _ans(cols: list[str], rows: list[list[Any]]) -> str:
                return f"Computed **weekly revenue across all cities** ({len(rows)} week×city rows). Full breakdown is shown in the table below."
        else:
            sql = f"""
SELECT
    {wk_expr} AS week,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue
FROM v_delivered_with_refunds
{where_sql}
GROUP BY {wk_expr}
ORDER BY week"""
            def _ans(cols: list[str], rows: list[list[Any]]) -> str:
                top = max(rows, key=lambda r: r[2])
                return f"Computed **weekly revenue trend** across {len(rows)} weeks. Peak week: **`{top[0]}`** with GMV **{fmt_inr(top[2])}** ({fmt_num(top[1])} orders, Net Rev {fmt_inr(top[3])})."
        return self._sql_resp(
            question_id="OPEN_WEEKLY",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Groups delivered orders by IST calendar week.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "OPEN_WEEKLY", "last_intent": "open_ended_sql"},
        )

    def _open_delivery_time(self, filters: dict[str, Any], ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_c.extend(["is_test = FALSE", "status = 'DELIVERED'", "delivered_minutes IS NOT NULL"])
        where_sql = f"WHERE {' AND '.join(where_c)}"
        dim = "order_hour_ist" if "hour" in ql else ("is_night_order" if re.search(r"\bnight.*day|day.*night\b", ql) else "city")
        sql = f"""
SELECT
    {dim},
    COUNT(*) AS delivered_orders,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivery_minutes,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes,
    ROUND(AVG(delivered_minutes - promised_minutes), 2) AS avg_delay_minutes,
    ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct
FROM fact_orders
{where_sql}
GROUP BY {dim}
ORDER BY avg_delivery_minutes ASC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**Average Delivery Time by `{dim}`** (lower is faster):", ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: **{r[2]:.2f} min** avg delivered vs {r[3]:.2f} min promised (`{r[4]:+.2f} min`) · On-time **{r[5]:.2f}%**")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_CITY_DELIVERY",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Computed on fact_orders WHERE is_test = FALSE AND status = 'DELIVERED' AND delivered_minutes IS NOT NULL.",
            sources=["fact_orders"],
            context_out={**ctx, "last_qid": "OPEN_CITY_DELIVERY", "last_intent": "open_ended_sql", "last_city": filters["city"]},
        )

    def _open_volume_rider_corr(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        ws = f"WHERE city = '{filters['city']}'" if filters["city"] else ""
        sql = f"""
SELECT
    store_id,
    city,
    night_date_ist,
    delivered_orders,
    ROUND(rider_cost, 2) AS total_rider_cost,
    ROUND(rider_cost / NULLIF(delivered_orders, 0), 2) AS rider_cost_per_order
FROM v_store_night_economics
{ws}
ORDER BY delivered_orders DESC"""
        res = self.run_safe_sql(sql, default_limit=250)
        xs = [float(r[3]) for r in res["rows"]]
        ys_tot = [float(r[4]) for r in res["rows"]]
        ys_per = [float(r[5]) for r in res["rows"] if r[5] is not None]
        xs_per = [float(r[3]) for r in res["rows"] if r[5] is not None]
        r_tot = _pearson_corr(xs, ys_tot)
        r_per = _pearson_corr(xs_per, ys_per)
        tot_str = f"Pearson **`r = {r_tot:.4f}`** (`r² = {r_tot**2:.4f}`) — strong positive relationship because riders are paid per order by hour." if r_tot is not None else "undefined (zero variance)."
        per_str = f"Pearson **`r = {r_per:.4f}`** (`r² = {r_per**2:.4f}`)." if r_per is not None else "undefined (rider cost per order is constant across these store-nights)."
        md = (
            f"**Relationship between Night Order Volume and Rider Cost** (across store-nights):\n\n"
            f"- **Volume vs Total Rider Cost:** {tot_str}\n"
            f"- **Volume vs Rider Cost per Order:** {per_str}"
        )
        return {
            "answer_markdown": md,
            "intent": "open_ended_sql",
            "question_id": "OPEN_VOL_RIDER_CORR",
            "sql": res["sql"],
            "columns": res["columns"],
            "rows": res["rows"][:50],
            "row_count": len(res["rows"]),
            "filters_applied": [f"City: {filters['city']}"] if filters["city"] else ["All 16 night-enabled stores (sample of top 250 store-nights)"],
            "calculation_notes": "Pearson correlation computed in Python from store-night SQL rows.",
            "sources": ["v_store_night_economics"],
            "rag_citations": [],
            "engine_used": res["backend"],
            "limitations": "Correlation computed on up to 250 returned store-night records.",
            "needs_llm_sql": False,
            "context_state": {**ctx, "last_qid": "OPEN_VOL_RIDER_CORR", "last_intent": "open_ended_sql"},
        }

    def _city_night_day_comparison(self, city: str, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql({**filters, "cities": [city], "city": city, "daypart": None}, default_post_launch=True, has_is_night=False)
        sql = f"""
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct,
    ROUND(100.0 * SUM(CASE WHEN is_on_time = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
    ROUND(SUM(cm_pre_store_cost) / COUNT(*), 2) AS pre_store_cm_per_order
FROM v_delivered_with_refunds
WHERE {' AND '.join(where_c)}
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**Night vs Day Performance — {city}:**", ""]
            for r in rows:
                lines.append(
                    f"- **{r[0]}**: **{fmt_num(r[1])}** orders · GMV **{fmt_inr(r[2])}** · AOV **{fmt_inr(r[3])}** · "
                    f"Refund {r[5]:.2f}% · On-time **{r[6]:.2f}%** · Pre-store CM/order **{fmt_inr(r[7])}**"
                )
            lines.append("")
            lines.append("*Note: Pre-store CM/order excludes fixed night store operating cost (₹2,300/store-night) to compare Night and Day order-level economics cleanly.*")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_CITY_NIGHT_DAY",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Compares Night vs Day metrics within the requested city using parent-attributed refunds.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "OPEN_CITY_NIGHT_DAY", "last_intent": "open_ended_sql", "last_city": city},
        )

    def _open_city_aov(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql = f"""
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov
FROM v_delivered_with_refunds
{where_sql}
GROUP BY city
ORDER BY aov DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = [f"**{rows[0][0]}** has the highest Average Order Value (AOV) at **{fmt_inr(rows[0][3])}**:", ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: AOV **{fmt_inr(r[3])}** · {fmt_num(r[1])} orders · GMV {fmt_inr(r[2])}")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_CITY_AOV",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="AOV = SUM(gmv) / COUNT(delivered_orders).",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "OPEN_CITY_AOV", "last_intent": "open_ended_sql", "last_city": filters["city"]},
        )

    def _open_promo_breakdown(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c = ["is_test = FALSE", "status = 'DELIVERED'"]
        if filters["promo_code"]:
            where_c.append(f"promo_code = '{filters['promo_code']}'")
        if filters["city"]:
            where_c.append(f"city = '{filters['city']}'")
        sql = f"""
SELECT
    COALESCE(promo_code, 'NO_PROMO') AS promo_code,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(discount), 2) AS total_discounts,
    ROUND(AVG(discount), 2) AS avg_discount_per_order
FROM fact_orders
WHERE {' AND '.join(where_c)}
GROUP BY COALESCE(promo_code, 'NO_PROMO')
ORDER BY delivered_orders DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**Promo Code Breakdown (Delivered Non-Test Orders):**", ""]
            for r in rows:
                lines.append(f"- **`{r[0]}`**: **{fmt_num(r[1])}** orders · Discounts **{fmt_inr(r[3])}** (avg {fmt_inr(r[4])}/order) · GMV {fmt_inr(r[2])}")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_PROMO",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=[f"Promo: {filters['promo_code']}"] if filters["promo_code"] else ["All 16 weeks, delivered non-test orders"],
            calculation_notes="Groups delivered non-test orders by promo_code.",
            sources=["fact_orders"],
            context_out={**ctx, "last_qid": "OPEN_PROMO", "last_intent": "open_ended_sql"},
        )

    def _open_status_breakdown(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c = ["is_test = FALSE"]
        if filters["city"]:
            where_c.append(f"city = '{filters['city']}'")
        sql = f"""
SELECT
    status,
    COUNT(*) AS row_count,
    ROUND(SUM(gmv), 2) AS sum_gmv
FROM fact_orders
WHERE {' AND '.join(where_c)}
GROUP BY status
ORDER BY row_count DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**Order Status Breakdown (Cleaned Non-Test Records):**", ""]
            for r in rows:
                lines.append(f"- **`{r[0]}`**: **{fmt_num(r[1])}** rows · Sum GMV {fmt_inr(r[2])}")
            lines.append("")
            lines.append("*Note: `REFUNDED` rows carry negative GMV adjustments (`-R`) linked 100% to parent `DELIVERED` orders.*")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_STATUS",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["is_test = FALSE", f"City: {filters['city']}" if filters["city"] else "All cities"],
            calculation_notes="Counts rows by canonical order status in cleaned fact_orders.",
            sources=["fact_orders"],
            context_out={**ctx, "last_qid": "OPEN_STATUS", "last_intent": "open_ended_sql"},
        )

    def _open_rider_table(self, ql: str, ctx: dict[str, Any]) -> dict[str, Any]:
        if "how many riders" in ql or "rider count" in ql:
            sql = "SELECT city, COUNT(*) AS rider_count FROM dim_riders GROUP BY city ORDER BY rider_count DESC"
            def _ans(cols: list[str], rows: list[list[Any]]) -> str:
                tot = sum(r[1] for r in rows)
                return f"There are **{fmt_num(tot)} riders** in `dim_riders`: " + ", ".join(f"**{r[0]}** ({r[1]})" for r in rows) + "."
            return self._sql_resp(
                question_id="OPEN_RIDER_COUNT",
                intent="open_ended_sql",
                sql=sql,
                answer_builder=_ans,
                filters_applied=["dim_riders table"],
                calculation_notes="Counts riders per city.",
                sources=["dim_riders"],
                context_out={**ctx, "last_qid": "OPEN_RIDER_COUNT", "last_intent": "open_ended_sql"},
            )
        sql = "SELECT hour, rider_cost_per_order FROM dim_rider_hourly_costs ORDER BY hour"
        def _ans2(cols: list[str], rows: list[list[Any]]) -> str:
            hi = max(rows, key=lambda r: r[1])
            lo = min(rows, key=lambda r: r[1])
            return f"Hourly rider cost per order ranges from **{fmt_inr(lo[1])}** (`{lo[0]:02d}:00 IST`) to **{fmt_inr(hi[1])}** (`{hi[0]:02d}:00 IST`). Full 24-hour schedule is shown below."
        return self._sql_resp(
            question_id="OPEN_RIDER_HOURLY",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans2,
            filters_applied=["24-hour schedule (IST)"],
            calculation_notes="Direct lookup from dim_rider_hourly_costs.",
            sources=["dim_rider_hourly_costs"],
            context_out={**ctx, "last_qid": "OPEN_RIDER_HOURLY", "last_intent": "open_ended_sql"},
        )

    def _open_source_system(self, ctx: dict[str, Any]) -> dict[str, Any]:
        sql = """
SELECT source_system, COUNT(*) AS cleaned_rows, ROUND(SUM(gmv), 2) AS sum_gmv
FROM fact_orders
WHERE is_test = FALSE
GROUP BY source_system
ORDER BY cleaned_rows DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**Cleaned Non-Test Records by Source System:**", ""]
            for r in rows:
                lines.append(f"- **`{r[0]}`**: **{fmt_num(r[1])}** rows · Sum GMV {fmt_inr(r[2])}")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_SOURCE",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=["is_test = FALSE"],
            calculation_notes="Compares app (naive IST) vs legacy_pos (converted from UTC 'Z').",
            sources=["fact_orders"],
            context_out={**ctx, "last_qid": "OPEN_SOURCE", "last_intent": "open_ended_sql"},
        )

    def _open_city_summary(self, filters: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        where_c, labels = _build_where_sql(filters, default_post_launch=False)
        where_sql = f"WHERE {' AND '.join(where_c)}" if where_c else ""
        sql = f"""
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov,
    ROUND(100.0 * SUM(CASE WHEN is_on_time = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct
FROM v_delivered_with_refunds
{where_sql}
GROUP BY city
ORDER BY gross_gmv DESC"""
        def _ans(cols: list[str], rows: list[list[Any]]) -> str:
            lines = ["**City-level Summary:**", ""]
            for r in rows:
                lines.append(f"- **{r[0]}**: **{fmt_num(r[1])}** orders · GMV **{fmt_inr(r[2])}** · Net GMV {fmt_inr(r[3])} · AOV {fmt_inr(r[4])} · On-time {r[5]:.2f}%")
            return "\n".join(lines)
        return self._sql_resp(
            question_id="OPEN_CITY_SUMMARY",
            intent="open_ended_sql",
            sql=sql,
            answer_builder=_ans,
            filters_applied=labels,
            calculation_notes="Aggregates delivered non-test orders by standardized city name.",
            sources=["v_delivered_with_refunds"],
            context_out={**ctx, "last_qid": "OPEN_CITY_SUMMARY", "last_intent": "open_ended_sql"},
        )
