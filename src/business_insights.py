"""Phase 4 Evidence-Based Business Insights generator.

Separates Observed Facts, Statistical Findings, Possible Explanations, Hypotheses,
and Operational Considerations. Explicitly defers the final Continue/Modify/Stop
strategic decision to Phase 7 per project brief.
"""

from __future__ import annotations

from typing import Any


def build_insights_and_bonus_answers(
    night_econ: dict[str, Any],
    day_econ: dict[str, Any],
    city_hour: dict[str, Any],
    customers: dict[str, Any],
    experiment: dict[str, Any],
    scenarios: dict[str, Any],
    spine: dict[str, Any],
) -> list[dict[str, Any]]:
    seg = customers["segments_post_launch"]
    freq = customers["frequency_summary"]
    gmv_conc = customers["gmv_concentration"]
    prim = experiment["primary_outcome_night_orders_per_user"]
    cm_u = experiment["secondary_outcomes_user_level"]["night_cm_pre_store_per_user"]
    nov = experiment["novelty_effect"]
    cities = city_hour["cities"]
    worst_city = city_hour["highlights"]["least_profitable_city"]
    best_city = city_hour["highlights"]["most_profitable_city"]
    worst_store = spine["store_ranking"][0]
    best_hr = city_hour["highlights"]["most_profitable_night_hour"]
    rider20 = next(s for s in scenarios["rider_cost_scenarios"] if "+20%" in s["scenario"])
    wk1 = spine["weekly_trend"][0]
    wk8 = spine["weekly_trend"][-1]

    return [
        {
            "id": "INS-01",
            "topic": "Night Owl Financial Sustainability",
            "observed_fact": (
                f"Post-launch night delivered orders ({night_econ['delivered_orders']:,}) generated "
                f"₹{night_econ['net_revenue_cost_sheet']:,.2f} net revenue against ₹{night_econ['rider_cost']:,.2f} rider, "
                f"₹{night_econ['packaging_cost']:,.2f} packaging, and ₹{night_econ['store_operating_cost']:,.2f} fixed store costs, "
                f"resulting in ₹{night_econ['contribution_margin']:,.2f} total CM (₹{night_econ['cm_per_order']:,.2f}/order)."
            ),
            "statistical_finding": f"Requires ~{scenarios['breakeven_orders_per_store_night']} orders/store-night ({scenarios['volume_gap_to_breakeven_pct']:+.1f}% volume lift) at current unit economics to break even.",
            "possible_explanation": "Fixed night store operating cost (₹2,300/store-night) averages ₹70.23/order versus only ₹48.71/order pre-store contribution margin.",
            "financial_impact": f"Current run-rate loss is ₹{abs(night_econ['contribution_margin']) / 8:,.0f}/week across 16 stores.",
            "consideration": "Prioritize store-level density, fee recovery, and variable-cost discipline before considering expansion (final Continue/Modify/Stop deferred to Phase 7).",
        },
        {
            "id": "INS-02",
            "topic": "City Profitability Divergence",
            "observed_fact": (
                f"{best_city} is closest to breakeven (₹{city_hour['highlights']['most_profitable_city_cm_per_order']:,.2f}/order), "
                f"whereas {worst_city} (₹{city_hour['highlights']['least_profitable_city_cm_per_order']:,.2f}/order) and Gurugram "
                f"drive the majority of losses."
            ),
            "statistical_finding": "All 4 cities post negative night CM after fixed store costs; order density per store-night explains nearly all per-order margin dispersion.",
            "possible_explanation": f"Higher store throughput in Bengaluru & Mumbai spreads ₹2,300/night across roughly 2× more orders than Hyderabad/Gurugram.",
            "financial_impact": f"Weakest single store ({worst_store['store_id']}, {worst_store['city']}) lost ₹{abs(worst_store['contribution_margin']):,.2f} over 56 nights ({worst_store['avg_orders_per_night']} orders/night).",
            "consideration": "Evaluate selective city/store hours or hub consolidation rather than uniform 4-store-per-city coverage.",
        },
        {
            "id": "INS-03",
            "topic": "Free-Delivery Experiment Trade-off",
            "observed_fact": (
                f"Treatment (`free_delivery`) averaged {prim['treatment']:.4f} night orders/user vs {prim['control']:.4f} control "
                f"({prim['rel_lift_pct']:+.2f}% lift, 95% CI [{prim['ci_95_low']:.4f}, {prim['ci_95_high']:.4f}]). "
                f"Pre-store CM/user dropped from ₹{cm_u['control']:.2f} to ₹{cm_u['treatment']:.2f}."
            ),
            "statistical_finding": (
                f"Pre-treatment randomization balanced (SRM p={experiment['population']['srm']['p_value']}; SMDs < 0.02). "
                f"Orders/user lift p={prim['p_value']}; CM/user drop p={cm_u['p_value']} (both significant at α=0.05; bootstrap CI confirms)."
            ),
            "possible_explanation": "Waiving the ₹25 delivery fee encourages repeat ordering, but 22% goods margin on smaller night baskets (₹475 AOV) does not offset ₹25 fee loss + ₹65 variable cost on subsidized orders.",
            "financial_impact": f"Net pre-store margin erosion of ₹{abs(cm_u['abs_diff']):.2f} per assigned user in treatment.",
            "consideration": "Test conditional free delivery (minimum order value threshold) rather than unconditional ₹0 fee.",
        },
        {
            "id": "INS-04",
            "topic": "Novelty vs Sustained Lift (8-Week Limit)",
            "observed_fact": f"Early W1–W4 treatment lift was {nov['early_w1_w4_lift_pct']:+.2f}% vs late W5–W8 lift of {nov['late_w5_w8_lift_pct']:+.2f}%.",
            "statistical_finding": f"Classification: {nov['classification']}.",
            "possible_explanation": "Customers respond consistently while free delivery stays active; behavior without the incentive was not observed in this dataset.",
            "financial_impact": "Ongoing subsidies remain margin-negative across all 8 weeks.",
            "consideration": "Run a holdback / incentive-removal test before assuming habit permanence.",
        },
        {
            "id": "INS-05",
            "topic": "Customer Overlap, Repeat & Refund Quality",
            "observed_fact": (
                f"{seg['pct_night_customers_also_ordering_day']:.2f}% of night customers also order daytime; "
                f"repeat night customers generate {gmv_conc['repeat_night_gmv_share_pct']:.2f}% of night GMV. "
                f"Night refund rate ({night_econ['refund_rate_pct']:.2f}%) exceeds daytime ({day_econ['refund_rate_pct']:.2f}%)."
            ),
            "statistical_finding": f"Both-day-and-night customers average {freq['avg_total_orders_both_day_night_customer']} total post-launch orders vs {freq['avg_total_orders_day_only_customer']} for day-only customers (observational correlation, not causation).",
            "possible_explanation": "Higher night refund rate despite faster on-time SLA (80.31% vs 66.58%) warrants checking item-availability/picking accuracy on late shifts.",
            "financial_impact": f"Night refunded GMV totals ₹{night_econ['refunded_gmv']:,.2f} across 56 nights.",
            "consideration": "Audit late-night inventory/packing accuracy to reduce avoidable refunds.",
        },
        {
            "id": "INS-06",
            "topic": "Rider Cost Sensitivity & Peak Night Hour",
            "observed_fact": f"Most profitable night hour (under equal 25% store-cost split) is {best_hr} (₹{city_hour['highlights']['most_profitable_night_hour_cm_per_order']:,.2f}/order). Weekly trend moved from Week 1 CM ₹{wk1['contribution_margin']:,.2f} to Week 8 CM ₹{wk8['contribution_margin']:,.2f}.",
            "statistical_finding": "Pure scenario modeling (not historical actuals).",
            "possible_explanation": "High rider base rate (₹58/order during 00:00–03:59 IST) makes profitability acutely sensitive to courier inflation.",
            "financial_impact": f"A hypothetical +20% rider cost increase worsens night CM to ₹{rider20['contribution_margin']:,.2f} (₹{rider20['cm_per_order']:,.2f}/order).",
            "consideration": "Track courier batching and peak-hour payout caps alongside volume growth.",
        },
    ]
