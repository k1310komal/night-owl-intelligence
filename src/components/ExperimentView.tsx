import {useState} from 'react';
import {Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {analyticsData, formatCount, formatINR} from '../utils/format';

export default function ExperimentView() {
  const [scope, setScope] = useState<'night' | 'all'>('night');
  const exp = analyticsData.experiment;
  const active = scope === 'night' ? exp.night_post_launch : exp.all_post_launch;
  const t = active.tests;

  const fmtP = (p: number | null) => {
    if (p === null) return '—';
    return p < 0.0001 ? '< 0.0001' : p.toFixed(4);
  };

  const verdict = (diff: number | null, p: number | null) => {
    if (diff === null || p === null) return {label: '—', cls: 'text-slate-400'};
    if (p >= 0.05) return {label: 'No significant diff', cls: 'text-slate-400'};
    return diff > 0
      ? {label: 'Significant lift', cls: 'text-emerald-400'}
      : {label: 'Significant drop', cls: 'text-rose-400'};
  };

  const rows = [
    {
      label: 'Order Conversion Rate',
      ctrl: `${t.order_conversion_rate.rate_a?.toFixed(2)}%`,
      treat: `${t.order_conversion_rate.rate_b?.toFixed(2)}%`,
      diff: `${(t.order_conversion_rate.diff_pp ?? 0) >= 0 ? '+' : ''}${t.order_conversion_rate.diff_pp?.toFixed(2)} pp`,
      ci: `[${t.order_conversion_rate.ci_low_pp?.toFixed(2)}, ${t.order_conversion_rate.ci_high_pp?.toFixed(2)}] pp`,
      z: t.order_conversion_rate.z_stat?.toFixed(2) ?? '—',
      p: fmtP(t.order_conversion_rate.p_value),
      v: verdict(t.order_conversion_rate.diff_pp, t.order_conversion_rate.p_value),
    },
    {
      label: 'Repeat Customer Rate (2+ orders)',
      ctrl: `${t.repeat_order_rate.rate_a?.toFixed(2)}%`,
      treat: `${t.repeat_order_rate.rate_b?.toFixed(2)}%`,
      diff: `${(t.repeat_order_rate.diff_pp ?? 0) >= 0 ? '+' : ''}${t.repeat_order_rate.diff_pp?.toFixed(2)} pp`,
      ci: `[${t.repeat_order_rate.ci_low_pp?.toFixed(2)}, ${t.repeat_order_rate.ci_high_pp?.toFixed(2)}] pp`,
      z: t.repeat_order_rate.z_stat?.toFixed(2) ?? '—',
      p: fmtP(t.repeat_order_rate.p_value),
      v: verdict(t.repeat_order_rate.diff_pp, t.repeat_order_rate.p_value),
    },
    {
      label: 'Orders per Assigned Customer',
      ctrl: t.orders_per_customer.mean_a?.toFixed(4) ?? '—',
      treat: t.orders_per_customer.mean_b?.toFixed(4) ?? '—',
      diff: `${(t.orders_per_customer.diff ?? 0) >= 0 ? '+' : ''}${t.orders_per_customer.diff?.toFixed(4)}`,
      ci: `[${t.orders_per_customer.ci_low?.toFixed(4)}, ${t.orders_per_customer.ci_high?.toFixed(4)}]`,
      z: t.orders_per_customer.z_stat?.toFixed(2) ?? '—',
      p: fmtP(t.orders_per_customer.p_value),
      v: verdict(t.orders_per_customer.diff, t.orders_per_customer.p_value),
    },
    {
      label: 'GMV per Assigned Customer',
      ctrl: formatINR(t.gmv_per_customer.mean_a ?? 0),
      treat: formatINR(t.gmv_per_customer.mean_b ?? 0),
      diff: `${(t.gmv_per_customer.diff ?? 0) >= 0 ? '+' : ''}${formatINR(t.gmv_per_customer.diff ?? 0)}`,
      ci: `[${formatINR(t.gmv_per_customer.ci_low ?? 0)}, ${formatINR(t.gmv_per_customer.ci_high ?? 0)}]`,
      z: t.gmv_per_customer.z_stat?.toFixed(2) ?? '—',
      p: fmtP(t.gmv_per_customer.p_value),
      v: verdict(t.gmv_per_customer.diff, t.gmv_per_customer.p_value),
    },
    {
      label: 'Net Revenue per Customer',
      ctrl: formatINR(t.net_rev_per_customer.mean_a ?? 0),
      treat: formatINR(t.net_rev_per_customer.mean_b ?? 0),
      diff: `${(t.net_rev_per_customer.diff ?? 0) >= 0 ? '+' : ''}${formatINR(t.net_rev_per_customer.diff ?? 0)}`,
      ci: `[${formatINR(t.net_rev_per_customer.ci_low ?? 0)}, ${formatINR(t.net_rev_per_customer.ci_high ?? 0)}]`,
      z: t.net_rev_per_customer.z_stat?.toFixed(2) ?? '—',
      p: fmtP(t.net_rev_per_customer.p_value),
      v: verdict(t.net_rev_per_customer.diff, t.net_rev_per_customer.p_value),
    },
    {
      label: 'Pre-Store CM per Customer',
      ctrl: formatINR(t.cm_pre_store_per_customer.mean_a ?? 0),
      treat: formatINR(t.cm_pre_store_per_customer.mean_b ?? 0),
      diff: `${(t.cm_pre_store_per_customer.diff ?? 0) >= 0 ? '+' : ''}${formatINR(t.cm_pre_store_per_customer.diff ?? 0)}`,
      ci: `[${formatINR(t.cm_pre_store_per_customer.ci_low ?? 0)}, ${formatINR(t.cm_pre_store_per_customer.ci_high ?? 0)}]`,
      z: t.cm_pre_store_per_customer.z_stat?.toFixed(2) ?? '—',
      p: fmtP(t.cm_pre_store_per_customer.p_value),
      v: verdict(t.cm_pre_store_per_customer.diff, t.cm_pre_store_per_customer.p_value),
    },
  ];

  const chartData = [
    {metric: 'GMV / Customer (₹)', Control: Number((t.gmv_per_customer.mean_a ?? 0).toFixed(2)), 'Free Delivery': Number((t.gmv_per_customer.mean_b ?? 0).toFixed(2))},
    {metric: 'Net Rev / Customer (₹)', Control: Number((t.net_rev_per_customer.mean_a ?? 0).toFixed(2)), 'Free Delivery': Number((t.net_rev_per_customer.mean_b ?? 0).toFixed(2))},
    {metric: 'Pre-Store CM / Cust (₹)', Control: Number((t.cm_pre_store_per_customer.mean_a ?? 0).toFixed(2)), 'Free Delivery': Number((t.cm_pre_store_per_customer.mean_b ?? 0).toFixed(2))},
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 border-b border-slate-800/80 pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span>SRM Check: {formatCount(exp.srm_control)} control vs {formatCount(exp.srm_treatment)} treatment</span>
            <span aria-hidden="true">·</span>
            <span className="tabular-nums">χ² = {exp.srm_chi2}</span>
            <span aria-hidden="true">·</span>
            <span className="tabular-nums text-emerald-400">p = {exp.srm_p_value} ({exp.srm_passed ? 'Passed' : 'Failed'})</span>
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Free delivery lifts repeat night orders (+14.9%), but drops margin per customer by 31%
          </h1>
        </div>
        <div className="inline-flex w-fit items-center gap-1 rounded-md border border-slate-800 bg-[#0B1120] p-1">
          <button
            type="button"
            onClick={() => setScope('night')}
            className={`whitespace-nowrap shrink-0 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
              scope === 'night' ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            Night Window
          </button>
          <button
            type="button"
            onClick={() => setScope('all')}
            className={`whitespace-nowrap shrink-0 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
              scope === 'all' ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            All Post-Launch
          </button>
        </div>
      </div>

      <section className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
        <div className="border-b border-slate-800/80 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-white">{active.scope}</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-xs">
            <thead>
              <tr className="border-b border-slate-800/80 text-left font-medium text-slate-400">
                <th className="px-4 py-2.5">Metric</th>
                <th className="px-4 py-2.5 text-right">Control</th>
                <th className="px-4 py-2.5 text-right">Free Delivery</th>
                <th className="px-4 py-2.5 text-right">Absolute Lift</th>
                <th className="px-4 py-2.5 text-right">95% CI</th>
                <th className="px-4 py-2.5 text-right">z-stat</th>
                <th className="px-4 py-2.5 text-right">p-value</th>
                <th className="px-4 py-2.5">Verdict</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {rows.map((r) => (
                <tr key={r.label} className="hover:bg-slate-900/40">
                  <td className="px-4 py-2.5 font-medium text-slate-100">{r.label}</td>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-300">{r.ctrl}</td>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums text-white">{r.treat}</td>
                  <td className={`px-4 py-2.5 text-right font-mono font-semibold tabular-nums ${r.v.cls}`}>{r.diff}</td>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-400">{r.ci}</td>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-300">{r.z}</td>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-300">{r.p}</td>
                  <td className={`px-4 py-2.5 font-medium ${r.v.cls}`}>{r.v.label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-lg border border-slate-800/80 bg-[#111827] p-5">
        <h2 className="mb-1 text-sm font-semibold text-white">Per-Customer Economics Comparison</h2>
        <p className="mb-4 text-xs text-slate-400">
          Average delivery fee charged: Control {formatINR(active.control_avg_fee)} vs Free Delivery {formatINR(active.treatment_avg_fee)} · AOV: {formatINR(active.control_aov)} vs {formatINR(active.treatment_aov)}
        </p>
        <div className="h-[250px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{top: 8, right: 16, left: 0, bottom: 0}}>
              <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="metric" tick={{fill: '#CBD5E1', fontSize: 12}} axisLine={{stroke: '#334155'}} />
              <YAxis tick={{fill: '#94A3B8', fontSize: 11}} tickFormatter={(v: number) => `₹${v}`} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={{backgroundColor: '#0F172A', border: '1px solid #334155', borderRadius: '6px', fontSize: '12px'}}
                formatter={(v: unknown) => [formatINR(Number(v))]}
              />
              <Legend wrapperStyle={{fontSize: '12px'}} />
              <Bar dataKey="Control" fill="#475569" barSize={36} />
              <Bar dataKey="Free Delivery" fill="#F59E0B" barSize={36} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
        <div className="border-b border-slate-800/80 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-white">Weekly Night Customer Retention Cohorts</h2>
          <p className="text-xs text-slate-400">Percentage of customers returning for a night order in subsequent weeks after their first night order.</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-xs">
            <thead>
              <tr className="border-b border-slate-800/80 text-left font-medium text-slate-400">
                <th className="px-4 py-2.5">Cohort Week</th>
                <th className="px-4 py-2.5 text-right">Size</th>
                {['W0', 'W1', 'W2', 'W3', 'W4', 'W5', 'W6', 'W7'].map((w) => (
                  <th key={w} className="px-3 py-2.5 text-right">{w}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {analyticsData.cohort_retention.map((c) => (
                <tr key={c.cohort_week}>
                  <td className="px-4 py-2 font-mono text-slate-200">{c.cohort_week}</td>
                  <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-300">{formatCount(c.size)}</td>
                  {(['W0', 'W1', 'W2', 'W3', 'W4', 'W5', 'W6', 'W7'] as const).map((w) => {
                    const val = c.retention_pct[w];
                    return (
                      <td
                        key={w}
                        className="px-3 py-2 text-right font-mono tabular-nums"
                        style={
                          val !== null
                            ? {backgroundColor: `rgba(245, 158, 11, ${Math.min(0.45, Math.max(0.06, val / 180))})`}
                            : undefined
                        }
                      >
                        <span className={val !== null ? 'text-slate-100' : 'text-slate-600'}>
                          {val !== null ? `${val.toFixed(1)}%` : '—'}
                        </span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
