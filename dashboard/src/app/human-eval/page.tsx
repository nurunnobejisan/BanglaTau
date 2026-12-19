"use client";

import Link from "next/link";
import { ArrowLeft, Users, FileCheck2, AlertTriangle } from "lucide-react";

export default function HumanEvalPage() {
  return (
    <main className="min-h-screen bg-[#FAF8F4] text-[#0F1E1A] px-6 py-10">
      <div className="mx-auto max-w-5xl space-y-8">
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
              href="/matrix"
              className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40 hover:text-[#006A4E]"
            >
              Matrix
            </Link>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#006A4E]/25 bg-[#006A4E]/10 px-3 py-1 text-xs font-semibold text-[#006A4E]">
              <Users className="h-3.5 w-3.5" />
              Human Validation &amp; Judge Calibration
            </span>
          </div>
        </div>

        <header className="space-y-2">
          <h1 className="font-display text-3xl font-bold tracking-tight text-[#0F1E1A]">
            Native Bengali Human Validation
          </h1>
          <p className="text-sm text-slate-600">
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
              className="rounded-2xl border border-[#E5DFD3] bg-white p-5 space-y-1 shadow-sm"
            >
              <div className="text-xs text-slate-600">{m.label}</div>
              <div className="font-mono text-lg font-semibold text-[#D92B3A]">{m.value}</div>
            </div>
          ))}
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-2xl border border-[#E5DFD3] bg-white p-6 space-y-3 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0F1E1A]">
              <FileCheck2 className="h-4 w-4 text-[#006A4E]" />
              Reviewer Sheets Ready
            </h2>
            <ul className="space-y-1.5 font-mono text-xs text-slate-700">
              <li>eval/human/sheets/annotator_1.csv (192 tasks)</li>
              <li>eval/human/sheets/annotator_2.csv (192 tasks)</li>
              <li>eval/human/sheets/annotator_3.csv (192 tasks)</li>
              <li>eval/human/ANNOTATOR_GUIDE_BN_EN.md</li>
            </ul>
          </div>

          <div className="rounded-2xl border border-[#E5DFD3] bg-white p-6 space-y-3 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0F1E1A]">
              <AlertTriangle className="h-4 w-4 text-[#D92B3A]" />
              Merge &amp; Calibrate Command
            </h2>
            <pre className="overflow-x-auto rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-3 text-xs text-[#006A4E]">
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
