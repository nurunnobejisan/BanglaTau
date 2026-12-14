"use client";

import Link from "next/link";
import { ArrowLeft, Users, FileCheck2, AlertTriangle } from "lucide-react";

export default function HumanEvalPage() {
  return (
    <main className="min-h-screen bg-[#070b14] text-slate-100 px-6 py-10">
      <div className="mx-auto max-w-5xl space-y-8">
        <div className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-sm text-slate-300 hover:border-emerald-500/50 hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Observatory
          </Link>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            <Users className="h-3.5 w-3.5" />
            Human Validation &amp; Judge Calibration
          </span>
        </div>

        <header className="space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-white">
            Native Bengali Human Validation
          </h1>
          <p className="text-sm text-slate-400">
            192-task core review across 3 native Bengali annotators. No synthetic or placeholder agreement scores are shown until real reviewer sheets are merged.
          </p>
        </header>

        <div className="grid gap-4 sm:grid-cols-4">
          {[
            { label: "Cohen's κ", value: "PENDING" },
            { label: "Fleiss' κ", value: "PENDING" },
            { label: "Krippendorff's α", value: "PENDING" },
            { label: "Judge Macro-F1", value: "PENDING" },
          ].map((m) => (
            <div
              key={m.label}
              className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-1"
            >
              <div className="text-xs text-slate-400">{m.label}</div>
              <div className="font-mono text-lg font-semibold text-amber-300">{m.value}</div>
            </div>
          ))}
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <FileCheck2 className="h-4 w-4 text-emerald-400" />
              Reviewer Sheets Ready
            </h2>
            <ul className="space-y-1.5 font-mono text-xs text-slate-300">
              <li>eval/human/sheets/annotator_1.csv (192 tasks)</li>
              <li>eval/human/sheets/annotator_2.csv (192 tasks)</li>
              <li>eval/human/sheets/annotator_3.csv (192 tasks)</li>
              <li>eval/human/ANNOTATOR_GUIDE_BN_EN.md</li>
            </ul>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              Merge &amp; Calibrate Command
            </h2>
            <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs text-emerald-300">
{`uv run python eval/human/prepare_and_merge_reviews.py \\
  --validate-and-merge \\
  --inputs eval/human/sheets/annotator_*.csv \\
  --out-dir eval/human/merged`}
            </pre>
          </div>
        </div>
      </div>
    </main>
  );
}
