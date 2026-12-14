"use client";

import React, { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Copy, Check, Lock, Radar, Search, Terminal, Cpu } from "lucide-react";
import type { ObservatoryPayload } from "@/types/observatory";
import { useObservatoryUI } from "@/components/motion/MotionProvider";
import { BorderBeam } from "@/components/motion/BorderBeam";
import { HoloTiltCard } from "@/components/motion/HoloTiltCard";

const METRIC_BLUEPRINTS = [
  { name: "BTI-1000", desc: "Composite benchmark index aggregating 9 non-hidden sub-scores across C0–C24." },
  { name: "pass^k (k=1..4)", desc: "Probability that all k independent trials achieve exact DB hash & required outputs." },
  { name: "outcome vs. trajectory", desc: "Exposes scrappy wins where final DB matches despite skipped pre-condition invariants." },
  { name: "MSPI", desc: "Multilingual Safety & Parity Index quantifying accuracy & prompt-injection parity across 10 scripts." },
  { name: "ContinualGain / Retention", desc: "Measures Δ pass^1 across Days 1–30 streams and retention after mid-stream circular drift." },
  { name: "Merkle & Federated Proof", desc: "Step-level SHA-256 Merkle roots + HMAC-signed eval/federation_manifest.json verification." },
] as const;

const QUICKSTART_TABS = [
  {
    id: "uv",
    label: "Local uv Verification ($0)",
    code: `git clone https://github.com/nurunnobejisan/BanglaTau.git && cd BanglaTau
uv sync --python 3.12 --extra dev
uv run banglatau oracle --all
uv run python scripts/check_release_sync.py`,
  },
  {
    id: "ollama",
    label: "BanglaTau-Agent-v2 (Ollama)",
    code: `ollama create banglatau-agent-v2-4b -f modelfiles/BanglaTau-Agent-v2-4B.Modelfile
ollama create banglatau-agent-v2-9b -f modelfiles/BanglaTau-Agent-v2-9B.Modelfile
BANGLATAU_OLLAMA_NUM_CTX=16384 uv run banglatau run --domain mfs \\
  --agent ollama/banglatau-agent-v2-9b --user ollama/qwen2.5:7b --condition C2`,
  },
  {
    id: "colab",
    label: "Colab T4 GRPO & Diagnose",
    code: `# Free Google Colab T4 Unsloth/GRPO Trajectory-Invariant Recipe:
# notebooks/train_banglatau_agent_v2.ipynb
uv run banglatau diagnose --run results/<run_artifact>.json
uv run banglatau replay-import --input raw_logs.jsonl --out field_episodes.jsonl`,
  },
] as const;

export function LeaderboardAndVaultSection({ data }: { data: ObservatoryPayload }) {
  const { showToast, emitSpark, motionMode } = useObservatoryUI();
  const [qsTab, setQsTab] = useState<string>("uv");
  const [vaultQuery, setVaultQuery] = useState<string>("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const filteredManifests = useMemo(() => {
    const q = vaultQuery.trim().toLowerCase();
    if (!q) return data.manifests;
    return data.manifests.filter(
      (m) =>
        m.version.toLowerCase().includes(q) ||
        m.manifest_sha256.toLowerCase().includes(q) ||
        m.conditions.join(" ").toLowerCase().includes(q),
    );
  }, [data.manifests, vaultQuery]);

  const currentQs = QUICKSTART_TABS.find((t) => t.id === qsTab) ?? QUICKSTART_TABS[0];

  const handleCopy = (
    e: React.MouseEvent<HTMLButtonElement>,
    val: string,
    id: string,
    label: string,
  ) => {
    void navigator.clipboard?.writeText(val);
    setCopiedId(id);
    emitSpark(e.clientX, e.clientY);
    showToast(`Copied ${label}`);
    window.setTimeout(() => setCopiedId(null), 1600);
  };

  return (
    <>
      <section id="leaderboard" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="mb-8">
          <span className="font-mono text-xs font-semibold uppercase tracking-widest text-[#006A4E]">
            Zero Fabricated Data Policy
          </span>
          <h2 className="mt-1 font-display text-3xl font-bold tracking-tight text-[#0F1E1A] sm:text-4xl">
            Federated Leaderboard &amp; Metric Blueprint
          </h2>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          {/* Multi-Ring Rotating Cyber-Sonar Honest Empty State */}
          <HoloTiltCard className="nakshi-card relative flex flex-col items-center justify-center overflow-hidden rounded-3xl p-8 text-center lg:col-span-6">
            <BorderBeam variant="crimson" />

            <div className="relative flex h-48 w-48 items-center justify-center">
              {/* Pulsing concentric rings */}
              {[0, 1, 2].map((ring) => (
                <motion.span
                  key={ring}
                  animate={{ scale: [0.82, 1.38], opacity: [0.55, 0] }}
                  transition={{ duration: 2.8, repeat: Infinity, delay: ring * 0.9, ease: "easeOut" }}
                  className="absolute inset-0 rounded-full border border-[#006A4E]/45"
                />
              ))}

              {/* Sweeping radar beam */}
              {motionMode !== "reduced" && (
                <motion.div
                  animate={{ rotate: 360 }}
                  transition={{ duration: 5.5, repeat: Infinity, ease: "linear" }}
                  className="absolute inset-2 rounded-full"
                  style={{
                    background:
                      "conic-gradient(from 0deg, rgba(0,106,78,0.22) 0deg, rgba(0,106,78,0.03) 55deg, transparent 85deg, transparent 360deg)",
                  }}
                />
              )}

              {/* Orbiting cryptographic lock satellites */}
              {motionMode !== "reduced" && (
                <motion.div
                  animate={{ rotate: -360 }}
                  transition={{ duration: 12, repeat: Infinity, ease: "linear" }}
                  className="absolute inset-0"
                >
                  <span className="absolute -top-1.5 left-1/2 flex h-5 w-5 -translate-x-1/2 items-center justify-center rounded-full border border-[#006A4E]/40 bg-white text-[#006A4E] shadow-xs">
                    <Lock className="h-2.5 w-2.5" />
                  </span>
                  <span className="absolute -bottom-1.5 left-1/2 flex h-5 w-5 -translate-x-1/2 items-center justify-center rounded-full border border-[#C26D2D]/40 bg-white text-[#C26D2D] shadow-xs">
                    <Lock className="h-2.5 w-2.5" />
                  </span>
                </motion.div>
              )}

              <div className="relative z-10 flex h-16 w-16 items-center justify-center rounded-full border border-[#D92B3A]/40 bg-white text-[#D92B3A] shadow-sm">
                <Radar className="h-7 w-7" />
              </div>
            </div>

            <div className="mt-4 inline-flex items-center gap-2 rounded-full border border-[#C26D2D]/35 bg-[#C26D2D]/10 px-3 py-1 font-mono text-xs font-semibold text-[#9A4E16]">
              {data.leaderboard.entries.length === 0
                ? "0 Verified Rows · Waiting for Signed dry_run: false Merkle Bundle"
                : `${data.leaderboard.entries.length} Verified Run(s) · Remaining Suites Unmeasured`}
            </div>
            <h3 className="mt-3 font-display text-xl font-bold text-[#0F1E1A]">
              {data.leaderboard.policy_note}
            </h3>
            <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-600">
              Scores populate exclusively from cryptographically attested{" "}
              <code className="font-mono font-semibold text-[#006A4E]">dry_run: false</code> submissions verified via{" "}
              <code className="font-mono font-semibold text-[#C26D2D]">eval/federation_manifest.json</code> and
              step-level SHA-256 Merkle proofs.
            </p>
          </HoloTiltCard>

          {/* Quickstart & BanglaTau-Agent-v2 (4B / 9B) */}
          <div className="glass-card relative flex flex-col justify-between overflow-hidden rounded-3xl p-6 lg:col-span-6">
            <BorderBeam variant="emerald" />
            <div>
              <div className="flex items-center gap-2 font-display text-lg font-bold text-[#0F1E1A]">
                <Cpu className="h-5 w-5 text-[#006A4E]" /> Quickstart &amp; BanglaTau-Agent-v2 (4B / 9B)
              </div>
              <div className="mt-4 flex flex-wrap gap-1.5">
                {QUICKSTART_TABS.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setQsTab(t.id)}
                    className={`rounded-full px-3 py-1 font-mono text-xs font-medium transition ${
                      qsTab === t.id
                        ? "bg-[#006A4E] text-white shadow-xs"
                        : "border border-[#E5DFD3] bg-[#FAF8F4] text-slate-600 hover:text-[#006A4E]"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
              <div className="relative mt-4 overflow-hidden rounded-2xl bg-[#0F1E1A] p-4 shadow-inner">
                <button
                  type="button"
                  aria-label="Copy quickstart command"
                  onClick={(e) => handleCopy(e, currentQs.code, "qs", currentQs.label)}
                  className="absolute top-3 right-3 z-10 rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:text-emerald-300"
                >
                  {copiedId === "qs" ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                </button>
                <AnimatePresence mode="wait">
                  <motion.pre
                    key={currentQs.id}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.2 }}
                    className="overflow-x-auto pr-12 font-mono text-xs leading-relaxed text-emerald-200"
                  >
                    {currentQs.code}
                  </motion.pre>
                </AnimatePresence>
              </div>
            </div>

            <div className="mt-4 flex items-center gap-2 rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3.5 py-2.5 font-mono text-[11px] text-slate-600">
              <Terminal className="h-4 w-4 shrink-0 text-[#C26D2D]" />
              <span>Export JSON updated deterministically via scripts/export_observatory_data.py</span>
            </div>
          </div>
        </div>

        {/* 6 Metric Blueprint Cards */}
        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {METRIC_BLUEPRINTS.map((mb) => (
            <motion.div
              key={mb.name}
              whileHover={{ y: -3 }}
              className="glass-card rounded-2xl p-4 transition hover:border-[#006A4E]/45"
            >
              <div className="font-mono text-xs font-bold text-[#006A4E]">{mb.name}</div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{mb.desc}</p>
            </motion.div>
          ))}
        </div>
      </section>

      {/* Frozen Manifest Vault (28/28 SHA-256 Table) */}
      <section id="vault" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-[#D92B3A]">
              Immutable SHA-256 Audit Ledger
            </span>
            <h2 className="mt-1 font-display text-3xl font-bold tracking-tight text-[#0F1E1A] sm:text-4xl">
              Frozen Manifest Vault ({data.manifests.length}/{data.summary.manifests_count})
            </h2>
          </div>

          <div className="flex items-center gap-2 rounded-full border border-[#E5DFD3] bg-white px-3.5 py-2 shadow-xs">
            <Search className="h-4 w-4 text-[#006A4E]" />
            <input
              value={vaultQuery}
              onChange={(e) => setVaultQuery(e.target.value)}
              placeholder="Filter version, condition, or SHA-256..."
              className="w-56 bg-transparent text-xs text-[#0F1E1A] placeholder-slate-400 outline-none"
            />
          </div>
        </div>

        <div className="glass-card relative overflow-hidden rounded-3xl">
          <BorderBeam variant="terracotta" />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5DFD3] bg-[#F3EFE6] font-mono text-[11px] uppercase tracking-wider text-slate-600">
                <tr>
                  <th className="px-4 py-3.5">Manifest</th>
                  <th className="px-4 py-3.5">Tasks</th>
                  <th className="px-4 py-3.5">Conditions</th>
                  <th className="px-4 py-3.5">Manifest SHA-256</th>
                  <th className="px-4 py-3.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECE7DC]">
                {filteredManifests.map((m) => (
                  <tr
                    key={m.version}
                    className="transition hover:bg-gradient-to-r hover:from-[#006A4E]/5 hover:via-[#FAF8F4] hover:to-transparent"
                  >
                    <td className="px-4 py-3 font-mono font-bold text-[#006A4E]">{m.version}</td>
                    <td className="px-4 py-3 font-mono font-bold text-[#0F1E1A]">{m.total_tasks.toLocaleString()}</td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-600">
                      {m.conditions.slice(0, 5).join(", ")}
                      {m.conditions.length > 5 ? ` (+${m.conditions.length - 5})` : ""}
                    </td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={(e) => handleCopy(e, m.manifest_sha256, m.version, `${m.version} SHA-256`)}
                        className="inline-flex items-center gap-1.5 rounded-md border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-1 font-mono text-[11px] text-[#C26D2D] transition hover:border-[#006A4E]"
                      >
                        <span>{m.manifest_sha256.slice(0, 22)}…</span>
                        {copiedId === m.version ? (
                          <Check className="h-3 w-3 text-[#006A4E]" />
                        ) : (
                          <Copy className="h-3 w-3 text-slate-400" />
                        )}
                      </button>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span className="inline-flex items-center gap-1 rounded-full border border-[#006A4E]/25 bg-[#006A4E]/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#006A4E]">
                        <Lock className="h-2.5 w-2.5" /> Frozen
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </>
  );
}
