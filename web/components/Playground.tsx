"use client";

import { useState } from "react";
import { CONDITIONS } from "@/lib/data";

const CLI_RECIPES = [
  {
    label: "Verify taskset (240/240)",
    code: "uv run banglatau oracle --all",
  },
  {
    label: "Run full matrix sweep (4 domains × C0–C3)",
    code: "uv run banglatau run-suite --agent ollama_chat/qwen3.5:9b --user ollama_chat/qwen3.5:9b --domains all --conditions C0,C1,C2,C3 --limit 3 --budget 0 --workers 3 --cache-dir .cache --out-dir results",
  },
  {
    label: "Export Web Arena JSON",
    code: "uv run banglatau export-web --out web/public/data/banglatau-data.json",
  },
  {
    label: "Offline smoke (deterministic mocks)",
    code: "uv run banglatau run --domain mfs --condition C2 --agent mock/perfect --user mock/user --trials 1 --dry-run --out results/smoke.json && uv run banglatau score results/smoke.json",
  },
];

export default function Playground() {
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
      <div className="lab-card">
        <h2 className="text-base font-semibold text-[#09090B]">
          BYO Endpoint Tester
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-amber-700">
          Client-side only: your endpoint and API key stay in memory in this
          browser tab and are never stored server-side.
        </p>

        <div className="mt-4 space-y-3 text-sm">
          <label className="block">
            <span className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              OpenAI-compatible endpoint URL
            </span>
            <input
              value={endpoint}
              onChange={(e) => setEndpoint(e.target.value)}
              placeholder="https://api.groq.com/openai/v1/chat/completions"
              className="w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 font-mono text-xs text-[#09090B] focus:border-[#2563EB] focus:bg-white focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              API key (kept in memory only)
            </span>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="gsk_… / sk-… (optional for local endpoints)"
              className="w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 font-mono text-xs text-[#09090B] focus:border-[#2563EB] focus:bg-white focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              System prompt
            </span>
            <textarea
              value={systemPrompt}
              onChange={(e) => setSystemPrompt(e.target.value)}
              rows={3}
              className="w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#09090B] focus:border-[#2563EB] focus:bg-white focus:outline-none"
            />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              Probe
            </span>
            {CONDITIONS.map((c) => (
              <button
                key={c}
                onClick={() => setCondition(c)}
                className={`lab-chip font-mono ${
                  condition === c
                    ? "border-[#2563EB] bg-blue-50 text-[#2563EB]"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
                }`}
              >
                {c}
              </button>
            ))}
          </div>
          <button
            onClick={callEndpoint}
            disabled={busy || !endpoint}
            className="lab-btn bg-[#2563EB] text-xs text-white hover:bg-blue-700 disabled:opacity-40"
          >
            {busy ? "Calling…" : "Send probe"}
          </button>
          {error && (
            <p className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
              {error}
            </p>
          )}
          {reply && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-[#09090B]">
              <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                Agent reply
              </div>
              {reply}
            </div>
          )}
        </div>
      </div>

      <div className="lab-card">
        <h2 className="text-base font-semibold text-[#09090B]">
          CLI Quickstart Recipes
        </h2>
        <p className="mt-1 text-xs text-[#475569]">
          Run locally with zero API spend; copy any command below.
        </p>
        <div className="mt-4 space-y-4">
          {CLI_RECIPES.map(({ label, code }) => (
            <div key={label}>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-medium text-[#09090B]">
                  {label}
                </span>
                <button
                  onClick={() => copyText(label, code)}
                  className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] text-[#475569] hover:border-blue-300 hover:text-[#09090B]"
                >
                  {copiedId === label ? "copied!" : "copy"}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 font-mono text-[11px] leading-relaxed text-[#09090B]">
                {code}
              </pre>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
