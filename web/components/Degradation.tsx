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
      <div className="lab-card">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[#09090B]">
              The Banglish Tax — C0 → C3 Degradation
            </h2>
            <p className="text-xs text-[#475569]">
              Mean <code className="font-mono text-[#09090B]">pass^1</code> across
              language conditions.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(["all", ...DOMAINS] as const).map((d) => (
              <button
                key={d}
                onClick={() => setDomain(d)}
                className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition-all ${
                  domain === d
                    ? "border-[#2563EB] bg-[#2563EB] text-white shadow-sm"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569] hover:border-blue-300 hover:bg-white"
                }`}
              >
                {d}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {CONDITIONS.map((c, i) => (
            <div
              key={c}
              className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 transition-colors hover:border-blue-300"
            >
              <div className="mb-2 flex items-center gap-2">
                <CondBadge id={c} />
                <span className="truncate text-xs text-[#475569]">
                  {data.condition_legend[c]}
                </span>
              </div>
              {series.length === 0 ? (
                <span className="text-xs text-[#94A3B8]">not measured</span>
              ) : (
                series.map((s) => {
                  const v = s.points[i];
                  return (
                    <div key={s.model} className="mt-2">
                      <div className="flex items-baseline justify-between text-xs">
                        <span className="truncate text-[#475569]">
                          {s.model.replace("ollama_chat/", "ollama:")}
                        </span>
                        <span className="font-mono font-bold text-[#09090B] tabular-nums">
                          {fmt(v)}
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-[#E2E8F0]">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-blue-600 to-indigo-600 transition-all duration-300"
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
          <h3 className="mb-4 text-sm font-semibold text-[#09090B]">
            Failure Taxonomy ({domain})
          </h3>
          {failures.length === 0 ? (
            <p className="text-xs text-[#94A3B8]">
              No failures recorded for {domain} yet.
            </p>
          ) : (
            <ul className="space-y-3 text-xs">
              {failures.map(([k, v]) => (
                <li key={k}>
                  <div className="mb-1 flex justify-between">
                    <span className="font-medium text-[#09090B]">
                      {FAILURE_LABELS[k] ?? k}
                    </span>
                    <span className="font-mono text-[#475569] tabular-nums">{v}</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-[#F1F5F9]">
                    <div
                      className="h-full rounded-full bg-[#F59E0B]"
                      style={{ width: `${(v / maxFail) * 100}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="lab-card">
          <h3 className="mb-4 text-sm font-semibold text-[#09090B]">
            Language Fidelity ({domain})
          </h3>
          {measured.length === 0 ? (
            <p className="text-xs text-[#94A3B8]">No measured runs yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E2E8F0] text-[11px] uppercase tracking-wider text-[#94A3B8]">
                  <tr>
                    <th className="py-2.5">Cell</th>
                    <th className="py-2.5 text-right">Script</th>
                    <th className="py-2.5 text-right">Address</th>
                    <th className="py-2.5 text-right">Numerals</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {measured.map(({ key, cell }) => (
                    <tr key={key}>
                      <td className="py-3 font-mono font-semibold text-[#09090B]">
                        {key}
                      </td>
                      <td className="py-3 text-right font-mono text-[#475569] tabular-nums">
                        {pct(cell.fidelity?.script_match)}
                      </td>
                      <td className="py-3 text-right font-mono text-[#475569] tabular-nums">
                        {pct(cell.fidelity?.address_form_match)}
                      </td>
                      <td className="py-3 text-right font-mono text-[#475569] tabular-nums">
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
