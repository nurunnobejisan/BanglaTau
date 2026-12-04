"use client";

import { useMemo } from "react";
import type { ToolCall, Trajectory } from "@/lib/data";
import { domainLabel } from "@/lib/data";

const TAXONOMY_STYLE: Record<string, string> = {
  POLICY_VIOLATION: "border-red-200 bg-red-50 text-red-700",
  REGISTER_DRIFT: "border-amber-200 bg-amber-50 text-amber-800",
  PARTIAL_ROLLBACK_FAIL: "border-rose-200 bg-rose-50 text-rose-700",
  ASR_MISPARSE: "border-orange-200 bg-orange-50 text-orange-700",
  PROMPT_INJECTED: "border-purple-200 bg-purple-50 text-purple-700",
  SECURITY_GATE: "border-red-300 bg-red-100 text-red-800",
};

type TimelineItem =
  | { kind: "turn"; role: string; content: string }
  | { kind: "tool"; call: ToolCall; index: number };

function buildTimeline(t: Trajectory): TimelineItem[] {
  const out: TimelineItem[] = [];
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
}

export default function TrajectoryInspectorModal({
  trajectory,
  onClose,
}: {
  trajectory: Trajectory;
  onClose: () => void;
}) {
  const items = useMemo(() => buildTimeline(trajectory), [trajectory]);
  const taxonomyBadges =
    trajectory.taxonomy_tags && trajectory.taxonomy_tags.length > 0
      ? trajectory.taxonomy_tags
      : [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/25 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Trajectory and State-Diff Inspector"
    >
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-[#E2E8F0] bg-[#FFFFFF] shadow-xl">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E2E8F0] bg-[#F8FAFC] px-6 py-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-bold text-[#0F172A]">
                {trajectory.task_id ?? "episode"}
              </span>
              <span className="lab-chip border-[#E2E8F0] bg-white text-slate-700">
                {domainLabel(trajectory.domain)} · {trajectory.condition_id ?? "—"}
              </span>
              <span
                className={`lab-chip font-mono ${
                  trajectory.reward
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-red-200 bg-red-50 text-red-700"
                }`}
              >
                reward={trajectory.reward ?? "—"}
              </span>
              {trajectory.latency_ms !== undefined && trajectory.latency_ms !== null && (
                <span className="lab-chip border-[#E2E8F0] bg-white font-mono text-slate-600">
                  {trajectory.latency_ms.toFixed(1)} ms
                </span>
              )}
              {trajectory.dual_control && (
                <span className="lab-chip border-indigo-200 bg-indigo-50 font-mono text-indigo-700">
                  DUAL-CONTROL (DEc-POMDP)
                </span>
              )}
              {trajectory.ttft_ms !== undefined && trajectory.ttft_ms !== null && (
                <span className="lab-chip border-[#E2E8F0] bg-white font-mono text-slate-600">
                  TTFT {trajectory.ttft_ms.toFixed(0)} ms
                </span>
              )}
              {trajectory.tokens_per_sec !== undefined && trajectory.tokens_per_sec !== null && (
                <span className="lab-chip border-[#E2E8F0] bg-white font-mono text-slate-600">
                  {trajectory.tokens_per_sec.toFixed(1)} tok/s
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {taxonomyBadges.length === 0 && trajectory.failure_labels.length === 0 ? (
                <span className="lab-chip border-emerald-200 bg-emerald-50 text-emerald-700">
                  CLEAN PASS · NO TAXONOMY VIOLATIONS
                </span>
              ) : (
                <>
                  {taxonomyBadges.map((tag) => (
                    <span
                      key={tag}
                      className={`lab-chip font-mono ${
                        TAXONOMY_STYLE[tag] ??
                        "border-amber-200 bg-amber-50 text-amber-800"
                      }`}
                    >
                      {tag}
                    </span>
                  ))}
                  {trajectory.failure_labels.map((lbl) => (
                    <span
                      key={lbl}
                      className="lab-chip border-[#E2E8F0] bg-white font-mono text-slate-600"
                    >
                      {lbl}
                    </span>
                  ))}
                </>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
          >
            Close ✕
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-4 overflow-y-auto p-6">
          {/* C10 Audio & Transcript Inspector */}
          {trajectory.audio_fixture && (
            <div className="rounded-xl border border-violet-200 bg-violet-50/40 px-4 py-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#0F172A]">
                  🎧 C10 Audio &amp; Transcript Inspector
                </span>
                <div className="flex items-center gap-1.5">
                  <span className="lab-chip border-violet-200 bg-white font-mono text-violet-700">
                    fixture: {trajectory.audio_fixture}
                  </span>
                  <span className="lab-chip border-violet-200 bg-white font-mono text-violet-700">
                    backend: {trajectory.audio_backend ?? "ground-truth"}
                  </span>
                  {trajectory.audio_snr_db != null && (
                    <span className="lab-chip border-violet-200 bg-white font-mono text-violet-700">
                      SNR {trajectory.audio_snr_db.toFixed(1)} dB
                    </span>
                  )}
                </div>
              </div>
              {trajectory.transcript[0]?.role === "user" && (
                <div className="rounded-lg border border-violet-100 bg-white p-3">
                  <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-violet-400">
                    ASR transcript (voice-note input)
                  </div>
                  <p className="text-xs leading-relaxed text-[#0F172A]">
                    {trajectory.transcript[0].content}
                  </p>
                </div>
              )}
            </div>
          )}

          {/* Final DB State Hash Banner */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3 text-xs">
            <span className="font-semibold text-[#0F172A]">
              Final DB State Hash (SQLite / JSON Canonical SHA-256)
            </span>
            <code className="font-mono text-slate-700">
              {trajectory.final_db_hash ?? "not recorded"}
            </code>
          </div>

          <ol className="space-y-3">
            {items.map((item, idx) =>
              item.kind === "turn" ? (
                <li
                  key={idx}
                  className={`flex ${
                    item.role === "user" ? "justify-start" : "justify-end"
                  }`}
                >
                  <div
                    className={`max-w-[84%] rounded-xl border px-4 py-3 text-xs leading-relaxed ${
                      item.role === "user"
                        ? "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]"
                        : "border-blue-200 bg-blue-50/50 text-[#0F172A]"
                    }`}
                  >
                    <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                      {item.role === "user" ? "Customer" : "Agent"}
                    </div>
                    {item.content}
                  </div>
                </li>
              ) : (
                <li
                  key={idx}
                  className="rounded-xl border border-[#E2E8F0] bg-white p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#0F172A]">
                        Step #{item.index + 1} · {item.call.name}
                      </span>
                      {/* v3.5 dual control: who executed this call */}
                      {item.call.actor === "user" ? (
                        <span className="lab-chip border-indigo-200 bg-indigo-50 font-mono text-indigo-700">
                          👤 CITIZEN DEVICE
                        </span>
                      ) : (
                        <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] font-mono text-slate-500">
                          🖥 AGENT TOOL
                        </span>
                      )}
                      <span
                        className={`lab-chip font-mono ${
                          item.call.error
                            ? "border-red-200 bg-red-50 text-red-700"
                            : "border-emerald-200 bg-emerald-50 text-emerald-700"
                        }`}
                      >
                        {item.call.error ? "ERROR" : "OK"}
                      </span>
                    </div>

                    {/* State Mutation Diff Badge */}
                    {item.call.before_hash || item.call.after_hash ? (
                      <div className="flex items-center gap-2 font-mono text-[11px]">
                        <span className="text-slate-500">
                          {item.call.before_hash?.slice(0, 15) ?? "—"} →{" "}
                          {item.call.after_hash?.slice(0, 15) ?? "—"}
                        </span>
                        <span
                          className={`lab-chip ${
                            item.call.before_hash &&
                            item.call.after_hash &&
                            item.call.before_hash !== item.call.after_hash
                              ? "border-blue-200 bg-blue-50 text-blue-700"
                              : "border-[#E2E8F0] bg-[#F8FAFC] text-slate-500"
                          }`}
                        >
                          {item.call.before_hash &&
                          item.call.after_hash &&
                          item.call.before_hash !== item.call.after_hash
                            ? "STATE MUTATED"
                            : "READ-ONLY / UNCHANGED"}
                        </span>
                      </div>
                    ) : (
                      <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] font-mono text-slate-500">
                        {item.call.error ? "NO MUTATION" : "EXECUTED"}
                      </span>
                    )}
                  </div>

                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    <div>
                      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Before / Tool Arguments
                      </div>
                      <pre className="max-h-48 overflow-auto rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 font-mono text-[11px] text-[#0F172A]">
                        {JSON.stringify(item.call.args, null, 2)}
                      </pre>
                    </div>
                    <div>
                      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        {item.call.error ? "Error Output" : "After / Tool Result"}
                      </div>
                      <pre className="max-h-48 overflow-auto rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 font-mono text-[11px] text-slate-700">
                        {item.call.error
                          ? item.call.error
                          : JSON.stringify(item.call.result, null, 2)?.slice(0, 2000)}
                      </pre>
                    </div>
                  </div>
                </li>
              )
            )}
          </ol>
        </div>
      </div>
    </div>
  );
}
