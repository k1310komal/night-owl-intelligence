"""Phase 4 City & Night-Hour Profitability Analysis module."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from src.unit_economics import compute_segment_economics, safe_div


def analyze_cities_and_hours(
    post_night_orders: list[dict[str, Any]],
    spine_rows: list[dict[str, Any]],
    refund_by_order: dict[str, float],
) -> dict[str, Any]:
    """Compute city-wise and night-hour-wise (00:00-03:59 IST) profitability & SLA metrics."""
    # Fixed store cost by city from complete store-night spine
    city_fixed: dict[str, float] = defaultdict(float)
    city_store_nights: Counter[str] = Counter()
    for sp in spine_rows:
        city_fixed[sp["city"]] += float(sp["night_store_cost"])
        city_store_nights[sp["city"]] += 1

    cities = sorted(city_fixed)
    city_rows = []
    for city in cities:
        ords = [o for o in post_night_orders if o["city"] == city]
        econ = compute_segment_economics(ords, fixed_store_cost=city_fixed[city], refund_by_order=refund_by_order)
        c_cust = Counter(o["customer_id"] for o in ords)
        rep = sum(1 for v in c_cust.values() if v >= 2)
        ot = sum(1 for o in ords if float(o["delivered_minutes"]) <= float(o["promised_minutes"]))
        avg_dm = safe_div(sum(float(o["delivered_minutes"]) for o in ords), len(ords))
        city_rows.append({
            "city": city,
            "store_nights": city_store_nights[city],
            "orders_per_store_night": round(safe_div(len(ords), city_store_nights[city]), 2),
            "active_night_customers": len(c_cust),
            "night_repeat_rate_pct": round(safe_div(rep, len(c_cust)) * 100.0, 2),
            "on_time_pct": round(safe_div(ot, len(ords)) * 100.0, 2),
            "avg_delivered_minutes": round(avg_dm, 2),
            **econ,
        })
    city_rows.sort(key=lambda r: r["contribution_margin"], reverse=True)

    # Hourly breakdown strictly across night window (0, 1, 2, 3 IST)
    # Fixed store cost (₹2,300/store-night) covers 4 equal hours -> allocate 1/4 per hour transparently
    total_fixed = sum(city_fixed.values())
    hourly_fixed_share = total_fixed / 4.0
    hour_rows = []
    for hr in (0, 1, 2, 3):
        ords = [o for o in post_night_orders if int(o["order_hour_ist"]) == hr]
        econ = compute_segment_economics(ords, fixed_store_cost=hourly_fixed_share, refund_by_order=refund_by_order)
        ot = sum(1 for o in ords if float(o["delivered_minutes"]) <= float(o["promised_minutes"]))
        avg_dm = safe_div(sum(float(o["delivered_minutes"]) for o in ords), len(ords))
        hour_rows.append({
            "hour_ist": hr,
            "label": f"{hr:02d}:00–{hr+1:02d}:00 IST",
            "on_time_pct": round(safe_div(ot, len(ords)) * 100.0, 2),
            "avg_delivered_minutes": round(avg_dm, 2),
            "fixed_cost_allocation_note": "Equal 25% share of ₹2,300/store-night across 4 night hours",
            **econ,
        })

    most_prof_city = city_rows[0]
    least_prof_city = min(city_rows, key=lambda r: r["cm_per_order"])
    most_prof_hour = max(hour_rows, key=lambda r: r["cm_per_order"])
    least_prof_hour = min(hour_rows, key=lambda r: r["cm_per_order"])

    return {
        "cities": city_rows,
        "night_hours": hour_rows,
        "highlights": {
            "most_profitable_city": most_prof_city["city"],
            "most_profitable_city_cm_per_order": most_prof_city["cm_per_order"],
            "least_profitable_city": least_prof_city["city"],
            "least_profitable_city_cm_per_order": least_prof_city["cm_per_order"],
            "cities_losing_money": [c["city"] for c in city_rows if c["contribution_margin"] < 0],
            "most_profitable_night_hour": most_prof_hour["label"],
            "most_profitable_night_hour_cm_per_order": most_prof_hour["cm_per_order"],
            "least_profitable_night_hour": least_prof_hour["label"],
            "least_profitable_night_hour_cm_per_order": least_prof_hour["cm_per_order"],
        },
    }
