import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  Briefcase,
  CheckCircle2,
  Lightbulb,
  SlidersHorizontal,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

interface ModelComparisonRow {
  model: string;
  params: Record<string, number>;
  mae: number;
  rmse: number;
  mape_pct: number;
}

interface BacktestPoint {
  date: string;
  actual: number;
  predicted: number;
  error: number;
}

interface HistoricalPoint {
  date: string;
  orders: number;
}

interface ForecastPoint {
  date: string;
  predicted_orders: number;
  lower_90: number;
  upper_90: number;
}

interface ForecastSeries {
  supported: boolean;
  validation_method: string;
  history_start: string;
  history_end: string;
  history_days: number;
  history_total_orders: number;
  avg_daily_actual: number;
  selected_model: string;
  selected_model_mae: number;
  selected_model_rmse: number;
  selected_model_mape_pct: number;
  models_compared: ModelComparisonRow[];
  backtest_actual_vs_predicted: BacktestPoint[];
  trend: {
    direction: string;
    ols_slope_orders_per_day: number;
    first_7d_avg: number;
    last_7d_avg: number;
    first_to_last_7d_pct: number;
  };
  forecast_start: string;
  forecast_end: string;
  forecast_28d_total: number;
  forecast_daily_avg: number;
  forecast_28d_lower_90: number;
  forecast_28d_upper_90: number;
  historical_daily: HistoricalPoint[];
  daily_forecast: ForecastPoint[];
  limitations: string;
}

interface ScenarioRow {
  group: string;
  scenario: string;
  is_actual: boolean;
  orders: number;
  expected_revenue: number;
  rider_cost: number;
  packaging_cost: number;
  fixed_store_cost: number;
  total_operating_costs: number;
  contribution_margin: number;
  cm_per_order: number;
  change_vs_actual_cm: number;
  change_vs_actual_cm_per_order: number;
  assumption_note: string;
}

interface BaselineEconomics {
  night_orders: number;
  store_nights: number;
  gmv: number;
  discounts: number;
  delivery_fees: number;
  net_revenue: number;
  rider_cost: number;
  packaging_cost: number;
  fixed_store_cost: number;
  total_operating_costs: number;
  contribution_margin: number;
  cm_per_order: number;
  avg_pre_store_cm_per_order: number;
  breakeven_total_orders: number;
  breakeven_orders_per_store_night: number;
  volume_gap_to_breakeven_pct: number;
}

interface InsightItem {
  id: string;
  category: string;
  finding: string;
  supporting_evidence: string;
  business_impact: string;
  suggested_action: string;
  limitation: string;
}

interface CfoQuestion {
  number: number;
  question: string;
  verdict: string;
  answer: string;
}

interface Phase7Payload {
  meta: {
    phase: string;
    generated_on: string;
    data_window: string;
    backend: string;
  };
  forecasting: {
    backend: string;
    overall: ForecastSeries;
    by_city: Record<string, ForecastSeries>;
  };
  scenarios: {
    disclaimer: string;
    baseline: BaselineEconomics;
    rider_cost_increase: ScenarioRow[];
    order_growth: ScenarioRow[];
    order_decline: ScenarioRow[];
    fee_and_discount_changes: ScenarioRow[];
  };
  insights: InsightItem[];
  cfo_summary: {
    overall_conclusion: string;
    evidence_assessment: string;
    executive_rationale: string;
    questions: CfoQuestion[];
  };
}

type SubTab = 'forecasting' | 'scenarios' | 'insights' | 'cfo';

const formatINR = (val: number, decimals = 0): string => {
  const sign = val < 0 ? '-' : '';
  const abs = Math.abs(val);
  return `${sign}₹${abs.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
};

const formatCompactINR = (val: number): string => {
  const sign = val < 0 ? '-' : '';
  const abs = Math.abs(val);
  if (abs >= 100000) return `${sign}₹${(abs / 100000).toFixed(2)}L`;
  if (abs >= 1000) return `${sign}₹${(abs / 1000).toFixed(1)}K`;
  return formatINR(val, 0);
};

const shortDate = (iso: string): string => {
  const d = new Date(`${iso}T00:00:00Z`);
  return d.toLocaleDateString('en-IN', { month: 'short', day: 'numeric', timeZone: 'UTC' });
};

export default function Phase7View() {
  const [data, setData] = useState<Phase7Payload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [subTab, setSubTab] = useState<SubTab>('forecasting');
  const [selectedCity, setSelectedCity] = useState<string>('Overall');

  // Interactive hypothetical simulator state
  const [riderPct, setRiderPct] = useState<number>(0);
  const [volumePct, setVolumePct] = useState<number>(0);
  const [feeDelta, setFeeDelta] = useState<number>(0);
  const [discountCutPct, setDiscountCutPct] = useState<number>(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetch('/api/phase7/data')
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}: Unable to load Phase 7 analytics`);
        return (await res.json()) as Phase7Payload;
      })
      .then((json) => {
        if (active) {
          setData(json);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load Phase 7 data');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const activeSeries: ForecastSeries | null = useMemo(() => {
    if (!data) return null;
    if (selectedCity === 'Overall') return data.forecasting.overall;
    return data.forecasting.by_city[selectedCity] ?? null;
  }, [data, selectedCity]);

  const combinedChartData = useMemo(() => {
    if (!activeSeries) return [];
    const btMap = new Map(activeSeries.backtest_actual_vs_predicted.map((b) => [b.date, b.predicted]));
    const hist = activeSeries.historical_daily.map((h) => ({
      date: shortDate(h.date),
      rawDate: h.date,
      actual: h.orders,
      backtest: btMap.get(h.date) ?? null,
      forecast: null as number | null,
      bandRange: null as [number, number] | null,
    }));
    const fc = activeSeries.daily_forecast.map((f) => ({
      date: shortDate(f.date),
      rawDate: f.date,
      actual: null as number | null,
      backtest: null as number | null,
      forecast: f.predicted_orders,
      bandRange: [f.lower_90, f.upper_90] as [number, number],
    }));
    return [...hist, ...fc];
  }, [activeSeries]);

  const customSim = useMemo(() => {
    if (!data) return null;
    const b = data.scenarios.baseline;
    const simOrders = Math.round(b.night_orders * (1 + volumePct / 100));
    const scaleFactor = b.night_orders > 0 ? simOrders / b.night_orders : 1;
    const baseRev = b.net_revenue * scaleFactor;
    const feeLift = simOrders * feeDelta;
    // Matches Phase 7 cost-sheet formula: net revenue captures 22% of saved discount
    const discSavings = b.discounts * scaleFactor * (discountCutPct / 100) * 0.22;
    const expRev = baseRev + feeLift + discSavings;
    const simRider = b.rider_cost * scaleFactor * (1 + riderPct / 100);
    const simPkg = b.packaging_cost * scaleFactor;
    const fixed = b.fixed_store_cost;
    const totalCost = simRider + simPkg + fixed;
    const cm = expRev - totalCost;
    const cmPerOrder = simOrders > 0 ? cm / simOrders : 0;
    return {
      orders: simOrders,
      revenue: expRev,
      riderCost: simRider,
      packagingCost: simPkg,
      fixedCost: fixed,
      totalCost,
      cm,
      cmPerOrder,
      deltaCm: cm - b.contribution_margin,
    };
  }, [data, riderPct, volumePct, feeDelta, discountCutPct]);

  const scenarioComparisonBars = useMemo(() => {
    if (!data) return [];
    const pick = [
      { label: 'Actual Baseline', cm: data.scenarios.baseline.contribution_margin, actual: true },
      { label: 'Rider +10%', cm: data.scenarios.rider_cost_increase[1]?.contribution_margin ?? 0, actual: false },
      { label: 'Rider +20%', cm: data.scenarios.rider_cost_increase[3]?.contribution_margin ?? 0, actual: false },
      { label: 'Orders +20%', cm: data.scenarios.order_growth[3]?.contribution_margin ?? 0, actual: false },
      { label: 'Orders -20%', cm: data.scenarios.order_decline[2]?.contribution_margin ?? 0, actual: false },
      {
        label: 'No Free Deliv.',
        cm: data.scenarios.fee_and_discount_changes[1]?.contribution_margin ?? 0,
        actual: false,
      },
      {
        label: '100% Free Deliv.',
        cm: data.scenarios.fee_and_discount_changes[4]?.contribution_margin ?? 0,
        actual: false,
      },
    ];
    return pick;
  }, [data]);

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-400">
        Loading Phase 7 advanced forecasting, scenarios, insights, and CFO summary…
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-xl border border-rose-800/60 bg-rose-950/30 p-6 text-sm text-rose-200">
        {error ?? 'Phase 7 analytics payload unavailable.'}
      </div>
    );
  }

  const cities = ['Overall', ...Object.keys(data.forecasting.by_city)];

  return (
    <div className="space-y-6">
      {/* Executive Banner */}
      <section className="rounded-xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-800/60 p-6">
        <div className="space-y-2 max-w-3xl">
          <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
            Phase 7 · Advanced Forecasting, Scenarios &amp; CFO Decision Pack
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            {data.cfo_summary.overall_conclusion}
          </h1>
          <p className="text-sm leading-relaxed text-slate-300">
            {data.cfo_summary.executive_rationale}
          </p>
          <div className="pt-1 text-xs text-slate-400">
            Window: {data.meta.data_window} · Evidence: <span className="text-slate-200 font-medium">{data.cfo_summary.evidence_assessment}</span> · Backend: {data.meta.backend}
          </div>
        </div>
      </section>

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        {(
          [
            { id: 'forecasting', label: 'Demand Forecasting', icon: BarChart3 },
            { id: 'scenarios', label: 'Scenario Analysis', icon: SlidersHorizontal },
            { id: 'insights', label: 'AI Insights (9)', icon: Lightbulb },
            { id: 'cfo', label: 'CFO Summary (9 Qs)', icon: Briefcase },
          ] as const
        ).map(({ id, label, icon: Icon }) => {
          const active = subTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setSubTab(id)}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition-colors ${
                active
                  ? 'bg-amber-500 text-slate-950'
                  : 'border border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-600 hover:text-white'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: FORECASTING */}
      {subTab === 'forecasting' && activeSeries && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-white">4-Week Night Demand Forecast</h2>
              <p className="text-xs text-slate-400">{activeSeries.validation_method}</p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {cities.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setSelectedCity(c)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    selectedCity === c
                      ? 'bg-slate-100 text-slate-950'
                      : 'border border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500'
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Selected Model (Lowest RMSE)</div>
              <div className="mt-1 text-base font-bold text-white">{activeSeries.selected_model}</div>
              <div className="mt-1 text-xs text-amber-400">
                RMSE {activeSeries.selected_model_rmse.toFixed(2)} · MAE {activeSeries.selected_model_mae.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Holdout MAPE</div>
              <div className="mt-1 text-2xl font-bold text-white">
                {activeSeries.selected_model_mape_pct.toFixed(2)}%
              </div>
              <div className="mt-1 text-xs text-slate-400">14-day chronological test window</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">28-Day Forecast (Projection)</div>
              <div className="mt-1 text-2xl font-bold text-white">
                {Math.round(activeSeries.forecast_28d_total).toLocaleString('en-IN')}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                90% band: {Math.round(activeSeries.forecast_28d_lower_90).toLocaleString('en-IN')}–
                {Math.round(activeSeries.forecast_28d_upper_90).toLocaleString('en-IN')}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Demand Trend (W1 → W8)</div>
              <div className="mt-1 flex items-center gap-1.5 text-xl font-bold text-white capitalize">
                {activeSeries.trend.direction === 'decreasing' ? (
                  <TrendingDown className="h-5 w-5 text-rose-400" />
                ) : (
                  <TrendingUp className="h-5 w-5 text-emerald-400" />
                )}
                {activeSeries.trend.direction}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {activeSeries.trend.first_to_last_7d_pct > 0 ? '+' : ''}
                {activeSeries.trend.first_to_last_7d_pct.toFixed(2)}% ({activeSeries.trend.ols_slope_orders_per_day.toFixed(3)}/day)
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white">
                Historical Actuals, Chronological Backtest & 28-Day Projection ({selectedCity})
              </h3>
              <span className="text-[11px] text-amber-400">
                Projection window: {activeSeries.forecast_start} → {activeSeries.forecast_end} (Hypothetical)
              </span>
            </div>
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={combinedChartData} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} interval={6} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '8px',
                      fontSize: '12px',
                      color: '#f8fafc',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Area
                    type="monotone"
                    dataKey="bandRange"
                    name="90% Forecast Band"
                    fill="#f59e0b"
                    fillOpacity={0.14}
                    stroke="none"
                  />
                  <Line
                    type="monotone"
                    dataKey="actual"
                    name="Actual Night Orders"
                    stroke="#38bdf8"
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="backtest"
                    name="Holdout Predicted"
                    stroke="#a78bfa"
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    dot={false}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="forecast"
                    name="28-Day Forecast"
                    stroke="#f59e0b"
                    strokeWidth={2.5}
                    strokeDasharray="5 3"
                    dot={false}
                    connectNulls={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-3 text-xs text-slate-400">{activeSeries.limitations}</p>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 overflow-x-auto">
              <h3 className="mb-3 text-sm font-semibold text-white">
                Model Validation Comparison ({selectedCity})
              </h3>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="pb-2 pr-3 font-medium">Model</th>
                    <th className="pb-2 pr-3 text-right font-medium">MAE</th>
                    <th className="pb-2 pr-3 text-right font-medium">RMSE</th>
                    <th className="pb-2 text-right font-medium">MAPE</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {activeSeries.models_compared.map((m) => {
                    const winner = m.model === activeSeries.selected_model;
                    return (
                      <tr key={m.model} className={winner ? 'bg-amber-500/10 text-white' : 'text-slate-300'}>
                        <td className="py-2.5 pr-3 font-medium">
                          {m.model} {winner && <span className="ml-1 text-[10px] text-amber-400">(Winner)</span>}
                        </td>
                        <td className="py-2.5 pr-3 text-right">{m.mae.toFixed(2)}</td>
                        <td className="py-2.5 pr-3 text-right">{m.rmse.toFixed(2)}</td>
                        <td className="py-2.5 text-right">{m.mape_pct.toFixed(2)}%</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 overflow-x-auto">
              <h3 className="mb-3 text-sm font-semibold text-white">City-Wise 28-Day Forecast Summary</h3>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="pb-2 pr-3 font-medium">City</th>
                    <th className="pb-2 pr-3 font-medium">Winning Model</th>
                    <th className="pb-2 pr-3 text-right font-medium">RMSE</th>
                    <th className="pb-2 pr-3 text-right font-medium">28d Forecast</th>
                    <th className="pb-2 text-right font-medium">Trend</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 text-slate-300">
                  {Object.entries(data.forecasting.by_city).map(([city, s]) => (
                    <tr key={city} className={selectedCity === city ? 'bg-slate-800/60 text-white' : ''}>
                      <td className="py-2.5 pr-3 font-medium">{city}</td>
                      <td className="py-2.5 pr-3">{s.selected_model}</td>
                      <td className="py-2.5 pr-3 text-right">{s.selected_model_rmse.toFixed(2)}</td>
                      <td className="py-2.5 pr-3 text-right">{Math.round(s.forecast_28d_total).toLocaleString('en-IN')}</td>
                      <td className="py-2.5 text-right capitalize">{s.trend.direction}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: SCENARIOS */}
      {subTab === 'scenarios' && customSim && (
        <div className="space-y-6">
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-100">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
            <span>
              <strong>Hypothetical Simulations:</strong> {data.scenarios.disclaimer}
            </span>
          </div>

          {/* Interactive Custom Simulator */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">Interactive Unit Economics Simulator</h2>
                <p className="text-xs text-slate-400">
                  Adjust assumptions against actual baseline ({data.scenarios.baseline.night_orders.toLocaleString('en-IN')} orders,{' '}
                  {formatINR(data.scenarios.baseline.contribution_margin, 2)} CM)
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setRiderPct(0);
                  setVolumePct(0);
                  setFeeDelta(0);
                  setDiscountCutPct(0);
                }}
                className="rounded-md border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:border-amber-500 hover:text-white"
              >
                Reset to Actuals
              </button>
            </div>

            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-4">
              <label className="block space-y-1.5 text-xs">
                <div className="flex justify-between text-slate-300">
                  <span>Rider Cost Change</span>
                  <span className="font-semibold text-amber-400">{riderPct > 0 ? `+${riderPct}%` : `${riderPct}%`}</span>
                </div>
                <input
                  type="range"
                  min={-20}
                  max={30}
                  step={5}
                  value={riderPct}
                  onChange={(e) => setRiderPct(Number(e.target.value))}
                  className="w-full accent-amber-500"
                />
              </label>

              <label className="block space-y-1.5 text-xs">
                <div className="flex justify-between text-slate-300">
                  <span>Order Volume Change</span>
                  <span className="font-semibold text-amber-400">{volumePct > 0 ? `+${volumePct}%` : `${volumePct}%`}</span>
                </div>
                <input
                  type="range"
                  min={-30}
                  max={60}
                  step={5}
                  value={volumePct}
                  onChange={(e) => setVolumePct(Number(e.target.value))}
                  className="w-full accent-amber-500"
                />
              </label>

              <label className="block space-y-1.5 text-xs">
                <div className="flex justify-between text-slate-300">
                  <span>Avg Delivery Fee Delta</span>
                  <span className="font-semibold text-amber-400">{feeDelta >= 0 ? `+₹${feeDelta}` : `-₹${Math.abs(feeDelta)}`}</span>
                </div>
                <input
                  type="range"
                  min={-15}
                  max={30}
                  step={5}
                  value={feeDelta}
                  onChange={(e) => setFeeDelta(Number(e.target.value))}
                  className="w-full accent-amber-500"
                />
              </label>

              <label className="block space-y-1.5 text-xs">
                <div className="flex justify-between text-slate-300">
                  <span>Discount Cut</span>
                  <span className="font-semibold text-amber-400">{discountCutPct}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={10}
                  value={discountCutPct}
                  onChange={(e) => setDiscountCutPct(Number(e.target.value))}
                  className="w-full accent-amber-500"
                />
              </label>
            </div>

            <div className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-800 pt-4 sm:grid-cols-4">
              <div>
                <div className="text-[11px] text-slate-400">Projected Orders</div>
                <div className="text-lg font-bold text-white">{customSim.orders.toLocaleString('en-IN')}</div>
              </div>
              <div>
                <div className="text-[11px] text-slate-400">Expected Revenue</div>
                <div className="text-lg font-bold text-white">{formatCompactINR(customSim.revenue)}</div>
              </div>
              <div>
                <div className="text-[11px] text-slate-400">Total Operating Cost</div>
                <div className="text-lg font-bold text-white">{formatCompactINR(customSim.totalCost)}</div>
              </div>
              <div>
                <div className="text-[11px] text-slate-400">Simulated Night CM</div>
                <div className={`text-lg font-bold ${customSim.cm >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {formatCompactINR(customSim.cm)} ({formatINR(customSim.cmPerOrder, 2)}/ord)
                </div>
              </div>
            </div>
          </section>

          {/* Bar Chart Comparison */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
            <h3 className="mb-3 text-sm font-semibold text-white">
              Total Night Contribution Margin Across Key Scenarios (Hypothetical vs Actual)
            </h3>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={scenarioComparisonBars} margin={{ top: 10, right: 20, left: 10, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="label" tick={{ fill: '#cbd5e1', fontSize: 11 }} />
                  <YAxis tickFormatter={(v: number) => formatCompactINR(v)} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <Tooltip
                    formatter={(val: unknown) => [formatINR(Number(val), 2), 'Contribution Margin']}
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '8px',
                      fontSize: '12px',
                      color: '#f8fafc',
                    }}
                  />
                  <ReferenceLine y={0} stroke="#64748b" />
                  <Bar dataKey="cm" radius={[4, 4, 0, 0]}>
                    {scenarioComparisonBars.map((entry, idx) => (
                      <Cell
                        key={`cell-${idx}`}
                        fill={entry.actual ? '#38bdf8' : entry.cm > data.scenarios.baseline.contribution_margin ? '#10b981' : '#f43f5e'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* 4 Structured Scenario Tables */}
          {(
            [
              { title: 'Scenario 1: Rider Cost Increase', rows: data.scenarios.rider_cost_increase },
              { title: 'Scenario 2: Night Order Growth', rows: data.scenarios.order_growth },
              { title: 'Scenario 3: Order Volume Decline', rows: data.scenarios.order_decline },
              { title: 'Scenario 4: Delivery Fee & Discount Changes', rows: data.scenarios.fee_and_discount_changes },
            ] as const
          ).map((block) => (
            <section key={block.title} className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 overflow-x-auto">
              <h3 className="mb-3 text-sm font-semibold text-white">{block.title}</h3>
              <table className="w-full min-w-[700px] text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="pb-2 pr-3 font-medium">Scenario</th>
                    <th className="pb-2 pr-3 text-right font-medium">Orders</th>
                    <th className="pb-2 pr-3 text-right font-medium">Exp. Revenue</th>
                    <th className="pb-2 pr-3 text-right font-medium">Op. Costs</th>
                    <th className="pb-2 pr-3 text-right font-medium">Night CM</th>
                    <th className="pb-2 pr-3 text-right font-medium">CM / Order</th>
                    <th className="pb-2 text-right font-medium">Δ vs Actual CM</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {block.rows.map((r) => (
                    <tr key={r.scenario} className={r.is_actual ? 'bg-sky-500/10 text-white' : 'text-slate-300'}>
                      <td className="py-2.5 pr-3 font-medium">{r.scenario}</td>
                      <td className="py-2.5 pr-3 text-right">{r.orders.toLocaleString('en-IN')}</td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(r.expected_revenue, 0)}</td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(r.total_operating_costs, 0)}</td>
                      <td className={`py-2.5 pr-3 text-right font-semibold ${r.contribution_margin >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {formatINR(r.contribution_margin, 0)}
                      </td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(r.cm_per_order, 2)}</td>
                      <td className={`py-2.5 text-right ${r.change_vs_actual_cm > 0 ? 'text-emerald-400' : r.change_vs_actual_cm < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
                        {r.change_vs_actual_cm === 0 ? '—' : `${r.change_vs_actual_cm > 0 ? '+' : ''}${formatINR(r.change_vs_actual_cm, 0)}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ))}
        </div>
      )}

      {/* TAB 3: 9 AI INSIGHTS */}
      {subTab === 'insights' && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {data.insights.map((ins) => (
            <article key={ins.id} className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-amber-400">
                  {ins.category}
                </span>
                <span className="font-mono text-[11px] text-slate-500">{ins.id}</span>
              </div>
              <h3 className="text-sm font-semibold text-white leading-snug">{ins.finding}</h3>
              <dl className="space-y-2 text-xs text-slate-300">
                <div>
                  <dt className="font-semibold text-slate-400">Supporting Evidence</dt>
                  <dd className="mt-0.5">{ins.supporting_evidence}</dd>
                </div>
                <div>
                  <dt className="font-semibold text-slate-400">Business Impact</dt>
                  <dd className="mt-0.5">{ins.business_impact}</dd>
                </div>
                <div>
                  <dt className="font-semibold text-emerald-400">Suggested Action</dt>
                  <dd className="mt-0.5 text-slate-200">{ins.suggested_action}</dd>
                </div>
                <div className="rounded-md border border-slate-800 bg-slate-950/50 p-2.5">
                  <dt className="font-semibold text-amber-400/90">Limitation</dt>
                  <dd className="mt-0.5 text-slate-400">{ins.limitation}</dd>
                </div>
              </dl>
            </article>
          ))}
        </div>
      )}

      {/* TAB 4: CFO DECISION SUMMARY */}
      {subTab === 'cfo' && (
        <div className="space-y-4">
          {data.cfo_summary.questions.map((q) => (
            <div key={q.number} className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <h3 className="text-sm font-semibold text-white">
                  {q.number}. {q.question}
                </h3>
                <span className="inline-flex items-center gap-1.5 w-fit rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-[11px] font-semibold text-amber-300 whitespace-nowrap">
                  <CheckCircle2 className="h-3 w-3" />
                  {q.verdict}
                </span>
              </div>
              <p className="mt-2.5 text-xs leading-relaxed text-slate-300">{q.answer}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
