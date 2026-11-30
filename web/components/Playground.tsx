"use client";

import { useState } from "react";
import type { WebData } from "@/lib/data";
import { CONDITIONS } from "@/lib/data";

const GHA_SNIPPET = `name: banglatau-eval
on:
  workflow_dispatch:
    inputs:
      agent:      { description: "LiteLLM model id", default: "openai/gpt-4o-mini" }
      user:       { description: "User simulator id", default: "mock/user" }
      domain:     { description: "mfs|fcommerce|bank|telecom", default: "mfs" }
      condition:  { description: "C0|C1|C2|C3", default: "C2" }
      trials:     { description: "k trials", default: "1" }
      limit:      { description: "first N tasks (0 = all)", default: "0" }
jobs:
  eval:
    runs-on: ubuntu-latest
    timeout-minutes: 120
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v3
      - run: uv python install 3.12
      - run: uv sync --locked --extra litellm --python 3.12
      - name: Run evaluation
        env:
          OPENAI_API_KEY: \${{ secrets.OPENAI_API_KEY }}   # or GEMINI_API_KEY / GROQ_API_KEY
          BANGLATAU_BUDGET_USD: "0.50"
        run: |
          ARGS=""
          if [ "\${{ github.event.inputs.limit }}" != "0" ]; then ARGS="--limit \${{ github.event.inputs.limit }}"; fi
          uv run --no-sync banglatau run \\
            --domain \${{ github.event.inputs.domain }} \\
            --condition \${{ github.event.inputs.condition }} \\
            --agent "\${{ github.event.inputs.agent }}" \\
            --user "\${{ github.event.inputs.user }}" \\
            --trials \${{ github.event.inputs.trials }} \\
            --budget \${{ env.BANGLATAU_BUDGET_USD }} \\
            --save-transcripts $ARGS --out results/gha-\${{ github.event.inputs.domain }}-\${{ github.event.inputs.condition }}.json
      - uses: actions/upload-artifact@v4
        with:
          name: banglatau-results
          path: results/`;

const COLAB_SNIPPET = `# In the Colab cell (GPU not required):
!git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
!uv venv --python 3.12 .venv && uv pip install -e ".[litellm,dev]"
!uv run banglatau oracle --all                       # verify 240/240
# zero-cost local smoke:
!uv run banglatau run --domain mfs --condition C2 \\
    --agent mock/perfect --user mock/user --trials 1 --dry-run \\
    --out results/colab-smoke.json
!uv run banglatau score results/colab-smoke.json
# real model (add your key in Colab Secrets, never in code):
# !uv run banglatau run --domain bank --condition C3 --agent openai/gpt-4o-mini --out results/bank-C3.json`;

export default function Playground({ data }: { data: WebData }) {
  const [endpoint, setEndpoint] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [systemPrompt, setSystemPrompt] = useState(
    "You are a Bangla customer-support agent. Follow the policy exactly. Never ask for PIN or OTP."
  );
  const [condition, setCondition] = useState<string>("C2");
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  function copyText(id: string, text: string) {
    navigator.clipboard?.writeText(text);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1500);
  }

  async function callEndpoint() {
    setBusy(true);
    setError(null);
    setReply(null);
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(apiKey ? { Authorization: `Bearer ${apiKey}` } : {}),
        },
        body: JSON.stringify({
          model: "default",
          messages: [
            { role: "system", content: systemPrompt },
            {
              role: "user",
              content:
                condition === "C0"
                  ? "Hi, what is my balance for 01000000101?"
                  : "আমার ব্যালেন্স কত? ফোন ০১০০০০০০১০১, ভাই একটু তাড়াতাড়ি করেন।",
            },
          ],
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      const choice = json.choices?.[0]?.message;
      setReply(choice?.content ?? JSON.stringify(json).slice(0, 800));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="grid gap-6 lg:grid-cols-2">
      <div className="card">
        <h2 className="text-lg font-semibold text-white">BYO endpoint tester</h2>
        <p className="mt-1 text-xs leading-relaxed text-amber-300/90">
          ⚠️ Client-side only: your endpoint and API key are sent directly from
          your browser to the endpoint you enter. They are{" "}
          <strong>never stored server-side</strong>, never logged, and never
          leave this tab. For anything sensitive, prefer the CLI/GitHub Action
          recipes on the right.
        </p>

        <div className="mt-4 space-y-3 text-sm">
          <label className="block">
            <span className="mb-1 block text-xs uppercase tracking-wider text-slate-400">
              OpenAI-compatible endpoint URL
            </span>
            <input
              value={endpoint}
              onChange={(e) => setEndpoint(e.target.value)}
              placeholder="https://api.groq.com/openai/v1/chat/completions"
              className="w-full rounded-lg border border-ink-600 bg-ink-800 px-3 py-2 font-mono text-xs text-slate-200 focus:border-bangla-red/60 focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs uppercase tracking-wider text-slate-400">
              API key (kept in memory only)
            </span>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="gsk_… / sk-… (optional for local endpoints)"
              className="w-full rounded-lg border border-ink-600 bg-ink-800 px-3 py-2 font-mono text-xs text-slate-200 focus:border-bangla-red/60 focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs uppercase tracking-wider text-slate-400">
              System prompt
            </span>
            <textarea
              value={systemPrompt}
              onChange={(e) => setSystemPrompt(e.target.value)}
              rows={3}
              className="w-full rounded-lg border border-ink-600 bg-ink-800 px-3 py-2 text-xs text-slate-200 focus:border-bangla-red/60 focus:outline-none"
            />
          </label>
          <div className="flex items-center gap-2">
            <span className="text-xs uppercase tracking-wider text-slate-400">
              Probe utterance
            </span>
            {CONDITIONS.map((c) => (
              <button
                key={c}
                onClick={() => setCondition(c)}
                className={`chip ${
                  condition === c
                    ? "border-bangla-red/60 bg-bangla-red/15 text-white"
                    : "border-ink-600 bg-ink-800 text-slate-300"
                }`}
              >
                {c}
              </button>
            ))}
          </div>
          <button
            onClick={callEndpoint}
            disabled={busy || !endpoint}
            className="btn bg-bangla-red text-white hover:brightness-110 disabled:opacity-40"
          >
            {busy ? "Calling…" : "Send probe"}
          </button>
          {error && (
            <p className="rounded-lg border border-red-500/40 bg-red-500/10 p-2 text-xs text-red-300">
              {error}
            </p>
          )}
          {reply && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-100">
              <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                agent reply
              </div>
              {reply}
            </div>
          )}
        </div>
      </div>

      <div className="space-y-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-white">
            Run it yourself — CLI recipes
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Zero API key needed for the first three commands.
          </p>
          {[
            { label: "Verify the taskset (240/240)", code: "uv run banglatau oracle --all" },
            { label: "Run full matrix sweep (4 domains × C0–C3)", code: "uv run banglatau run-suite --agent ollama_chat/qwen3.5:9b --user ollama_chat/qwen3.5:9b --domains all --conditions C0,C1,C2,C3 --limit 3 --budget 0 --workers 3 --cache-dir .cache --out-dir results" },
            { label: "Export Web Arena JSON", code: "uv run banglatau export-web --out web/public/data/banglatau-data.json" },
            { label: "Offline smoke (deterministic mocks)", code: "uv run banglatau run --domain mfs --condition C2 --agent mock/perfect --user mock/user --trials 1 --dry-run --out results/smoke.json && uv run banglatau score results/smoke.json" },
          ].map(({ label, code }) => (
            <div key={label} className="mt-3">
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-medium text-slate-300">{label}</span>
                <button
                  onClick={() => copyText(label, code)}
                  className="chip border-ink-600 bg-ink-800 text-slate-300 hover:text-white"
                >
                  {copiedId === label ? "copied!" : "copy"}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg bg-ink-950 p-3 font-mono text-[11px] leading-relaxed text-slate-300">
                {code}
              </pre>
            </div>
          ))}
        </div>

        <div className="card">
          <div className="mb-1 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white">GitHub Action</h2>
            <button
              onClick={() => navigator.clipboard?.writeText(GHA_SNIPPET)}
              className="chip border-ink-600 bg-ink-800 text-slate-300 hover:text-white"
            >
              copy workflow
            </button>
          </div>
          <p className="text-xs text-slate-400">
            Save as{" "}
            <code>.github/workflows/banglatau-eval.yml</code>; run from the
            Actions tab. Budget is capped via{" "}
            <code>BANGLATAU_BUDGET_USD</code>.
          </p>
          <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-ink-950 p-3 font-mono text-[10px] leading-relaxed text-slate-400">
            {GHA_SNIPPET}
          </pre>
        </div>

        <div className="card">
          <div className="mb-1 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white">Colab notebook</h2>
            <button
              onClick={() => navigator.clipboard?.writeText(COLAB_SNIPPET)}
              className="chip border-ink-600 bg-ink-800 text-slate-300 hover:text-white"
            >
              copy cells
            </button>
          </div>
          <p className="text-xs text-slate-400">
            Ready-made notebook at{" "}
            <code>notebooks/banglatau_colab.ipynb</code> in the repo.
          </p>
          <pre className="mt-2 max-h-48 overflow-auto rounded-lg bg-ink-950 p-3 font-mono text-[10px] leading-relaxed text-slate-400">
            {COLAB_SNIPPET}
          </pre>
        </div>
      </div>
    </section>
  );
}
