"use client";

import { useMemo, useState } from "react";
import type { ConditionCell, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, fmt, pct } from "@/lib/data";
import { CondBadge } from "@/components/Leaderboard";

const FAILURE_LABELS: Record<string, string> = {
  policy_violation: "Policy violation",
  wrong_tool: "Wrong tool",
  wrong_args: "Wrong args",
  hallucinated_fee: "Hallucinated fee/number",
  premature_end: "Premature end",
  language_mismatch: "Language mismatch",
  wrong_language: "Wrong language / script",
  address_violation: "Address-form violation (তুই)",
  missing_output: "Missing required output",
  db_mismatch: "DB end-state mismatch",
  forbidden_called: "Forbidden action called",
  step_limit: "Step limit",
  budget_abort: "Budget abort",
  simulator_noncompliant: "Simulator noncompliant",
  simulator_empty: "Simulator empty",
  infra_error: "Infra error",
};

function cells(data: WebData): { key: string; cell: ConditionCell }[] {
  const out: { key: string; cell: ConditionCell }[] = [];
  for (const m of data.models) {
    for (const [key, cell] of Object.entries(m.conditions)) out.push({ key, cell });
  }
  return out;
}

export default function Degradation({ data }: { data: WebData }) {
  const [domain, setDomain] = useState<string>("mfs");
  const all = useMemo(() => cells(data), [data]);

  // group per model: pass^1 per condition on the selected domain
  const series = useMemo(() => {
    const byModel = new Map<string, { model: string; user: string; points: (number | null)[] }>();
    for (const m of data.models) {
      const points = CONDITIONS.map((c) => {
        const cell = m.conditions[`${c}:${domain}`];
        return cell ? cell.pass_hat["pass^1"] ?? null : null;
      });
      byModel.set(m.model + "|" + m.user_model, {
        model: m.model,
        user: m.user_model,
        points,
      });
    }
    return [...byModel.values()];
  }, [data, domain]);

  const failures = useMemo(() => {
    const totals: Record<string, number> = {};
    for (const { cell } of all) {
      if (domain !== "all" && cell.domain !== domain) continue;
      for (const [k, v] of Object.entries(cell.failures)) {
        totals[k] = (totals[k] ?? 0) + v;
      }
    }
    return Object.entries(totals).sort((a, b) => b[1] - a[1]);
  }, [all, domain]);

  const measured = all.filter(
    ({ cell }) => domain === "all" || cell.domain === domain
  );
  const maxFail = Math.max(1, ...failures.map(([, v]) => v));

  return (
    <section className="space-y-6">
      <div className="card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-white">
            The Banglish Tax — C0 → C3 degradation
          </h2>
          <div className="flex gap-2">
            {(["all", ...DOMAINS] as const).map((d) => (
              <button
                key={d}
                onClick={() => setDomain(d)}
                className={`btn border text-xs ${
                  domain === d
                    ? "border-bangla-red/60 bg-bangla-red/15 text-white"
                    : "border-ink-600 bg-ink-800/60 text-slate-300"
                }`}
              >
                {d}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
          {CONDITIONS.map((c, i) => (
            <div key={c} className="rounded-xl border border-ink-700 bg-ink-800/60 p-3">
              <div className="mb-1.5 flex items-center gap-2">
                <CondBadge id={c} />
                <span className="text-slate-400">{data.condition_legend[c]}</span>
              </div>
              {series.length === 0 ? (
                <span className="text-slate-500">not measured</span>
              ) : (
                series.map((s) => {
                  const v = s.points[i];
                  return (
                    <div key={s.model} className="mb-1.5">
                      <div className="flex items-baseline justify-between">
                        <span className="truncate text-slate-300">
                          {s.model.replace("ollama_chat/", "ollama:")}
                        </span>
                        <span className="font-mono text-white">{fmt(v)}</span>
                      </div>
                      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-ink-600">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-bangla-green to-emerald-400"
                          style={{ width: `${(v ?? 0) * 100}%` }}
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          ))}
        </div>
        <p className="mt-4 text-xs leading-relaxed text-slate-500">
          C0→C2 isolate user-side language load (policy stays English); C3
          localizes the whole stack. A drop from C0 to C2 is the{" "}
          <span className="text-amber-300">Banglish tax</span>; C3 adds
          policy-localization load. Nulls are unrun cells.
        </p>
      </div>

      <div className="card">
        <h2 className="mb-4 text-lg font-semibold text-white">
          Failure taxonomy{" "}
          <span className="text-sm font-normal text-slate-400">
            ({measured.length} measured cell{measured.length === 1 ? "" : "s"}
            {domain !== "all" ? ` · ${domain}` : " · all domains"})
          </span>
        </h2>
        {failures.length === 0 ? (
          <p className="text-sm text-slate-400">No failures recorded yet.</p>
        ) : (
          <div className="space-y-2.5">
            {failures.map(([label, count]) => (
              <div key={label} className="flex items-center gap-3 text-sm">
                <span className="w-48 shrink-0 truncate text-slate-300">
                  {FAILURE_LABELS[label] ?? label}
                </span>
                <div className="h-5 flex-1 overflow-hidden rounded-md bg-ink-800">
                  <div
                    className="flex h-full items-center justify-end rounded-md bg-gradient-to-r from-bangla-red/70 to-bangla-red pr-2 text-[10px] font-bold text-white"
                    style={{ width: `${Math.max(8, (count / maxFail) * 100)}%` }}
                  >
                    {count}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
        {measured.length > 0 && (
          <div className="mt-5 grid gap-3 text-xs sm:grid-cols-3">
            {measured.slice(0, 3).map(({ key, cell }) => (
              <div key={key} className="rounded-xl border border-ink-700 bg-ink-800/60 p-3">
                <div className="mb-1 font-mono text-slate-400">{key}</div>
                <div className="flex justify-between text-slate-300">
                  <span>script fidelity</span>
                  <span className="text-white">{pct(cell.fidelity.script_match)}</span>
                </div>
                <div className="flex justify-between text-slate-300">
                  <span>address-form match</span>
                  <span className="text-white">{pct(cell.fidelity.address_form_match)}</span>
                </div>
                <div className="flex justify-between text-slate-300">
                  <span>numeral consistency</span>
                  <span className="text-white">{pct(cell.fidelity.numeral_consistency)}</span>
                </div>
                <div className="flex justify-between text-slate-300">
                  <span>simulator compliance</span>
                  <span className="text-white">{fmt(cell.simulator_compliance)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
