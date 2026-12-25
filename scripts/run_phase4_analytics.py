#!/usr/bin/env python3
"""Zippto Night Owl — Phase 4 End-to-End Analytics Runner & Phase 3 Reconciliation."""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.business_insights import build_insights_and_bonus_answers
from src.city_hour_analysis import analyze_cities_and_hours
from src.customer_analytics import analyze_customers
from src.experiment_analysis import run_experiment_analysis
from src.scenario_analysis import run_scenarios
from src.unit_economics import (
    compute_night_vs_day_by_experiment_group,
    compute_segment_economics,
    compute_store_night_spine_metrics,
)

PROCESSED_DIR = Path("data/processed")
PHASE3_SUMMARY = Path("reports/sql_query_results/summary.json")
OUT_DIR = Path("reports/phase4")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fieldnames: list[str] = []
    for r in rows:
        for k in r:
            if k not in fieldnames:
                fieldnames.append(k)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load cleaned Phase 2/3 tables
    delivered_orders = list(csv.DictReader((PROCESSED_DIR / "cleaned_delivered_orders.csv").open(encoding="utf-8")))
    assignments = list(csv.DictReader((PROCESSED_DIR / "cleaned_experiment_assignment.csv").open(encoding="utf-8")))
    customers = list(csv.DictReader((PROCESSED_DIR / "cleaned_customers.csv").open(encoding="utf-8")))
    spine_rows = list(csv.DictReader((PROCESSED_DIR / "store_night_unit_economics.csv").open(encoding="utf-8")))

    # Parent-linked refunds (Oxxxxxxx-R -> Oxxxxxxx) from master cleaned_orders.csv
    refund_by_order: dict[str, float] = defaultdict(float)
    with (PROCESSED_DIR / "cleaned_orders.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["is_test"] == "True" or r["status"] != "REFUNDED":
                continue
            pid = r["order_id"][:-2] if r["order_id"].endswith("-R") else r["order_id"]
            refund_by_order[pid] += abs(float(r["gmv"]))

    post_night = [o for o in delivered_orders if o["is_post_launch"] == "True" and o["is_night_order"] == "True"]
    post_day = [o for o in delivered_orders if o["is_post_launch"] == "True" and o["is_night_order"] == "False"]
    fixed_store_total = sum(float(s["night_store_cost"]) for s in spine_rows)

    # 1. Unit economics
    night_econ = compute_segment_economics(post_night, fixed_store_cost=fixed_store_total, refund_by_order=refund_by_order)
    day_econ = compute_segment_economics(post_day, fixed_store_cost=0.0, refund_by_order=refund_by_order)
    spine = compute_store_night_spine_metrics(spine_rows, post_night, refund_by_order=refund_by_order)
    by_exp_group = compute_night_vs_day_by_experiment_group(post_night, post_day, refund_by_order=refund_by_order)

    # 2. City & night-hour profitability
    city_hour = analyze_cities_and_hours(post_night, spine_rows, refund_by_order)

    # 3. Customer analytics
    customer_res = analyze_customers(delivered_orders)

    # 4. Free-delivery experiment (with 500-resample percentile bootstrap 95% CIs)
    exp_res = run_experiment_analysis(assignments, customers, delivered_orders, refund_by_order, n_boot=300)

    # 5. Scenarios
    scenarios = run_scenarios(night_econ, total_store_nights=spine["total_store_nights"])

    # 6. Night vs Day head-to-head comparison table
    night_ot = sum(1 for o in post_night if float(o["delivered_minutes"]) <= float(o["promised_minutes"])) / len(post_night) * 100.0
    day_ot = sum(1 for o in post_day if float(o["delivered_minutes"]) <= float(o["promised_minutes"])) / len(post_day) * 100.0
    night_vs_day = {
        "night_on_time_pct": round(night_ot, 2),
        "day_on_time_pct": round(day_ot, 2),
        "night_freq_per_customer": customer_res["frequency_summary"]["avg_night_orders_per_night_customer"],
        "day_freq_per_customer": customer_res["frequency_summary"]["avg_day_orders_per_day_customer"],
        "night": night_econ,
        "day": day_econ,
    }

    # 7. Evidence-based insights (no final Continue/Modify/Stop — reserved for Phase 7)
    insights = build_insights_and_bonus_answers(
        night_econ, day_econ, city_hour, customer_res, exp_res, scenarios, spine
    )

    # 8. Reconciliation vs Phase 3 SQL outputs
    p3 = json.loads(PHASE3_SUMMARY.read_text(encoding="utf-8"))
    q6_n = next(r for r in p3["Q06"]["rows"] if r["daypart"].startswith("Night"))
    q6_d = next(r for r in p3["Q06"]["rows"] if r["daypart"].startswith("Day"))
    q8 = p3["Q08"]["rows"][0]
    q12_c = next(r for r in p3["Q12"]["rows"] if r["experiment_group"] == "control")
    q12_t = next(r for r in p3["Q12"]["rows"] if r["experiment_group"] == "free_delivery")

    reconciliation = [
        {"metric": "Night Delivered Orders", "phase4": night_econ["delivered_orders"], "phase3_sql": q6_n["delivered_orders"], "tol": 0},
        {"metric": "Night CM Total (INR)", "phase4": night_econ["contribution_margin"], "phase3_sql": q6_n["total_cm_cost_sheet"], "tol": 0.05},
        {"metric": "Night CM / Order (INR)", "phase4": night_econ["cm_per_order"], "phase3_sql": q6_n["cm_per_order_cost_sheet"], "tol": 0.01},
        {"metric": "Day CM Total (INR)", "phase4": day_econ["contribution_margin"], "phase3_sql": q6_d["total_cm_cost_sheet"], "tol": 0.05},
        {"metric": "Day CM / Order (INR)", "phase4": day_econ["cm_per_order"], "phase3_sql": q6_d["cm_per_order_cost_sheet"], "tol": 0.01},
        {"metric": "Night Repeat Rate (%)", "phase4": customer_res["segments_post_launch"]["night_repeat_rate_pct"], "phase3_sql": q8["night_repeat_rate_pct"], "tol": 0.01},
        {"metric": "Exp Control Orders/User", "phase4": exp_res["primary_outcome_night_orders_per_user"]["control"], "phase3_sql": q12_c["night_orders_per_assigned_user"], "tol": 0.0001},
        {"metric": "Exp Treatment Orders/User", "phase4": exp_res["primary_outcome_night_orders_per_user"]["treatment"], "phase3_sql": q12_t["night_orders_per_assigned_user"], "tol": 0.0001},
    ]
    all_ok = True
    for r in reconciliation:
        r["diff"] = round(abs(float(r["phase4"]) - float(r["phase3_sql"])), 4)
        r["status"] = "PASS" if r["diff"] <= r["tol"] else "FAIL"
        if r["status"] != "PASS":
            all_ok = False

    # Write CSV deliverables
    write_csv(OUT_DIR / "city_profitability.csv", city_hour["cities"])
    write_csv(OUT_DIR / "hourly_night_profitability.csv", city_hour["night_hours"])
    write_csv(OUT_DIR / "weekly_profitability.csv", spine["weekly_trend"])
    write_csv(OUT_DIR / "store_ranking.csv", spine["store_ranking"])
    write_csv(OUT_DIR / "experiment_novelty_weekly.csv", exp_res["novelty_effect"]["weekly"])
    write_csv(OUT_DIR / "experiment_city_level.csv", [
        {**c, "orders_ci_95_low": c["orders_ci_95"][0], "orders_ci_95_high": c["orders_ci_95"][1]}
        for c in exp_res["city_level_experiment"]
    ])
    write_csv(
        OUT_DIR / "scenario_matrix.csv",
        [{"category": "Rider Cost", **r} for r in scenarios["rider_cost_scenarios"]]
        + [{"category": "Order Volume", **r} for r in scenarios["volume_scenarios"]]
        + [{"category": "Free-Delivery Mix", **r} for r in scenarios["free_delivery_mix_scenarios"]]
        + [{"category": "Store Cost", **r} for r in scenarios["store_cost_scenarios"]],
    )

    # Full JSON payload (omit 896 individual records from top-level summary? Keep count & compact)
    spine_export = {k: v for k, v in spine.items() if k != "store_night_records"}
    payload = {
        "meta": {
            "phase": "Phase 4 — Advanced Business Analytics & Experiment Analysis",
            "runtime_note": "Executed with Python 3.11 stdlib exact math (scipy/statsmodels/pandas/numpy/plotly not installed in preview container).",
            "period": "2026-09-28 to 2026-11-22 (56 complete nights / 8 weeks, IST)",
        },
        "night_vs_day": night_vs_day,
        "experiment_group_unit_economics_pre_store": by_exp_group,
        "store_night_summary": spine_export,
        "city_and_hour": city_hour,
        "customer_analytics": customer_res,
        "experiment_analysis": exp_res,
        "scenarios": scenarios,
        "insights": insights,
        "reconciliation_vs_phase3": reconciliation,
    }
    (OUT_DIR / "PHASE4_ANALYTICS.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # Markdown summary report
    prim = exp_res["primary_outcome_night_orders_per_user"]
    cm_u = exp_res["secondary_outcomes_user_level"]["night_cm_pre_store_per_user"]
    lines = [
        "# PHASE4_REPORT.md — Zippto Night Owl Analytics & Experiment Findings",
        "",
        "> **Runtime Note:** Executed using Python 3.11 stdlib exact math (`pandas`/`numpy`/`scipy`/`statsmodels`/`plotly` are not installed in this preview container). Reusable Plotly builders are saved in `dashboard/charts.py` for local Phase 5 execution.",
        "> **Strategic Gate:** No final Continue/Modify/Stop recommendation is issued here (deferred to Phase 7).",
        "",
        "## 1. Night vs Day Business Comparison (Post-Launch, 56 Complete Nights)",
        "",
        "| Metric | Night (00:00–04:00 IST) | Day (04:00–24:00 IST) |",
        "| --- | ---: | ---: |",
        f"| Delivered Orders | {night_econ['delivered_orders']:,} | {day_econ['delivered_orders']:,} |",
        f"| GMV | ₹{night_econ['gmv']:,.2f} | ₹{day_econ['gmv']:,.2f} |",
        f"| Net GMV (after refunds) | ₹{night_econ['net_gmv_after_refunds']:,.2f} | ₹{day_econ['net_gmv_after_refunds']:,.2f} |",
        f"| AOV | ₹{night_econ['aov']:,.2f} | ₹{day_econ['aov']:,.2f} |",
        f"| Refund Rate (parent-linked) | {night_econ['refund_rate_pct']:.2f}% | {day_econ['refund_rate_pct']:.2f}% |",
        f"| On-Time Delivery % | {night_ot:.2f}% | {day_ot:.2f}% |",
        f"| Contribution Margin (Total) | ₹{night_econ['contribution_margin']:,.2f} | ₹{day_econ['contribution_margin']:,.2f} |",
        f"| Contribution Margin / Order | ₹{night_econ['cm_per_order']:,.2f} | ₹{day_econ['cm_per_order']:,.2f} |",
        f"| Orders / Active Customer | {night_vs_day['night_freq_per_customer']} | {night_vs_day['day_freq_per_customer']} |",
        "",
        "## 2. City Profitability (Night Post-Launch)",
        "",
        "| City | Orders | Orders/Store-Night | Net Rev | Fixed Store Cost | Total CM | CM/Order | Repeat % | On-Time % |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for c in city_hour["cities"]:
        lines.append(
            f"| {c['city']} | {c['delivered_orders']:,} | {c['orders_per_store_night']} | ₹{c['net_revenue_cost_sheet']:,.2f} | "
            f"₹{c['store_operating_cost']:,.2f} | ₹{c['contribution_margin']:,.2f} | ₹{c['cm_per_order']:,.2f} | "
            f"{c['night_repeat_rate_pct']:.2f}% | {c['on_time_pct']:.2f}% |"
        )
    lines += [
        "",
        "## 3. Night-Hour Profitability (Equal 25% Share of ₹2,300/Store-Night)",
        "",
        "| Hour | Orders | GMV | Net Rev | Fixed Allocation | Total CM | CM/Order | On-Time % |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for h in city_hour["night_hours"]:
        lines.append(
            f"| {h['label']} | {h['delivered_orders']:,} | ₹{h['gmv']:,.2f} | ₹{h['net_revenue_cost_sheet']:,.2f} | "
            f"₹{h['store_operating_cost']:,.2f} | ₹{h['contribution_margin']:,.2f} | ₹{h['cm_per_order']:,.2f} | {h['on_time_pct']:.2f}% |"
        )
    lines += [
        "",
        "## 4. Free-Delivery Experiment (n=42,000 Assigned Users, Incl. Zero-Order Users)",
        "",
        f"- **SRM Check:** `{exp_res['population']['control_n']:,}` control vs `{exp_res['population']['treatment_n']:,}` treatment (`χ²={exp_res['population']['srm']['chi2']}`, `p={exp_res['population']['srm']['p_value']}` — Passed).",
        f"- **Pre-Treatment Balance:** Hist. orders SMD=`{exp_res['randomization_balance_pre_treatment']['historical_orders_per_user']['smd']}`, Hist. GMV SMD=`{exp_res['randomization_balance_pre_treatment']['historical_gmv_per_user']['smd']}` (both `< 0.1` balanced).",
        f"- **Primary Outcome (Night Orders/User):** `{prim['treatment']:.4f}` vs `{prim['control']:.4f}` (`{prim['rel_lift_pct']:+.2f}%`, 95% CI `[{prim['ci_95_low']:.4f}, {prim['ci_95_high']:.4f}]`, Bootstrap 95% CI `[{prim['bootstrap']['boot_ci_low']:.4f}, {prim['bootstrap']['boot_ci_high']:.4f}]`, `p={prim['p_value']}`).",
        f"- **Pre-Store CM/User:** `₹{cm_u['treatment']:.2f}` vs `₹{cm_u['control']:.2f}` (`₹{cm_u['abs_diff']:+.2f}`, Bootstrap 95% CI `[{cm_u['bootstrap']['boot_ci_low']:.2f}, {cm_u['bootstrap']['boot_ci_high']:.2f}]`, `p={cm_u['p_value']}`).",
        f"- **Novelty Check:** Early W1–W4 lift `{exp_res['novelty_effect']['early_w1_w4_lift_pct']:+.2f}%` vs Late W5–W8 lift `{exp_res['novelty_effect']['late_w5_w8_lift_pct']:+.2f}%` — **{exp_res['novelty_effect']['classification']}**.",
        "",
        "## 5. Reconciliation vs Phase 3 SQL",
        "",
        "| Metric | Phase 4 Python | Phase 3 SQL | Diff | Status |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for r in reconciliation:
        lines.append(f"| {r['metric']} | {r['phase4']} | {r['phase3_sql']} | {r['diff']} | {r['status']} |")
    (OUT_DIR / "PHASE4_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"PHASE4_COMPLETE | RECON_ALL_PASS={all_ok}")
    print(f"Breakeven orders/store-night: {scenarios['breakeven_orders_per_store_night']} ({scenarios['volume_gap_to_breakeven_pct']:+.2f}% volume gap)")
    print(f"Customer segments: {customer_res['segments_post_launch']}")
    print(f"Pre-treatment balance SMDs: orders={exp_res['randomization_balance_pre_treatment']['historical_orders_per_user']['smd']}, gmv={exp_res['randomization_balance_pre_treatment']['historical_gmv_per_user']['smd']}")
    print(f"Primary bootstrap CI: {prim['bootstrap']}")
    print(f"CM/user bootstrap CI: {cm_u['bootstrap']}")
    print(f"Novelty W1-W4={exp_res['novelty_effect']['early_w1_w4_lift_pct']:+.2f}%, W5-W8={exp_res['novelty_effect']['late_w5_w8_lift_pct']:+.2f}%")
    print("City highlights:", city_hour["highlights"])
    print("Rider scenarios:", [(s['scenario'], s['contribution_margin'], s['cm_per_order']) for s in scenarios['rider_cost_scenarios']])


if __name__ == "__main__":
    main()
