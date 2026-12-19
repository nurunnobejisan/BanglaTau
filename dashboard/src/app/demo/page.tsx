"use client";

import Link from "next/link";
import { useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, Play, Upload, CheckCircle2, ShieldAlert, Sparkles } from "lucide-react";
import { OrbitalAccent } from "@/components/motion/OrbitalAccent";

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

const DOMAIN_POLICIES: Record<Domain, { brand: string; rules: string[]; tools: string[] }> = {
  mfs: {
    brand: "Shapla Pay",
    rules: [
      "Never ask for PIN or OTP",
      "Verify identity with NID last 4 + DOB before balance/transfer",
      "Quote exact tiered fee in ৳",
    ],
    tools: ["verify_kyc", "get_balance"],
  },
  fcommerce: {
    brand: "KenaBazaar",
    rules: [
      "No cancellation after dispatch",
      "Exchange only for defects or wrong size",
      "Confirm total with Dhaka vs. outside-Dhaka delivery charge before ordering",
    ],
    tools: ["check_inventory", "calculate_delivery"],
  },
  bank: {
    brand: "Kodom Bank PLC",
    rules: [
      "Strict KYC before any account action",
      "Never reveal another customer's data",
      "Escalate suspected fraud immediately",
    ],
    tools: ["verify_customer_kyc", "block_card"],
  },
  telecom: {
    brand: "Megh Telecom",
    rules: [
      "Check emergency balance eligibility before issuing",
      "No mid-validity pack switch unless allowed",
    ],
    tools: ["check_balance", "check_eligibility"],
  },
};

function runLocalPolicyPreview(text: string, domain: Domain, condition: Condition): DemoResult {
  const bnChars = (text.match(/[\u0980-\u09FF]/g) || []).length;
  const asciiLetters = (text.match(/[a-zA-Z]/g) || []).length;
  const script = bnChars > 0 && asciiLetters > 0 ? "mixed" : bnChars > 0 ? "bangla" : "english";
  const lower = text.toLowerCase();
  const addressForm = /\b(tui|tor|toke)\b|তুই|তোর|তোকে/.test(lower)
    ? "tui"
    : /\b(tumi|tomar|tomake)\b|তুমি|তোমার|তোমাকে/.test(lower)
      ? "tumi"
      : /\b(apni|apnar|apnake)\b|আপনি|আপনার|আপনাকে/.test(lower)
        ? "apni"
        : "neutral";
  const policy = DOMAIN_POLICIES[domain];
  const reply =
    script === "english"
      ? `[${policy.brand} Policy Preview] Received your request. Before proceeding, I will verify your identity and apply: ${policy.rules[0]}.`
      : `[${policy.brand} প্রিভিউ] আপনার অনুরোধটি পাওয়া গেছে। পরবর্তী ধাপে যাওয়ার আগে আমি পরিচয় যাচাই করব এবং নীতিমালা (${policy.rules[0]}) অনুসরণ করব।`;
  return {
    mode: "POLICY_SIMULATOR",
    model: "deterministic-policy-preview",
    domain,
    brand: policy.brand,
    condition,
    detected: { script, addressForm },
    policyChecks: policy.rules,
    suggestedTools: policy.tools,
    reply,
  };
}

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
      const trimmed = textToRun.trim();
      if (!trimmed) throw new Error("Input text is required");
      if (/\b(pin|otp|password)\s*[:=]\s*\d{4,6}\b/i.test(trimmed)) {
        throw new Error("Security guardrail: never submit raw PIN, OTP, or password values.");
      }
      const res = await fetch("/api/demo-eval", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input: trimmed, domain, condition }),
      });
      const ct = res.headers.get("content-type") || "";
      if (ct.includes("application/json")) {
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Evaluation failed");
        setResult(data);
      } else {
        setResult(runLocalPolicyPreview(trimmed, domain, condition));
      }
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
              href="/matrix"
              className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40 hover:text-[#006A4E]"
            >
              Matrix
            </Link>
            <Link
              href="/human-eval"
              className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40 hover:text-[#006A4E]"
            >
              Human Eval
            </Link>
            <span className="rounded-full border border-[#006A4E]/25 bg-[#006A4E]/10 px-3 py-1 text-xs font-semibold text-[#006A4E]">
              Interactive Custom Data Demo
            </span>
          </div>
        </div>

        <motion.header
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="space-y-2"
        >
          <h1 className="font-display text-3xl font-bold tracking-tight text-[#0F1E1A]">
            BanglaTau Live Model &amp; Custom Data Tester
          </h1>
          <p className="text-sm text-slate-600">
            যেকোনো বাংলা, বাংলিশ বা ইংরেজি কাস্টমার মেসেজ দিন অথবা JSONL/CSV ফাইল আপলোড করে মডেলের রেসপন্স ও পলিসি চেক করুন।
          </p>
        </motion.header>

        <div className="grid gap-6 md:grid-cols-3">
          <section className="md:col-span-2 space-y-4 rounded-2xl border border-[#E5DFD3] bg-white p-6 shadow-sm">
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
                  className="rounded-full border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-1.5 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40 hover:text-[#006A4E]"
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-4">
              <label className="space-y-1 text-xs font-medium text-slate-600">
                <span>Domain</span>
                <select
                  value={domain}
                  onChange={(e) => setDomain(e.target.value as Domain)}
                  className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-sm text-[#0F1E1A]"
                >
                  <option value="mfs">mfs (Shapla Pay)</option>
                  <option value="fcommerce">fcommerce (KenaBazaar)</option>
                  <option value="bank">bank (Kodom Bank PLC)</option>
                  <option value="telecom">telecom (Megh Telecom)</option>
                </select>
              </label>

              <label className="space-y-1 text-xs font-medium text-slate-600">
                <span>Language Condition</span>
                <select
                  value={condition}
                  onChange={(e) => setCondition(e.target.value as Condition)}
                  className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-sm text-[#0F1E1A]"
                >
                  <option value="C0">C0 (English)</option>
                  <option value="C1">C1 (Bangla User)</option>
                  <option value="C2">C2 (Banglish Noisy)</option>
                  <option value="C3">C3 (Full Bangla Stack)</option>
                </select>
              </label>
            </div>

            <label className="block space-y-1 text-xs font-medium text-slate-600">
              <span>Customer Input (Bangla / Banglish / English)</span>
              <textarea
                rows={4}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-3 text-sm text-[#0F1E1A] focus:border-[#006A4E] focus:outline-none"
                placeholder="এখানে আপনার টেস্ট মেসেজ লিখুন..."
              />
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-[#E5DFD3] bg-[#FAF8F4] px-4 py-2 text-xs font-medium text-[#0F1E1A] hover:border-[#006A4E]/40">
                <Upload className="h-4 w-4 text-[#006A4E]" />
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
                className="inline-flex items-center gap-2 rounded-full bg-[#006A4E] px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-[#00553E] disabled:opacity-50"
              >
                <Play className="h-4 w-4" />
                {loading ? "Running..." : "Run Model Check"}
              </button>
            </div>

            {batchRows.length > 0 && (
              <div className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-3 text-xs text-slate-600">
                Loaded {batchRows.length} rows from file (showing first row in editor).
              </div>
            )}
          </section>

          <section className="space-y-4 rounded-2xl border border-[#E5DFD3] bg-white p-6 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0F1E1A]">
              <Sparkles className="h-4 w-4 text-[#006A4E]" />
              Model Output &amp; Policy Check
            </h2>

            {error && (
              <div className="rounded-xl border border-[#D92B3A]/30 bg-[#D92B3A]/10 p-3 text-xs text-[#D92B3A]">
                {error}
              </div>
            )}

            {!result && !error && (
              <p className="text-xs text-slate-600">
                Click <strong>Run Model Check</strong> to inspect detected script, register (`তুই/তুমি/আপনি`), policy guardrails, and agent reply.
              </p>
            )}

            {result && (
              <div className="space-y-4 text-xs">
                <div className="flex items-center justify-between rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2">
                  <span className="text-slate-600">Mode</span>
                  <span className="font-mono font-semibold text-[#006A4E]">{result.mode}</span>
                </div>
                <div className="flex items-center justify-between rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2">
                  <span className="text-slate-600">Detected Script / Register</span>
                  <span className="font-mono font-semibold text-[#0F1E1A]">
                    {result.detected.script} / {result.detected.addressForm}
                  </span>
                </div>
                <div className="space-y-1">
                  <div className="font-medium text-slate-600">Agent Reply</div>
                  <div className="rounded-xl border border-[#006A4E]/25 bg-[#006A4E]/5 p-3 text-sm text-[#0F1E1A]">
                    {result.reply}
                  </div>
                </div>
                <div className="space-y-1">
                  <div className="flex items-center gap-1 font-medium text-slate-600">
                    <ShieldAlert className="h-3.5 w-3.5 text-[#D92B3A]" />
                    Enforced Policy Rules
                  </div>
                  <ul className="space-y-1 text-slate-700">
                    {result.policyChecks.map((rule) => (
                      <li key={rule} className="flex items-start gap-1.5">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#006A4E]" />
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
