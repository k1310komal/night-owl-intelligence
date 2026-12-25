import {useMemo, useState} from 'react';
import {analyticsData, formatCount, formatINR} from '../utils/format';

type SortKey = 'contribution_margin' | 'night_orders' | 'cm_per_order' | 'sla_breach_pct';

export default function UnitEconomicsView() {
  const [selectedCity, setSelectedCity] = useState<string>('All');
  const [sortBy, setSortBy] = useState<SortKey>('contribution_margin');
  const [sortDesc, setSortDesc] = useState(true);

  const econ = analyticsData.unit_economics;
  const cities = ['All', ...analyticsData.city_night_summary.map((c) => c.city)];

  const filteredStores = useMemo(() => {
    const base =
      selectedCity === 'All'
        ? analyticsData.store_summary
        : analyticsData.store_summary.filter((s) => s.city === selectedCity);
    return [...base].sort((a, b) => {
      const av = a[sortBy] ?? -Infinity;
      const bv = b[sortBy] ?? -Infinity;
      return sortDesc ? Number(bv) - Number(av) : Number(av) - Number(bv);
    });
  }, [selectedCity, sortBy, sortDesc]);

  function handleSort(key: SortKey) {
    if (sortBy === key) {
      setSortDesc((prev) => !prev);
    } else {
      setSortBy(key);
      setSortDesc(true);
    }
  }

  const comparisonRows = [
    {label: 'Delivered Orders', night: formatCount(econ.night_post_launch.orders), day: formatCount(econ.day_post_launch.orders), pre: formatCount(econ.pre_launch_all.orders)},
    {label: 'Average Order Value (GMV)', night: formatINR(econ.night_post_launch.aov), day: formatINR(econ.day_post_launch.aov), pre: formatINR(econ.pre_launch_all.aov)},
    {label: 'Net Revenue / Order', night: formatINR(econ.night_post_launch.net_rev_per_order), day: formatINR(econ.day_post_launch.net_rev_per_order), pre: formatINR(econ.pre_launch_all.net_rev_per_order)},
    {label: 'Rider Cost / Order', night: `-${formatINR(econ.night_post_launch.rider_cost_per_order)}`, day: `-${formatINR(econ.day_post_launch.rider_cost_per_order)}`, pre: `-${formatINR(econ.pre_launch_all.rider_cost_per_order)}`},
    {label: 'Packaging Cost / Order', night: `-${formatINR(econ.night_post_launch.packaging_cost_per_order)}`, day: `-${formatINR(econ.day_post_launch.packaging_cost_per_order)}`, pre: `-${formatINR(econ.pre_launch_all.packaging_cost_per_order)}`},
    {label: 'Fixed Store Cost / Order', night: `-${formatINR(econ.night_post_launch.store_cost_per_order)}`, day: '₹0.00', pre: '₹0.00'},
    {label: 'Contribution Margin / Order', night: formatINR(econ.night_post_launch.cm_per_order), day: formatINR(econ.day_post_launch.cm_per_order), pre: formatINR(econ.pre_launch_all.cm_per_order), emphasize: true},
    {label: 'Total Contribution Margin', night: formatINR(econ.night_post_launch.contribution_margin, true), day: formatINR(econ.day_post_launch.contribution_margin, true), pre: formatINR(econ.pre_launch_all.contribution_margin, true), emphasize: true},
    {label: 'Avg Delivery Time (min)', night: `${econ.night_post_launch.avg_delivered_minutes.toFixed(2)}`, day: `${econ.day_post_launch.avg_delivered_minutes.toFixed(2)}`, pre: `${econ.pre_launch_all.avg_delivered_minutes.toFixed(2)}`},
    {label: 'SLA Breach (>10 min)', night: `${econ.night_post_launch.sla_breach_pct.toFixed(2)}%`, day: `${econ.day_post_launch.sla_breach_pct.toFixed(2)}%`, pre: `${econ.pre_launch_all.sla_breach_pct.toFixed(2)}%`},
  ];

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800/80 pb-5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span>Net revenue = 22% × (GMV − discount) + delivery fee</span>
          <span aria-hidden="true">·</span>
          <span>Packaging = ₹7/order</span>
          <span aria-hidden="true">·</span>
          <span>Fixed night store = ₹2,300/store-night ({econ.total_store_nights} store-nights)</span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">Unit Economics &amp; Store Profitability</h1>
      </div>

      <section className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
        <div className="border-b border-slate-800/80 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-white">Segment Margin Comparison (Delivered Non-Test Orders)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-sm">
            <thead>
              <tr className="border-b border-slate-800/80 text-left text-xs font-medium text-slate-400">
                <th className="px-5 py-2.5">Metric</th>
                <th className="px-5 py-2.5 text-right">Post-Launch Night</th>
                <th className="px-5 py-2.5 text-right">Post-Launch Day</th>
                <th className="px-5 py-2.5 text-right">Pre-Launch All</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {comparisonRows.map((row) => (
                <tr key={row.label} className={row.emphasize ? 'bg-slate-900/60' : 'hover:bg-slate-900/30'}>
                  <td className={`px-5 py-2.5 ${row.emphasize ? 'font-medium text-white' : 'text-slate-300'}`}>{row.label}</td>
                  <td className={`px-5 py-2.5 text-right font-mono tabular-nums ${row.emphasize ? 'font-semibold text-rose-400' : 'text-slate-200'}`}>{row.night}</td>
                  <td className={`px-5 py-2.5 text-right font-mono tabular-nums ${row.emphasize ? 'font-semibold text-emerald-400' : 'text-slate-300'}`}>{row.day}</td>
                  <td className={`px-5 py-2.5 text-right font-mono tabular-nums ${row.emphasize ? 'font-semibold text-emerald-400' : 'text-slate-300'}`}>{row.pre}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
        <div className="flex flex-col gap-3 border-b border-slate-800/80 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white">Night-Enabled Store Ranking ({filteredStores.length} stores)</h2>
            <p className="text-xs text-slate-400">Click column headers to sort. Every store bears 56 × ₹2,300 = ₹1,28,800 fixed night cost.</p>
          </div>
          <div className="inline-flex flex-wrap items-center gap-1 rounded-md border border-slate-800 bg-[#0B1120] p-1">
            {cities.map((city) => (
              <button
                key={city}
                type="button"
                onClick={() => setSelectedCity(city)}
                className={`whitespace-nowrap shrink-0 rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  selectedCity === city ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:text-white'
                }`}
              >
                {city}
              </button>
            ))}
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-xs">
            <thead>
              <tr className="border-b border-slate-800/80 text-left font-medium text-slate-400">
                <th className="px-4 py-2.5">Store</th>
                <th className="px-4 py-2.5">City</th>
                <th className="px-4 py-2.5 text-right">
                  <button type="button" onClick={() => handleSort('night_orders')} className="hover:text-white">
                    Orders {sortBy === 'night_orders' ? (sortDesc ? '↓' : '↑') : ''}
                  </button>
                </th>
                <th className="px-4 py-2.5 text-right">Orders/Night</th>
                <th className="px-4 py-2.5 text-right">Net Rev</th>
                <th className="px-4 py-2.5 text-right">Fixed Cost</th>
                <th className="px-4 py-2.5 text-right">
                  <button type="button" onClick={() => handleSort('contribution_margin')} className="hover:text-white">
                    Total CM {sortBy === 'contribution_margin' ? (sortDesc ? '↓' : '↑') : ''}
                  </button>
                </th>
                <th className="px-4 py-2.5 text-right">
                  <button type="button" onClick={() => handleSort('cm_per_order')} className="hover:text-white">
                    CM/Order {sortBy === 'cm_per_order' ? (sortDesc ? '↓' : '↑') : ''}
                  </button>
                </th>
                <th className="px-4 py-2.5 text-right">
                  <button type="button" onClick={() => handleSort('sla_breach_pct')} className="hover:text-white">
                    Late % {sortBy === 'sla_breach_pct' ? (sortDesc ? '↓' : '↑') : ''}
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredStores.map((st) => {
                const pos = st.contribution_margin >= 0;
                return (
                  <tr key={st.store_id} className="hover:bg-slate-900/40">
                    <td className="px-4 py-2.5 font-mono font-medium text-white">{st.store_id}</td>
                    <td className="px-4 py-2.5 text-slate-300">{st.city}</td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-200">{formatCount(st.night_orders)}</td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-300">{st.orders_per_night.toFixed(1)}</td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-200">{formatINR(st.net_revenue, true)}</td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-400">{formatINR(st.store_night_cost, true)}</td>
                    <td className={`px-4 py-2.5 text-right font-mono font-semibold tabular-nums ${pos ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {pos ? '+' : ''}{formatINR(st.contribution_margin)}
                    </td>
                    <td className={`px-4 py-2.5 text-right font-mono tabular-nums ${pos ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {st.cm_per_order !== null ? `${pos ? '+' : ''}${formatINR(st.cm_per_order)}` : '—'}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-300">{st.sla_breach_pct.toFixed(1)}%</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
        <div className="border-b border-slate-800/80 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-white">Promo Code Impact (Post-Launch Delivered)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-xs">
            <thead>
              <tr className="border-b border-slate-800/80 text-left font-medium text-slate-400">
                <th className="px-5 py-2.5">Promo Code</th>
                <th className="px-5 py-2.5 text-right">All Orders</th>
                <th className="px-5 py-2.5 text-right">Night Orders</th>
                <th className="px-5 py-2.5 text-right">GMV</th>
                <th className="px-5 py-2.5 text-right">Total Discount</th>
                <th className="px-5 py-2.5 text-right">Avg Discount</th>
                <th className="px-5 py-2.5 text-right">Pre-Store CM/Order</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {analyticsData.promo_summary.map((p) => (
                <tr key={p.promo_code} className="hover:bg-slate-900/40">
                  <td className="px-5 py-2.5 font-mono font-medium text-white">{p.promo_code}</td>
                  <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-200">{formatCount(p.orders)}</td>
                  <td className="px-5 py-2.5 text-right font-mono tabular-nums text-amber-300">{formatCount(p.night_orders)}</td>
                  <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-200">{formatINR(p.gmv, true)}</td>
                  <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-300">{formatINR(p.discount, true)}</td>
                  <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-300">{formatINR(p.avg_discount)}</td>
                  <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-200">{formatINR(p.cm_pre_store_per_order)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
