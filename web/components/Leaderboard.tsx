"use client";

import { useMemo, useState } from "react";
import type { ConditionCell, ModelEntry, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, fmt, pct } from "@/lib/data";

function cellFor(
  entry: ModelEntry,
  condition: string,
  domain: string
): ConditionCell | null {
  return entry.conditions[`${condition}:${domain}`] ?? null;
}

const FAILURE_KEYS = [
  "policy_violation",
  "wrong_tool",
  "wrong_args",
  "hallucinated_fee",
  "premature_end",
  "language_mismatch",
  "missing_output",
  "step_limit",
] as const;

export default function Leaderboard({ data }: { data: WebData }) {
  const [domain, setDomain] = useState<string>("all");
  const [condition, setCondition] = useState<string>("all");

  const rows = useMemo(() => {
    const out: {
      entry: ModelEntry;
      condition: string;
      domain: string;
      cell: ConditionCell;
    }[] = [];
    for (const entry of data.models) {
      const conds =
        condition === "all" ? CONDITIONS : ([condition] as const);
      const doms = domain === "all" ? DOMAINS : ([domain] as const);
      for (const c of conds) {
        for (const d of doms) {
          const cell = cellFor(entry, c, d);
          if (cell) out.push({ entry, condition: c, domain: d, cell });
        }
      }
    }
    out.sort(
      (a, b) =>
        (b.cell.pass_hat["pass^1"] ?? 0) - (a.cell.pass_hat["pass^1"] ?? 0)
    );
    return out;
  }, [data, domain, condition]);

  const hasAny = data.models.some((m) => Object.keys(m.conditions).length > 0);

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Filter
          label="Domain"
          value={domain}
          onChange={setDomain}
          options={["all", ...DOMAINS]}
        />
        <Filter
          label="Condition"
          value={condition}
          onChange={setCondition}
          options={["all", ...CONDITIONS]}
        />
        <span className="ml-auto text-xs text-slate-500">
          {rows.length} measured cell{rows.length === 1 ? "" : "s"} · unrun
          cells are simply absent, never faked
        </span>
      </div>

      {!hasAny && (
        <div className="card text-sm text-slate-400">
          No verified results yet. Run{" "}
          <code className="text-slate-200">banglatau run …</code> and{" "}
          <code className="text-slate-200">banglatau export-web</code> to
          populate this table.
        </div>
      )}

      {hasAny && (
        <div className="overflow-x-auto rounded-2xl border border-ink-700">
          <table className="w-full min-w-[880px] text-left text-sm">
            <thead className="bg-ink-800/80 text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Model</th>
                <th className="px-4 py-3">Cond</th>
                <th className="px-4 py-3">Domain</th>
                <th className="px-4 py-3 text-right">pass^1</th>
                <th className="px-4 py-3 text-right">Reward</th>
                <th className="px-4 py-3 text-right">Script fidelity</th>
                <th className="px-4 py-3 text-right">Address form</th>
                <th className="px-4 py-3 text-right">Top failure</th>
                <th className="px-4 py-3 text-right">Tasks</th>
                <th className="px-4 py-3 text-right">Cost</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ entry, condition: c, domain: d, cell }, i) => {
                const p1 = cell.pass_hat["pass^1"];
                const topFailure = Object.entries(cell.failures).sort(
                  (a, b) => b[1] - a[1]
                )[0];
                return (
                  <tr
                    key={`${entry.model}-${c}-${d}`}
                    className={i % 2 ? "bg-ink-900/40" : undefined}
                  >
                    <td className="px-4 py-3 font-medium text-slate-200">
                      {entry.model.replace("ollama_chat/", "ollama:")}
                      <div className="text-xs text-slate-500">
                        user: {entry.user_model?.replace("ollama_chat/", "ollama:")}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <CondBadge id={(c as "C0") ?? "C0"} />
                    </td>
                    <td className="px-4 py-3 text-slate-300">{d}</td>
                    <td className="px-4 py-3 text-right">
                      <span
                        className={
                          (p1 ?? 0) >= 0.5
                            ? "font-semibold text-emerald-400"
                            : (p1 ?? 0) > 0
                            ? "font-semibold text-amber-400"
                            : "font-semibold text-red-400"
                        }
                      >
                        {fmt(p1)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right text-slate-300">
                      {fmt(cell.mean_reward)}
                    </td>
                    <td className="px-4 py-3 text-right text-slate-300">
                      {pct(cell.fidelity.script_match)}
                    </td>
                    <td className="px-4 py-3 text-right text-slate-300">
                      {pct(cell.fidelity.address_form_match)}
                    </td>
                    <td className="px-4 py-3 text-right text-xs text-slate-400">
                      {topFailure
                        ? `${topFailure[0]} ×${topFailure[1]}`
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-slate-400">
                      {cell.n_tasks ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right text-emerald-400/80">
                      ${fmt(cell.cost_usd, 2)}
                    </td>
                  </tr>
                );
              })}
              {renderMissingCells(data)}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function renderMissingCells(data: WebData) {
  // surface explicitly unrun cells so the table is honest about gaps
  const present = new Set(
    data.models.flatMap((m) => Object.keys(m.conditions))
  );
  const missing: string[] = [];
  for (const m of data.models) {
    for (const c of CONDITIONS) {
      for (const d of DOMAINS) {
        const key = `${c}:${d}`;
        if (!present.has(key)) missing.push(key);
      }
    }
  }
  return (
    <tr className="border-t border-ink-700">
      <td colSpan={10} className="px-4 py-3 text-xs text-slate-500">
        Unrun cells ({missing.length}): {missing.join(", ") || "none"} —{" "}
        <em>not measured, not shown as scores.</em>
      </td>
    </tr>
  );
}

export function CondBadge({ id }: { id: "C0" | "C1" | "C2" | "C3" }) {
  const style: Record<string, string> = {
    C0: "border-sky-500/40 bg-sky-500/10 text-sky-300",
    C1: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    C2: "border-amber-500/40 bg-amber-500/10 text-amber-300",
    C3: "border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-300",
  };
  return <span className={`chip ${style[id]}`}>{id}</span>;
}

function Filter({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: readonly string[];
}) {
  return (
    <label className="flex items-center gap-2 text-xs text-slate-400">
      <span className="uppercase tracking-wider">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-ink-600 bg-ink-800 px-2 py-1.5 text-sm text-slate-200 focus:border-bangla-red/60 focus:outline-none"
      >
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    </label>
  );
}
