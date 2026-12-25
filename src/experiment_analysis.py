"""Phase 4 Free-Delivery Experiment Analysis module.

Strictly preserves original assignment population (all 42,000 assigned users,
including zero-order users in denominators). Checks pre-treatment balance using
historical orders strictly BEFORE 2026-09-28 IST, evaluates primary & secondary
outcomes with Welch + bootstrap CIs, measures weekly novelty vs sustained lift,
and reports city-level heterogeneity with sample-size caveats.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from typing import Any

from src.statistical_analysis import (
    bootstrap_diff_ci,
    srm_chi_square,
    standardized_mean_diff,
    two_proportion_z_test,
    welch_test_from_samples,
)


def _mean_var(vals: list[float]) -> tuple[float, float]:
    n = len(vals)
    if n < 2:
        return (vals[0] if n == 1 else 0.0), 0.0
    m = sum(vals) / n
    return m, sum((x - m) ** 2 for x in vals) / (n - 1)


def run_experiment_analysis(
    assignments: list[dict[str, str]],
    customers: list[dict[str, str]],
    delivered_orders: list[dict[str, Any]],
    refund_by_order: dict[str, float],
    launch_date: date = date(2026, 9, 28),
    n_boot: int = 500,
) -> dict[str, Any]:
    """Execute complete A/B evaluation for free_delivery vs control."""
    exp_map = {a["customer_id"]: a["experiment_group"] for a in assignments}
    cust_city = {c["customer_id"]: c["city"] for c in customers}
    ctrl_ids = [cid for cid, g in exp_map.items() if g == "control"]
    treat_ids = [cid for cid, g in exp_map.items() if g == "free_delivery"]

    # 1. Population & SRM
    srm = srm_chi_square(len(ctrl_ids), len(treat_ids))
    dup_assignments = len(assignments) - len(exp_map)

    # 2. Pre-treatment baseline balance (strictly BEFORE launch_date)
    pre_orders: dict[str, int] = defaultdict(int)
    pre_gmv: dict[str, float] = defaultdict(float)
    for o in delivered_orders:
        if o["is_post_launch"] == "False":
            cid = o["customer_id"]
            pre_orders[cid] += 1
            pre_gmv[cid] += float(o["gmv"])

    pre_o_c = [float(pre_orders[c]) for c in ctrl_ids]
    pre_o_t = [float(pre_orders[c]) for c in treat_ids]
    pre_g_c = [pre_gmv[c] for c in ctrl_ids]
    pre_g_t = [pre_gmv[c] for c in treat_ids]
    pre_act_c = sum(1 for c in ctrl_ids if pre_orders[c] > 0)
    pre_act_t = sum(1 for c in treat_ids if pre_orders[c] > 0)

    mc_o, vc_o = _mean_var(pre_o_c)
    mt_o, vt_o = _mean_var(pre_o_t)
    mc_g, vc_g = _mean_var(pre_g_c)
    mt_g, vt_g = _mean_var(pre_g_t)

    city_balance = []
    for city in sorted(set(cust_city.values())):
        cc = sum(1 for c in ctrl_ids if cust_city[c] == city)
        ct = sum(1 for c in treat_ids if cust_city[c] == city)
        pc = cc / len(ctrl_ids) * 100.0
        pt = ct / len(treat_ids) * 100.0
        city_balance.append({
            "city": city,
            "control_n": cc,
            "control_pct": round(pc, 2),
            "treatment_n": ct,
            "treatment_pct": round(pt, 2),
            "diff_pp": round(pt - pc, 2),
        })

    pre_balance = {
        "historical_orders_per_user": {
            "control_mean": round(mc_o, 4),
            "treatment_mean": round(mt_o, 4),
            "smd": round(standardized_mean_diff(mc_o, vc_o, mt_o, vt_o), 4),
            "balanced": abs(standardized_mean_diff(mc_o, vc_o, mt_o, vt_o)) < 0.1,
        },
        "historical_gmv_per_user": {
            "control_mean": round(mc_g, 2),
            "treatment_mean": round(mt_g, 2),
            "smd": round(standardized_mean_diff(mc_g, vc_g, mt_g, vt_g), 4),
            "balanced": abs(standardized_mean_diff(mc_g, vc_g, mt_g, vt_g)) < 0.1,
        },
        "historical_active_rate": two_proportion_z_test(len(ctrl_ids), pre_act_c, len(treat_ids), pre_act_t),
        "city_distribution": city_balance,
    }

    # 3. Post-launch primary & secondary outcomes (user-level & order-level clearly separated)
    night_orders = defaultdict(int)
    night_gmv = defaultdict(float)
    night_ref = defaultdict(float)
    night_cm_pre = defaultdict(float)
    day_orders = defaultdict(int)
    order_grp_stats: dict[str, dict[str, float]] = {
        "control": {"orders": 0, "gmv": 0.0, "cm_pre": 0.0, "ref": 0.0, "fee": 0.0},
        "free_delivery": {"orders": 0, "gmv": 0.0, "cm_pre": 0.0, "ref": 0.0, "fee": 0.0},
    }
    unassigned_orders = 0
    for o in delivered_orders:
        if o["is_post_launch"] != "True":
            continue
        cid = o["customer_id"]
        grp = exp_map.get(cid)
        if not grp:
            unassigned_orders += 1
            continue
        if o["is_night_order"] == "True":
            g = float(o["gmv"])
            rf = refund_by_order.get(o["order_id"], 0.0)
            cm = float(o["cm_pre_store_cost"])
            fe = float(o["delivery_fee"])
            night_orders[cid] += 1
            night_gmv[cid] += g
            night_ref[cid] += rf
            night_cm_pre[cid] += cm
            og = order_grp_stats[grp]
            og["orders"] += 1; og["gmv"] += g; og["cm_pre"] += cm; og["ref"] += rf; og["fee"] += fe
        else:
            day_orders[cid] += 1

    no_c = [float(night_orders[c]) for c in ctrl_ids]
    no_t = [float(night_orders[c]) for c in treat_ids]
    ng_c = [night_gmv[c] for c in ctrl_ids]
    ng_t = [night_gmv[c] for c in treat_ids]
    nr_c = [night_ref[c] for c in ctrl_ids]
    nr_t = [night_ref[c] for c in treat_ids]
    ncm_c = [night_cm_pre[c] for c in ctrl_ids]
    ncm_t = [night_cm_pre[c] for c in treat_ids]
    do_c = [float(day_orders[c]) for c in ctrl_ids]
    do_t = [float(day_orders[c]) for c in treat_ids]

    primary_test = welch_test_from_samples(no_c, no_t)
    primary_test["bootstrap"] = bootstrap_diff_ci(no_c, no_t, n_boot=n_boot, seed=42)

    gmv_test = welch_test_from_samples(ng_c, ng_t)
    gmv_test["bootstrap"] = bootstrap_diff_ci(ng_c, ng_t, n_boot=n_boot, seed=43)

    cm_user_test = welch_test_from_samples(ncm_c, ncm_t)
    cm_user_test["bootstrap"] = bootstrap_diff_ci(ncm_c, ncm_t, n_boot=n_boot, seed=44)

    conv_c = sum(1 for c in ctrl_ids if night_orders[c] > 0)
    conv_t = sum(1 for c in treat_ids if night_orders[c] > 0)
    rep_c = sum(1 for c in ctrl_ids if night_orders[c] >= 2)
    rep_t = sum(1 for c in treat_ids if night_orders[c] >= 2)

    # Order-level summary
    order_level = {}
    for grp, og in order_grp_stats.items():
        n = og["orders"]
        order_level[grp] = {
            "night_orders": int(n),
            "night_aov": round(og["gmv"] / n, 2) if n else 0.0,
            "avg_delivery_fee": round(og["fee"] / n, 2) if n else 0.0,
            "cm_pre_store_per_order": round(og["cm_pre"] / n, 2) if n else 0.0,
            "refund_rate_pct": round(100.0 * og["ref"] / og["gmv"], 2) if og["gmv"] else 0.0,
        }

    # 4. Novelty effect: Week 1 through Week 8 comparison
    wk_orders: dict[int, Counter[str]] = defaultdict(Counter)
    wk_repeat: dict[int, dict[str, set[str]]] = defaultdict(lambda: {"control": set(), "free_delivery": set()})
    wk_user_cnt: dict[int, dict[str, Counter[str]]] = defaultdict(lambda: {"control": Counter(), "free_delivery": Counter()})
    for o in delivered_orders:
        if o["is_post_launch"] == "True" and o["is_night_order"] == "True":
            cid = o["customer_id"]
            grp = exp_map.get(cid)
            if not grp:
                continue
            d = date.fromisoformat(o["order_date_ist"])
            wk = (d - launch_date).days // 7 + 1
            wk_orders[wk][grp] += 1
            wk_user_cnt[wk][grp][cid] += 1

    weekly_novelty = []
    for wk in sorted(wk_orders):
        rc = wk_orders[wk]["control"] / len(ctrl_ids)
        rt = wk_orders[wk]["free_delivery"] / len(treat_ids)
        lift = ((rt - rc) / rc * 100.0) if rc > 0 else 0.0
        weekly_novelty.append({
            "week": f"Week {wk}",
            "week_num": wk,
            "control_orders": wk_orders[wk]["control"],
            "treatment_orders": wk_orders[wk]["free_delivery"],
            "control_orders_per_user": round(rc, 4),
            "treatment_orders_per_user": round(rt, 4),
            "abs_diff": round(rt - rc, 4),
            "rel_lift_pct": round(lift, 2),
        })

    # Early (W1-W4) vs Late (W5-W8) lift check
    early_c = sum(x["control_orders"] for x in weekly_novelty if x["week_num"] <= 4) / len(ctrl_ids)
    early_t = sum(x["treatment_orders"] for x in weekly_novelty if x["week_num"] <= 4) / len(treat_ids)
    late_c = sum(x["control_orders"] for x in weekly_novelty if x["week_num"] >= 5) / len(ctrl_ids)
    late_t = sum(x["treatment_orders"] for x in weekly_novelty if x["week_num"] >= 5) / len(treat_ids)
    early_lift = (early_t - early_c) / early_c * 100.0 if early_c else 0.0
    late_lift = (late_t - late_c) / late_c * 100.0 if late_c else 0.0

    # 5. City-level experiment effects
    city_results = []
    for city in sorted(set(cust_city.values())):
        c_city = [c for c in ctrl_ids if cust_city[c] == city]
        t_city = [c for c in treat_ids if cust_city[c] == city]
        co = [float(night_orders[c]) for c in c_city]
        to = [float(night_orders[c]) for c in t_city]
        ccm = [night_cm_pre[c] for c in c_city]
        tcm = [night_cm_pre[c] for c in t_city]
        ot = welch_test_from_samples(co, to)
        cmt = welch_test_from_samples(ccm, tcm)
        city_results.append({
            "city": city,
            "control_n": len(c_city),
            "treatment_n": len(t_city),
            "control_orders_per_user": ot["control"],
            "treatment_orders_per_user": ot["treatment"],
            "rel_lift_pct": ot["rel_lift_pct"],
            "orders_ci_95": [ot["ci_95_low"], ot["ci_95_high"]],
            "orders_p_value": ot["p_value"],
            "cm_pre_control_per_user": cmt["control"],
            "cm_pre_treatment_per_user": cmt["treatment"],
            "cm_pre_diff_per_user": cmt["abs_diff"],
            "cm_pre_p_value": cmt["p_value"],
            "sample_note": "Adequate (n > 3,700/arm)" if min(len(c_city), len(t_city)) > 3500 else "Caution: small city sample",
        })

    return {
        "population": {
            "total_assigned": len(exp_map),
            "duplicate_assignment_rows": dup_assignments,
            "control_n": len(ctrl_ids),
            "treatment_n": len(treat_ids),
            "control_zero_night_users": sum(1 for c in ctrl_ids if night_orders[c] == 0),
            "treatment_zero_night_users": sum(1 for c in treat_ids if night_orders[c] == 0),
            "unassigned_post_launch_orders": unassigned_orders,
            "srm": srm,
        },
        "randomization_balance_pre_treatment": pre_balance,
        "primary_outcome_night_orders_per_user": primary_test,
        "secondary_outcomes_user_level": {
            "conversion_1plus_night_order": two_proportion_z_test(len(ctrl_ids), conv_c, len(treat_ids), conv_t),
            "repeat_2plus_night_orders": two_proportion_z_test(len(ctrl_ids), rep_c, len(treat_ids), rep_t),
            "night_gmv_per_user": gmv_test,
            "night_refunded_gmv_per_user": welch_test_from_samples(nr_c, nr_t),
            "night_cm_pre_store_per_user": cm_user_test,
            "day_orders_per_user": welch_test_from_samples(do_c, do_t),
        },
        "secondary_outcomes_order_level": order_level,
        "novelty_effect": {
            "weekly": weekly_novelty,
            "early_w1_w4_lift_pct": round(early_lift, 2),
            "late_w5_w8_lift_pct": round(late_lift, 2),
            "classification": (
                "Sustained lift across the 8-week observation window"
                if abs(late_lift - early_lift) < 5.0 and late_lift > 5.0
                else ("Temporary/fading novelty effect" if late_lift < early_lift * 0.5 else "Inconclusive pattern")
            ),
            "caveat": "8 weeks is insufficient to prove permanent long-term habit formation beyond the promotion period.",
        },
        "city_level_experiment": city_results,
    }
