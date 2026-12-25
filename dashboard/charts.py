"""Reusable Plotly visualization builders for Phase 5 Streamlit dashboard.

Do NOT build the Streamlit dashboard in Phase 4 — these pure functions accept
Phase 4 output dictionaries (`reports/phase4/PHASE4_ANALYTICS.json`) and return
configured `plotly.graph_objects.Figure` instances once `plotly` is installed locally.
"""

from __future__ import annotations

from typing import Any


def _plotly_go() -> Any:
    import plotly.graph_objects as go  # type: ignore[import-not-found]
    return go


def build_city_profitability_chart(cities: list[dict[str, Any]]) -> Any:
    go = _plotly_go()
    names = [c["city"] for c in cities]
    vals = [c["cm_per_order"] for c in cities]
    colors = ["#10B981" if v >= 0 else "#F43F5E" for v in vals]
    fig = go.Figure(go.Bar(x=names, y=vals, marker_color=colors, text=[f"₹{v:.2f}" for v in vals], textposition="outside"))
    fig.update_layout(title="Night Contribution Margin per Order by City (INR)", yaxis_title="CM / Order (₹)", template="plotly_dark")
    fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
    return fig


def build_hourly_cm_chart(night_hours: list[dict[str, Any]]) -> Any:
    go = _plotly_go()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=[h["label"] for h in night_hours], y=[h["cm_per_order"] for h in night_hours], name="CM / Order (₹)", marker_color="#F59E0B"))
    fig.update_layout(title="Contribution Margin per Order by Night Hour (Equal Fixed Cost Split)", yaxis_title="CM / Order (₹)", template="plotly_dark")
    fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
    return fig


def build_weekly_margin_trend_chart(weekly_trend: list[dict[str, Any]]) -> Any:
    go = _plotly_go()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[w["week"] for w in weekly_trend], y=[w["contribution_margin"] for w in weekly_trend], mode="lines+markers", name="Night CM (₹)", line=dict(color="#F43F5E", width=2.5)))
    fig.update_layout(title="Weekly Night Contribution Margin (Weeks 1–8)", yaxis_title="Total CM (₹)", template="plotly_dark")
    fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
    return fig


def build_novelty_effect_chart(weekly_novelty: list[dict[str, Any]]) -> Any:
    go = _plotly_go()
    fig = go.Figure()
    weeks = [w["week"] for w in weekly_novelty]
    fig.add_trace(go.Scatter(x=weeks, y=[w["control_orders_per_user"] for w in weekly_novelty], mode="lines+markers", name="Control", line=dict(color="#94A3B8")))
    fig.add_trace(go.Scatter(x=weeks, y=[w["treatment_orders_per_user"] for w in weekly_novelty], mode="lines+markers", name="Free Delivery", line=dict(color="#F59E0B")))
    fig.update_layout(title="Weekly Night Orders per Assigned User (Novelty Check)", yaxis_title="Orders / Assigned User", template="plotly_dark")
    return fig


def build_rider_cost_scenario_chart(rider_scenarios: list[dict[str, Any]]) -> Any:
    go = _plotly_go()
    fig = go.Figure(go.Bar(
        x=[s["scenario"] for s in rider_scenarios],
        y=[s["contribution_margin"] for s in rider_scenarios],
        marker_color=["#F59E0B" if s["is_actual"] else "#F43F5E" for s in rider_scenarios],
        text=[f"₹{s['contribution_margin']:,.0f}" for s in rider_scenarios],
        textposition="outside",
    ))
    fig.update_layout(title="Hypothetical Rider Cost Scenarios — Total Night CM (INR)", yaxis_title="Total CM (₹)", template="plotly_dark")
    return fig


def build_city_experiment_chart(city_exp: list[dict[str, Any]]) -> Any:
    go = _plotly_go()
    fig = go.Figure(go.Bar(
        x=[c["city"] for c in city_exp],
        y=[c["rel_lift_pct"] for c in city_exp],
        marker_color="#F59E0B",
        text=[f"{c['rel_lift_pct']:+.1f}%" for c in city_exp],
        textposition="outside",
    ))
    fig.update_layout(title="Free-Delivery Lift (%) in Night Orders/User by City", yaxis_title="Relative Lift (%)", template="plotly_dark")
    return fig


def build_experiment_ci_chart(experiment: dict[str, Any]) -> Any:
    go = _plotly_go()
    prim = experiment["primary_outcome_night_orders_per_user"]
    cm_u = experiment["secondary_outcomes_user_level"]["night_cm_pre_store_per_user"]
    fig = go.Figure()
    for idx, (label, d) in enumerate([("Night Orders / User", prim), ("Pre-Store CM / User (₹)", cm_u)]):
        fig.add_trace(go.Scatter(
            x=[label],
            y=[d["abs_diff"]],
            error_y=dict(type="data", symmetric=False, array=[d["ci_95_high"] - d["abs_diff"]], arrayminus=[d["abs_diff"] - d["ci_95_low"]]),
            mode="markers",
            marker=dict(size=10, color="#F59E0B" if idx == 0 else "#F43F5E"),
            name=label,
        ))
    fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
    fig.update_layout(title="Treatment − Control Difference with 95% Confidence Intervals", template="plotly_dark")
    return fig
