import {useState} from 'react';
import {Check, Copy, Download, FolderArchive} from 'lucide-react';
import metricsSql from '../../sql/analytics/01_night_owl_metrics.sql?raw';
import {downloadManifest, formatBytes} from '../utils/format';

const DESCRIPTIONS: Record<string, {title: string; contents: string}> = {
  'Zippto_Night_Owl_Project.zip': {
    title: 'Complete Project Folder Bundle',
    contents: 'All Python modules (src/ & scripts/), DuckDB SQL layer (sql/ & database/), reports, unit tests, docs, and the 896-row store-night CSV. Excludes raw 36 MB orders file so download stays instant.',
  },
  'Zippto_Night_Owl_SQL_And_Reports.zip': {
    title: 'SQL Queries & Executive Reports',
    contents: 'Reusable DuckDB SQL queries (DDL, assertions, Q1–Q6), data-quality audit reports, verified schema JSON, docs, and store_night_unit_economics.csv.',
  },
  'Zippto_Night_Owl_Cleaned_Data.zip': {
    title: 'Full Cleaned Datasets (CSV)',
    contents: 'All 8 processed CSV tables including cleaned_orders.csv (336,547 rows), cleaned_delivered_orders.csv (316,981 rows), customers, stores, riders, and experiment assignments.',
  },
};

const FOLDER_TREE = `Zippto_Night_Owl/
├── data/
│   ├── raw/README.txt                      # Keep unmodified source CSV/JSON files here
│   └── processed/                          # Cleaned CSVs + 896-row store-night cost spine
├── database/
│   └── db_manager.py                       # DuckDB builder & read-only validator
├── sql/
│   ├── ddl/01_schema_and_spine.sql         # Canonical tables & store × night spine
│   ├── validation/01_data_quality_assertions.sql
│   └── analytics/01_night_owl_metrics.sql  # Q1–Q6 business metrics SQL
├── scripts/
│   ├── inspect_dataset.py                  # Phase 1 read-only profiler
│   └── run_real_analytics.py               # Stdlib cleaner, unit econ & A/B stats
├── src/                                    # Modular Phase 2 Python pipeline (Pandas-ready)
├── reports/
│   ├── raw_inspection_profile.json
│   ├── verified_schema.json
│   └── artifacts/                          # DATA_QUALITY_REPORT.md/.json & ANALYTICS_SUMMARY.json
├── tests/test_phase2_pipeline.py           # 15 passing unit tests
└── *.md                                    # README, Inspection, Dictionary, Quality, Status`;

export default function DownloadsView() {
  const [copied, setCopied] = useState(false);

  async function handleCopySql() {
    try {
      await navigator.clipboard.writeText(metricsSql);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800/80 pb-5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span>Organized into ready-to-unzip folders</span>
          <span aria-hidden="true">·</span>
          <span>Standard ZIP deflate format</span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">Download Project Folders &amp; SQL</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-400">
          Each archive extracts cleanly into a single <code className="font-mono text-xs text-slate-200">Zippto_Night_Owl/</code> directory with every subfolder intact.
        </p>
      </div>

      <section className="grid gap-4 lg:grid-cols-3">
        {downloadManifest.map((item) => {
          const info = DESCRIPTIONS[item.name] ?? {title: item.name, contents: 'Packaged project archive.'};
          return (
            <div key={item.name} className="flex flex-col justify-between rounded-lg border border-slate-800/80 bg-[#111827] p-5">
              <div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <FolderArchive className="h-4 w-4 text-amber-400" />
                  <span className="tabular-nums">{item.file_count} files</span>
                  <span aria-hidden="true">·</span>
                  <span className="font-mono tabular-nums">{formatBytes(item.size_bytes)}</span>
                </div>
                <h2 className="mt-3 text-base font-semibold text-white">{info.title}</h2>
                <p className="mt-2 text-xs leading-relaxed text-slate-400">{info.contents}</p>
              </div>
              <a
                href={item.href}
                download={item.name}
                className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-md bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-amber-400 whitespace-nowrap"
              >
                <Download className="h-3.5 w-3.5" />
                Download {item.name.replace('Zippto_Night_Owl_', '').replace('.zip', '')} ZIP
              </a>
            </div>
          );
        })}
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
          <div className="border-b border-slate-800/80 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-white">Folder Layout Inside Archive</h2>
          </div>
          <pre className="overflow-x-auto p-5 font-mono text-xs leading-relaxed text-slate-300">
            {FOLDER_TREE}
          </pre>
        </div>

        <div className="overflow-hidden rounded-lg border border-slate-800/80 bg-[#111827]">
          <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-3">
            <h2 className="text-sm font-semibold text-white">sql/analytics/01_night_owl_metrics.sql</h2>
            <button
              type="button"
              onClick={handleCopySql}
              className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-200 transition-colors hover:bg-slate-800 whitespace-nowrap shrink-0"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy SQL'}
            </button>
          </div>
          <pre className="max-h-[320px] overflow-auto p-5 font-mono text-[11px] leading-relaxed text-slate-300">
            {metricsSql}
          </pre>
        </div>
      </section>
    </div>
  );
}
