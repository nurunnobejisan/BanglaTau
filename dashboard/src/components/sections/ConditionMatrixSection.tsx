"use client";

import React, { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Copy, Check, X, Layers, Terminal, Database } from "lucide-react";
import type { ConditionSpec, ObservatoryPayload } from "@/types/observatory";
import { useObservatoryUI } from "@/components/motion/MotionProvider";
import { BorderBeam } from "@/components/motion/BorderBeam";

const CATEGORIES = [
  "All",
  "Language & Register",
  "Multimodal & Web",
  "OS & Enterprise",
  "Multi-Agent & Security",
  "Causal & Field",
  "Federated",
] as const;

function ConditionMicroViz({ id }: { id: string }) {
  // Voice / Duplex equalizer bars
  if (id === "C8" || id === "C12") {
    return (
      <svg viewBox="0 0 28 16" className="h-4 w-7 shrink-0" aria-hidden="true">
        {[4, 10, 16, 22].map((x, i) => (
          <motion.rect
            key={x}
            x={x}
            y={3}
            width={3}
            height={10}
            rx={1.5}
            fill={i % 2 === 0 ? "#006A4E" : "#D92B3A"}
            animate={{ scaleY: [0.35, 1, 0.45, 0.9, 0.35] }}
            transition={{ duration: 1.4, repeat: Infinity, delay: i * 0.16 }}
            style={{ transformOrigin: `${x + 1.5}px 13px` }}
          />
        ))}
      </svg>
    );
  }
  // OS / CLI blinking cursor waveform
  if (id === "C11" || id === "C15") {
    return (
      <svg viewBox="0 0 28 16" className="h-4 w-7 shrink-0" aria-hidden="true">
        <path d="M 3 4 L 9 8 L 3 12" fill="none" stroke="#006A4E" strokeWidth="1.8" strokeLinecap="round" />
        <motion.rect
          x={13}
          y={10}
          width={9}
          height={2.2}
          rx={1}
          fill="#C26D2D"
          animate={{ opacity: [1, 0.15, 1] }}
          transition={{ duration: 0.95, repeat: Infinity }}
        />
      </svg>
    );
  }
  // Multi-agent / Swarm / A2A orbiting nodes
  if (id === "C13" || id === "C16" || id === "C19") {
    return (
      <svg viewBox="0 0 28 16" className="h-4 w-7 shrink-0" aria-hidden="true">
        <circle cx={14} cy={8} r={2.2} fill="#006A4E" />
        <motion.g
          animate={{ rotate: 360 }}
          transition={{ duration: 4.5, repeat: Infinity, ease: "linear" }}
          style={{ transformOrigin: "14px 8px" }}
        >
          <circle cx={6} cy={8} r={1.8} fill="#D92B3A" />
          <circle cx={22} cy={8} r={1.8} fill="#C26D2D" />
        </motion.g>
      </svg>
    );
  }
  // Causal radar ping
  if (id === "C20" || id === "C23") {
    return (
      <svg viewBox="0 0 28 16" className="h-4 w-7 shrink-0" aria-hidden="true">
        <circle cx={14} cy={8} r={2} fill="#D92B3A" />
        <motion.circle
          cx={14}
          cy={8}
          r={6}
          fill="none"
          stroke="#006A4E"
          strokeWidth="1.2"
          animate={{ scale: [0.4, 1.15], opacity: [0.9, 0] }}
          transition={{ duration: 1.6, repeat: Infinity }}
          style={{ transformOrigin: "14px 8px" }}
        />
      </svg>
    );
  }
  // Default subtle pulsing signal dots (C0-C7, C21, etc.)
  return (
    <svg viewBox="0 0 28 16" className="h-4 w-7 shrink-0" aria-hidden="true">
      {[5, 14, 23].map((cx, i) => (
        <motion.circle
          key={cx}
          cx={cx}
          cy={8}
          r={2}
          fill={i === 1 ? "#C26D2D" : "#006A4E"}
          animate={{ opacity: [0.3, 1, 0.3] }}
          transition={{ duration: 1.8, repeat: Infinity, delay: i * 0.28 }}
        />
      ))}
    </svg>
  );
}

export function ConditionMatrixSection({
  data,
  selectedConditionId,
  onSelectCondition,
}: {
  data: ObservatoryPayload;
  selectedConditionId: string | null;
  onSelectCondition: (id: string | null) => void;
}) {
  const { langMode, showToast, emitSpark } = useObservatoryUI();
  const [category, setCategory] = useState<string>("All");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedConditionId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onSelectCondition(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedConditionId, onSelectCondition]);

  const filtered = useMemo(() => {
    if (category === "All") return data.conditions;
    return data.conditions.filter((c) => c.category === category);
  }, [data.conditions, category]);

  const activeCondition: ConditionSpec | null = useMemo(() => {
    if (!selectedConditionId) return null;
    return data.conditions.find((c) => c.id === selectedConditionId) ?? null;
  }, [data.conditions, selectedConditionId]);

  const activeManifest = useMemo(() => {
    if (!activeCondition) return null;
    return data.manifests.find((m) => m.version === activeCondition.linked_manifest) ?? null;
  }, [data.manifests, activeCondition]);

  const copyText = (
    e: React.MouseEvent<HTMLButtonElement>,
    text: string,
    key: string,
    label: string,
  ) => {
    void navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    emitSpark(e.clientX, e.clientY);
    showToast(`Copied ${label}`);
    window.setTimeout(() => setCopiedKey(null), 1600);
  };

  return (
    <section id="conditions" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
      <div className="mb-8 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <span className="font-mono text-xs font-semibold uppercase tracking-widest text-[#C26D2D]">
            {data.summary.conditions_count} Conditions · {data.summary.domains_count} Domains + Cross-Domain
          </span>
          <h2 className="mt-1 font-display text-3xl font-bold tracking-tight text-[#0F1E1A] sm:text-4xl">
            Condition Matrix (C0–C24) &amp; Domain Explorer
          </h2>
        </div>
      </div>

      {/* Category Filter Pills */}
      <div className="mb-6 flex flex-wrap gap-2">
        {CATEGORIES.map((cat) => {
          const isCur = cat === category;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`relative rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                isCur
                  ? "text-white"
                  : "border border-[#E5DFD3] bg-white text-slate-600 hover:border-[#006A4E]/40 hover:text-[#006A4E]"
              }`}
            >
              {isCur && (
                <motion.span
                  layoutId="condition-cat-pill"
                  transition={{ type: "spring", stiffness: 360, damping: 28 }}
                  className="absolute inset-0 rounded-full bg-[#006A4E]"
                />
              )}
              <span className="relative z-10">{cat}</span>
            </button>
          );
        })}
      </div>

      {/* Bento Grid with Ambient Micro-Visualizers */}
      <motion.div layout className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <AnimatePresence mode="popLayout">
          {filtered.map((cond) => (
            <motion.button
              key={cond.id}
              layout
              type="button"
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.94 }}
              whileHover={{ y: -3 }}
              transition={{ duration: 0.2 }}
              onClick={() => onSelectCondition(cond.id)}
              className="glass-card group relative overflow-hidden rounded-2xl p-4 text-left transition hover:border-[#006A4E]/55 hover:shadow-md"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="rounded-md border border-[#006A4E]/25 bg-[#006A4E]/10 px-2 py-0.5 font-mono text-xs font-bold text-[#006A4E]">
                  {cond.id}
                </span>
                <div className="flex items-center gap-1.5">
                  <ConditionMicroViz id={cond.id} />
                  <span className="font-mono text-[10px] text-slate-500">{cond.linked_manifest}</span>
                </div>
              </div>
              <div className="mt-2.5 font-bn text-sm font-semibold text-[#0F1E1A] group-hover:text-[#006A4E]">
                {langMode === "bn" ? cond.label_bn : cond.label_en}
              </div>
              <div className="mt-2 flex items-center justify-between font-mono text-[10px] text-slate-500">
                <span>{cond.category}</span>
                <span className="font-semibold text-[#D92B3A]">{cond.linked_tasks} tasks</span>
              </div>
            </motion.button>
          ))}
        </AnimatePresence>
      </motion.div>

      {/* 8 Synthetic Domains + cross_domain */}
      <div className="mt-12">
        <h3 className="mb-4 inline-flex items-center gap-2 font-display text-xl font-bold text-[#0F1E1A]">
          <Database className="h-5 w-5 text-[#006A4E]" /> Synthetic Bangladeshi Domains ({data.summary.root_domain_tasks} Root Tasks · {data.summary.kb_circulars_count} KB Circulars)
        </h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {data.domains.map((dom) => (
            <motion.div
              key={dom.id}
              whileHover={{ y: -3 }}
              className="glass-card rounded-2xl p-4 transition hover:border-[#006A4E]/45"
            >
              <div className="flex items-center justify-between">
                <div>
                  <span className="font-mono text-xs font-semibold text-[#C26D2D]">{dom.id}</span>
                  <h4 className="font-display text-base font-bold text-[#0F1E1A]">{dom.brand}</h4>
                </div>
                <span className="rounded-lg border border-[#006A4E]/25 bg-[#006A4E]/10 px-2.5 py-1 font-mono text-xs font-bold text-[#006A4E]">
                  {dom.root_tasks} tasks
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">{dom.summary}</p>
              <div className="mt-3 flex flex-wrap gap-1.5 font-mono text-[10px] text-slate-600">
                <span className="rounded border border-[#E5DFD3] bg-[#FAF8F4] px-2 py-0.5">easy {dom.easy}</span>
                <span className="rounded border border-[#E5DFD3] bg-[#FAF8F4] px-2 py-0.5">hard {dom.hard}</span>
                <span className="rounded border border-[#E5DFD3] bg-[#FAF8F4] px-2 py-0.5">refusal {dom.refusal}</span>
                <span className="rounded border border-[#C26D2D]/25 bg-[#C26D2D]/10 px-2 py-0.5 font-semibold text-[#9A4E16]">
                  {dom.kb_circulars} circulars
                </span>
              </div>
            </motion.div>
          ))}
        </div>
      </div>

      {/* Slide-Over Condition Inspector Drawer */}
      <AnimatePresence>
        {activeCondition && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => onSelectCondition(null)}
            className="fixed inset-0 z-50 flex justify-end bg-[#0F1E1A]/35 backdrop-blur-sm"
          >
            <motion.aside
              role="dialog"
              aria-modal="true"
              aria-label={`Condition Inspector ${activeCondition.id}`}
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "spring", stiffness: 320, damping: 32 }}
              onClick={(e) => e.stopPropagation()}
              className="relative flex h-full w-full max-w-md flex-col overflow-hidden border-l border-[#E5DFD3] bg-[#FAF8F4] p-6 shadow-2xl"
            >
              <BorderBeam variant="emerald" />

              <div className="flex items-center justify-between border-b border-[#E5DFD3] pb-4">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-[#006A4E]" />
                  <span className="font-mono text-sm font-bold text-[#006A4E]">{activeCondition.id}</span>
                  <span className="font-mono text-xs text-slate-500">({activeCondition.key})</span>
                </div>
                <button
                  type="button"
                  aria-label="Close condition inspector"
                  onClick={() => onSelectCondition(null)}
                  className="inline-flex min-h-6 min-w-6 items-center justify-center rounded-lg p-1.5 text-slate-500 hover:bg-white hover:text-[#D92B3A]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="mt-5 flex-1 space-y-5 overflow-y-auto">
                <div>
                  <h4 className="font-display text-lg font-bold text-[#0F1E1A]">{activeCondition.label_en}</h4>
                  <p className="mt-1 font-bn text-sm font-medium text-[#006A4E]">{activeCondition.label_bn}</p>
                </div>

                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-xl border border-[#E5DFD3] bg-white p-3">
                    <div className="text-[10px] uppercase text-slate-500">Category</div>
                    <div className="mt-1 font-semibold text-[#0F1E1A]">{activeCondition.category}</div>
                  </div>
                  <div className="rounded-xl border border-[#E5DFD3] bg-white p-3">
                    <div className="text-[10px] uppercase text-slate-500">Surface Mode</div>
                    <div className="mt-1 break-all font-mono font-semibold text-[#006A4E]">{activeCondition.surface_mode}</div>
                  </div>
                </div>

                {activeManifest && (
                  <div className="space-y-2 rounded-2xl border border-[#E5DFD3] bg-white p-4">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono font-semibold text-[#C26D2D]">{activeManifest.path}</span>
                      <span className="font-mono text-slate-500">{activeManifest.total_tasks} tasks</span>
                    </div>
                    <div className="flex items-center justify-between gap-2 rounded-lg border border-[#ECE7DC] bg-[#FAF8F4] px-3 py-2 font-mono text-[11px] text-[#0F1E1A]">
                      <span className="truncate">{activeManifest.manifest_sha256}</span>
                      <button
                        type="button"
                        aria-label="Copy manifest SHA-256"
                        onClick={(e) => copyText(e, activeManifest.manifest_sha256, "sha", "Manifest SHA-256")}
                        className="inline-flex min-h-6 min-w-6 shrink-0 items-center justify-center rounded p-1 text-[#006A4E] hover:bg-white hover:text-[#D92B3A]"
                      >
                        {copiedKey === "sha" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                      </button>
                    </div>
                  </div>
                )}

                <div className="space-y-2">
                  <div className="inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider text-slate-600">
                    <Terminal className="h-3.5 w-3.5 text-[#C26D2D]" /> Reproduce Locally ($0)
                  </div>
                  <div className="flex items-center justify-between gap-2 rounded-xl bg-[#0F1E1A] px-3.5 py-3 font-mono text-xs text-emerald-300">
                    <code className="break-all">{activeCondition.cli_command}</code>
                    <button
                      type="button"
                      aria-label="Copy CLI command"
                      onClick={(e) => copyText(e, activeCondition.cli_command, "cli", "CLI Command")}
                      className="inline-flex min-h-6 min-w-6 shrink-0 items-center justify-center rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                    >
                      {copiedKey === "cli" ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              </div>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
