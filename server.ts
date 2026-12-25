import { GoogleGenAI } from '@google/genai';
import { spawn, spawnSync } from 'child_process';
import dotenv from 'dotenv';
import express, { type Request, type Response } from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

dotenv.config();

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PORT = Number(process.env.PORT || 3000);
const CLI_SCRIPT = path.resolve(__dirname, 'scripts', 'assistant_cli.py');

let cachedPythonCmd: string | null = null;
function resolvePythonCommand(): string {
  if (cachedPythonCmd) return cachedPythonCmd;
  const override = process.env.PYTHON_BIN?.trim();
  const candidates = override ? [override, 'python3', 'python', 'py'] : ['python3', 'python', 'py'];
  for (const cmd of candidates) {
    try {
      const check = spawnSync(cmd, ['--version'], { stdio: 'ignore' });
      if (check.status === 0) {
        cachedPythonCmd = cmd;
        return cmd;
      }
    } catch {
      // try next candidate
    }
  }
  cachedPythonCmd = 'python3';
  return cachedPythonCmd;
}

interface PythonBridgeResult {
  ok: boolean;
  error?: string;
  error_type?: string;
  schema?: Record<string, unknown>;
  result?: {
    backend: string;
    sql: string;
    columns: string[];
    rows: unknown[][];
    row_count: number;
  };
  response?: Record<string, unknown>;
  chunks?: Record<string, unknown>[];
  stats?: Record<string, unknown>;
}

const DB_DUCKDB_PATH = path.resolve(__dirname, 'database', 'zippto.duckdb');
const DB_SQLITE_PATH = path.resolve(__dirname, 'database', 'zippto_mirror.sqlite');
const CLEANED_ZIP_PATH = path.resolve(__dirname, 'public', 'downloads', 'Zippto_Night_Owl_Cleaned_Data.zip');
const PHASE3_REBUILD_SCRIPT = path.resolve(__dirname, 'scripts', 'run_phase3_sql_and_validation.py');

let dbInitPromise: Promise<void> | null = null;

function ensureDatabaseReady(): Promise<void> {
  if (fs.existsSync(DB_SQLITE_PATH) || fs.existsSync(DB_DUCKDB_PATH)) {
    return Promise.resolve();
  }
  if (dbInitPromise) {
    return dbInitPromise;
  }
  if (!fs.existsSync(CLEANED_ZIP_PATH) || !fs.existsSync(PHASE3_REBUILD_SCRIPT)) {
    return Promise.reject(
      new Error('Analytical database and bundled cleaned-data archive are missing.'),
    );
  }

  dbInitPromise = new Promise<void>((resolve, reject) => {
    const bootstrapPy = [
      'import pathlib, shutil, zipfile, subprocess, sys',
      'root = pathlib.Path.cwd()',
      'zip_path = root / "public" / "downloads" / "Zippto_Night_Owl_Cleaned_Data.zip"',
      'out_dir = root / "data" / "processed"',
      'out_dir.mkdir(parents=True, exist_ok=True)',
      'with zipfile.ZipFile(zip_path) as z:',
      '    for info in z.infolist():',
      '        dest = out_dir / pathlib.Path(info.filename).name',
      '        if not dest.exists() or dest.stat().st_size != info.file_size:',
      '            with z.open(info) as src, open(dest, "wb") as dst:',
      '                shutil.copyfileobj(src, dst)',
      'res = subprocess.run([sys.executable, str(root / "scripts" / "run_phase3_sql_and_validation.py")], check=False)',
      'sys.exit(res.returncode)',
    ].join('\n');

    const child = spawn(resolvePythonCommand(), ['-c', bootstrapPy], {
      cwd: __dirname,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let stderr = '';
    child.stderr.on('data', (chunk: Buffer) => {
      stderr += chunk.toString('utf8');
    });
    child.on('error', (err) => {
      dbInitPromise = null;
      reject(err);
    });
    child.on('close', (code) => {
      if (code === 0 && (fs.existsSync(DB_SQLITE_PATH) || fs.existsSync(DB_DUCKDB_PATH))) {
        resolve();
      } else {
        dbInitPromise = null;
        reject(new Error(`Database auto-restore failed (exit ${code}): ${stderr.trim()}`));
      }
    });
  });

  return dbInitPromise;
}

async function callPythonAssistant(payload: Record<string, unknown>): Promise<PythonBridgeResult> {
  await ensureDatabaseReady();
  return new Promise((resolve, reject) => {
    const child = spawn(resolvePythonCommand(), [CLI_SCRIPT], {
      cwd: __dirname,
      stdio: ['pipe', 'pipe', 'pipe'],
    });
    let stdout = '';
    let stderr = '';
    const timer = setTimeout(() => {
      child.kill('SIGTERM');
      reject(new Error('Analytics query timed out after 30 seconds.'));
    }, 30000);

    child.stdout.on('data', (chunk: Buffer) => {
      stdout += chunk.toString('utf8');
    });
    child.stderr.on('data', (chunk: Buffer) => {
      stderr += chunk.toString('utf8');
    });
    child.on('error', (err) => {
      clearTimeout(timer);
      reject(err);
    });
    child.on('close', (code) => {
      clearTimeout(timer);
      if (code !== 0 && !stdout.trim()) {
        reject(new Error(stderr.trim() || `Python bridge exited with code ${code}`));
        return;
      }
      try {
        resolve(JSON.parse(stdout.trim()) as PythonBridgeResult);
      } catch (parseErr) {
        reject(new Error(`Invalid JSON from analytics bridge: ${String(parseErr)}`));
      }
    });

    child.stdin.write(JSON.stringify(payload));
    child.stdin.end();
  });
}

function getGeminiClient(): GoogleGenAI | null {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey || apiKey === 'MY_GEMINI_API_KEY') {
    return null;
  }
  return new GoogleGenAI({
    apiKey,
    httpOptions: { headers: { 'User-Agent': 'aistudio-build' } },
  });
}

async function generateNovelSqlWithGemini(
  ai: GoogleGenAI,
  question: string,
  schemaSummary: string,
  ragContext: string,
  history: { role: string; content: string }[],
): Promise<{ sql: string | null; missing_reason: string | null; intent_note: string }> {
  const recentTurns = history
    .slice(-6)
    .map((m) => `${m.role.toUpperCase()}: ${m.content.slice(0, 400)}`)
    .join('\n');

  const prompt = [
    'Generate a single read-only ANSI/SQLite-compatible SELECT query for Zippto Night Owl to answer the user question.',
    'STRICT RULES:',
    '- Use ONLY tables and columns listed in the live schema below.',
    '- NEVER invent columns, names, phone numbers, SKUs, weather, payment methods, or ratings.',
    '- Booleans in SQLite are 1 and 0 (is_night_order = 1, is_post_launch = 1, is_test = 0).',
    '- Night window is order_hour_ist IN (0,1,2,3); Launch is 2026-09-28.',
    '- Prefer v_delivered_with_refunds for order/revenue/refund questions and v_store_night_economics for night profitability (preserves zero-order nights).',
    '- Keep queries clean, aggregated, and concise with LIMIT <= 100.',
    '- If the required data does NOT exist in the schema, set sql to null and explain exactly what column is missing in missing_reason.',
    '',
    schemaSummary,
    ragContext ? `\nRelevant project documentation:\n${ragContext}` : '',
    recentTurns ? `\nRecent conversation context:\n${recentTurns}` : '',
    `\nUser question: ${question}`,
  ]
    .filter(Boolean)
    .join('\n');

  const interaction = await ai.interactions.create({
    model: 'gemini-helium',
    input: prompt,
    system_instruction:
      'You are a careful senior SQL engineer writing read-only analytical SELECT queries strictly against the provided database schema.',
    store: false,
    response_format: {
      type: 'text',
      mime_type: 'application/json',
      schema: {
        type: 'object',
        properties: {
          sql: { type: 'string', description: 'Single read-only SELECT query, or empty string if data is missing.' },
          missing_reason: { type: 'string', description: 'Empty string if answerable; otherwise exact explanation of missing data.' },
          intent_note: { type: 'string', description: 'Brief 1-sentence note on what the query calculates.' },
        },
        required: ['sql', 'missing_reason', 'intent_note'],
      },
    },
  });

  const raw = interaction.output_text?.trim() || '{}';
  const parsed = JSON.parse(raw) as { sql?: string; missing_reason?: string; intent_note?: string };
  return {
    sql: parsed.sql && parsed.sql.trim() ? parsed.sql.trim() : null,
    missing_reason: parsed.missing_reason && parsed.missing_reason.trim() ? parsed.missing_reason.trim() : null,
    intent_note: parsed.intent_note || 'Custom read-only SQL query generated from live schema.',
  };
}

function stripMarkdownInline(s: string): string {
  return s
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/^#+\s*/, '')
    .trim();
}

function extractExactAnswer(responseObj: Record<string, unknown>): string {
  const md = String(responseObj.answer_markdown || '').trim();
  if (!md) return 'No answer available.';

  const qid = String(responseObj.question_id || '').toUpperCase();
  const cols = Array.isArray(responseObj.columns) ? responseObj.columns.map(String) : [];
  const rows = Array.isArray(responseObj.rows) ? (responseObj.rows as unknown[][]) : [];

  // Ultra-clean exact formatting for single-cell SQL results
  if (rows.length === 1 && cols.length === 1 && rows[0]?.[0] !== null && rows[0]?.[0] !== undefined) {
    const val = rows[0][0];
    if (typeof val === 'number') {
      const formatted = Number.isInteger(val)
        ? val.toLocaleString('en-IN')
        : val.toLocaleString('en-IN', { maximumFractionDigits: 2 });
      const label = cols[0].replace(/_/g, ' ');
      if (/pct|rate|share|percent/i.test(cols[0])) return `${formatted}%`;
      if (/gmv|rev|cost|cm|aov|fee|discount/i.test(cols[0])) return `₹${formatted}`;
      return `${formatted} ${label}`;
    }
  }

  // Strip noise paragraphs and keep strictly the core factual answer lines
  const lines = md
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.length > 0 && !l.startsWith('---') && !l.startsWith('|'));

  // Drop trailing disclaimers / rag citations / methodology blocks
  const filtered: string[] = [];
  for (const line of lines) {
    if (/^(\*\*)?(closest documented context|note:|caveat:|limitation|source|calculation|methodology|filters applied|suggested action)/i.test(line)) {
      break;
    }
    filtered.push(line);
  }
  const sourceLines = filtered.length > 0 ? filtered : lines;

  // Compact Q-specific multi-item results onto one crisp exact line
  if (qid === 'Q02' && sourceLines.length > 1) {
    const ranked = sourceLines
      .filter((l) => l.startsWith('-') || /^\d+\./.test(l))
      .slice(0, 4)
      .map((l) => stripMarkdownInline(l.replace(/^[-*]\s*|\d+\.\s*/, '')));
    if (ranked.length > 0) return ranked.join(' | ');
  }

  // Prefer the first direct sentence/line + up to 2 short bullet values for comparison questions
  const first = stripMarkdownInline(sourceLines[0] || md);
  if (/^Q0[4569]$|^Q1[02]$/.test(qid) && sourceLines.length > 1) {
    const bullets = sourceLines
      .slice(1)
      .filter((l) => l.startsWith('-'))
      .slice(0, 2)
      .map((l) => stripMarkdownInline(l.replace(/^-\s*/, '')));
    if (bullets.length > 0) return bullets.join(' · ');
  }

  // Trim trailing colon when the answer itself is in the next short bullet(s)
  if (first.endsWith(':') && sourceLines.length > 1) {
    const bullets = sourceLines
      .slice(1)
      .filter((l) => l.startsWith('-') || /^\d+\./.test(l))
      .slice(0, 4)
      .map((l) => stripMarkdownInline(l.replace(/^[-*]\s*|\d+\.\s*/, '')));
    if (bullets.length > 0) return bullets.join(' · ');
  }

  // Keep only first concise sentence if paragraph is long
  const sentenceMatch = first.match(/^[^.!?]+[.!?]/);
  if (first.length > 180 && sentenceMatch) {
    return sentenceMatch[0].trim();
  }
  return first;
}

async function explainResultsWithGemini(
  ai: GoogleGenAI,
  question: string,
  sql: string,
  columns: string[],
  rows: unknown[][],
  concise = false,
): Promise<string | null> {
  const preview = rows.slice(0, 25);
  const styleRule = concise
    ? 'Reply with ONLY the exact direct answer in ONE short line using the exact numbers from the result rows (use ₹ for INR). NO preamble, NO explanation, NO greeting, NO extra caveats.'
    : 'Write a crisp, executive-ready plain-English answer (2-5 sentences or short bullets) using ONLY the exact numbers present in the result rows above. Use INR (₹) for currency where appropriate. NEVER invent, estimate, or round away important precision.';
  const prompt = [
    `User question: ${question}`,
    `Executed read-only SQL:\n${sql}`,
    `Exact result columns: ${JSON.stringify(columns)}`,
    `Exact result rows (first ${preview.length} of ${rows.length}): ${JSON.stringify(preview)}`,
    '',
    styleRule,
  ].join('\n');

  const interaction = await ai.interactions.create({
    model: 'gemini-helium',
    input: prompt,
    system_instruction:
      'You are a Zippto Night Owl business analytics assistant. Ground every single number strictly in the executed SQL results provided. Never invent numbers.',
    store: false,
    generation_config: { thinking_level: 'low' },
  });
  return interaction.output_text?.trim() || null;
}

const app = express();
app.use(express.json({ limit: '1mb' }));

app.get('/api/health', (_req: Request, res: Response) => {
  res.json({ ok: true });
});

app.get('/api/assistant/health', (_req: Request, res: Response) => {
  res.json({
    ok: true,
    llm_configured: getGeminiClient() !== null,
    model: 'gemini-helium',
  });
});

app.get('/api/assistant/schema', async (_req: Request, res: Response) => {
  try {
    const out = await callPythonAssistant({ mode: 'schema' });
    if (!out.ok) {
      res.status(500).json({ ok: false, error: out.error || 'Failed to read schema.' });
      return;
    }
    res.json({
      ok: true,
      schema: out.schema,
      llm_configured: getGeminiClient() !== null,
    });
  } catch (err) {
    res.status(500).json({ ok: false, error: err instanceof Error ? err.message : String(err) });
  }
});

app.post('/api/assistant/run-sql', async (req: Request, res: Response) => {
  try {
    const sql = typeof req.body?.sql === 'string' ? req.body.sql : '';
    if (!sql.trim()) {
      res.status(400).json({ ok: false, error: 'SQL query cannot be empty.' });
      return;
    }
    const out = await callPythonAssistant({ mode: 'exec-sql', sql });
    if (!out.ok) {
      const status = out.error_type === 'validation' ? 400 : 500;
      res.status(status).json({ ok: false, error: out.error || 'Query execution failed.' });
      return;
    }
    res.json({ ok: true, result: out.result });
  } catch (err) {
    res.status(500).json({ ok: false, error: err instanceof Error ? err.message : String(err) });
  }
});

app.post('/api/assistant/ask', async (req: Request, res: Response) => {
  try {
    const question = typeof req.body?.question === 'string' ? req.body.question.trim() : '';
    const concise = req.body?.concise === true;
    const contextState =
      req.body?.context_state && typeof req.body.context_state === 'object' ? req.body.context_state : {};
    const history = Array.isArray(req.body?.history) ? req.body.history : [];

    if (!question) {
      res.status(400).json({ ok: false, error: 'Please enter a question.' });
      return;
    }

    // Step 1: Run unified Python AI Engine (Q1–Q12, bonus, statistical, forecasting, open-ended SQL planner, Hybrid RAG)
    const pyOut = await callPythonAssistant({
      mode: 'ask',
      question,
      context_state: contextState,
    });

    if (!pyOut.ok || !pyOut.response) {
      res.status(500).json({ ok: false, error: pyOut.error || 'Assistant engine error.' });
      return;
    }

    const responseObj = pyOut.response as Record<string, unknown>;
    const ai = getGeminiClient();

    // Step 2: For novel open-ended Zippto questions flagged as LLM candidates, generate & validate SQL via Gemini
    if (responseObj.needs_llm_sql === true && ai !== null) {
      try {
        const schemaOut = await callPythonAssistant({ mode: 'schema' });
        const schemaSummary = String((schemaOut.schema as Record<string, unknown>)?.schema_summary_text || '');
        const ragHits = Array.isArray(responseObj.rag_citations) ? responseObj.rag_citations : [];
        const ragText = ragHits
          .slice(0, 3)
          .map((c) => {
            const ch = c as Record<string, unknown>;
            return `[${String(ch.source_file)} § ${String(ch.section)}] ${String(ch.content).slice(0, 400)}`;
          })
          .join('\n\n');

        const plan = await generateNovelSqlWithGemini(ai, question, schemaSummary, ragText, history);

        if (plan.sql) {
          const execOut = await callPythonAssistant({ mode: 'exec-sql', sql: plan.sql });
          if (execOut.ok && execOut.result) {
            const explanation = await explainResultsWithGemini(
              ai,
              question,
              execOut.result.sql,
              execOut.result.columns,
              execOut.result.rows,
              concise,
            );
            const finalMarkdown =
              explanation ||
              `Executed a validated read-only SQL query and returned **${execOut.result.row_count} row(s)** (see table below).`;
            const mergedResponse = {
              ...responseObj,
              answer_markdown: finalMarkdown,
              intent: 'open_ended_sql',
              question_id: 'OPEN_SQL_GEMINI',
              sql: execOut.result.sql,
              columns: execOut.result.columns,
              rows: execOut.result.rows,
              row_count: execOut.result.row_count,
              calculation_notes: `${plan.intent_note} (SQL validated by sql_safety.py before execution.)`,
              sources: [execOut.result.backend, 'gemini-helium NL->SQL'],
              engine_used: `${execOut.result.backend} + gemini-helium`,
              llm_enhanced: true,
              limitations: null,
              needs_llm_sql: false,
            };
            res.json({
              ok: true,
              response: {
                ...mergedResponse,
                exact_answer: concise && explanation ? stripMarkdownInline(explanation) : extractExactAnswer(mergedResponse),
              },
            });
            return;
          }
          // If Gemini SQL failed safety/column validation, transparently report it
          res.json({
            ok: true,
            response: {
              ...responseObj,
              answer_markdown: `I attempted to generate a custom SQL query for that question, but it did not pass schema safety validation: \`${execOut.error}\`.\n\nTry rephrasing with exact column concepts like orders, GMV, refunds, delivery time, stores, customers, or dates.`,
              engine_used: 'sql_safety_guardrail',
              llm_enhanced: true,
              needs_llm_sql: false,
            },
          });
          return;
        }

        if (plan.missing_reason) {
          res.json({
            ok: true,
            response: {
              ...responseObj,
              answer_markdown: `This question cannot be answered from the available Zippto Night Owl dataset.\n\n${plan.missing_reason}`,
              intent: 'unsupported_missing_data',
              question_id: 'MISSING_DATA',
              engine_used: 'schema_guardrail + gemini-helium',
              llm_enhanced: true,
              needs_llm_sql: false,
            },
          });
          return;
        }
      } catch (llmErr) {
        // Keep transparent fallback instead of fabricating answers
        const msg = llmErr instanceof Error ? llmErr.message : String(llmErr);
        res.json({
          ok: true,
          response: {
            ...responseObj,
            limitations: `Dynamic LLM SQL generation encountered an upstream error (${msg}). Showing closest documented context instead.`,
          },
        });
        return;
      }
    }

    res.json({
      ok: true,
      response: {
        ...responseObj,
        exact_answer: extractExactAnswer(responseObj),
        llm_enhanced: false,
      },
    });
  } catch (err) {
    res.status(500).json({ ok: false, error: err instanceof Error ? err.message : String(err) });
  }
});

const PHASE7_DIR = path.resolve(__dirname, 'reports', 'phase7');
const PHASE7_REPORT_ALLOWLIST: Record<string, string> = {
  executive: 'Zippto_Executive_Summary_Report.pdf',
  detailed: 'Zippto_Detailed_Analytics_Report.pdf',
  viva: 'Zippto_Night_Owl_Viva_Guide.pdf',
  cfo_memo: 'Zippto_CFO_Memo_1Page.pdf',
};

app.get('/api/phase7/data', (_req: Request, res: Response) => {
  try {
    const jsonPath = path.resolve(PHASE7_DIR, 'PHASE7_ANALYTICS.json');
    if (!jsonPath.startsWith(PHASE7_DIR + path.sep) || !fs.existsSync(jsonPath)) {
      res.status(404).json({ ok: false, error: 'Phase 7 analytics data not found.' });
      return;
    }
    const raw = fs.readFileSync(jsonPath, 'utf-8');
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.send(raw);
  } catch (err) {
    res.status(500).json({ ok: false, error: err instanceof Error ? err.message : String(err) });
  }
});

app.get('/api/phase7/reports/:type', (req: Request, res: Response) => {
  try {
    const rawType = String(req.params.type || '').toLowerCase();
    const filename = Object.prototype.hasOwnProperty.call(PHASE7_REPORT_ALLOWLIST, rawType)
      ? PHASE7_REPORT_ALLOWLIST[rawType]
      : null;
    if (!filename) {
      res.status(400).json({ ok: false, error: 'Invalid report type. Use executive, detailed, viva, or cfo_memo.' });
      return;
    }
    const filePath = path.resolve(PHASE7_DIR, filename);
    if (!filePath.startsWith(PHASE7_DIR + path.sep) || !fs.existsSync(filePath)) {
      res.status(404).json({ ok: false, error: 'Requested PDF report not found.' });
      return;
    }
    res.setHeader('Content-Type', 'application/pdf');
    res.setHeader('Content-Disposition', `attachment; filename="${filename}"`);
    res.sendFile(filePath);
  } catch (err) {
    res.status(500).json({ ok: false, error: err instanceof Error ? err.message : String(err) });
  }
});

const DOWNLOADS_DIR = path.resolve(__dirname, 'public', 'downloads');
if (fs.existsSync(DOWNLOADS_DIR)) {
  app.use('/downloads', express.static(DOWNLOADS_DIR, { fallthrough: false }));
}

async function start() {
  const isProd = process.env.NODE_ENV === 'production';
  const distDir = path.resolve(__dirname, 'dist');

  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else if (fs.existsSync(distDir)) {
    app.use(express.static(distDir));
    app.get('*', (req, res) => {
      if (req.path.startsWith('/api/')) {
        res.status(404).json({ ok: false, error: 'API route not found.' });
        return;
      }
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Zippto Night Owl server listening on http://localhost:${PORT}`);
    ensureDatabaseReady().catch((err) => {
      console.error('Background database bootstrap failed:', err instanceof Error ? err.message : String(err));
    });
  });
}

start().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
