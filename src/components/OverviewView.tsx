import { useEffect, useMemo, useState } from 'react';
import {
  Clock,
  FlaskConical,
  IndianRupee,
  PackageCheck,
  Repeat,
  TrendingDown,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { analyticsData, formatCount, formatINR } from '../utils/format';
import ExactAiWidget from './ExactAiWidget';

interface Phase7ForecastSnippet {
  forecasting?: {
    overall?: {
      selected_model: string;
      selected_model_mape_pct: number;
      forecast_28d_total: number;
      forecast_daily_avg: number;
      forecast_28d_lower_90: number;
      forecast_28d_upper_90: number;
      historical_daily: { date: string; orders: number }[];
      daily_forecast: { date: string; predicted_orders: number; lower_90: number; upper_90: number }[];
    };
  };
}

const DONUT_COLORS = ['#6366F1', '#38BDF8', '#14B8A6', '#F59E0B'];
const FUNNEL_COLORS = ['#6366F1', '#3B82F6', '#14B8A6', '#F59E0B', '#22C55E'];

const CITY_BADGE: Record<string, string> = {
  Bengaluru: 'BL',
  Mumbai: 'MU',
  Gurugram: 'GG',
  Hyderabad: 'HY',
};

const shortDay = (iso: string) => {
  const d = new Date(`${iso}T00:00:00Z`);
  return d.toLocaleDateString('en-IN', { month: 'short', day: 'numeric', timeZone: 'UTC' });
};

export default function OverviewView({
  onOpenAssistant,
  onOpenReports,
}: {
  onOpenAssistant?: () => void;
  onOpenReports?: () => void;
}) {
  const [phase7, setPhase7] = useState<Phase7ForecastSnippet | null>(null);

  useEffect(() => {
    let active = true;
    fetch('/api/phase7/data')
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (active && j) setPhase7(j as Phase7ForecastSnippet);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const kpis = analyticsData.overview_kpis;
  const nightEcon = analyticsData.unit_economics.night_post_launch;
  const postLaunchDays = useMemo(
    () => analyticsData.daily_trend.filter((d) => d.is_complete_operating_day && d.is_post_launch),
    [],
  );
  const preLaunchDays = useMemo(
    () => analyticsData.daily_trend.filter((d) => d.is_complete_operating_day && !d.is_post_launch),
    [],
  );
  const cities = useMemo(
    () => [...analyticsData.city_night_summary].sort((a, b) => b.gmv - a.gmv),
    [],
  );
  const nightHours = useMemo(
    () => analyticsData.hourly_profile.filter((h) => h.is_night),
    [],
  );

  const revenueOverTime = useMemo(() => {
    // Compare last 28 post-launch nights vs prior 28 post-launch nights (clean symmetric series)
    const first28 = postLaunchDays.slice(0, 28);
    const last28 = postLaunchDays.slice(28, 56);
    return last28.map((d, i) => ({
      date: shortDay(d.date),
      current: Math.round(d.night_gmv),
      previous: Math.round(first28[i]?.night_gmv ?? 0),
    }));
  }, [postLaunchDays]);

  const current28Gmv = useMemo(
    () => revenueOverTime.reduce((s, r) => s + r.current, 0),
    [revenueOverTime],
  );
  const prev28Gmv = useMemo(
    () => revenueOverTime.reduce((s, r) => s + r.previous, 0),
    [revenueOverTime],
  );
  const diff28Gmv = current28Gmv - prev28Gmv;
  const pct28Gmv = prev28Gmv > 0 ? (diff28Gmv / prev28Gmv) * 100 : 0;

  const sparkOrders = useMemo(
    () => postLaunchDays.slice(-16).map((d, i) => ({ i, v: d.night_orders + d.day_orders })),
    [postLaunchDays],
  );
  const sparkGmv = useMemo(
    () => postLaunchDays.slice(-16).map((d, i) => ({ i, v: Math.round(d.night_gmv) })),
    [postLaunchDays],
  );
  const sparkCm = useMemo(
    () => postLaunchDays.slice(-16).map((d, i) => ({ i, v: Math.round(d.night_cm) })),
    [postLaunchDays],
  );
  const sparkNightOrd = useMemo(
    () => postLaunchDays.slice(-16).map((d, i) => ({ i, v: d.night_orders })),
    [postLaunchDays],
  );
  const sparkDayOrd = useMemo(
    () => preLaunchDays.slice(-16).map((d, i) => ({ i, v: d.day_orders })),
    [preLaunchDays],
  );

  const onTimeNightPct = +(100 - nightEcon.sla_breach_pct).toFixed(2);
  const ordTest = analyticsData.experiment.night_post_launch.tests.orders_per_customer;
  const expLiftPct = ordTest.mean_a > 0 ? ((ordTest.mean_b - ordTest.mean_a) / ordTest.mean_a) * 100 : 0;

  const kpiCards = [
    {
      label: 'Delivered Orders',
      value: formatCount(kpis.delivered_orders),
      delta: `+${((kpis.avg_daily_post_launch_orders - kpis.avg_daily_pre_launch_orders) / kpis.avg_daily_pre_launch_orders * 100).toFixed(1)}%`,
      pos: true,
      sub: '16 wks (post-cleaning)',
      icon: PackageCheck,
      spark: sparkOrders,
      color: '#6366F1',
    },
    {
      label: 'Night GMV',
      value: formatINR(nightEcon.gmv, true),
      delta: `${pct28Gmv >= 0 ? '+' : ''}${pct28Gmv.toFixed(1)}%`,
      pos: pct28Gmv >= 0,
      sub: '56 post-launch nights',
      icon: IndianRupee,
      spark: sparkGmv,
      color: '#7C3AED',
    },
    {
      label: 'Night Net CM',
      value: formatINR(nightEcon.contribution_margin, true),
      delta: `${formatINR(nightEcon.cm_per_order)}/ord`,
      pos: false,
      sub: 'Incl. ₹2,300/store-night',
      icon: TrendingDown,
      spark: sparkCm,
      color: '#F43F5E',
    },
    {
      label: 'On-Time Night SLA',
      value: `${onTimeNightPct.toFixed(1)}%`,
      delta: '+13.7% vs Day',
      pos: true,
      sub: `${nightEcon.avg_delivered_minutes.toFixed(1)} min avg delivery`,
      icon: Clock,
      spark: sparkNightOrd,
      color: '#22C55E',
    },
    {
      label: 'Night Repeat Rate',
      value: `${kpis.repeat_night_rate_pct.toFixed(1)}%`,
      delta: `${formatCount(kpis.repeat_night_customers)} users`,
      pos: true,
      sub: '2+ night orders placed',
      icon: Repeat,
      spark: sparkDayOrd,
      color: '#38BDF8',
    },
    {
      label: 'Experiment Lift',
      value: `+${expLiftPct.toFixed(2)}%`,
      delta: 'p < 0.001',
      pos: true,
      sub: 'Free-delivery orders/user',
      icon: FlaskConical,
      spark: sparkNightOrd,
      color: '#A855F7',
    },
  ];

  const funnelStages = [
    { label: 'Raw Orders', count: kpis.raw_orders, pct: 100.0 },
    { label: 'Unique Cleaned', count: kpis.unique_orders, pct: (kpis.unique_orders / kpis.raw_orders) * 100 },
    { label: 'Delivered Orders', count: kpis.delivered_orders, pct: (kpis.delivered_orders / kpis.raw_orders) * 100 },
    { label: 'Post-Launch', count: kpis.post_launch_day_orders + kpis.post_launch_night_orders, pct: ((kpis.post_launch_day_orders + kpis.post_launch_night_orders) / kpis.raw_orders) * 100 },
    { label: 'Night Orders', count: kpis.post_launch_night_orders, pct: (kpis.post_launch_night_orders / kpis.raw_orders) * 100 },
  ];

  const forecastOverall = phase7?.forecasting?.overall;
  const forecastSeries = useMemo(() => {
    if (!forecastOverall) {
      return postLaunchDays.slice(-28).map((d) => ({
        date: shortDay(d.date),
        actual: d.night_orders,
        projected: null as number | null,
      }));
    }
    const hist = forecastOverall.historical_daily.slice(-28).map((h) => ({
      date: shortDay(h.date),
      actual: h.orders,
      projected: null as number | null,
    }));
    const lastHist = hist[hist.length - 1];
    const fc = forecastOverall.daily_forecast.map((f, idx) => ({
      date: shortDay(f.date),
      actual: null as number | null,
      projected: idx === 0 && lastHist ? f.predicted_orders : f.predicted_orders,
    }));
    return [...hist, ...fc];
  }, [forecastOverall, postLaunchDays]);

  const maxCityGmv = cities[0]?.gmv || 1;
  const totalCityGmv = cities.reduce((s, c) => s + c.gmv, 0) || 1;
  const breakevenPerStore = 47.22;
  const currentPerStore = nightEcon.orders / (analyticsData.meta.nights_since_launch * 16);
  const breakevenProgress = Math.min(100, Math.round((currentPerStore / breakevenPerStore) * 100));

  return (
    <div className="space-y-4">
      {/* Row 1: 6 Sparkline KPI Cards */}
      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          const gradId = `sp-${card.label.replace(/\s+/g, '')}`;
          return (
            <div
              key={card.label}
              className="flex flex-col justify-between overflow-hidden rounded-xl border border-[#1E2235] bg-[#111420] p-3.5 transition-colors hover:border-indigo-500/40"
            >
              <div>
                <div className="flex items-start gap-2.5">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-500/15 text-indigo-300">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[11px] font-medium text-slate-400">{card.label}</p>
                    <div className="mt-0.5 flex flex-wrap items-baseline gap-1.5">
                      <span className="font-display text-lg font-bold tracking-tight text-white tabular-nums">
                        {card.value}
                      </span>
                      <span
                        className={`text-[10px] font-semibold tabular-nums ${
                          card.pos ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {card.delta}
                      </span>
                    </div>
                  </div>
                </div>
                <p className="mt-1 pl-[42px] text-[10px] text-slate-500">{card.sub}</p>
              </div>

              <div className="mt-2 h-9 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={card.spark} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={card.color} stopOpacity={0.35} />
                        <stop offset="100%" stopColor={card.color} stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <Area
                      type="monotone"
                      dataKey="v"
                      stroke={card.color}
                      strokeWidth={1.6}
                      fill={`url(#${gradId})`}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        })}
      </section>

      {/* Row 2: Revenue Over Time + GMV by City Donut */}
      <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="rounded-xl border border-[#1E2235] bg-[#111420] p-4 xl:col-span-7">
          <div className="mb-3 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white">Night GMV Over Time</h2>
              <p className="text-[11px] text-slate-400">
                <span className="mr-3 inline-flex items-center gap-1.5">
                  <span className="h-0.5 w-3 bg-indigo-400" /> Weeks 5–8
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-0.5 w-3 border-t border-dashed border-slate-400" /> Weeks 1–4
                </span>
              </p>
            </div>
            <span className="rounded-md border border-[#262b42] bg-[#161a2b] px-2.5 py-1 text-[11px] text-slate-300">
              Daily
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_170px]">
            <div className="h-[225px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={revenueOverTime} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="nightGmvFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#6366F1" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#6366F1" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#1C2032" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" tick={{ fill: '#7B849E', fontSize: 10 }} interval={5} axisLine={false} tickLine={false} />
                  <YAxis
                    tick={{ fill: '#7B849E', fontSize: 10 }}
                    tickFormatter={(v: number) => `₹${(v / 1000).toFixed(0)}k`}
                    axisLine={false}
                    tickLine={false}
                    width={46}
                  />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0C0E16', border: '1px solid #2A2F4A', borderRadius: '8px', fontSize: '11px' }}
                    formatter={(v: unknown) => [formatINR(Number(v)), '']}
                  />
                  <Area type="monotone" dataKey="previous" name="Weeks 1–4" stroke="#64748B" strokeWidth={1.5} strokeDasharray="4 4" fill="none" dot={false} />
                  <Area type="monotone" dataKey="current" name="Weeks 5–8" stroke="#7C3AED" strokeWidth={2} fill="url(#nightGmvFill)" dot={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="flex flex-col justify-center space-y-3 rounded-lg border border-[#1E2235] bg-[#0D101B] p-3.5 text-xs">
              <div>
                <div className="text-[10px] text-slate-400">Weeks 5–8 GMV</div>
                <div className="mt-0.5 font-display text-base font-bold text-white tabular-nums">
                  {formatINR(current28Gmv, true)}
                </div>
                <div className={`text-[10px] font-semibold tabular-nums ${pct28Gmv >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {pct28Gmv >= 0 ? '+' : ''}{pct28Gmv.toFixed(1)}% vs W1–W4
                </div>
              </div>
              <div className="border-t border-[#1E2235] pt-2.5">
                <div className="text-[10px] text-slate-400">Weeks 1–4 GMV</div>
                <div className="mt-0.5 font-mono text-sm font-semibold text-slate-200 tabular-nums">
                  {formatINR(prev28Gmv, true)}
                </div>
              </div>
              <div className="border-t border-[#1E2235] pt-2.5">
                <div className="text-[10px] text-slate-400">Difference</div>
                <div className={`mt-0.5 font-mono text-sm font-semibold tabular-nums ${diff28Gmv >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {diff28Gmv >= 0 ? '+' : ''}{formatINR(diff28Gmv, true)}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Donut: Night GMV by City */}
        <div className="flex flex-col rounded-xl border border-[#1E2235] bg-[#111420] p-4 xl:col-span-5">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Night GMV by City</h2>
            {onOpenReports && (
              <button
                type="button"
                onClick={onOpenReports}
                className="text-[11px] font-medium text-indigo-400 hover:text-indigo-300"
              >
                Full report →
              </button>
            )}
          </div>

          <div className="grid flex-1 grid-cols-1 items-center gap-4 sm:grid-cols-[190px_1fr]">
            <div className="relative h-[195px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={cities}
                    dataKey="gmv"
                    nameKey="city"
                    cx="50%"
                    cy="50%"
                    innerRadius={58}
                    outerRadius={82}
                    paddingAngle={2}
                    stroke="none"
                  >
                    {cities.map((c, idx) => (
                      <Cell key={c.city} fill={DONUT_COLORS[idx % DONUT_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0C0E16', border: '1px solid #2A2F4A', borderRadius: '8px', fontSize: '11px' }}
                    formatter={(v: unknown) => [formatINR(Number(v)), 'Night GMV']}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="font-display text-lg font-bold text-white tabular-nums">
                  {formatINR(totalCityGmv, true)}
                </span>
                <span className="text-[10px] text-slate-400">Total</span>
              </div>
            </div>

            <div className="space-y-2.5 text-xs">
              {cities.map((c, idx) => {
                const share = (c.gmv / totalCityGmv) * 100;
                return (
                  <div key={c.city} className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: DONUT_COLORS[idx % DONUT_COLORS.length] }}
                      />
                      <span className="truncate text-slate-200">{c.city}</span>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 tabular-nums">
                      <span className="font-mono text-white">{formatINR(c.gmv, true)}</span>
                      <span className="w-10 text-right text-[11px] text-slate-400">{share.toFixed(1)}%</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* Row 3: Order Funnel + Hourly Night Activity + Top Performing Cities */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Funnel */}
        <div className="rounded-xl border border-[#1E2235] bg-[#111420] p-4">
          <h2 className="mb-3 text-sm font-semibold text-white">Order Pipeline by Stage</h2>
          <div className="space-y-2.5">
            {funnelStages.map((st, idx) => (
              <div key={st.label} className="flex items-center gap-3 text-xs">
                <div className="flex h-7 w-28 shrink-0 items-center justify-center">
                  <div
                    className="h-6 rounded-sm transition-all"
                    style={{
                      width: `${Math.max(28, 100 - idx * 14)}%`,
                      backgroundColor: FUNNEL_COLORS[idx % FUNNEL_COLORS.length],
                      opacity: 0.92,
                    }}
                  />
                </div>
                <div className="flex flex-1 items-center justify-between gap-2 min-w-0">
                  <span className="truncate text-slate-300">{st.label}</span>
                  <div className="flex items-center gap-2 tabular-nums shrink-0">
                    <span className="font-mono font-semibold text-white">{formatCount(st.count)}</span>
                    <span className="w-10 text-right text-[10px] text-slate-400">{st.pct.toFixed(1)}%</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Hourly Night Activity */}
        <div className="rounded-xl border border-[#1E2235] bg-[#111420] p-4">
          <h2 className="mb-2 text-sm font-semibold text-white">Night Activity by Hour (IST)</h2>
          <div className="mb-3 grid grid-cols-4 gap-2 text-xs">
            {nightHours.map((h) => (
              <div key={h.hour}>
                <div className="text-[10px] text-slate-500">{h.label}</div>
                <div className="font-display text-sm font-bold text-white tabular-nums">
                  {formatCount(h.post_launch_orders)}
                </div>
              </div>
            ))}
          </div>
          <div className="h-[145px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={nightHours} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1C2032" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: '#7B849E', fontSize: 10 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#7B849E', fontSize: 10 }} axisLine={false} tickLine={false} width={38} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0C0E16', border: '1px solid #2A2F4A', borderRadius: '8px', fontSize: '11px' }}
                />
                <Bar dataKey="post_launch_orders" name="Night Orders" radius={[4, 4, 0, 0]} barSize={28}>
                  {nightHours.map((h, idx) => (
                    <Cell key={h.hour} fill={FUNNEL_COLORS[idx % FUNNEL_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Top Performing Cities */}
        <div className="rounded-xl border border-[#1E2235] bg-[#111420] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Top Performing Cities</h2>
            <span className="rounded border border-[#262b42] bg-[#161a2b] px-2 py-0.5 text-[10px] text-slate-400">
              By Night GMV
            </span>
          </div>
          <div className="space-y-3.5">
            {cities.map((c) => {
              const barPct = Math.round((c.gmv / maxCityGmv) * 100);
              return (
                <div key={c.city} className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-bold text-indigo-300">
                        {CITY_BADGE[c.city] ?? c.city.slice(0, 2).toUpperCase()}
                      </span>
                      <span className="font-medium text-slate-200">{c.city}</span>
                    </div>
                    <div className="flex items-center gap-2.5 tabular-nums">
                      <span className="font-mono text-white">{formatINR(c.gmv, true)}</span>
                      <span className={`text-[10px] font-semibold ${c.cm_per_order >= -10 ? 'text-amber-300' : 'text-rose-400'}`}>
                        {formatINR(c.cm_per_order)}/ord
                      </span>
                    </div>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#1B1F30]">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500"
                      style={{ width: `${barPct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Row 4: Demand Forecast + Inline Exact-Answer AI Assistant */}
      <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="rounded-xl border border-[#1E2235] bg-[#111420] p-4 xl:col-span-8">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-white">Night Order Forecast (28-Day Projection)</h2>
            <span className="text-[11px] text-slate-400">
              {forecastOverall ? `${forecastOverall.selected_model} · MAPE ${forecastOverall.selected_model_mape_pct.toFixed(2)}%` : 'Holt-Winters Seasonal ETS'}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-[190px_1fr]">
            <div className="flex flex-col justify-center space-y-3">
              <div>
                <div className="text-[10px] text-slate-400">Projected Night Orders (28d)</div>
                <div className="mt-0.5 font-display text-2xl font-bold text-white tabular-nums">
                  {forecastOverall ? formatCount(Math.round(forecastOverall.forecast_28d_total)) : '13,926'}
                </div>
                <div className="text-[10px] text-rose-400 tabular-nums">
                  {forecastOverall ? `${forecastOverall.forecast_daily_avg.toFixed(0)}/day avg` : '~497/day avg'}
                </div>
              </div>
              <div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-400">vs Breakeven ({breakevenPerStore}/store)</span>
                  <span className="font-semibold text-white tabular-nums">{breakevenProgress}%</span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[#1C2032]">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500"
                    style={{ width: `${breakevenProgress}%` }}
                  />
                </div>
                <div className="mt-1 text-[10px] text-slate-500 tabular-nums">
                  Current: {currentPerStore.toFixed(1)} orders/store-night
                </div>
              </div>
            </div>

            <div className="h-[195px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={forecastSeries} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="fcArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#6366F1" stopOpacity={0.28} />
                      <stop offset="100%" stopColor="#6366F1" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#1C2032" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" tick={{ fill: '#7B849E', fontSize: 10 }} interval={7} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fill: '#7B849E', fontSize: 10 }} axisLine={false} tickLine={false} width={38} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0C0E16', border: '1px solid #2A2F4A', borderRadius: '8px', fontSize: '11px' }}
                  />
                  <ReferenceLine y={756} stroke="#64748B" strokeDasharray="3 3" label={{ value: 'Breakeven', fill: '#94A3B8', fontSize: 10, position: 'insideTopRight' }} />
                  <Area type="monotone" dataKey="actual" name="Actual" stroke="#7C3AED" strokeWidth={2} fill="url(#fcArea)" dot={false} connectNulls={false} />
                  <Line type="monotone" dataKey="projected" name="Projected" stroke="#818CF8" strokeWidth={2} strokeDasharray="5 4" dot={false} connectNulls={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Inline AI Business Assistant right on Main Page */}
        <div className="xl:col-span-4">
          <ExactAiWidget onExpand={onOpenAssistant} />
        </div>
      </section>
    </div>
  );
}
