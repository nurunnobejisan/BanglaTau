"use client";

import { useState } from "react";
import type { WebData } from "@/lib/data";
import Leaderboard from "@/components/Leaderboard";
import Degradation from "@/components/Degradation";
import Replay from "@/components/Replay";
import Playground from "@/components/Playground";

const TABS = [
  { id: "leaderboard", label: "Leaderboard", bn: "লিডারবোর্ড" },
  { id: "degradation", label: "C0→C3 & Failures", bn: "ভাঙন" },
  { id: "replay", label: "Trajectory Replay", bn: "রিপ্লে" },
  { id: "playground", label: "Playground / BYO", bn: "প্লেগ্রাউন্ড" },
] as const;

type TabId = (typeof TABS)[number]["id"];

export default function Arena({ data }: { data: WebData }) {
  const [tab, setTab] = useState<TabId>("leaderboard");

  return (
    <div>
      <nav className="mb-8 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`btn border ${
              tab === t.id
                ? "border-bangla-red/60 bg-bangla-red/15 text-white"
                : "border-ink-600 bg-ink-800/60 text-slate-300 hover:border-ink-600 hover:bg-ink-700/60"
            }`}
          >
            {t.label}
            <span className="text-xs text-slate-400">{t.bn}</span>
          </button>
        ))}
      </nav>

      {tab === "leaderboard" && <Leaderboard data={data} />}
      {tab === "degradation" && <Degradation data={data} />}
      {tab === "replay" && <Replay data={data} />}
      {tab === "playground" && <Playground data={data} />}
    </div>
  );
}
