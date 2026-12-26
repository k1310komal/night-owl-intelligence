
import { useState } from 'react';
import {
  Bot,
  FlaskConical,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  TrendingUp,
  Wallet,
  X,
} from 'lucide-react';
import OverviewView from './components/OverviewView';
import UnitEconomicsView from './components/UnitEconomicsView';
import ExperimentView from './components/ExperimentView';
import DataQualityView from './components/DataQualityView';
import AssistantView from './components/AssistantView';
import Phase7View from './components/Phase7View';

type TabId = 'overview' | 'economics' | 'experiment' | 'quality' | 'phase7' | 'assistant';

const NAV_ITEMS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'economics', label: 'Unit Economics', icon: Wallet },
  { id: 'experiment', label: 'Experiment', icon: FlaskConical },
  { id: 'phase7', label: 'Forecast & Reports', icon: TrendingUp },
  { id: 'quality', label: 'Data Quality', icon: ShieldCheck },
  { id: 'assistant', label: 'AI Assistant', icon: Bot },
];

const HEADER_COPY: Record<TabId, { title: string; subtitle: string }> = {
  overview: {
    title: 'Dashboards, Reporting & Analytics',
    subtitle: 'Zippto Night Owl performance across Bengaluru, Mumbai, Gurugram & Hyderabad.',
  },
  economics: {
    title: 'Unit Economics & Profitability',
    subtitle: 'Revenue, courier, packaging, and fixed night store cost breakdown.',
  },
  experiment: {
    title: 'Free-Delivery Experiment Analysis',
    subtitle: 'A/B test results across all 42,000 assigned users including zero-order cohorts.',
  },
  phase7: {
    title: 'Forecasting, Scenarios & CFO Reports',
    subtitle: 'Chronologically validated 28-day demand forecasts, hypothetical scenarios & PDFs.',
  },
  quality: {
    title: 'Data Quality & Validation',
    subtitle: 'Raw-to-clean reconciliation, duplicate removal & UTC-to-IST audit.',
  },
  assistant: {
    title: 'AI Business Assistant',
    subtitle: 'Exact verified answers backed by live read-only SQL & Hybrid RAG.',
  },
};

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('overview');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const selectTab = (id: TabId) => {
    setActiveTab(id);
    setMobileNavOpen(false);
  };

  const copy = HEADER_COPY[activeTab];

  return (
    <div className="flex min-h-screen bg-[#090B11] text-slate-100 selection:bg-indigo-500/30 selection:text-indigo-100">
      {/* Desktop Obsidian Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-[#1A1E2F] bg-[#0C0E16] lg:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 text-sm font-bold text-white shadow-[0_0_18px_rgba(99,102,241,0.45)]">
            ZN
          </div>
          <div>
            <div className="font-display text-sm font-bold tracking-tight text-white">Zippto Night Owl</div>
            <div className="text-[10px] text-slate-500">Analytics Platform</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-2" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const isActive = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => selectTab(id)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-[13px] font-medium transition-all ${
                  isActive
                    ? 'border border-indigo-500/45 bg-gradient-to-r from-[#282157] to-[#1a1838] text-white shadow-[0_0_18px_rgba(99,102,241,0.18)]'
                    : 'border border-transparent text-slate-400 hover:bg-[#131624] hover:text-slate-100'
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-indigo-300' : 'text-slate-500'}`} />
                <span className="truncate">{label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 border-r border-[#1A1E2F] bg-[#0C0E16] p-4 shadow-2xl">
            <div className="mb-5 flex items-center justify-between">
              <span className="font-display text-sm font-bold text-white">Zippto Night Owl</span>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                className="rounded-md p-1 text-slate-400 hover:text-white"
                aria-label="Close navigation"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="space-y-1">
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => selectTab(id)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${
                    activeTab === id
                      ? 'bg-[#282157] text-white'
                      : 'text-slate-400 hover:bg-[#131624] hover:text-white'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </button>
              ))}
            </nav>
          </div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileNavOpen(false)} />
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-4 border-b border-[#1A1E2F] bg-[#090B11]/95 px-5 py-4 backdrop-blur lg:px-7">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="rounded-lg border border-[#1E2235] bg-[#111420] p-2 text-slate-300 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate font-display text-lg font-bold tracking-tight text-white sm:text-xl">
                {copy.title}
              </h1>
              <p className="truncate text-xs text-slate-400">{copy.subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => selectTab('assistant')}
              className="hidden items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-[#17152e] px-3 py-1.5 text-xs font-medium text-indigo-200 transition-colors hover:bg-[#221e44] sm:inline-flex"
            >
              <Bot className="h-3.5 w-3.5 text-indigo-400" />
              Ask AI
            </button>
          </div>
        </header>

        <main className="flex-1 px-5 py-6 lg:px-7">
          {activeTab === 'overview' && (
            <OverviewView
              onOpenAssistant={() => selectTab('assistant')}
              onOpenReports={() => selectTab('phase7')}
            />
          )}
          {activeTab === 'economics' && <UnitEconomicsView />}
          {activeTab === 'experiment' && <ExperimentView />}
          {activeTab === 'quality' && <DataQualityView />}
          {activeTab === 'phase7' && <Phase7View />}
          {activeTab === 'assistant' && <AssistantView />}
        </main>
      </div>
    </div>
  );
}
