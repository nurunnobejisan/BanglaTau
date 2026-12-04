"use client";

import { useMemo } from "react";
import type { Trajectory } from "@/lib/data";

type Step =
  | { kind: "turn"; role: string; content: string }
  | { kind: "tool"; name: string; ok: boolean; args: unknown; result: unknown };

function stepsOf(t: Trajectory): Step[] {
  const out: Step[] = [];
  let toolIdx = 0;
  for (const turn of t.transcript) {
    out.push({ kind: "turn", role: turn.role, content: turn.content });
    if (turn.role === "assistant" && toolIdx < t.tool_log.length) {
      const call = t.tool_log[toolIdx];
      out.push({
        kind: "tool",
        name: call.name,
        ok: !call.error,
        args: call.args,
        result: call.result,
      });
      toolIdx += 1;
    }
  }
  while (toolIdx < t.tool_log.length) {
    const call = t.tool_log[toolIdx];
    out.push({ kind: "tool", name: call.name, ok: !call.error, args: call.args, result: call.result });
    toolIdx += 1;
  }
  return out;
}

function EpisodeColumn({
  t,
  tone,
  title,
}: {
  t: Trajectory;
  tone: "fail" | "pass";
  title: string;
}) {
  const steps = useMemo(() => stepsOf(t), [t]);
  const accent =
    tone === "fail"
      ? "border-red-200 bg-red-50/40"
      : "border-emerald-200 bg-emerald-50/40";
  return (
    <div className="min-w-0 flex-1">
      <div className={`mb-2 flex flex-wrap items-center gap-2 rounded-xl border p-2.5 ${accent}`}>
        <span
          className={`font-semibold text-xs ${
            tone === "fail" ? "text-red-700" : "text-emerald-700"
          }`}
        >
          {title}
        </span>
        <span className="lab-chip border-[#E2E8F0] bg-white font-mono text-[#09090B]">
          {t.task_id ?? "—"}
        </span>
        <span className="lab-chip border-[#E2E8F0] bg-white text-[#475569]">
          {t.domain ?? "—"} · {t.condition_id ?? "—"}
        </span>
        <span
          className={`lab-chip font-mono ${
            tone === "fail"
              ? "border-red-200 bg-white text-red-700"
              : "border-emerald-200 bg-white text-emerald-700"
          }`}
        >
          r={t.reward ?? "—"}
        </span>
        {t.final_db_hash && (
          <span
            className="max-w-full truncate font-mono text-[10px] text-[#94A3B8]"
            title={`final DB state hash: ${t.final_db_hash}`}
          >
            db: {t.final_db_hash.slice(0, 19)}…
          </span>
        )}
      </div>

      <ol className="space-y-2">
        {steps.map((s, i) =>
          s.kind === "turn" ? (
            <li key={i} className="flex flex-col">
              <div
                className={`rounded-lg px-3 py-2 text-xs leading-relaxed ${
                  s.role === "user"
                    ? "border border-[#E2E8F0] bg-[#F8FAFC] text-[#09090B]"
                    : "border border-blue-200 bg-blue-50/60 text-[#09090B]"
                }`}
              >
                <span className="mb-0.5 block text-[9px] font-bold uppercase tracking-wider text-[#94A3B8]">
                  {s.role === "user" ? "Customer" : "Agent"}
                </span>
                {s.content}
              </div>
            </li>
          ) : (
            <li key={i}>
              <details className="rounded-lg border border-indigo-200 bg-indigo-50/30">
                <summary className="cursor-pointer px-3 py-1.5 font-mono text-[11px] font-semibold text-indigo-700">
                  {s.name}
                  {s.ok ? (
                    <span className="ml-2 text-[#10B981]">ok</span>
                  ) : (
                    <span className="ml-2 text-red-600">error</span>
                  )}
                </summary>
                <pre className="overflow-x-auto px-3 pb-2 font-mono text-[10px] text-[#475569]">
                  {JSON.stringify(s.args, null, 1)?.slice(0, 600)}
                </pre>
              </details>
            </li>
          )
        )}
      </ol>

      {t.failure_labels?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {t.failure_labels.map((f) => (
            <span
              key={f}
              className="lab-chip border-amber-200 bg-amber-50 font-mono text-amber-700"
            >
              {f}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export default function DiffViewer({
  failing,
  passing,
  onExit,
}: {
  failing: Trajectory;
  passing: Trajectory;
  onExit: () => void;
}) {
  return (
    <div className="lab-card">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[#F1F5F9] pb-3">
        <div>
          <h3 className="text-sm font-semibold text-[#09090B]">
            Failure Diff — failing vs. passing run
          </h3>
          <p className="text-xs text-[#475569]">
            Same task, side by side: where did the failing run diverge? Compare
            tool calls, outputs, and final DB state hashes.
          </p>
        </div>
        <button
          onClick={onExit}
          className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-medium text-[#475569] hover:border-blue-300 hover:bg-white"
        >
          ← Back to replay
        </button>
      </div>
      <div className="flex flex-col gap-4 lg:flex-row">
        <EpisodeColumn t={failing} tone="fail" title="✗ Failing run" />
        <EpisodeColumn t={passing} tone="pass" title="✓ Passing run" />
      </div>
    </div>
  );
}
