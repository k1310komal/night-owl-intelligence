import {analyticsData, formatCount} from '../utils/format';

export default function DataQualityView() {
  const dq = analyticsData.data_quality;
  const s = dq.overall_summary;

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800/80 pb-5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span>Source files unmodified (read-only)</span>
          <span aria-hidden="true">·</span>
          <span>0 unresolved conflicting order IDs</span>
          <span aria-hidden="true">·</span>
          <span>0 non-test foreign-key orphans</span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">Data Cleaning &amp; Quality Audit</h1>
      </div>

      <section className="grid grid-cols-1 gap-px overflow-hidden rounded-lg border border-slate-800/80 bg-slate-800/80 sm:grid-cols-2 lg:grid-cols-4">
        <div className="bg-[#111827] p-5">
          <p className="text-xs font-medium text-slate-400">Raw Orders Rows</p>
          <p className="mt-2 font-mono text-2xl font-semibold tabular-nums text-white">{formatCount(s.total_raw_rows)}</p>
          <p className="mt-1 text-xs text-slate-400 tabular-nums">{formatCount(s.exact_duplicate_rows_removed)} exact dups removed</p>
        </div>
        <div className="bg-[#111827] p-5">
          <p className="text-xs font-medium text-slate-400">Canonical Unique Orders</p>
          <p className="mt-2 font-mono text-2xl font-semibold tabular-nums text-white">{formatCount(s.total_canonical_unique_orders)}</p>
          <p className="mt-1 text-xs text-slate-400 tabular-nums">{formatCount(s.canonical_alias_tz_duplicates_resolved)} alias/TZ pairs merged</p>
        </div>
        <div className="bg-[#111827] p-5">
          <p className="text-xs font-medium text-slate-400">Analysis-Ready Delivered</p>
          <p className="mt-2 font-mono text-2xl font-semibold tabular-nums text-emerald-400">{formatCount(s.delivered_non_test_orders)}</p>
          <p className="mt-1 text-xs text-slate-400 tabular-nums">{formatCount(s.test_orders_unique)} test orders excluded</p>
        </div>
        <div className="bg-[#111827] p-5">
          <p className="text-xs font-medium text-slate-400">Spillover Refunds Isolated</p>
          <p className="mt-2 font-mono text-2xl font-semibold tabular-nums text-amber-300">{analyticsData.meta.spillover_refund_rows}</p>
          <p className="mt-1 text-xs text-slate-400">On {analyticsData.meta.data_max_raw_date} (0 delivered orders)</p>
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
        <div className="border-b border-slate-800/80 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-white">Issues Identified &amp; Actions Taken</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px] text-xs">
            <thead>
              <tr className="border-b border-slate-800/80 text-left font-medium text-slate-400">
                <th className="px-5 py-2.5">Issue</th>
                <th className="px-5 py-2.5 text-right">Affected Rows</th>
                <th className="px-5 py-2.5">Action Taken</th>
                <th className="px-5 py-2.5">Remaining</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {dq.issues.map((iss) => (
                <tr key={iss.issue} className="hover:bg-slate-900/40">
                  <td className="px-5 py-3 font-medium text-slate-100">{iss.issue}</td>
                  <td className="px-5 py-3 text-right font-mono tabular-nums text-amber-300">{formatCount(iss.affected_rows)}</td>
                  <td className="px-5 py-3 text-slate-300">{iss.action_taken}</td>
                  <td className="px-5 py-3 text-slate-400">{iss.remaining_issues}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
          <div className="border-b border-slate-800/80 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-white">City Standardization (13 raw → 4 canonical)</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-800/80 text-left font-medium text-slate-400">
                  <th className="px-4 py-2">Raw Value</th>
                  <th className="px-4 py-2">Canonical</th>
                  <th className="px-4 py-2 text-right">Raw Rows</th>
                  <th className="px-4 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {dq.city_standardization.map((c) => (
                  <tr key={c.original} className="hover:bg-slate-900/40">
                    <td className="px-4 py-2 font-mono text-slate-200">&ldquo;{c.original}&rdquo;</td>
                    <td className="px-4 py-2 text-slate-300">{c.standardized}</td>
                    <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-300">{formatCount(c.rows)}</td>
                    <td className={`px-4 py-2 ${c.changed ? 'text-amber-300' : 'text-slate-500'}`}>
                      {c.changed ? 'Normalized' : 'Canonical'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
          <div className="border-b border-slate-800/80 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-white">Referential Integrity (Post-Cleaning)</h2>
          </div>
          <div className="divide-y divide-slate-800/60">
            {dq.referential_integrity.map((ri) => (
              <div key={ri.relationship} className="px-5 py-3.5 text-xs">
                <div className="flex items-center justify-between gap-4">
                  <span className="font-mono font-medium text-white">{ri.relationship}</span>
                  <span className="font-mono tabular-nums text-emerald-400">
                    {ri.non_test_orphans} non-test orphans
                  </span>
                </div>
                <p className="mt-1 text-slate-400">
                  Checked {formatCount(ri.total_rows)} rows · {formatCount(ri.orphan_rows)} total orphans. {ri.note}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
