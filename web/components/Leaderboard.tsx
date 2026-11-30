"use client";

import { useMemo, useState } from "react";
import type { ConditionCell, ModelEntry, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, QUARANTINED_CELLS, fmt, pct } from "@/lib/data";
import type { InspectedCell } from "@/components/Arena";

function cellFor(
  entry: ModelEntry,
  condition: string,
  domain: string
): ConditionCell | null {
  return entry.conditions[`${condition}:${domain}`] ?? null;
}

export default function Leaderboard({
  data,
  search,
  selectedKey,
  onSelectCell,
}: {
  data: WebData;
  search: string;
  selectedKey: string | null;
  onSelectCell: (cell: InspectedCell) => void;
}) {
  const [domain, setDomain] = useState<string>("all");
  const [condition, setCondition] = useState<string>("all");

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const out: {
      entry: ModelEntry;
      condition: string;
      domain: string;
      cell: ConditionCell;
    }[] = [];
    for (const entry of data.models) {
      const conds = condition === "all" ? CONDITIONS : ([condition] as const);
      const doms = domain === "all" ? DOMAINS : ([domain] as const);
      for (const c of conds) {
        for (const d of doms) {
          const cell = cellFor(entry, c, d);
          if (!cell) continue;
          if (
            q &&
            !`${entry.model} ${c} ${d} ${Object.keys(cell.failures).join(" ")}`
              .toLowerCase()
              .includes(q)
          ) {
            continue;
          }
          out.push({ entry, condition: c, domain: d, cell });
        }
      }
    }
    out.sort(
      (a, b) =>
        (b.cell.pass_hat["pass^1"] ?? 0) - (a.cell.pass_hat["pass^1"] ?? 0)
    );
    return out;
  }, [data, domain, condition, search]);

  const primaryModel = data.models[0] ?? null;
  const hasAny = data.models.some((m) => Object.keys(m.conditions).length > 0);

  return (
    <section className="space-y-6">
      {/* 4 x 4 Matrix Card */}
      <div className="lab-card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#09090B]">
              4 × 4 Condition × Domain Matrix
            </h2>
            <p className="text-xs text-[#475569]">
              Click any cell to inspect its metrics, failures, or quarantine reason.
            </p>
          </div>
          {primaryModel && (
            <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] font-mono text-[#475569]">
              {primaryModel.model.replace("ollama_chat/", "ollama:")}
            </span>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] border-separate border-spacing-2 text-left text-xs">
            <thead>
              <tr className="text-[#94A3B8]">
                <th className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider">
                  Domain
                </th>
                {CONDITIONS.map((c) => (
                  <th key={c} className="px-2 py-1">
                    <div className="flex items-center gap-1.5">
                      <CondBadge id={c} />
                      <span className="font-normal text-[#94A3B8]">
                        {data.condition_legend[c]}
                      </span>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {DOMAINS.map((d) => (
                <tr key={d}>
                  <td className="px-2 py-2 font-mono font-semibold text-[#09090B]">
                    {d}
                  </td>
                  {CONDITIONS.map((c) => {
                    const key = `${c}:${d}`;
                    const cell = primaryModel?.conditions[key] ?? null;
                    const quarantined = !cell ? QUARANTINED_CELLS[key] : undefined;
                    const isSelected = selectedKey === key;

                    if (cell) {
                      const p1 = cell.pass_hat["pass^1"] ?? 0;
                      const tone =
                        p1 >= 0.5
                          ? "border-emerald-200 bg-emerald-50/70 hover:border-emerald-400"
                          : p1 > 0
                          ? "border-blue-200 bg-blue-50/60 hover:border-blue-400"
                          : "border-[#E2E8F0] bg-[#F8FAFC] hover:border-blue-300";
                      return (
                        <td key={key} className="p-0">
                          <button
                            type="button"
                            onClick={() =>
                              onSelectCell({ key, condition: c, domain: d, cell })
                            }
                            className={`w-full rounded-xl border p-3 text-left transition-all ${tone} ${
                              isSelected ? "ring-2 ring-[#2563EB] ring-offset-1" : ""
                            }`}
                          >
                            <div className="flex items-baseline justify-between">
                              <span className="font-mono text-base font-bold text-[#09090B] tabular-nums">
                                {fmt(p1)}
                              </span>
                              <span className="font-mono text-[11px] text-[#94A3B8]">
                                n={cell.n_tasks ?? "—"}
                              </span>
                            </div>
                            <div className="mt-1 text-[11px] text-[#475569]">
                              script {pct(cell.fidelity?.script_match)} · addr{" "}
                              {pct(cell.fidelity?.address_form_match)}
                            </div>
                          </button>
                        </td>
                      );
                    }

                    if (quarantined) {
                      return (
                        <td key={key} className="p-0">
                          <button
                            type="button"
                            onClick={() =>
                              onSelectCell({
                                key,
                                condition: c,
                                domain: d,
                                cell: null,
                                quarantined,
                              })
                            }
                            className={`w-full rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-left transition-all hover:border-amber-400 ${
                              isSelected ? "ring-2 ring-[#F59E0B] ring-offset-1" : ""
                            }`}
                          >
                            <div className="flex items-center gap-1.5 font-semibold text-amber-800">
                              <span className="h-1.5 w-1.5 rounded-full bg-[#F59E0B]" />
                              Quarantined
                            </div>
                            <div className="mt-1 text-[11px] text-amber-700/80">
                              sim drift · invalid/
                            </div>
                          </button>
                        </td>
                      );
                    }

                    return (
                      <td key={key} className="p-0">
                        <button
                          type="button"
                          onClick={() =>
                            onSelectCell({ key, condition: c, domain: d, cell: null })
                          }
                          className={`w-full rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC]/60 p-3 text-left text-[#94A3B8] transition-all hover:border-blue-300 ${
                            isSelected ? "ring-2 ring-[#2563EB] ring-offset-1" : ""
                          }`}
                        >
                          <div className="font-mono">null</div>
                          <div className="mt-1 text-[11px]">unrun</div>
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Filters */}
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
        <span className="ml-auto font-mono text-xs text-[#94A3B8]">
          {rows.length} measured cell{rows.length === 1 ? "" : "s"}
        </span>
      </div>

      {!hasAny ? (
        <div className="lab-card text-sm text-[#475569]">
          No verified results yet. Run{" "}
          <code className="font-mono text-[#09090B]">banglatau run …</code> and{" "}
          <code className="font-mono text-[#09090B]">banglatau export-web</code>{" "}
          to populate this table.
        </div>
      ) : (
        <div className="lab-card overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="sticky top-0 border-b border-[#E2E8F0] bg-[#F8FAFC] text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                <tr>
                  <th className="px-5 py-3.5">Model</th>
                  <th className="px-4 py-3.5">Cond</th>
                  <th className="px-4 py-3.5">Domain</th>
                  <th className="px-4 py-3.5 text-right">pass^1</th>
                  <th className="px-4 py-3.5 text-right">Reward</th>
                  <th className="px-4 py-3.5 text-right">Script</th>
                  <th className="px-4 py-3.5 text-right">Address</th>
                  <th className="px-4 py-3.5 text-right">Top Failure</th>
                  <th className="px-5 py-3.5 text-right">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {rows.map(({ entry, condition: c, domain: d, cell }) => {
                  const p1 = cell.pass_hat["pass^1"];
                  const topFailure = Object.entries(cell.failures).sort(
                    (a, b) => b[1] - a[1]
                  )[0];
                  const key = `${c}:${d}`;
                  const isSelected = selectedKey === key;
                  const dotTone =
                    (p1 ?? 0) >= 0.5
                      ? "bg-[#10B981] shadow-[0_0_6px_#10B981]"
                      : (p1 ?? 0) > 0
                      ? "bg-[#2563EB] shadow-[0_0_6px_#2563EB]"
                      : "bg-[#94A3B8]";

                  return (
                    <tr
                      key={`${entry.model}-${c}-${d}`}
                      onClick={() =>
                        onSelectCell({ key, condition: c, domain: d, cell })
                      }
                      className={`cursor-pointer transition-colors hover:bg-[#F8FAFC] ${
                        isSelected ? "bg-blue-50/50" : "bg-white"
                      }`}
                    >
                      <td className="px-5 py-3.5 font-medium text-[#09090B]">
                        <div className="flex items-center gap-2">
                          <span className={`h-2 w-2 rounded-full ${dotTone}`} />
                          <span>{entry.model.replace("ollama_chat/", "ollama:")}</span>
                        </div>
                        <div className="pl-4 text-xs text-[#94A3B8]">
                          sim: {entry.user_model?.replace("ollama_chat/", "ollama:")}
                        </div>
                      </td>
                      <td className="px-4 py-3.5">
                        <CondBadge id={(c as "C0") ?? "C0"} />
                      </td>
                      <td className="px-4 py-3.5 font-mono text-xs font-medium text-[#09090B]">
                        {d}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono font-semibold text-[#09090B] tabular-nums">
                        {fmt(p1)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-[#475569] tabular-nums">
                        {fmt(cell.mean_reward)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-[#475569] tabular-nums">
                        {pct(cell.fidelity.script_match)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-[#475569] tabular-nums">
                        {pct(cell.fidelity.address_form_match)}
                      </td>
                      <td className="px-4 py-3.5 text-right text-xs text-[#475569]">
                        {topFailure ? (
                          <span className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono">
                            {topFailure[0]} ×{topFailure[1]}
                          </span>
                        ) : (
                          <span className="text-[#10B981]">clean</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono text-xs text-[#475569] tabular-nums">
                        ${fmt(cell.cost_usd, 2)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}

export function CondBadge({ id }: { id: "C0" | "C1" | "C2" | "C3" }) {
  const style: Record<string, string> = {
    C0: "border-sky-200 bg-sky-50 text-sky-700",
    C1: "border-emerald-200 bg-emerald-50 text-emerald-700",
    C2: "border-amber-200 bg-amber-50 text-amber-700",
    C3: "border-indigo-200 bg-indigo-50 text-indigo-700",
  };
  return <span className={`lab-chip font-mono ${style[id]}`}>{id}</span>;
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
    <label className="flex items-center gap-2 text-xs text-[#475569]">
      <span className="font-semibold uppercase tracking-wider text-[#94A3B8]">
        {label}
      </span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-xl border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#09090B] shadow-ambient-sm focus:border-[#2563EB] focus:outline-none"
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
