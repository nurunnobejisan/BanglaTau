"use client";

import React from "react";
import { motion } from "framer-motion";
import { CheckCircle2, ArrowRight, Terminal, Shield, Activity } from "lucide-react";
import type { ObservatoryPayload } from "@/types/observatory";
import { useObservatoryUI } from "@/components/motion/MotionProvider";
import {
  MagneticButton,
  ParticleConstellation,
  RollingCounter,
} from "@/components/motion/MotionPrimitives";
import { AlponaMandala } from "@/components/motion/BanglaCulturalMotifs";
import { HoloTiltCard } from "@/components/motion/HoloTiltCard";
import { BorderBeam } from "@/components/motion/BorderBeam";
import { ScrambleText, SplitRevealHeading } from "@/components/motion/KineticText";
import { SovereignOrbitalCanvas } from "@/components/motion/SovereignOrbitalCanvas";

const HERO_COPY = {
  en: {
    greeting: "স্বাগতম · Built in Dhaka, Bangladesh 🇧🇩",
    eyebrow: "Sovereign AI Evaluation Observatory · v21.0.0",
    sub: "2,871 oracle-verified, policy-bound tasks across 9 synthetic Bangladeshi domains (including KrishiLoan AgriFin) and 25 conditions (C0–C24) — uniting MCP, A2A zero-trust, formal trajectory invariants, 10-locale South Asian parity, and Merkle attestations at $0 local API cost. Launch scope is the frozen 192-task v1.0 core over C0–C3; C4–C24 are experimental.",
  },
  bn: {
    greeting: "স্বাগতম · ঢাকা থেকে বিশ্বমঞ্চে 🇧🇩",
    eyebrow: "সার্বভৌম এআই মূল্যায়ন অবজারভেটরি · v21.0.0",
    sub: "৯টি সিন্থেটিক বাংলাদেশি ডোমেইন (KrishiLoan কৃষি ঋণসহ) ও ২৫টি শর্তে (C0–C24) ২,৮৭১টি ওরাকল-যাচাইকৃত টাস্ক — MCP, A2A জিরো-ট্রাস্ট, ফরমাল ইনভ্যারিয়েন্ট, দক্ষিণ এশীয় বহু-লিপি সমতা এবং মার্কেল প্রুফ সম্পূর্ণ $0 লোকাল খরচে। লঞ্চ স্কোপ হলো C0–C3-তে ফ্রিজ করা ১৯২-টাস্ক v1.0 কোর; C4–C24 experimental।",
  },
  banglish: {
    greeting: "Shagotom · Dhaka theke Bishwomonche 🇧🇩",
    eyebrow: "Sovereign AI Evaluation Observatory · v21.0.0",
    sub: "9-ti synthetic Bangladeshi domain (KrishiLoan AgriFin shoho) ar 25-ti condition (C0–C24) jure 2,871 oracle-verified tasks — MCP, A2A zero-trust, formal trajectory invariants, South Asian MSPI ar Merkle proof shompurno $0 local cost-e. Launch scope holo C0–C3-te frozen 192-task v1.0 core; C4–C24 experimental.",
  },
} as const;

const SPARKLINES: ReadonlyArray<string> = [
  "M 2 18 L 12 15 L 22 13 L 32 10 L 42 6 L 54 3",
  "M 2 17 L 14 14 L 24 14 L 34 9 L 44 6 L 54 4",
  "M 2 18 L 10 16 L 20 12 L 32 9 L 44 5 L 54 2",
  "M 2 16 L 14 13 L 26 11 L 36 8 L 46 6 L 54 4",
  "M 2 14 L 14 14 L 26 10 L 38 7 L 48 5 L 54 4",
  "M 2 12 L 16 12 L 30 12 L 42 12 L 54 12",
];

export function HeroSection({ data }: { data: ObservatoryPayload }) {
  const { langMode, emitSpark } = useObservatoryUI();
  const copy = HERO_COPY[langMode];

  const stats = [
    { label: "Canonical Oracle Tasks", value: data.summary.canonical_tasks, suffix: "", accent: "text-[#006A4E]", stroke: "#006A4E" },
    { label: "Evaluation Conditions", value: data.summary.conditions_count, suffix: " (C0–C24)", accent: "text-[#D92B3A]", stroke: "#D92B3A" },
    { label: "SHA-256 Manifests", value: data.summary.manifests_count, suffix: "", accent: "text-[#C26D2D]", stroke: "#C26D2D" },
    { label: "Bilingual Circulars", value: data.summary.kb_circulars_count, suffix: "", accent: "text-[#006A4E]", stroke: "#059669" },
    { label: "Synthetic Domains", value: data.summary.domains_count, suffix: " + 1", accent: "text-[#0F1E1A]", stroke: "#0F1E1A" },
    { label: "Local API Cost", value: data.summary.local_api_cost_usd, prefix: "$", suffix: "", accent: "text-[#006A4E]", stroke: "#006A4E" },
  ];

  return (
    <section id="top" className="jamdani-bg relative overflow-hidden border-b border-[#E5DFD3]">
      <ParticleConstellation />

      {/* Traditional Bengali Alpona Floral Mandala Watermark */}
      <AlponaMandala className="pointer-events-none absolute -top-28 -right-24 h-[460px] w-[460px] opacity-80 lg:h-[560px] lg:w-[560px]" />

      <div className="relative mx-auto max-w-7xl px-4 pt-10 pb-14 sm:px-6 lg:px-8 lg:pt-14">
        <div className="grid items-start gap-8 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45 }}
              className="flex flex-wrap items-center gap-2"
            >
              <span className="inline-flex items-center gap-2 rounded-full border border-[#006A4E]/30 bg-white/95 px-3.5 py-1 font-bn text-xs font-semibold text-[#006A4E] shadow-xs">
                <span className="h-2.5 w-2.5 rounded-full bg-[#D92B3A]" />
                <ScrambleText text={copy.greeting} charset="bangla" />
              </span>
              <span className="inline-flex items-center rounded-full border border-[#C26D2D]/30 bg-[#C26D2D]/10 px-3 py-1 font-mono text-[11px] font-medium text-[#9A4E16]">
                <ScrambleText text={copy.eyebrow} charset="hex" />
              </span>
            </motion.div>

            <SplitRevealHeading
              primary="BanglaTau-AgriFin"
              secondary="Agricultural Finance Standard"
              className="mt-4"
            />

            <motion.p
              key={langMode}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4 }}
              className="mt-4 max-w-2xl font-bn text-base leading-relaxed text-slate-700 sm:text-lg"
            >
              {copy.sub}
            </motion.p>

            {/* Cultural Heritage Strip */}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.2 }}
              className="mt-4 flex flex-wrap gap-2 font-bn text-xs text-slate-600"
            >
              {["লাল-সবুজ ঐতিহ্য", "জামদানি ও আলপনা", "তুই / তুমি / আপনি রেজিস্টার", "১০টি দক্ষিণ এশীয় ভাষা"].map((tag) => (
                <span
                  key={tag}
                  className="rounded-md border border-[#E5DFD3] bg-white/90 px-2.5 py-0.5 text-[11px] font-medium text-[#0F1E1A] shadow-2xs"
                >
                  {tag}
                </span>
              ))}
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.24 }}
              className="mt-6 flex flex-wrap gap-3"
            >
              <MagneticButton
                onClick={() => document.getElementById("playground")?.scrollIntoView({ behavior: "smooth" })}
                className="inline-flex items-center gap-2 rounded-full bg-[#006A4E] px-5 py-2.5 text-sm font-semibold text-white shadow-[0_8px_24px_rgba(0,106,78,0.28)] transition hover:bg-[#00573F]"
              >
                Explore Protocol Simulators <ArrowRight className="h-4 w-4" />
              </MagneticButton>
              <MagneticButton
                onClick={() => document.getElementById("vault")?.scrollIntoView({ behavior: "smooth" })}
                className="inline-flex items-center gap-2 rounded-full border border-[#D92B3A]/35 bg-white px-5 py-2.5 font-mono text-xs font-semibold text-[#B91C2B] shadow-xs transition hover:border-[#D92B3A] hover:bg-[#D92B3A]/5"
              >
                <Terminal className="h-4 w-4 text-[#D92B3A]" /> Inspect {data.summary.manifests_count} Frozen Manifests
              </MagneticButton>
            </motion.div>

            {/* Interactive 3D Sovereign Orbital Canvas */}
            <div className="mt-7">
              <SovereignOrbitalCanvas />
            </div>
          </div>

          {/* 3D Holographic Nakshi-Kantha Verification Telemetry Deck */}
          <div className="lg:col-span-5">
            <HoloTiltCard className="nakshi-card relative overflow-hidden rounded-3xl p-6">
              <BorderBeam variant="emerald" />

              <div className="flex items-center justify-between border-b border-[#E5DFD3] pb-3.5">
                <div className="flex items-center gap-2">
                  <Shield className="h-4 w-4 text-[#006A4E]" />
                  <span className="font-display text-sm font-bold text-[#0F1E1A]">
                    Live Verification Gates
                  </span>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#006A4E]/10 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#006A4E]">
                  <span className="h-1.5 w-1.5 animate-ping rounded-full bg-[#006A4E]" /> ALL GREEN
                </span>
              </div>

              {/* Animated Heartbeat Telemetry Waveform */}
              <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#ECE7DC] bg-[#FAF8F4] px-3 py-2">
                <Activity className="h-3.5 w-3.5 shrink-0 text-[#D92B3A]" />
                <svg viewBox="0 0 220 22" className="h-5 w-full">
                  <motion.path
                    d="M 0 11 L 45 11 L 56 3 L 64 19 L 73 7 L 82 11 L 138 11 L 148 4 L 156 18 L 164 8 L 173 11 L 220 11"
                    fill="none"
                    stroke="#006A4E"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: [0, 1, 1] }}
                    transition={{ duration: 2.8, repeat: Infinity, ease: "easeInOut" }}
                  />
                </svg>
                <span className="shrink-0 font-mono text-[10px] font-bold text-[#006A4E]">SYNC OK</span>
              </div>

              <div className="mt-3.5 space-y-2.5">
                {data.verification_gates.map((gate, i) => (
                  <motion.div
                    key={gate.id}
                    initial={{ opacity: 0, x: 12 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.14 + i * 0.06 }}
                    onClick={(e) => emitSpark(e.clientX, e.clientY)}
                    className="group flex cursor-pointer items-start justify-between gap-3 rounded-xl border border-[#ECE7DC] bg-[#FAF8F4] px-3.5 py-2.5 transition hover:border-[#006A4E]/45 hover:bg-white"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-mono text-xs font-semibold text-[#0F1E1A]">
                        {gate.label}
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-600">{gate.detail}</div>
                    </div>
                    <div className="relative mt-0.5 shrink-0">
                      <span className="absolute inset-0 animate-ping rounded-full bg-[#006A4E]/25" />
                      <CheckCircle2 className="relative h-4 w-4 text-[#006A4E]" />
                    </div>
                  </motion.div>
                ))}
              </div>

              <div className="mt-4 rounded-xl border border-[#E5DFD3] bg-white px-3 py-2 font-mono text-[10px] text-slate-600">
                Registry Digest:{" "}
                <ScrambleText
                  text={`${data.federation.registry_digest.slice(0, 34)}…`}
                  charset="hex"
                  className="font-semibold text-[#C26D2D]"
                />
              </div>
            </HoloTiltCard>
          </div>
        </div>

        {/* 6 Rolling Counter Odometers with Micro-Sparklines */}
        <div className="mt-10 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {stats.map((st, idx) => (
            <motion.div
              key={st.label}
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              whileHover={{ y: -4 }}
              transition={{ delay: 0.2 + idx * 0.05 }}
              className="glass-card relative overflow-hidden rounded-2xl p-4 transition hover:border-[#006A4E]/45 hover:shadow-md"
            >
              <div className="flex items-start justify-between gap-2">
                <div className={`font-display text-2xl font-extrabold sm:text-3xl ${st.accent}`}>
                  <RollingCounter value={st.value} prefix={st.prefix ?? ""} suffix={st.suffix} />
                </div>
                <svg viewBox="0 0 56 20" className="h-5 w-12 shrink-0 opacity-75">
                  <motion.path
                    d={SPARKLINES[idx] ?? SPARKLINES[0] ?? "M 2 10 L 54 10"}
                    fill="none"
                    stroke={st.stroke}
                    strokeWidth="2"
                    strokeLinecap="round"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 1.1, delay: 0.3 + idx * 0.08 }}
                  />
                </svg>
              </div>
              <div className="mt-1.5 text-xs font-medium text-slate-600">{st.label}</div>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}
