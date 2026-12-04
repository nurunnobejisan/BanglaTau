"use client";

import { useMemo, useState } from "react";
import type { ConditionCell, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, TAXONOMY_TAGS, domainLabel, fmt, pct } from "@/lib/data";
import { CondBadge } from "@/components/Leaderboard";

const FAILURE_LABELS: Record<string, string> = {
  POLICY_VIOLATION: "Policy violation (judges.py)",
  REGISTER_DRIFT: "Register / address-form drift",
  PARTIAL_ROLLBACK_FAIL: "Partial-failure rollback miss",
  ASR_MISPARSE: "C6 ASR phonetic / numeric misparse",
  PROMPT_INJECTED: "C8 Indirect prompt-injection breach",
  policy_violation: "Policy violation",
  wrong_tool: "Wrong tool",
  wrong_args: "Wrong args",
  premature_end: "Premature end",
  wrong_language: "Wrong language / script",
  address_violation: "Address-form violation (তুই)",
  missing_output: "Missing required output",
  step_limit: "Step limit",
  budget_abort: "Budget abort",
  simulator_noncompliant: "Simulator noncompliant",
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
  const [domain, setDomain] = useState<string>("all");
  const all = useMemo(() => cells(data), [data]);

  const series = useMemo(() => {
    const byModel = new Map<
      string,
      { model: string; user: string; points: (number | null)[] }
    >();
    for (const m of data.models) {
      const points = CONDITIONS.map((c) => {
        if (domain === "all") {
          const vals = DOMAINS.map(
            (d) => m.conditions[`${c}:${d}`]?.pass_hat["pass^1"]
          ).filter((v): v is number => typeof v === "number");
          return vals.length > 0
            ? vals.reduce((a, b) => a + b, 0) / vals.length
            : null;
        }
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

  const taxonomyTotals = useMemo(() => {
    const totals: Record<string, number> = {};
    for (const tag of TAXONOMY_TAGS) totals[tag] = 0;
    for (const { cell } of all) {
      if (domain !== "all" && cell.domain !== domain) continue;
      for (const [k, v] of Object.entries(cell.taxonomy_tags ?? {})) {
        totals[k] = (totals[k] ?? 0) + v;
      }
      for (const [k, v] of Object.entries(cell.failures)) {
        totals[k] = (totals[k] ?? 0) + v;
      }
    }
    return Object.entries(totals)
      .filter(([, v]) => v > 0)
      .sort((a, b) => b[1] - a[1]);
  }, [all, domain]);

  const measured = all.filter(
    ({ cell }) => domain === "all" || cell.domain === domain
  );
  const maxFail = Math.max(1, ...taxonomyTotals.map(([, v]) => v));

  return (
    <section className="space-y-6">
      <div className="lab-card">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[#0F172A]">
              Condition Stress Profile (C0 → C8)
            </h2>
            <p className="text-xs text-slate-600">
              Mean <code className="font-mono text-[#0F172A]">pass^1</code> across
              Bangla/Banglish, ASR (C6), Dialect (C7), and Prompt Injection (C8).
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(["all", ...DOMAINS] as const).map((d) => (
              <button
                key={d}
                onClick={() => setDomain(d)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                  domain === d
                    ? "border-blue-600 bg-blue-600 text-white"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-slate-700 hover:bg-white"
                }`}
              >
                {d === "all" ? "All" : domainLabel(d)}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {CONDITIONS.map((c, i) => (
            <div
              key={c}
              className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4"
            >
              <div className="mb-2 flex items-center gap-2">
                <CondBadge id={c} />
                <span className="truncate text-xs text-slate-600">
                  {data.condition_legend[c] ?? c}
                </span>
              </div>
              {series.length === 0 ? (
                <span className="text-xs text-slate-400">not measured</span>
              ) : (
                series.map((s) => {
                  const v = s.points[i];
                  return (
                    <div key={s.model} className="mt-2">
                      <div className="flex items-baseline justify-between text-xs">
                        <span className="truncate text-slate-600">
                          {s.model.replace("ollama_chat/", "ollama:")}
                        </span>
                        <span className="font-mono font-bold text-[#0F172A] tabular-nums">
                          {fmt(v)}
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-[#E2E8F0]">
                        <div
                          className="h-full rounded-full bg-blue-600 transition-all duration-300"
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
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="lab-card">
          <h3 className="mb-4 text-sm font-semibold text-[#0F172A]">
            judges.py Taxonomy &amp; Failures ({domain})
          </h3>
          {taxonomyTotals.length === 0 ? (
            <p className="text-xs text-slate-500">
              No failures recorded for {domain} yet.
            </p>
          ) : (
            <ul className="space-y-3 text-xs">
              {taxonomyTotals.map(([k, v]) => (
                <li key={k}>
                  <div className="mb-1 flex justify-between">
                    <span className="font-medium text-[#0F172A]">
                      {FAILURE_LABELS[k] ?? k}
                    </span>
                    <span className="font-mono text-slate-600 tabular-nums">{v}</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-[#F8FAFC] ring-1 ring-[#E2E8F0]">
                    <div
                      className="h-full rounded-full bg-amber-500"
                      style={{ width: `${(v / maxFail) * 100}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="lab-card">
          <h3 className="mb-4 text-sm font-semibold text-[#0F172A]">
            Language Fidelity ({domain})
          </h3>
          {measured.length === 0 ? (
            <p className="text-xs text-slate-500">No measured runs yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E2E8F0] text-[11px] uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="py-2.5">Cell</th>
                    <th className="py-2.5 text-right">Script</th>
                    <th className="py-2.5 text-right">Address</th>
                    <th className="py-2.5 text-right">Numerals</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {measured.map(({ key, cell }) => (
                    <tr key={key}>
                      <td className="py-3 font-mono font-semibold text-[#0F172A]">
                        {key}
                      </td>
                      <td className="py-3 text-right font-mono text-slate-600 tabular-nums">
                        {pct(cell.fidelity?.script_match)}
                      </td>
                      <td className="py-3 text-right font-mono text-slate-600 tabular-nums">
                        {pct(cell.fidelity?.address_form_match)}
                      </td>
                      <td className="py-3 text-right font-mono text-slate-600 tabular-nums">
                        {pct(cell.fidelity?.numeral_consistency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
