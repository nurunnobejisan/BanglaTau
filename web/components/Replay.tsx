"use client";

import { useMemo, useState } from "react";
import type { ToolCall, Trajectory, WebData } from "@/lib/data";

export default function Replay({ data }: { data: WebData }) {
  const [selected, setSelected] = useState(0);

  const trajectories = useMemo(() => data.trajectories ?? [], [data]);

  if (trajectories.length === 0) {
    return (
      <div className="card text-sm text-slate-400">
        No saved trajectories yet. Run{" "}
        <code className="text-slate-200">
          banglatau run … --save-transcripts
        </code>{" "}
        then <code className="text-slate-200">banglatau export-web</code>.
      </div>
    );
  }

  const t = trajectories[Math.min(selected, trajectories.length - 1)];
  // interleave tool calls between turns for a step view
  const steps: ({ kind: "turn"; role: string; content: string } | { kind: "tool"; call: ToolCall; index: number })[] = [];
  let toolIdx = 0;
  for (const turn of t.transcript) {
    steps.push({ kind: "turn", role: turn.role, content: turn.content });
    if (turn.role === "assistant" && toolIdx < t.tool_log.length) {
      steps.push({ kind: "tool", call: t.tool_log[toolIdx], index: toolIdx });
      toolIdx += 1;
    }
  }
  while (toolIdx < t.tool_log.length) {
    steps.push({ kind: "tool", call: t.tool_log[toolIdx], index: toolIdx });
    toolIdx += 1;
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {trajectories.map((tr, i) => (
          <button
            key={i}
            onClick={() => setSelected(i)}
            className={`btn border text-xs ${
              i === selected
                ? "border-bangla-red/60 bg-bangla-red/15 text-white"
                : "border-ink-600 bg-ink-800/60 text-slate-300"
            }`}
          >
            {tr.task_id ?? `ep-${i}`} · {tr.condition_id} ·{" "}
            <span className={tr.reward ? "text-emerald-400" : "text-red-400"}>
              reward {tr.reward}
            </span>
          </button>
        ))}
      </div>

      <div className="card">
        <div className="mb-4 flex flex-wrap gap-2 text-xs">
          <span className="chip border-ink-600 bg-ink-800 text-slate-300">
            task {t.task_id}
          </span>
          <span className="chip border-ink-600 bg-ink-800 text-slate-300">
            domain: {t.domain}
          </span>
          <span className="chip border-ink-600 bg-ink-800 text-slate-300">
            condition: {t.condition_id}
          </span>
          <span className="chip border-ink-600 bg-ink-800 text-slate-300">
            agent: {t.agent_model}
          </span>
          <span className="chip border-ink-600 bg-ink-800 text-slate-300">
            user sim: {t.user_model}
          </span>
          <span
            className={`chip ${
              t.reward
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-red-500/40 bg-red-500/10 text-red-300"
            }`}
          >
            reward {t.reward}
          </span>
          {t.failure_labels?.map((f) => (
            <span
              key={f}
              className="chip border-amber-500/40 bg-amber-500/10 text-amber-300"
            >
              {f}
            </span>
          ))}
        </div>

        <ol className="space-y-3">
          {steps.map((s, i) =>
            s.kind === "turn" ? (
              <li
                key={i}
                className={`flex ${s.role === "user" ? "justify-start" : "justify-end"}`}
              >
                <div
                  className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                    s.role === "user"
                      ? "bg-ink-700/70 text-slate-200"
                      : "bg-bangla-green/25 text-emerald-50 ring-1 ring-bangla-green/40"
                  }`}
                >
                  <div className="mb-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    {s.role === "user" ? "customer (simulated)" : "agent"}
                  </div>
                  {s.content}
                </div>
              </li>
            ) : (
              <li key={i} className="mx-auto w-full max-w-[85%]">
                <details className="rounded-xl border border-fuchsia-500/30 bg-fuchsia-500/5">
                  <summary className="cursor-pointer px-4 py-2 text-xs font-semibold text-fuchsia-300">
                    🔧 tool call: {s.call.name}
                    {s.call.error ? (
                      <span className="ml-2 text-red-400">error!</span>
                    ) : (
                      <span className="ml-2 text-emerald-400">ok</span>
                    )}
                  </summary>
                  <div className="space-y-2 px-4 pb-3 text-xs">
                    <pre className="overflow-x-auto rounded-lg bg-ink-950 p-3 font-mono text-slate-300">
                      {JSON.stringify(s.call.args, null, 1)}
                    </pre>
                    <pre className="max-h-48 overflow-auto rounded-lg bg-ink-950 p-3 font-mono text-slate-400">
                      {JSON.stringify(s.call.result, null, 1)?.slice(0, 2000)}
                    </pre>
                  </div>
                </details>
              </li>
            )
          )}
        </ol>
        <p className="mt-4 text-xs text-slate-500">
          Real episode from <code>results/*.transcripts.jsonl</code> — the user
          side is an LLM simulator under the {t.condition_id} realism profile;
          the agent is graded on the final database hash, required outputs and
          forbidden actions.
        </p>
      </div>
    </section>
  );
}
