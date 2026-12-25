"""Phase 4 Scenario & Sensitivity Analysis module.

Clearly separates hypothetical simulations from actual observed performance.
Models:
- Rider cost +10%, +15%, +20%
- Night order volume ±10%, +20%, +30% (holding fixed store cost constant)
- Free-delivery share 0% (all ₹25 fee), 50% (baseline-like), 100% (all ₹0 fee)
- Night store operating cost ₹1,500 / ₹1,800 / ₹2,300 (actual) / ₹2,800 per store-night
"""

from __future__ import annotations

from typing import Any


def run_scenarios(
    actual_night_econ: dict[str, Any],
    total_store_nights: int,
) -> dict[str, Any]:
    """Simulate financial sensitivity strictly around verified actual post-launch night totals."""
    n = float(actual_night_econ["delivered_orders"])
    nrev = float(actual_night_econ["net_revenue_cost_sheet"])
    rider = float(actual_night_econ["rider_cost"])
    pkg = float(actual_night_econ["packaging_cost"])
    fixed = float(actual_night_econ["store_operating_cost"])
    cm_pre_store = nrev - rider - pkg
    cm_actual = cm_pre_store - fixed
    avg_pre_per_order = cm_pre_store / n if n else 0.0
    breakeven_orders_needed = fixed / avg_pre_per_order if avg_pre_per_order > 0 else None

    rider_scenarios = []
    for pct in (0, 10, 15, 20):
        new_rider = rider * (1.0 + pct / 100.0)
        new_cm = nrev - new_rider - pkg - fixed
        rider_scenarios.append({
            "scenario": "Actual Baseline" if pct == 0 else f"Rider Cost +{pct}%",
            "is_actual": pct == 0,
            "rider_cost": round(new_rider, 2),
            "incremental_cost": round(new_rider - rider, 2),
            "contribution_margin": round(new_cm, 2),
            "cm_per_order": round(new_cm / n, 2) if n else 0.0,
        })

    volume_scenarios = []
    for pct in (-10, 0, 10, 20, 30, 50):
        sim_n = n * (1.0 + pct / 100.0)
        sim_cm = sim_n * avg_pre_per_order - fixed
        volume_scenarios.append({
            "scenario": "Actual Baseline" if pct == 0 else f"Volume {pct:+d}%",
            "is_actual": pct == 0,
            "simulated_orders": round(sim_n),
            "contribution_margin": round(sim_cm, 2),
            "cm_per_order": round(sim_cm / sim_n, 2) if sim_n else 0.0,
        })

    # Delivery fee mix (baseline has ₹25 fee on control orders, ₹0 on free_delivery orders)
    delivery_fees_actual = float(actual_night_econ["delivery_fees"])
    nrev_ex_fee = nrev - delivery_fees_actual
    fee_scenarios = []
    for free_share in (0.0, 0.25, 0.50, 0.75, 1.0):
        sim_fees = n * (1.0 - free_share) * 25.0
        sim_cm = nrev_ex_fee + sim_fees - rider - pkg - fixed
        fee_scenarios.append({
            "scenario": f"{int(free_share * 100)}% Free-Delivery Orders",
            "is_actual": False,
            "simulated_delivery_fees": round(sim_fees, 2),
            "contribution_margin": round(sim_cm, 2),
            "cm_per_order": round(sim_cm / n, 2) if n else 0.0,
        })

    store_cost_scenarios = []
    for rate in (1500.0, 1800.0, 2000.0, 2300.0, 2800.0):
        sim_fixed = total_store_nights * rate
        sim_cm = cm_pre_store - sim_fixed
        store_cost_scenarios.append({
            "scenario": f"₹{int(rate):,}/store-night" + (" (Actual)" if rate == 2300.0 else ""),
            "is_actual": rate == 2300.0,
            "fixed_store_cost": round(sim_fixed, 2),
            "contribution_margin": round(sim_cm, 2),
            "cm_per_order": round(sim_cm / n, 2) if n else 0.0,
        })

    return {
        "disclaimer": "All non-baseline rows are hypothetical sensitivity simulations, NOT actual historical performance.",
        "baseline_actual_cm": round(cm_actual, 2),
        "baseline_actual_cm_per_order": round(cm_actual / n, 2) if n else 0.0,
        "avg_cm_pre_store_per_order": round(avg_pre_per_order, 2),
        "breakeven_total_orders_needed": round(breakeven_orders_needed) if breakeven_orders_needed else None,
        "breakeven_orders_per_store_night": round(breakeven_orders_needed / total_store_nights, 2) if breakeven_orders_needed else None,
        "volume_gap_to_breakeven_pct": round((breakeven_orders_needed / n - 1.0) * 100.0, 2) if (breakeven_orders_needed and n) else None,
        "rider_cost_scenarios": rider_scenarios,
        "volume_scenarios": volume_scenarios,
        "free_delivery_mix_scenarios": fee_scenarios,
        "store_cost_scenarios": store_cost_scenarios,
    }
