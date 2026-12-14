"use client";

import Link from "next/link";
import { ArrowLeft, Grid3X3, Clock, ShieldCheck } from "lucide-react";

const MODELS = [
  "openai/gpt-4o",
  "openai/gpt-4o-mini",
  "anthropic/claude-3-5-sonnet",
  "anthropic/claude-3-5-haiku",
  "gemini/gemini-2.5-pro",
  "gemini/gemini-2.5-flash",
  "openrouter/qwen-2.5-72b",
  "openrouter/llama-3.3-70b",
  "ollama/qwen2.5:14b",
  "ollama/llama3.1:8b",
];

const CONDITIONS = ["C0 (en)", "C1 (bn-user)", "C2 (banglish)", "C3 (bn-full)"];

export default function MatrixPage() {
  return (
    <main className="min-h-screen bg-[#070b14] text-slate-100 px-6 py-10">
      <div className="mx-auto max-w-6xl space-y-8">
        <div className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-sm text-slate-300 hover:border-emerald-500/50 hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Observatory
          </Link>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            <Grid3X3 className="h-3.5 w-3.5" />
            10 Models × C0–C3 × k=4
          </span>
        </div>

        <header className="space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-white">
            BanglaTau Benchmark Matrix
          </h1>
          <p className="text-sm text-slate-400">
            Frozen 192-task core across 4 domains (MFS, F-commerce, Bank, Telecom). Incomplete cells are explicitly marked <span className="font-mono text-amber-300">PENDING</span> — no scores are fabricated.
          </p>
        </header>

        <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-950/70 text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Model</th>
                {CONDITIONS.map((c) => (
                  <th key={c} className="px-4 py-3 font-medium">
                    {c}
                  </th>
                ))}
                <th className="px-4 py-3 font-medium">Δ C0 → C3</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {MODELS.map((model) => (
                <tr key={model} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-mono text-slate-200">{model}</td>
                  {CONDITIONS.map((c) => (
                    <td key={c} className="px-4 py-3">
                      <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-mono text-[11px] text-amber-300">
                        <Clock className="h-3 w-3" />
                        PENDING
                      </span>
                    </td>
                  ))}
                  <td className="px-4 py-3 font-mono text-slate-500">PENDING</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0" />
          <span>
            Run <code className="text-slate-200">uv run python scripts/run_benchmark_matrix.py --aggregate --out results/matrix_summary.json</code> to populate verified <code className="text-slate-200">pass@1</code>, <code className="text-slate-200">pass@4</code>, and <code className="text-slate-200">pass^4</code> metrics.
          </span>
        </div>
      </div>
    </main>
  );
}
