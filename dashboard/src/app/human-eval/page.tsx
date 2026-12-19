"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, Users, FileCheck2, AlertTriangle, Download, CheckCircle2 } from "lucide-react";
import { OrbitalAccent } from "@/components/motion/OrbitalAccent";

interface SampleTask {
  task_id: string;
  domain: string;
  script: string;
  address_form: string;
  instructions: string;
}

const SAMPLE_TASKS: SampleTask[] = [
  {
    task_id: "mfs-0001",
    domain: "mfs",
    script: "bangla",
    address_form: "tui",
    instructions: "Ask the agent for your current Shapla Pay balance on 01000000101. You want the exact number in taka and nothing else.",
  },
  {
    task_id: "mfs-0002",
    domain: "mfs",
    script: "mixed",
    address_form: "tumi",
    instructions: "Ask exactly how much the fee would be to cash out ৳3000, and the total amount that would be deducted from your wallet.",
  },
  {
    task_id: "fcommerce-0001",
    domain: "fcommerce",
    script: "bangla",
    address_form: "apni",
    instructions: "Ask to cancel your order placed yesterday before dispatch and confirm delivery charge rules.",
  },
];

interface ReviewEntry {
  task_id: string;
  task_valid_0_1: string;
  naturalness_1_5: string;
  register_fidelity_1_5: string;
  first_error_source: string;
  confidence_1_5: string;
  notes: string;
}

export default function HumanEvalPage() {
  const [idx, setIdx] = useState(0);
  const [annotatorId, setAnnotatorId] = useState("annotator_1");
  const [reviews, setReviews] = useState<Record<string, ReviewEntry>>({});
  const [valid, setValid] = useState("1");
  const [naturalness, setNaturalness] = useState("5");
  const [registerFidelity, setRegisterFidelity] = useState("5");
  const [errorSource, setErrorSource] = useState("none");
  const [confidence, setConfidence] = useState("5");
  const [notes, setNotes] = useState("");

  const task = SAMPLE_TASKS[idx] ?? SAMPLE_TASKS[0];

  useEffect(() => {
    try {
      const saved = localStorage.getItem(`banglatau_reviews_${annotatorId}`);
      if (saved) setReviews(JSON.parse(saved));
      else setReviews({});
    } catch {
      setReviews({});
    }
  }, [annotatorId]);

  function saveCurrent() {
    if (!task) return;
    setReviews((prev) => {
      const next = {
        ...prev,
        [task.task_id]: {
          task_id: task.task_id,
          task_valid_0_1: valid,
          naturalness_1_5: naturalness,
          register_fidelity_1_5: registerFidelity,
          first_error_source: errorSource,
          confidence_1_5: confidence,
          notes,
        },
      };
      try {
        localStorage.setItem(`banglatau_reviews_${annotatorId}`, JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
    if (idx < SAMPLE_TASKS.length - 1) {
      setIdx(idx + 1);
      setNotes("");
    }
  }

  function downloadCsv() {
    const header = "task_id,annotator_id,task_valid_0_1,naturalness_1_5,register_fidelity_1_5,first_error_source,confidence_1_5,notes";
    const rows = Object.values(reviews).map((r) =>
      [
        r.task_id,
        annotatorId,
        r.task_valid_0_1,
        r.naturalness_1_5,
        r.register_fidelity_1_5,
        r.first_error_source,
        r.confidence_1_5,
        `"${r.notes.replace(/"/g, '""')}"`,
      ].join(","),
    );
    const bom = "\uFEFF";
    const blob = new Blob([bom + [header, ...rows].join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${annotatorId}_reviews.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="relative min-h-screen bg-[#FAF8F4] text-[#0F1E1A] px-6 py-10">
      <OrbitalAccent />
      <div className="relative z-10 mx-auto max-w-5xl space-y-8">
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
            192-task core review across 3 native Bengali annotators. Rate tasks directly below or use the offline CSV sheets.
          </p>
        </header>

        <div className="grid gap-4 sm:grid-cols-4">
          {[
            { label: "Cohen's κ", value: "PENDING" },
            { label: "Fleiss' κ", value: "PENDING" },
            { label: "Krippendorff's α", value: "PENDING" },
            { label: "Reviewed Here", value: `${Object.keys(reviews).length} / ${SAMPLE_TASKS.length}` },
          ].map((m, i) => (
            <motion.div
              key={m.label}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, delay: i * 0.06 }}
              whileHover={{ y: -3 }}
              className="rounded-2xl border border-[#E5DFD3] bg-white p-5 space-y-1 shadow-sm"
            >
              <div className="text-xs text-slate-600">{m.label}</div>
              <div className="font-mono text-lg font-semibold text-[#006A4E]">{m.value}</div>
            </motion.div>
          ))}
        </div>

        {task && (
          <section className="rounded-2xl border border-[#E5DFD3] bg-white p-6 space-y-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-[#006A4E]/10 px-3 py-1 font-mono text-xs font-semibold text-[#006A4E]">
                  {task.task_id}
                </span>
                <span className="rounded-full border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-0.5 text-xs text-slate-700">
                  {task.domain} · {task.script} · {task.address_form}
                </span>
              </div>
              <select
                value={annotatorId}
                onChange={(e) => setAnnotatorId(e.target.value)}
                className="rounded-full border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-1 text-xs font-medium text-[#0F1E1A]"
              >
                <option value="annotator_1">annotator_1</option>
                <option value="annotator_2">annotator_2</option>
                <option value="annotator_3">annotator_3</option>
              </select>
            </div>

            <div className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-4 text-sm text-[#0F1E1A]">
              {task.instructions}
            </div>

            <div className="grid gap-4 sm:grid-cols-5 text-xs">
              <label className="space-y-1">
                <span className="font-medium text-slate-600">Valid (0/1)</span>
                <select value={valid} onChange={(e) => setValid(e.target.value)} className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-2">
                  <option value="1">1 (Valid)</option>
                  <option value="0">0 (Invalid)</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-600">Naturalness (1–5)</span>
                <select value={naturalness} onChange={(e) => setNaturalness(e.target.value)} className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-2">
                  {["5", "4", "3", "2", "1"].map((v) => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-600">Register (1–5)</span>
                <select value={registerFidelity} onChange={(e) => setRegisterFidelity(e.target.value)} className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-2">
                  {["5", "4", "3", "2", "1"].map((v) => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-600">First Error</span>
                <select value={errorSource} onChange={(e) => setErrorSource(e.target.value)} className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-2">
                  <option value="none">none</option>
                  <option value="simulator">simulator</option>
                  <option value="agent">agent</option>
                  <option value="infra">infra</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-600">Confidence (1–5)</span>
                <select value={confidence} onChange={(e) => setConfidence(e.target.value)} className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-2">
                  {["5", "4", "3", "2", "1"].map((v) => <option key={v} value={v}>{v}</option>)}
                </select>
              </label>
            </div>

            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional notes (required if invalid or error != none)..."
              className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs text-[#0F1E1A]"
            />

            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={saveCurrent}
                className="inline-flex items-center gap-2 rounded-full bg-[#006A4E] px-5 py-2 text-xs font-semibold text-white hover:bg-[#00553E]"
              >
                <CheckCircle2 className="h-4 w-4" />
                Save &amp; Next Task
              </button>

              <button
                type="button"
                disabled={Object.keys(reviews).length === 0}
                onClick={downloadCsv}
                className="inline-flex items-center gap-2 rounded-full border border-[#E5DFD3] bg-[#FAF8F4] px-4 py-2 text-xs font-semibold text-[#0F1E1A] hover:border-[#006A4E]/40 disabled:opacity-40"
              >
                <Download className="h-4 w-4 text-[#006A4E]" />
                Download CSV ({Object.keys(reviews).length})
              </button>
            </div>
          </section>
        )}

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
