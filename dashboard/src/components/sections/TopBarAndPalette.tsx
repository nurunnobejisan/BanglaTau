"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { Search, Command, ShieldCheck, X } from "lucide-react";
import type { LangMode, MotionMode, ObservatoryPayload } from "@/types/observatory";
import { useObservatoryUI } from "@/components/motion/MotionProvider";
import { ShaplaCrest } from "@/components/motion/BanglaCulturalMotifs";

export function TopBarAndPalette({
  data,
  onSelectCondition,
}: {
  data: ObservatoryPayload;
  onSelectCondition: (id: string) => void;
}) {
  const { motionMode, setMotionMode, langMode, setLangMode, toastMessage } = useObservatoryUI();
  const [open, setOpen] = useState<boolean>(false);
  const [query, setQuery] = useState<string>("");

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const conds = data.conditions
      .filter((c) => !q || `${c.id} ${c.key} ${c.label_en} ${c.category}`.toLowerCase().includes(q))
      .slice(0, 6);
    const mans = data.manifests
      .filter((m) => !q || `${m.version} ${m.manifest_sha256}`.toLowerCase().includes(q))
      .slice(0, 5);
    return { conds, mans };
  }, [data.conditions, data.manifests, query]);

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-[#E5DFD3] bg-[#FAF8F4]/90 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <a
              href="#top"
              className="flex items-center gap-2.5 font-display text-base font-bold tracking-tight text-[#0F1E1A]"
            >
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#006A4E]/20 bg-white shadow-sm">
                <ShaplaCrest className="h-7 w-7" />
              </span>
              <span className="flex flex-col leading-tight">
                <span>BanglaTau-AgriFin</span>
                <span className="font-bn text-[10px] font-medium text-[#006A4E]">বাংলা-তাউ · বাংলাদেশ 🇧🇩</span>
              </span>
            </a>
            <span className="hidden items-center gap-1.5 rounded-full border border-[#006A4E]/25 bg-[#006A4E]/8 px-3 py-1 font-mono text-[11px] font-medium text-[#006A4E] md:inline-flex">
              <ShieldCheck className="h-3.5 w-3.5 text-[#D92B3A]" /> v{data.version} · {data.commit_sha} ·{" "}
              {data.summary.canonical_tasks.toLocaleString()} Tasks · Zero Fabricated Data
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <nav className="flex items-center gap-1.5" aria-label="Observatory pages">
              <Link
                href="/demo"
                className="rounded-full border border-[#006A4E]/30 bg-[#006A4E]/10 px-3 py-1 text-[11px] font-semibold text-[#006A4E] transition hover:bg-[#006A4E] hover:text-white"
              >
                Live Demo
              </Link>
              <Link
                href="/matrix"
                className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1 text-[11px] font-medium text-[#0F1E1A] transition hover:border-[#006A4E]/40 hover:text-[#006A4E]"
              >
                Matrix
              </Link>
              <Link
                href="/human-eval"
                className="rounded-full border border-[#E5DFD3] bg-white px-3 py-1 text-[11px] font-medium text-[#0F1E1A] transition hover:border-[#006A4E]/40 hover:text-[#006A4E]"
              >
                Human Eval
              </Link>
            </nav>

            {/* Motion tier toggle */}
            <div className="hidden items-center rounded-full border border-[#E5DFD3] bg-white p-0.5 text-[11px] shadow-xs sm:flex">
              {(["hyper", "full", "balanced", "reduced"] as const satisfies readonly MotionMode[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMotionMode(m)}
                  className={`rounded-full px-2.5 py-1 capitalize transition ${
                    motionMode === m
                      ? "bg-[#006A4E] font-semibold text-white"
                      : "text-slate-600 hover:text-[#006A4E]"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            {/* Language mode toggle */}
            <div className="flex items-center rounded-full border border-[#E5DFD3] bg-white p-0.5 text-[11px] shadow-xs">
              {(
                [
                  { id: "en", label: "EN" },
                  { id: "bn", label: "বাংলা" },
                  { id: "banglish", label: "Banglish" },
                ] as const satisfies ReadonlyArray<{ id: LangMode; label: string }>
              ).map((l) => (
                <button
                  key={l.id}
                  type="button"
                  onClick={() => setLangMode(l.id)}
                  className={`rounded-full px-2.5 py-1 font-bn transition ${
                    langMode === l.id
                      ? "bg-[#D92B3A] font-semibold text-white"
                      : "text-slate-600 hover:text-[#D92B3A]"
                  }`}
                >
                  {l.label}
                </button>
              ))}
            </div>

            {/* Command Palette button */}
            <button
              type="button"
              onClick={() => setOpen(true)}
              aria-label="Open Command Palette (Command + K)"
              className="inline-flex items-center gap-1 rounded-full border border-[#006A4E]/25 bg-white px-3 py-1.5 font-mono text-xs font-semibold text-[#0F1E1A] shadow-xs transition hover:border-[#006A4E] hover:text-[#006A4E]"
            >
              <Command className="h-3.5 w-3.5 text-[#006A4E]" />
              <span>K</span>
            </button>
          </div>
        </div>
      </header>

      {/* Command Palette Modal */}
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setOpen(false)}
            className="fixed inset-0 z-50 flex items-start justify-center bg-[#0F1E1A]/40 px-4 pt-20 backdrop-blur-md"
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-label="Command Palette"
              initial={{ opacity: 0, scale: 0.96, y: -12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: -12 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-xl overflow-hidden rounded-2xl border border-[#E5DFD3] bg-white shadow-2xl"
            >
              <div className="flex items-center gap-3 border-b border-[#E5DFD3] px-4 py-3">
                <Search className="h-4 w-4 text-[#006A4E]" />
                <input
                  autoFocus
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Jump to condition (C0–C24), manifest (v1.0–v21.0), or SHA-256..."
                  className="w-full bg-transparent text-sm text-[#0F1E1A] placeholder-slate-400 outline-none"
                />
                <button
                  type="button"
                  aria-label="Close command palette"
                  onClick={() => setOpen(false)}
                  className="inline-flex min-h-6 min-w-6 items-center justify-center rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-[#D92B3A]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="max-h-80 space-y-4 overflow-y-auto p-4">
                <div>
                  <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-slate-500">
                    Conditions (C0–C24)
                  </div>
                  <div className="space-y-1">
                    {results.conds.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => {
                          onSelectCondition(c.id);
                          setOpen(false);
                          document.getElementById("conditions")?.scrollIntoView({ behavior: "smooth" });
                        }}
                        className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-xs text-[#0F1E1A] hover:bg-[#006A4E]/10"
                      >
                        <span>
                          <strong className="font-mono text-[#006A4E]">{c.id}</strong> · {c.label_en}
                        </span>
                        <span className="font-mono text-[10px] text-slate-500">{c.linked_manifest}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-slate-500">
                    Frozen Manifests (28/28)
                  </div>
                  <div className="space-y-1">
                    {results.mans.map((m) => (
                      <a
                        key={m.version}
                        href="#vault"
                        onClick={() => setOpen(false)}
                        className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-xs text-[#0F1E1A] hover:bg-[#C26D2D]/10"
                      >
                        <span className="font-mono font-semibold text-[#C26D2D]">{m.version}</span>
                        <span className="font-mono text-[10px] text-slate-500">
                          {m.total_tasks} tasks · {m.manifest_sha256.slice(0, 18)}…
                        </span>
                      </a>
                    ))}
                  </div>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Spring Toast Notification */}
      <AnimatePresence>
        {toastMessage && (
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.95 }}
            className="fixed right-5 bottom-5 z-50 rounded-xl border border-[#006A4E]/40 bg-[#006A4E] px-4 py-2.5 font-mono text-xs text-white shadow-xl md:bottom-20"
          >
            {toastMessage}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
