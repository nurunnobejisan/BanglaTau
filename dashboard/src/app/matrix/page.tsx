"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, Grid3X3, Clock, ShieldCheck, Search, Sparkles, Layers } from "lucide-react";
import { OrbitalAccent } from "@/components/motion/OrbitalAccent";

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
    <main className="relative min-h-screen bg-[#FAF8F4] text-[#0F1E1A] px-6 py-10">
      <OrbitalAccent />
      <div className="relative z-10 mx-auto max-w-6xl space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-full border border-[#E5DFD3] bg-white px-4 py-2 text-sm font-medium text-[#0F1E1A] shadow-xs hover:border-[#006A4E]/40 hover:text-[#006A4E]"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Observatory
          </Link>
          <div className="flex items-center gap-2">
            <Link
              href="/demo"
              className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40 hover:text-[#006A4E]"
            >
              Live Demo
            </Link>
            <Link
              href="/human-eval"
              className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40 hover:text-[#006A4E]"
            >
              Human Eval
            </Link>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#006A4E]/25 bg-[#006A4E]/10 px-3 py-1 text-xs font-semibold text-[#006A4E]">
              <Grid3X3 className="h-3.5 w-3.5" />
              10 Models × C0–C3 × k=4
            </span>
          </div>
        </div>

        <header className="space-y-2">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#006A4E]">
            <Sparkles className="h-3.5 w-3.5" />
            Sovereign Evaluation Matrix
          </div>
          <h1 className="font-display text-3xl font-bold tracking-tight text-[#0F1E1A] sm:text-4xl">
            BanglaTau Benchmark Matrix
          </h1>
          <p className="max-w-3xl text-sm text-slate-600">
            Frozen 192-task core across 4 domains (MFS, F-commerce, Bank, Telecom). Incomplete cells are explicitly marked{" "}
            <span className="font-mono font-semibold text-[#D92B3A]">PENDING</span> — no scores are fabricated.
          </p>
        </header>

        <div className="grid gap-4 sm:grid-cols-4">
          {[
            { label: "Target Models", value: "10", sub: "5 Providers + Local" },
            { label: "Language Conditions", value: "C0–C3", sub: "EN / BN / Banglish / Full" },
            { label: "Total Episodes", value: "30,720", sub: "192 tasks × 4 × 4 × 10" },
            { label: "Active Metric", value: metric, sub: "Strict DB-State + Policy" },
          ].map((kpi, i) => (
            <motion.div
              key={kpi.label}
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: i * 0.06 }}
              whileHover={{ y: -3 }}
              className="rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-sm"
            >
              <div className="text-xs text-slate-600">{kpi.label}</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#0F1E1A]">{kpi.value}</div>
              <div className="mt-0.5 text-[11px] font-medium text-[#006A4E]">{kpi.sub}</div>
            </motion.div>
          ))}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center gap-1.5">
            {PROVIDERS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setProvider(p)}
                className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                  provider === p
                    ? "bg-[#006A4E] text-white"
                    : "border border-[#E5DFD3] bg-[#FAF8F4] text-[#0F1E1A] hover:border-[#006A4E]/40"
                }`}
              >
                {p}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-1 rounded-full border border-[#E5DFD3] bg-[#FAF8F4] p-1">
              <Layers className="ml-1.5 h-3.5 w-3.5 text-slate-500" />
              {METRICS.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMetric(m)}
                  className={`rounded-full px-2.5 py-1 font-mono text-[11px] transition ${
                    metric === m
                      ? "bg-[#006A4E] text-white font-semibold"
                      : "text-slate-600 hover:text-[#006A4E]"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter model..."
                className="rounded-full border border-[#E5DFD3] bg-[#FAF8F4] pl-8 pr-3 py-1.5 text-xs text-[#0F1E1A] placeholder:text-slate-400 focus:border-[#006A4E] focus:outline-none"
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto rounded-2xl border border-[#E5DFD3] bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#E5DFD3] bg-[#FAF8F4] text-slate-600">
              <tr>
                <th className="px-4 py-3.5 font-semibold">Model</th>
                <th className="px-4 py-3.5 font-semibold">Provider</th>
                <th className="px-4 py-3.5 font-semibold">Est. Budget</th>
                {CONDITIONS.map((c) => (
                  <th key={c} className="px-4 py-3.5 font-semibold">
                    {c}
                  </th>
                ))}
                <th className="px-4 py-3.5 font-semibold">Δ C0 → C3</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5DFD3]/70">
              {filtered.map((model) => (
                <tr key={model.id} className="transition hover:bg-[#FAF8F4]">
                  <td className="px-4 py-3.5 font-mono font-medium text-[#0F1E1A]">{model.id}</td>
                  <td className="px-4 py-3.5 text-slate-700">
                    <span className="rounded-full border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-0.5 text-[11px]">
                      {model.provider} · {model.params}
                    </span>
                  </td>
                  <td className="px-4 py-3.5 font-mono font-semibold text-[#006A4E]">{model.estCost}</td>
                  {CONDITIONS.map((c) => (
                    <td key={c} className="px-4 py-3.5">
                      <span className="inline-flex items-center gap-1 rounded-full border border-[#D92B3A]/25 bg-[#D92B3A]/8 px-2.5 py-0.5 font-mono text-[11px] text-[#D92B3A]">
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

        <div className="flex items-center gap-2.5 rounded-2xl border border-[#E5DFD3] bg-white p-4 text-xs text-slate-600 shadow-xs">
          <ShieldCheck className="h-4 w-4 text-[#006A4E] shrink-0" />
          <span>
            Run <code className="font-mono text-[#0F1E1A]">uv run python scripts/run_benchmark_matrix.py --aggregate --out results/matrix_summary.json</code> to populate verified{" "}
            <code className="font-mono text-[#0F1E1A]">pass@1</code>, <code className="font-mono text-[#0F1E1A]">pass@4</code>, and{" "}
            <code className="font-mono text-[#0F1E1A]">pass^4</code> metrics.
          </span>
        </div>
      </div>
    </main>
  );
}
