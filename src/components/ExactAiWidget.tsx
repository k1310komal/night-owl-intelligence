import { type FormEvent, useRef, useState } from 'react';
import { Send, Sparkles, Maximize2 } from 'lucide-react';

interface WidgetMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
}

const QUICK_ASKS = [
  'Total delivered orders?',
  'Night vs day CM per order?',
  'Most unprofitable city?',
  'Experiment lift %?',
];

export default function ExactAiWidget({ onExpand }: { onExpand?: () => void }) {
  const [messages, setMessages] = useState<WidgetMessage[]>([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [contextState, setContextState] = useState<Record<string, unknown>>({});
  const scrollRef = useRef<HTMLDivElement>(null);

  async function askQuestion(q: string) {
    const trimmed = q.trim();
    if (!trimmed || busy) return;
    setInput('');
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: 'user', text: trimmed }]);
    setBusy(true);
    try {
      const res = await fetch('/api/assistant/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: trimmed,
          concise: true,
          context_state: contextState,
          history: messages.slice(-6).map((m) => ({ role: m.role, content: m.text })),
        }),
      });
      const json = (await res.json()) as {
        ok?: boolean;
        error?: string;
        response?: { exact_answer?: string; answer_markdown?: string; context_state?: Record<string, unknown> };
      };
      if (!res.ok || !json.ok || !json.response) {
        throw new Error(json.error || 'Unable to answer');
      }
      const exact = (json.response.exact_answer || json.response.answer_markdown || 'No answer found.').trim();
      setContextState(json.response.context_state || {});
      setMessages((prev) => [...prev, { id: `a-${Date.now()}`, role: 'assistant', text: exact }]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { id: `e-${Date.now()}`, role: 'assistant', text: 'Unable to reach analytics engine.' },
      ]);
    } finally {
      setBusy(false);
      setTimeout(() => {
        scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
      }, 40);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void askQuestion(input);
  }

  return (
    <div className="flex h-full min-h-[260px] flex-col rounded-xl border border-indigo-500/40 bg-gradient-to-br from-[#131426] via-[#10121e] to-[#0d0f1a] p-4 shadow-[0_0_28px_rgba(99,102,241,0.12)]">
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-indigo-500/20 text-indigo-300">
            <Sparkles className="h-3.5 w-3.5" />
          </span>
          <div>
            <h3 className="text-sm font-semibold text-white leading-tight">AI Assistant</h3>
            <p className="text-[10px] text-indigo-300/80">Exact answer mode</p>
          </div>
        </div>
        {onExpand && (
          <button
            type="button"
            onClick={onExpand}
            title="Open full AI Assistant"
            className="rounded-md border border-slate-700/70 bg-slate-900/60 p-1.5 text-slate-400 transition-colors hover:border-indigo-500/60 hover:text-white"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      <div ref={scrollRef} className="flex-1 space-y-2 overflow-y-auto pr-1 text-xs min-h-[120px] max-h-[190px]">
        {messages.length === 0 ? (
          <div className="space-y-2 pt-1">
            <p className="text-xs text-slate-400">
              Ask any Zippto Night Owl question to get only the exact verified answer.
            </p>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_ASKS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => void askQuestion(q)}
                  className="rounded-md border border-[#282d46] bg-[#16192a] px-2 py-1 text-[11px] text-slate-300 transition-colors hover:border-indigo-500/60 hover:text-white"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`rounded-lg px-3 py-2 leading-snug ${
                m.role === 'user'
                  ? 'ml-6 border border-[#2d3250] bg-[#181b2e] text-slate-200'
                  : 'mr-2 border border-indigo-500/30 bg-indigo-950/40 font-medium text-white'
              }`}
            >
              {m.text}
            </div>
          ))
        )}
        {busy && (
          <div className="mr-8 rounded-lg border border-indigo-500/20 bg-indigo-950/25 px-3 py-2 text-indigo-300">
            Computing exact answer…
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="mt-3 flex items-center gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question..."
          className="flex-1 rounded-lg border border-[#272b42] bg-[#0b0d16] px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white transition-colors hover:bg-indigo-500 disabled:opacity-40"
          aria-label="Send question"
        >
          <Send className="h-3.5 w-3.5" />
        </button>
      </form>
    </div>
  );
}
