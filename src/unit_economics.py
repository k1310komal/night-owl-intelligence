"""Phase 4 Unit Economics & Profitability module (Python stdlib core + DuckDB/CSV inputs).

Reuses verified Phase 3 rules:
- Net Revenue (cost sheet) = 0.22 * (GMV - discount) + delivery_fee
- Packaging = ₹7.00/order
- Rider cost joined by IST hour (00-03: ₹58, 04-05/22-23: ₹42, 06-21: ₹34)
- Night store operating cost = ₹2,300/night-enabled store/night (16 × 56 = 896 store-nights)
- Zero-order store-nights retained on the spine and never excluded from fixed costs.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any


def safe_div(num: float, den: float) -> float:
    return num / den if den else 0.0


def compute_segment_economics(
    orders: list[dict[str, Any]],
    fixed_store_cost: float = 0.0,
    refund_by_order: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute complete revenue, cost, and contribution margin breakdown for an order list."""
    refund_by_order = refund_by_order or {}
    n = len(orders)
    gmv = sum(float(o["gmv"]) for o in orders)
    discount = sum(float(o["discount"]) for o in orders)
    delivery_fee = sum(float(o["delivery_fee"]) for o in orders)
    refunded_gmv = sum(refund_by_order.get(o["order_id"], 0.0) for o in orders)
    net_rev = sum(float(o["net_revenue"]) for o in orders)
    rider_cost = sum(float(o["rider_cost"]) for o in orders)
    packaging_cost = sum(float(o["packaging_cost"]) for o in orders)
    gross_rev_before_disc = 0.22 * gmv + delivery_fee
    cm_pre_store = net_rev - rider_cost - packaging_cost
    cm_cost_sheet = cm_pre_store - fixed_store_cost
    # Refund margin sensitivity: deducts 22% platform goods margin on refunded GMV (no double-subtraction of goods cost)
    cm_refund_margin_adj = cm_cost_sheet - (0.22 * refunded_gmv)

    return {
        "delivered_orders": n,
        "gmv": round(gmv, 2),
        "discounts": round(discount, 2),
        "delivery_fees": round(delivery_fee, 2),
        "refunded_gmv": round(refunded_gmv, 2),
        "net_gmv_after_refunds": round(gmv - refunded_gmv, 2),
        "net_gmv_after_discounts_and_refunds": round(gmv - discount - refunded_gmv, 2),
        "gross_revenue_before_discount": round(gross_rev_before_disc, 2),
        "net_revenue_cost_sheet": round(net_rev, 2),
        "rider_cost": round(rider_cost, 2),
        "packaging_cost": round(packaging_cost, 2),
        "store_operating_cost": round(fixed_store_cost, 2),
        "cm_before_store_cost": round(cm_pre_store, 2),
        "contribution_margin": round(cm_cost_sheet, 2),
        "cm_refund_margin_adj": round(cm_refund_margin_adj, 2),
        "aov": round(safe_div(gmv, n), 2),
        "net_rev_per_order": round(safe_div(net_rev, n), 2),
        "rider_cost_per_order": round(safe_div(rider_cost, n), 2),
        "packaging_cost_per_order": round(safe_div(packaging_cost, n), 2),
        "store_cost_per_order": round(safe_div(fixed_store_cost, n), 2),
        "cm_per_order": round(safe_div(cm_cost_sheet, n), 2),
        "cm_per_order_refund_margin_adj": round(safe_div(cm_refund_margin_adj, n), 2),
        "refund_rate_pct": round(safe_div(refunded_gmv, gmv) * 100.0, 2),
    }


def compute_store_night_spine_metrics(
    spine_rows: list[dict[str, Any]],
    night_orders: list[dict[str, Any]],
    refund_by_order: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Attach night delivered orders onto the full store × night-date spine (zero-order safe)."""
    refund_by_order = refund_by_order or {}
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for o in night_orders:
        grouped[(o["store_id"], o["order_date_ist"])].append(o)

    records: list[dict[str, Any]] = []
    zero_nights = 0
    loss_nights = 0
    total_fixed = 0.0
    total_cm = 0.0
    for sp in spine_rows:
        key = (sp["store_id"], sp["night_date_ist"])
        cost = float(sp["night_store_cost"])
        ords = grouped.get(key, [])
        cnt = len(ords)
        nrev = sum(float(o["net_revenue"]) for o in ords)
        rcost = sum(float(o["rider_cost"]) for o in ords)
        pcost = sum(float(o["packaging_cost"]) for o in ords)
        ref_gmv = sum(refund_by_order.get(o["order_id"], 0.0) for o in ords)
        cm = nrev - rcost - pcost - cost
        total_fixed += cost
        total_cm += cm
        if cnt == 0:
            zero_nights += 1
        if cm < 0:
            loss_nights += 1
        records.append({
            "store_id": sp["store_id"],
            "city": sp["city"],
            "night_date_ist": sp["night_date_ist"],
            "delivered_orders": cnt,
            "is_zero_order_night": cnt == 0,
            "net_revenue": round(nrev, 2),
            "rider_cost": round(rcost, 2),
            "packaging_cost": round(pcost, 2),
            "refunded_gmv": round(ref_gmv, 2),
            "store_operating_cost": round(cost, 2),
            "allocated_cost_per_order": round(cost / cnt, 2) if cnt > 0 else None,
            "contribution_margin": round(cm, 2),
        })

    # Weekly night profitability trend (8 launch weeks)
    by_week: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "store_nights": 0, "orders": 0, "net_rev": 0.0, "rider": 0.0, "pkg": 0.0, "fixed": 0.0, "cm": 0.0
    })
    for r in records:
        d = date.fromisoformat(r["night_date_ist"])
        wk_num = (d - date(2026, 9, 28)).days // 7 + 1
        wlabel = f"Week {wk_num}"
        w = by_week[wlabel]
        w["store_nights"] += 1
        w["orders"] += r["delivered_orders"]
        w["net_rev"] += r["net_revenue"]
        w["rider"] += r["rider_cost"]
        w["pkg"] += r["packaging_cost"]
        w["fixed"] += r["store_operating_cost"]
        w["cm"] += r["contribution_margin"]

    weekly_trend = [
        {
            "week": k,
            "store_nights": v["store_nights"],
            "night_orders": v["orders"],
            "net_revenue": round(v["net_rev"], 2),
            "rider_cost": round(v["rider"], 2),
            "packaging_cost": round(v["pkg"], 2),
            "fixed_store_cost": round(v["fixed"], 2),
            "contribution_margin": round(v["cm"], 2),
            "cm_per_order": round(safe_div(v["cm"], v["orders"]), 2),
        }
        for k, v in sorted(by_week.items(), key=lambda kv: int(kv[0].split()[1]))
    ]

    # Store summary
    by_store: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "city": "", "nights": 0, "zero_nights": 0, "loss_nights": 0,
        "orders": 0, "net_rev": 0.0, "rider": 0.0, "pkg": 0.0, "fixed": 0.0, "cm": 0.0,
    })
    for r in records:
        st = by_store[r["store_id"]]
        st["city"] = r["city"]
        st["nights"] += 1
        st["zero_nights"] += 1 if r["is_zero_order_night"] else 0
        st["loss_nights"] += 1 if r["contribution_margin"] < 0 else 0
        st["orders"] += r["delivered_orders"]
        st["net_rev"] += r["net_revenue"]
        st["rider"] += r["rider_cost"]
        st["pkg"] += r["packaging_cost"]
        st["fixed"] += r["store_operating_cost"]
        st["cm"] += r["contribution_margin"]

    store_ranking = [
        {
            "store_id": sid,
            "city": v["city"],
            "nights": v["nights"],
            "zero_order_nights": v["zero_nights"],
            "loss_making_nights": v["loss_nights"],
            "night_orders": v["orders"],
            "avg_orders_per_night": round(safe_div(v["orders"], v["nights"]), 2),
            "net_revenue": round(v["net_rev"], 2),
            "rider_cost": round(v["rider"], 2),
            "packaging_cost": round(v["pkg"], 2),
            "fixed_store_cost": round(v["fixed"], 2),
            "contribution_margin": round(v["cm"], 2),
            "cm_per_order": round(safe_div(v["cm"], v["orders"]), 2) if v["orders"] else None,
        }
        for sid, v in by_store.items()
    ]
    store_ranking.sort(key=lambda x: x["contribution_margin"])

    return {
        "total_store_nights": len(records),
        "zero_order_store_nights": zero_nights,
        "loss_making_store_nights": loss_nights,
        "profitable_store_nights": len(records) - loss_nights,
        "total_fixed_store_cost": round(total_fixed, 2),
        "total_contribution_margin": round(total_cm, 2),
        "weekly_trend": weekly_trend,
        "store_ranking": store_ranking,
        "store_night_records": records,
    }


def compute_night_vs_day_by_experiment_group(
    post_night_orders: list[dict[str, Any]],
    post_day_orders: list[dict[str, Any]],
    refund_by_order: dict[str, float] | None = None,
) -> dict[str, dict[str, Any]]:
    """Pre-store unit economics by experiment group (fixed store cost is shared, not doubled)."""
    refund_by_order = refund_by_order or {}
    out: dict[str, dict[str, Any]] = {}
    for grp in ("control", "free_delivery"):
        n_ords = [o for o in post_night_orders if o["experiment_group"] == grp]
        d_ords = [o for o in post_day_orders if o["experiment_group"] == grp]
        out[grp] = {
            "night_pre_store": compute_segment_economics(n_ords, fixed_store_cost=0.0, refund_by_order=refund_by_order),
            "day_pre_store": compute_segment_economics(d_ords, fixed_store_cost=0.0, refund_by_order=refund_by_order),
        }
    return out
