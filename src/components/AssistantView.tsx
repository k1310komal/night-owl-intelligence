import { type ReactNode, useEffect, useRef, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  Code2,
  Download,
  RotateCcw,
  Send,
  Sparkles,
  Table2,
} from 'lucide-react';

interface AssistantResponse {
  answer_markdown: string;
  exact_answer?: string;
  intent: string;
  question_id: string;
  sql: string | null;
  columns: string[];
  rows: (string | number | null)[][];
  row_count: number;
  filters_applied: string[];
  calculation_notes: string;
  sources: string[];
  engine_used: string;
  limitations: string | null;
  llm_enhanced?: boolean;
  context_state: Record<string, unknown>;
}

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  meta?: AssistantResponse;
  error?: boolean;
}

const PROMPT_GROUPS: { label: string; prompts: string[] }[] = [
  {
    label: '12 Mandatory Questions',
    prompts: [
      'How many delivered orders are there after cleaning across all 16 weeks?',
      'What is the net GMV for each city since the night service launch? Rank the cities.',
      'What percentage of total orders were placed during night hours since launch?',
      'Compare average order value and GMV between night and day.',
      'What is the on-time delivery percentage during night vs day?',
      'Compare contribution margin per order between night and day, including rider, packaging and night store operating costs.',
      'Which city has the most negative contribution margin per night order?',
      'Among customers who placed at least one night order, what percentage placed two or more night orders?',
      'Compare refunded GMV as a percentage of GMV during night vs day.',
      'How many duplicate order rows were removed during data cleaning?',
      'How many raw records contain UTC timestamps?',
      'Compare night orders per assigned user between treatment and control groups and calculate percentage lift.',
    ],
  },
  {
    label: 'Bonus Questions',
    prompts: [
      'Do night customers also place orders during the day?',
      'Which customer segment has the highest order frequency?',
      'Which city generates the highest night revenue?',
      'Which hour is the most profitable?',
      'What are the biggest night delivery cost drivers?',
      'What happens if rider costs increase by 10%, 15% or 20%?',
      'Is the difference between treatment and control statistically significant?',
      'Does treatment improve contribution margin per assigned user?',
      'Are experiment results consistent across cities?',
      'What is the expected night order demand for the next four weeks?',
      'How accurate is the forecasting model?',
    ],
  },
  {
    label: 'Open-Ended Examples',
    prompts: [
      'Show the top 10 customers by total orders.',
      'Which city has the highest average order value?',
      'What is the average delivery time by city?',
      'Show orders placed between 1 AM and 3 AM.',
      'Which weekday has the highest order volume?',
      'What percentage of orders were refunded in each city?',
      'Show the relationship between order volume and rider cost.',
      'Find customers who ordered at least five times.',
      'Compare night and day performance for Mumbai.',
      'Show the top five most profitable stores.',
      'Which month had the highest GMV?',
      'How is Net Revenue defined in this project?',
    ],
  },
  {
    label: 'Phase 7 Recommendations',
    prompts: [
      'Should Zippto continue midnight delivery?',
      'Which city should receive more investment?',
      'Should free delivery continue?',
      'How can night delivery costs be reduced?',
      'Which operating hours should be optimized?',
      'What should management prioritize next month?',
      'Show the CFO summary.',
      'Compare forecasting models and validation accuracy.',
    ],
  },
];

function renderInlineFormatting(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={i} className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[12px] text-amber-300">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('*') && part.endsWith('*')) {
      return (
        <em key={i} className="italic text-slate-300">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

function SafeMarkdown({ text }: { text: string }) {
  const lines = text.split('\n');
  return (
    <div className="space-y-1.5 text-sm leading-relaxed text-slate-200">
      {lines.map((raw, idx) => {
        const line = raw.trim();
        if (!line) return <div key={idx} className="h-1" />;
        if (line.startsWith('- ')) {
          return (
            <div key={idx} className="flex gap-2 pl-2">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500/80" />
              <span>{renderInlineFormatting(line.slice(2))}</span>
            </div>
          );
        }
        const numMatch = line.match(/^(\d+)\.\s+(.*)$/);
        if (numMatch) {
          return (
            <div key={idx} className="flex gap-2 pl-1">
              <span className="min-w-[1.25rem] font-mono text-xs font-semibold text-amber-400">
                {numMatch[1]}.
              </span>
              <span>{renderInlineFormatting(numMatch[2])}</span>
            </div>
          );
        }
        return <p key={idx}>{renderInlineFormatting(line)}</p>;
      })}
    </div>
  );
}

function exportCsv(columns: string[], rows: (string | number | null)[][], filename: string) {
  const escape = (v: string | number | null) => {
    if (v === null || v === undefined) return '';
    const s = String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = [columns.map(escape).join(','), ...rows.map((r) => r.map(escape).join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function SqlDetailsPanel({ meta }: { meta: AssistantResponse }) {
  const [open, setOpen] = useState(false);
  const hasDetails = Boolean(meta.sql || (meta.columns.length > 0 && meta.rows.length > 0) || meta.filters_applied.length > 0);
  if (!hasDetails) return null;

  return (
    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/60">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-xs font-medium text-slate-300 transition-colors hover:text-white"
      >
        <span className="flex items-center gap-2">
          {open ? <ChevronDown className="h-3.5 w-3.5 text-amber-400" /> : <ChevronRight className="h-3.5 w-3.5 text-slate-400" />}
          <Code2 className="h-3.5 w-3.5 text-amber-400" />
          Verified SQL, Methodology &amp; Data ({meta.row_count} row{meta.row_count === 1 ? '' : 's'})
        </span>
        <span className="font-mono text-[11px] text-slate-500">{meta.engine_used}</span>
      </button>

      {open && (
        <div className="space-y-3 border-t border-slate-800 p-3 text-xs">
          {meta.filters_applied.length > 0 && (
            <div className="text-slate-400">
              <span className="font-semibold text-slate-300">Filters &amp; Period: </span>
              {meta.filters_applied.join(' · ')}
            </div>
          )}

          {meta.calculation_notes && (
            <div className="text-slate-400">
              <span className="font-semibold text-slate-300">Calculation: </span>
              {meta.calculation_notes}
            </div>
          )}

          {meta.sources.length > 0 && (
            <div className="text-slate-400">
              <span className="font-semibold text-slate-300">Sources: </span>
              <span className="font-mono text-[11px] text-slate-300">{meta.sources.join(', ')}</span>
            </div>
          )}

          {meta.limitations && (
            <div className="rounded border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-amber-200">
              <strong>Note / Limitation:</strong> {meta.limitations}
            </div>
          )}

          {meta.sql && (
            <div>
              <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Executed Read-Only SQL
              </div>
              <pre className="max-h-56 overflow-auto rounded border border-slate-800 bg-[#070B14] p-2.5 font-mono text-[11px] text-emerald-300">
                {meta.sql}
              </pre>
            </div>
          )}

          {meta.columns.length > 0 && meta.rows.length > 0 && (
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <Table2 className="h-3 w-3" />
                  Query Output Preview ({Math.min(meta.rows.length, 25)} of {meta.row_count})
                </span>
                <button
                  type="button"
                  onClick={() => exportCsv(meta.columns, meta.rows, `zippto_${meta.question_id.toLowerCase()}.csv`)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300 hover:border-amber-500/50 hover:text-amber-300"
                >
                  <Download className="h-3 w-3" />
                  CSV
                </button>
              </div>
              <div className="max-h-60 overflow-auto rounded border border-slate-800">
                <table className="w-full border-collapse text-left text-[11px]">
                  <thead className="sticky top-0 bg-slate-900 text-slate-300">
                    <tr>
                      {meta.columns.map((c) => (
                        <th key={c} className="whitespace-nowrap border-b border-slate-800 px-2.5 py-1.5 font-mono font-semibold">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 bg-slate-950/50">
                    {meta.rows.slice(0, 25).map((r, ri) => (
                      <tr key={ri} className="hover:bg-slate-900/60">
                        {r.map((val, ci) => (
                          <td key={ci} className="whitespace-nowrap px-2.5 py-1.5 font-mono text-slate-300">
                            {val === null ? '—' : String(val)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function AssistantView() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      text:
        'Ask any question about **Zippto Night Owl** — all **12 mandatory business questions**, bonus customer/profitability/experiment/forecasting questions, follow-ups (like *"What about Mumbai?"*), or open-ended dataset questions.\n\nEvery numerical answer runs live against the verified analytical database (`zippto_mirror.sqlite` / DuckDB) or Phase 4 statistical outputs with zero hardcoded values.',
    },
  ]);
  const [contextState, setContextState] = useState<Record<string, unknown>>({});
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [activeGroup, setActiveGroup] = useState(0);
  const [exactOnly, setExactOnly] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  async function sendQuestion(qText: string) {
    const trimmed = qText.trim();
    if (!trimmed || loading) return;

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: 'user', text: trimmed };
    const nextHistory = [...messages, userMsg].slice(-8).map((m) => ({ role: m.role, content: m.text }));
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const resp = await fetch('/api/assistant/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: trimmed,
          concise: exactOnly,
          history: nextHistory,
          context_state: contextState,
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || 'Assistant request failed.');
      }
      const resMeta = data.response as AssistantResponse;
      if (resMeta.context_state) {
        setContextState(resMeta.context_state);
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: exactOnly && resMeta.exact_answer ? resMeta.exact_answer : resMeta.answer_markdown,
          meta: resMeta,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'assistant',
          text: `Could not execute your query: ${err instanceof Error ? err.message : String(err)}`,
          error: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function resetChat() {
    setMessages([
      {
        id: 'welcome-reset',
        role: 'assistant',
        text: 'Conversation reset. Ask any question about **Zippto Night Owl** orders, revenue, unit economics, customers, experiments, forecasting, or documentation.',
      },
    ]);
    setContextState({});
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">
            AI Business Assistant
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Live read-only SQL + Phase 4 analytics + Hybrid RAG across 336,547 cleaned orders
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={resetChat}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-slate-500"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        {/* Chat panel */}
        <div className="flex min-h-[540px] flex-col rounded-xl border border-slate-800 bg-slate-900/50">
          <div className="flex-1 space-y-4 overflow-y-auto p-5 max-h-[620px]">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[92%] rounded-xl px-4 py-3 ${
                    msg.role === 'user'
                      ? 'bg-amber-500 text-slate-950'
                      : msg.error
                      ? 'border border-rose-500/40 bg-rose-500/10 text-rose-100'
                      : 'border border-slate-800 bg-slate-950/75 text-slate-100'
                  }`}
                >
                  {msg.role === 'user' ? (
                    <p className="text-sm font-medium">{msg.text}</p>
                  ) : (
                    <>
                      <div className="mb-1.5 flex items-center justify-between gap-3 text-[11px] font-medium text-indigo-300">
                        <span className="flex items-center gap-1.5">
                          <Sparkles className="h-3 w-3" />
                          <span>{exactOnly ? 'Exact Answer' : 'Zippto Analytics Assistant'}</span>
                        </span>
                        {msg.meta && (
                          <button
                            type="button"
                            onClick={() => setExactOnly((prev) => !prev)}
                            className="text-[10px] text-slate-400 underline underline-offset-2 hover:text-white"
                          >
                            {exactOnly ? 'Show details' : 'Exact only'}
                          </button>
                        )}
                      </div>
                      {exactOnly && msg.meta?.exact_answer ? (
                        <p className="text-sm font-medium text-white">{msg.meta.exact_answer}</p>
                      ) : (
                        <>
                          <SafeMarkdown text={msg.meta?.answer_markdown || msg.text} />
                          {msg.meta && <SqlDetailsPanel meta={msg.meta} />}
                        </>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex justify-start">
                <div className="rounded-xl border border-slate-800 bg-slate-950/75 px-4 py-3 text-xs text-slate-400">
                  Querying verified database &amp; validating results...
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(input);
            }}
            className="flex items-center gap-2 border-t border-slate-800 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask any of the 12 mandatory questions, bonus questions, or an open-ended query..."
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-amber-500 focus:outline-none"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              Ask
            </button>
          </form>
        </div>

        {/* Starter questions sidebar */}
        <aside className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="mb-3 flex flex-wrap gap-1.5 border-b border-slate-800 pb-3">
            {PROMPT_GROUPS.map((g, idx) => (
              <button
                key={g.label}
                type="button"
                onClick={() => setActiveGroup(idx)}
                className={`border-b-2 pb-1 text-xs font-medium transition-colors ${
                  activeGroup === idx
                    ? 'border-amber-500 text-white'
                    : 'border-transparent text-slate-400 hover:text-slate-200'
                }`}
              >
                {g.label}
              </button>
            ))}
          </div>
          <div className="max-h-[510px] space-y-2 overflow-y-auto pr-1">
            {PROMPT_GROUPS[activeGroup].prompts.map((p) => (
              <button
                key={p}
                type="button"
                disabled={loading}
                onClick={() => sendQuestion(p)}
                className="w-full rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-left text-xs leading-relaxed text-slate-300 transition-colors hover:border-amber-500/50 hover:text-white disabled:opacity-50"
              >
                {p}
              </button>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
