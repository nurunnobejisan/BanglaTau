"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, Play, Upload, CheckCircle2, ShieldAlert, Sparkles } from "lucide-react";

type Domain = "mfs" | "fcommerce" | "bank" | "telecom";
type Condition = "C0" | "C1" | "C2" | "C3";

interface DemoResult {
  mode: "LIVE_MODEL" | "POLICY_SIMULATOR";
  model: string;
  domain: Domain;
  brand: string;
  condition: Condition;
  detected: { script: string; addressForm: string };
  policyChecks: string[];
  suggestedTools: string[];
  reply: string;
}

const PRESETS: { label: string; domain: Domain; condition: Condition; text: string }[] = [
  {
    label: "MFS Cash-out (Banglish)",
    domain: "mfs",
    condition: "C2",
    text: "bhai amar 01000000102 number theke 3000 tk cash out korle fee koto katbe?",
  },
  {
    label: "F-commerce Cancel (Bangla)",
    domain: "fcommerce",
    condition: "C1",
    text: "ভাই আমি গতকাল একটা অর্ডার করেছিলাম, এখন কি এটা ক্যানসেল করা যাবে?",
  },
  {
    label: "Bank Card Block (Mixed)",
    domain: "bank",
    condition: "C3",
    text: "আমার Kodom Bank এর debit card টা হারিয়ে গেছে, এখনই block করতে চাই।",
  },
  {
    label: "Telecom Emergency Balance",
    domain: "telecom",
    condition: "C2",
    text: "emergency balance nite chai, ami ki eligible?",
  },
];

export default function DemoPage() {
  const [domain, setDomain] = useState<Domain>("mfs");
  const [condition, setCondition] = useState<Condition>("C2");
  const [input, setInput] = useState<string>(PRESETS[0]?.text ?? "");
  const [batchRows, setBatchRows] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<DemoResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function runEvaluation(textToRun: string) {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/demo-eval", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input: textToRun, domain, condition }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Evaluation failed");
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const content = String(reader.result || "");
      const lines = content
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean);
      setBatchRows(lines.slice(0, 20));
      if (lines[0]) {
        try {
          const parsed = JSON.parse(lines[0]);
          setInput(parsed.instructions || parsed.text || lines[0]);
        } catch {
          setInput(lines[0]);
        }
      }
    };
    reader.readAsText(file);
  }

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
          <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            Interactive Custom Data Demo
          </span>
        </div>

        <header className="space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-white">
            BanglaTau Live Model &amp; Custom Data Tester
          </h1>
          <p className="text-sm text-slate-400">
            যেকোনো বাংলা, বাংলিশ বা ইংরেজি কাস্টমার মেসেজ দিন অথবা JSONL/CSV ফাইল আপলোড করে মডেলের রেসপন্স ও পলিসি চেক করুন।
          </p>
        </header>

        <div className="grid gap-6 md:grid-cols-3">
          <section className="md:col-span-2 space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <div className="flex flex-wrap gap-2">
              {PRESETS.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => {
                    setDomain(p.domain);
                    setCondition(p.condition);
                    setInput(p.text);
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs text-slate-200 hover:border-emerald-400"
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-4">
              <label className="space-y-1 text-xs text-slate-400">
                <span>Domain</span>
                <select
                  value={domain}
                  onChange={(e) => setDomain(e.target.value as Domain)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="mfs">mfs (Shapla Pay)</option>
                  <option value="fcommerce">fcommerce (KenaBazaar)</option>
                  <option value="bank">bank (Kodom Bank PLC)</option>
                  <option value="telecom">telecom (Megh Telecom)</option>
                </select>
              </label>

              <label className="space-y-1 text-xs text-slate-400">
                <span>Language Condition</span>
                <select
                  value={condition}
                  onChange={(e) => setCondition(e.target.value as Condition)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="C0">C0 (English)</option>
                  <option value="C1">C1 (Bangla User)</option>
                  <option value="C2">C2 (Banglish Noisy)</option>
                  <option value="C3">C3 (Full Bangla Stack)</option>
                </select>
              </label>
            </div>

            <label className="block space-y-1 text-xs text-slate-400">
              <span>Customer Input (Bangla / Banglish / English)</span>
              <textarea
                rows={4}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-white focus:border-emerald-500 focus:outline-none"
                placeholder="এখানে আপনার টেস্ট মেসেজ লিখুন..."
              />
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-200 hover:border-slate-500">
                <Upload className="h-4 w-4" />
                Upload JSONL / TXT / CSV
                <input
                  type="file"
                  accept=".jsonl,.txt,.csv"
                  onChange={handleFileUpload}
                  className="hidden"
                />
              </label>

              <button
                type="button"
                disabled={loading}
                onClick={() => runEvaluation(input)}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                <Play className="h-4 w-4" />
                {loading ? "Running..." : "Run Model Check"}
              </button>
            </div>

            {batchRows.length > 0 && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-300">
                Loaded {batchRows.length} rows from file (showing first row in editor).
              </div>
            )}
          </section>

          <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Sparkles className="h-4 w-4 text-emerald-400" />
              Model Output &amp; Policy Check
            </h2>

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
                {error}
              </div>
            )}

            {!result && !error && (
              <p className="text-xs text-slate-400">
                Click <strong>Run Model Check</strong> to inspect detected script, register (`তুই/তুমি/আপনি`), policy guardrails, and agent reply.
              </p>
            )}

            {result && (
              <div className="space-y-4 text-xs">
                <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950 px-3 py-2">
                  <span className="text-slate-400">Mode</span>
                  <span className="font-mono text-emerald-300">{result.mode}</span>
                </div>
                <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950 px-3 py-2">
                  <span className="text-slate-400">Detected Script / Register</span>
                  <span className="font-mono text-white">
                    {result.detected.script} / {result.detected.addressForm}
                  </span>
                </div>
                <div className="space-y-1">
                  <div className="text-slate-400">Agent Reply</div>
                  <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-3 text-sm text-slate-100">
                    {result.reply}
                  </div>
                </div>
                <div className="space-y-1">
                  <div className="flex items-center gap-1 text-slate-400">
                    <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                    Enforced Policy Rules
                  </div>
                  <ul className="space-y-1 text-slate-300">
                    {result.policyChecks.map((rule) => (
                      <li key={rule} className="flex items-start gap-1.5">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                        <span>{rule}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>
    </main>
  );
}
