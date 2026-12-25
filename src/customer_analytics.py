"""Phase 4 Customer Analytics module — segmentation, frequency, repeat trends & cohort retention."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any


def safe_div(num: float, den: float) -> float:
    return num / den if den else 0.0


def analyze_customers(
    delivered_orders: list[dict[str, Any]],
    launch_date: date = date(2026, 9, 28),
) -> dict[str, Any]:
    """Analyze post-launch customer segments, frequency distributions, weekly repeat & night cohorts."""
    post_orders = [o for o in delivered_orders if o["is_post_launch"] == "True"]
    pre_orders = [o for o in delivered_orders if o["is_post_launch"] == "False"]

    pre_customers = {o["customer_id"] for o in pre_orders}
    night_cnt = Counter(o["customer_id"] for o in post_orders if o["is_night_order"] == "True")
    day_cnt = Counter(o["customer_id"] for o in post_orders if o["is_night_order"] == "False")
    all_post_cnt = Counter(o["customer_id"] for o in post_orders)

    night_custs = set(night_cnt)
    day_custs = set(day_cnt)
    both_custs = night_custs & day_custs
    night_only_custs = night_custs - day_custs
    day_only_custs = day_custs - night_custs
    repeat_night = {c for c, n in night_cnt.items() if n >= 2}
    single_night = {c for c, n in night_cnt.items() if n == 1}
    started_night_after_launch = {c for c in night_custs if c not in pre_customers}

    # GMV share by repeat vs single-order night customers
    night_gmv_by_cust: dict[str, float] = defaultdict(float)
    for o in post_orders:
        if o["is_night_order"] == "True":
            night_gmv_by_cust[o["customer_id"]] += float(o["gmv"])
    repeat_night_gmv = sum(night_gmv_by_cust[c] for c in repeat_night)
    single_night_gmv = sum(night_gmv_by_cust[c] for c in single_night)
    total_night_gmv = repeat_night_gmv + single_night_gmv

    # Order frequency distribution (post-launch night)
    freq_buckets: Counter[str] = Counter()
    for n in night_cnt.values():
        if n >= 6:
            freq_buckets["6+"] += 1
        else:
            freq_buckets[str(n)] += 1

    # Weekly night repeat rate & orders per active night customer
    wk_cust_orders: dict[int, Counter[str]] = defaultdict(Counter)
    for o in post_orders:
        if o["is_night_order"] == "True":
            d = date.fromisoformat(o["order_date_ist"])
            wk = (d - launch_date).days // 7 + 1
            wk_cust_orders[wk][o["customer_id"]] += 1

    weekly_behavior = []
    for wk in sorted(wk_cust_orders):
        cc = wk_cust_orders[wk]
        act = len(cc)
        rep = sum(1 for v in cc.values() if v >= 2)
        tot_o = sum(cc.values())
        weekly_behavior.append({
            "week": f"Week {wk}",
            "active_night_customers": act,
            "night_orders": tot_o,
            "orders_per_active_customer": round(safe_div(tot_o, act), 3),
            "within_week_repeat_customers": rep,
            "within_week_repeat_pct": round(safe_div(rep, act) * 100.0, 2),
        })

    # Free-delivery share among repeat night customers (correlation only — not causation)
    grp_by_cust = {o["customer_id"]: o["experiment_group"] for o in post_orders if o["experiment_group"]}
    repeat_by_group = Counter(grp_by_cust.get(c, "unassigned") for c in repeat_night)
    active_by_group = Counter(grp_by_cust.get(c, "unassigned") for c in night_custs)

    # First-observed night order weekly cohort retention (W0..W7)
    first_night: dict[str, date] = {}
    for o in post_orders:
        if o["is_night_order"] == "True":
            cid = o["customer_id"]
            d = date.fromisoformat(o["order_date_ist"])
            if cid not in first_night or d < first_night[cid]:
                first_night[cid] = d

    cohort_sizes: Counter[str] = Counter()
    cohort_active: dict[str, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    for cid, fd in first_night.items():
        w0 = (fd - timedelta(days=(fd - launch_date).days % 7)).isoformat()
        cohort_sizes[w0] += 1
    for o in post_orders:
        if o["is_night_order"] != "True":
            continue
        cid = o["customer_id"]
        fd = first_night[cid]
        w0 = (fd - timedelta(days=(fd - launch_date).days % 7)).isoformat()
        d = date.fromisoformat(o["order_date_ist"])
        wk_idx = ((d - launch_date).days // 7) - ((fd - launch_date).days // 7)
        if 0 <= wk_idx <= 7:
            cohort_active[w0][wk_idx].add(cid)

    cohort_matrix = []
    for w0 in sorted(cohort_sizes):
        sz = cohort_sizes[w0]
        row = {"cohort_week_start": w0, "cohort_size": sz}
        for wk in range(8):
            cnt = len(cohort_active[w0].get(wk, set()))
            row[f"W{wk}_pct"] = round(safe_div(cnt, sz) * 100.0, 2) if (cnt > 0 or wk == 0) else None
        cohort_matrix.append(row)

    night_freq_vals = list(night_cnt.values())
    day_freq_vals = list(day_cnt.values())
    day_only_freq_vals = [day_cnt[c] for c in day_only_custs]
    both_total_freq_vals = [all_post_cnt[c] for c in both_custs]
    all_freq_vals = list(all_post_cnt.values())

    return {
        "segments_post_launch": {
            "total_active_customers": len(all_post_cnt),
            "night_only_customers": len(night_only_custs),
            "day_only_customers": len(day_only_custs),
            "both_day_and_night_customers": len(both_custs),
            "pct_night_customers_also_ordering_day": round(safe_div(len(both_custs), len(night_custs)) * 100.0, 2),
            "new_to_zippto_via_night_after_launch": len(started_night_after_launch),
            "repeat_night_customers_2plus": len(repeat_night),
            "single_night_order_customers": len(single_night),
            "night_repeat_rate_pct": round(safe_div(len(repeat_night), len(night_custs)) * 100.0, 2),
            "overall_repeat_rate_pct": round(safe_div(sum(1 for v in all_post_cnt.values() if v >= 2), len(all_post_cnt)) * 100.0, 2),
        },
        "frequency_summary": {
            "avg_all_orders_per_active_customer": round(safe_div(sum(all_freq_vals), len(all_freq_vals)), 3),
            "median_all_orders_per_active_customer": float(statistics.median(all_freq_vals)),
            "avg_night_orders_per_night_customer": round(safe_div(sum(night_freq_vals), len(night_freq_vals)), 3),
            "median_night_orders_per_night_customer": float(statistics.median(night_freq_vals)),
            "avg_day_orders_per_day_customer": round(safe_div(sum(day_freq_vals), len(day_freq_vals)), 3),
            "median_day_orders_per_day_customer": float(statistics.median(day_freq_vals)),
            "avg_total_orders_day_only_customer": round(safe_div(sum(day_only_freq_vals), len(day_only_freq_vals)), 3),
            "avg_total_orders_both_day_night_customer": round(safe_div(sum(both_total_freq_vals), len(both_total_freq_vals)), 3),
        },
        "gmv_concentration": {
            "repeat_night_customers_gmv": round(repeat_night_gmv, 2),
            "single_night_customers_gmv": round(single_night_gmv, 2),
            "repeat_night_gmv_share_pct": round(safe_div(repeat_night_gmv, total_night_gmv) * 100.0, 2),
        },
        "repeat_rate_by_experiment_group": {
            grp: {
                "active_night_customers": active_by_group[grp],
                "repeat_night_customers": repeat_by_group[grp],
                "repeat_rate_pct": round(safe_div(repeat_by_group[grp], active_by_group[grp]) * 100.0, 2),
            }
            for grp in ("control", "free_delivery")
        },
        "night_order_frequency_distribution": dict(sorted(freq_buckets.items())),
        "weekly_night_behavior": weekly_behavior,
        "cohort_retention_weekly": cohort_matrix,
        "cohort_limitations": (
            "Observation window is strictly 8 weeks post-launch (2026-09-28 to 2026-11-22); "
            "later cohorts (W5-W7) have fewer follow-up weeks. Long-term retention (3-12 months) cannot be inferred."
        ),
    }
