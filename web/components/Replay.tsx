"use client";

import { useEffect, useMemo, useState } from "react";
import type { ToolCall, Trajectory, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, domainLabel } from "@/lib/data";
import TrajectoryInspectorModal from "@/components/TrajectoryInspectorModal";

type ReplayStep =
  | { kind: "turn"; role: string; content: string }
  | { kind: "tool"; call: ToolCall; index: number };

export default function Replay({
  data,
  search,
}: {
  data: WebData;
  search: string;
}) {
  const [domainFilter, setDomainFilter] = useState<string>("all");
  const [condFilter, setCondFilter] = useState<string>("all");
  const [selected, setSelected] = useState(0);
  const [visibleSteps, setVisibleSteps] = useState<number>(Infinity);
  const [playing, setPlaying] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);

  const trajectories = useMemo(() => {
    const q = search.trim().toLowerCase();
    const all = data.trajectories ?? [];
    return all.filter((tr) => {
      if (domainFilter !== "all" && tr.domain !== domainFilter) return false;
      if (condFilter !== "all" && tr.condition_id !== condFilter) return false;
      if (
        q &&
        !`${tr.task_id ?? ""} ${tr.domain ?? ""} ${tr.condition_id ?? ""} ${(tr.failure_labels ?? []).join(" ")} ${(tr.taxonomy_tags ?? []).join(" ")}`
          .toLowerCase()
          .includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, domainFilter, condFilter, search]);

  const activeIdx = Math.min(selected, Math.max(0, trajectories.length - 1));
  const t: Trajectory | undefined = trajectories[activeIdx];

  const steps: ReplayStep[] = useMemo(() => {
    if (!t) return [];
    const out: ReplayStep[] = [];
    let toolIdx = 0;
    for (const turn of t.transcript) {
      out.push({ kind: "turn", role: turn.role, content: turn.content });
      if (turn.role === "assistant" && toolIdx < t.tool_log.length) {
        out.push({ kind: "tool", call: t.tool_log[toolIdx], index: toolIdx });
        toolIdx += 1;
      }
    }
    while (toolIdx < t.tool_log.length) {
      out.push({ kind: "tool", call: t.tool_log[toolIdx], index: toolIdx });
      toolIdx += 1;
    }
    return out;
  }, [t]);

  const clampedVisible = Math.min(visibleSteps, steps.length);

  useEffect(() => {
    if (!playing) return;
    if (clampedVisible >= steps.length) {
      setPlaying(false);
      return;
    }
    const id = window.setInterval(() => {
      setVisibleSteps((prev) => {
        const next = prev + 1;
        if (next >= steps.length) {
          setPlaying(false);
          return steps.length;
        }
        return next;
      });
    }, 850);
    return () => window.clearInterval(id);
  }, [playing, clampedVisible, steps.length]);

  if ((data.trajectories ?? []).length === 0) {
    return (
      <div className="lab-card text-sm text-slate-600">
        No saved trajectories yet. Run{" "}
        <code className="font-mono text-[#0F172A]">uv run banglatau run …</code>{" "}
        then{" "}
        <code className="font-mono text-[#0F172A]">
          uv run banglatau export-submission
        </code>
        .
      </div>
    );
  }

  function selectEpisode(idx: number) {
    setSelected(idx);
    setPlaying(false);
    setVisibleSteps(Infinity);
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-xs text-slate-600">
          <span className="font-semibold uppercase tracking-wider text-slate-500">
            Domain
          </span>
          <select
            value={domainFilter}
            onChange={(e) => {
              setDomainFilter(e.target.value);
              selectEpisode(0);
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] focus:border-blue-600 focus:outline-none"
          >
            <option value="all">All Domains</option>
            {DOMAINS.map((d) => (
              <option key={d} value={d}>
                {domainLabel(d)}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2 text-xs text-slate-600">
          <span className="font-semibold uppercase tracking-wider text-slate-500">
            Condition
          </span>
          <select
            value={condFilter}
            onChange={(e) => {
              setCondFilter(e.target.value);
              selectEpisode(0);
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] focus:border-blue-600 focus:outline-none"
          >
            <option value="all">All (C0–C8)</option>
            {CONDITIONS.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>

        <span className="ml-auto font-mono text-xs text-slate-500">
          {trajectories.length} episode{trajectories.length === 1 ? "" : "s"}
        </span>
      </div>

      {trajectories.length === 0 ? (
        <div className="lab-card text-sm text-slate-600">
          No trajectories match the current filter.
        </div>
      ) : (
        <>
          <div className="flex max-h-36 flex-wrap items-center gap-2 overflow-y-auto pr-1">
            {trajectories.map((tr, i) => (
              <button
                key={`${tr.task_id ?? i}-${tr.condition_id}-${i}`}
                onClick={() => selectEpisode(i)}
                className={`rounded-lg border px-3 py-1.5 font-mono text-xs transition-colors ${
                  i === activeIdx
                    ? "border-blue-600 bg-blue-50 font-semibold text-blue-700"
                    : "border-[#E2E8F0] bg-white text-slate-700 hover:border-slate-300"
                }`}
              >
                {tr.task_id ?? `ep-${i}`} · {tr.condition_id ?? "—"} ·{" "}
                <span className={tr.reward ? "text-emerald-700" : "text-red-600"}>
                  r={tr.reward ?? "—"}
                </span>
              </button>
            ))}
          </div>

          {t && (
            <div className="lab-card">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-4">
                <div className="flex flex-wrap gap-2 text-xs">
                  <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] font-mono text-[#0F172A]">
                    {t.task_id}
                  </span>
                  <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] text-slate-700">
                    {domainLabel(t.domain)} · {t.condition_id ?? "—"}
                  </span>
                  <span
                    className={`lab-chip ${
                      t.reward
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : "border-red-200 bg-red-50 text-red-700"
                    }`}
                  >
                    reward {t.reward ?? "—"}
                  </span>
                  {(t.taxonomy_tags ?? []).map((tag) => (
                    <span
                      key={tag}
                      className="lab-chip border-rose-200 bg-rose-50 font-mono text-rose-700"
                    >
                      {tag}
                    </span>
                  ))}
                  {t.failure_labels?.map((f) => (
                    <span
                      key={f}
                      className="lab-chip border-amber-200 bg-amber-50 font-mono text-amber-800"
                    >
                      {f}
                    </span>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <button
                    onClick={() => setModalOpen(true)}
                    className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-100"
                  >
                    State-Diff Modal ↗
                  </button>
                  <button
                    onClick={() => {
                      setPlaying(false);
                      setVisibleSteps(1);
                    }}
                    className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-white"
                  >
                    First
                  </button>
                  <button
                    onClick={() => {
                      setPlaying(false);
                      setVisibleSteps(Math.max(1, clampedVisible - 1));
                    }}
                    disabled={clampedVisible <= 1}
                    className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-white disabled:opacity-40"
                  >
                    Prev
                  </button>
                  <button
                    onClick={() => {
                      if (clampedVisible >= steps.length) setVisibleSteps(1);
                      setPlaying((p) => !p);
                    }}
                    className="rounded-lg bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    {playing ? "Pause" : "Play"}
                  </button>
                  <button
                    onClick={() => {
                      setPlaying(false);
                      setVisibleSteps(Math.min(steps.length, clampedVisible + 1));
                    }}
                    disabled={clampedVisible >= steps.length}
                    className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-white disabled:opacity-40"
                  >
                    Next
                  </button>
                  <button
                    onClick={() => {
                      setPlaying(false);
                      setVisibleSteps(Infinity);
                    }}
                    className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-white"
                  >
                    All ({steps.length})
                  </button>
                  <span className="ml-2 font-mono text-xs text-slate-500 tabular-nums">
                    {clampedVisible}/{steps.length}
                  </span>
                </div>
              </div>

              <ol className="space-y-3">
                {steps.slice(0, clampedVisible).map((s, i) =>
                  s.kind === "turn" ? (
                    <li
                      key={i}
                      className={`flex ${
                        s.role === "user" ? "justify-start" : "justify-end"
                      }`}
                    >
                      <div
                        className={`max-w-[82%] rounded-xl px-4 py-3 text-sm leading-relaxed ${
                          s.role === "user"
                            ? "border border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]"
                            : "border border-blue-200 bg-blue-50/60 text-[#0F172A]"
                        }`}
                      >
                        <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                          {s.role === "user" ? "Customer (simulated)" : "Agent"}
                        </div>
                        {s.content}
                      </div>
                    </li>
                  ) : (
                    <li key={i} className="mx-auto w-full max-w-[92%]">
                      <details
                        open
                        className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC]"
                      >
                        <summary className="flex cursor-pointer items-center justify-between px-4 py-2 font-mono text-xs font-semibold text-[#0F172A]">
                          <span>
                            tool #{s.index + 1}: {s.call.name}
                            {s.call.error ? (
                              <span className="ml-2 text-red-600">error</span>
                            ) : (
                              <span className="ml-2 text-emerald-700">ok</span>
                            )}
                          </span>
                          {(s.call.before_hash || s.call.after_hash) && (
                            <span className="text-[11px] font-normal text-slate-500">
                              {s.call.before_hash?.slice(0, 13)} →{" "}
                              {s.call.after_hash?.slice(0, 13)}
                            </span>
                          )}
                        </summary>
                        <div className="space-y-2 px-4 pb-3 text-xs">
                          <pre className="overflow-x-auto rounded-lg border border-[#E2E8F0] bg-white p-3 font-mono text-[#0F172A]">
                            {JSON.stringify(s.call.args, null, 1)}
                          </pre>
                          <pre className="max-h-48 overflow-auto rounded-lg border border-[#E2E8F0] bg-white p-3 font-mono text-slate-700">
                            {JSON.stringify(s.call.result, null, 1)?.slice(0, 2000)}
                          </pre>
                        </div>
                      </details>
                    </li>
                  )
                )}
              </ol>
            </div>
          )}
        </>
      )}

      {modalOpen && t && (
        <TrajectoryInspectorModal
          trajectory={t}
          onClose={() => setModalOpen(false)}
        />
      )}
    </section>
  );
}
