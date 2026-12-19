"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowLeft, Grid3X3, Clock, ShieldCheck, Search, Sparkles, Layers } from "lucide-react";

interface MatrixModel {
  id: string;
  provider: "OpenAI" | "Anthropic" | "Gemini" | "OpenRouter" | "Ollama";
  params: string;
  estCost: string;
}

const MODELS: MatrixModel[] = [
  { id: "openai/gpt-4o", provider: "OpenAI", params: "Frontier", estCost: "$46.08" },
  { id: "openai/gpt-4o-mini", provider: "OpenAI", params: "Fast", estCost: "$6.14" },
  { id: "anthropic/claude-3-5-sonnet", provider: "Anthropic", params: "Frontier", estCost: "$55.30" },
  { id: "anthropic/claude-3-5-haiku", provider: "Anthropic", params: "Fast", estCost: "$9.22" },
  { id: "gemini/gemini-2.5-pro", provider: "Gemini", params: "Frontier", estCost: "$36.86" },
  { id: "gemini/gemini-2.5-flash", provider: "Gemini", params: "Fast", estCost: "$6.14" },
  { id: "openrouter/qwen-2.5-72b", provider: "OpenRouter", params: "72B", estCost: "$12.29" },
  { id: "openrouter/llama-3.3-70b", provider: "OpenRouter", params: "70B", estCost: "$12.29" },
  { id: "ollama/qwen2.5:14b", provider: "Ollama", params: "14B Local", estCost: "$0.00" },
  { id: "ollama/llama3.1:8b", provider: "Ollama", params: "8B Local", estCost: "$0.00" },
];

const PROVIDERS = ["All", "OpenAI", "Anthropic", "Gemini", "OpenRouter", "Ollama"] as const;
const CONDITIONS = ["C0 (en)", "C1 (bn-user)", "C2 (banglish)", "C3 (bn-full)"];
const METRICS = ["pass^4", "pass@1", "pass@4"] as const;

export default function MatrixPage() {
  const [provider, setProvider] = useState<(typeof PROVIDERS)[number]>("All");
  const [metric, setMetric] = useState<(typeof METRICS)[number]>("pass^4");
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    return MODELS.filter((m) => {
      const okProvider = provider === "All" || m.provider === provider;
      const okQuery = m.id.toLowerCase().includes(query.trim().toLowerCase());
      return okProvider && okQuery;
    });
  }, [provider, query]);

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#050811] text-slate-100 px-6 py-10">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,_rgba(16,185,129,0.14),_transparent_55%),radial-gradient(ellipse_at_bottom_right,_rgba(56,189,248,0.12),_transparent_50%)]" />

      <div className="relative mx-auto max-w-6xl space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-800/90 bg-slate-900/70 px-3.5 py-2 text-sm text-slate-300 backdrop-blur hover:border-emerald-500/50 hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Observatory
          </Link>
          <div className="flex items-center gap-2">
            <Link
              href="/demo"
              className="rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300 hover:border-emerald-500/50 hover:text-white"
            >
              Live Demo
            </Link>
            <Link
              href="/human-eval"
              className="rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300 hover:border-emerald-500/50 hover:text-white"
            >
              Human Eval
            </Link>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <Grid3X3 className="h-3.5 w-3.5" />
              10 Models × C0–C3 × k=4
            </span>
          </div>
        </div>

        <header className="space-y-2">
          <div className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-emerald-400">
            <Sparkles className="h-3.5 w-3.5" />
            Sovereign Evaluation Matrix
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
            BanglaTau Benchmark Matrix
          </h1>
          <p className="max-w-3xl text-sm text-slate-400">
            Frozen 192-task core across 4 domains (MFS, F-commerce, Bank, Telecom). Incomplete cells are explicitly marked{" "}
            <span className="font-mono text-amber-300">PENDING</span> — no scores are fabricated.
          </p>
        </header>

        <div className="grid gap-4 sm:grid-cols-4">
          {[
            { label: "Target Models", value: "10", sub: "5 Providers + Local" },
            { label: "Language Conditions", value: "C0–C3", sub: "EN / BN / Banglish / Full" },
            { label: "Total Episodes", value: "30,720", sub: "192 tasks × 4 × 4 × 10" },
            { label: "Active Metric", value: metric, sub: "Strict DB-State + Policy" },
          ].map((kpi) => (
            <div
              key={kpi.label}
              className="rounded-2xl border border-slate-800/90 bg-slate-900/60 p-4 backdrop-blur shadow-lg shadow-black/20"
            >
              <div className="text-xs text-slate-400">{kpi.label}</div>
              <div className="mt-1 font-mono text-2xl font-bold text-white">{kpi.value}</div>
              <div className="mt-0.5 text-[11px] text-emerald-400/90">{kpi.sub}</div>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800/90 bg-slate-900/50 p-4 backdrop-blur">
          <div className="flex flex-wrap items-center gap-1.5">
            {PROVIDERS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setProvider(p)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  provider === p
                    ? "bg-emerald-500 text-slate-950"
                    : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700"
                }`}
              >
                {p}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/70 p-1">
              <Layers className="ml-1.5 h-3.5 w-3.5 text-slate-400" />
              {METRICS.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMetric(m)}
                  className={`rounded-md px-2.5 py-1 font-mono text-[11px] transition ${
                    metric === m
                      ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter model..."
                className="rounded-lg border border-slate-800 bg-slate-950/80 pl-8 pr-3 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto rounded-2xl border border-slate-800/90 bg-slate-900/60 backdrop-blur shadow-xl shadow-black/30">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
              <tr>
                <th className="px-4 py-3.5 font-medium">Model</th>
                <th className="px-4 py-3.5 font-medium">Provider</th>
                <th className="px-4 py-3.5 font-medium">Est. Budget</th>
                {CONDITIONS.map((c) => (
                  <th key={c} className="px-4 py-3.5 font-medium">
                    {c}
                  </th>
                ))}
                <th className="px-4 py-3.5 font-medium">Δ C0 → C3</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filtered.map((model) => (
                <tr key={model.id} className="transition hover:bg-slate-800/35">
                  <td className="px-4 py-3.5 font-mono font-medium text-slate-100">{model.id}</td>
                  <td className="px-4 py-3.5 text-slate-300">
                    <span className="rounded-md border border-slate-700/80 bg-slate-800/70 px-2 py-0.5 text-[11px]">
                      {model.provider} · {model.params}
                    </span>
                  </td>
                  <td className="px-4 py-3.5 font-mono text-emerald-300">{model.estCost}</td>
                  {CONDITIONS.map((c) => (
                    <td key={c} className="px-4 py-3.5">
                      <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-mono text-[11px] text-amber-300">
                        <Clock className="h-3 w-3" />
                        PENDING
                      </span>
                    </td>
                  ))}
                  <td className="px-4 py-3.5 font-mono text-slate-500">PENDING</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center gap-2.5 rounded-xl border border-slate-800/90 bg-slate-900/40 p-4 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0" />
          <span>
            Run <code className="text-slate-200">uv run python scripts/run_benchmark_matrix.py --aggregate --out results/matrix_summary.json</code> to populate verified{" "}
            <code className="text-slate-200">pass@1</code>, <code className="text-slate-200">pass@4</code>, and{" "}
            <code className="text-slate-200">pass^4</code> metrics.
          </span>
        </div>
      </div>
    </main>
  );
}
