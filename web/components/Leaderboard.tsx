"use client";

import { useMemo, useState } from "react";
import type { ConditionCell, ModelEntry, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, domainLabel, fmt, pct } from "@/lib/data";
import type { InspectedCell } from "@/components/Arena";

function cellFor(
  entry: ModelEntry,
  condition: string,
  domain: string,
  normalized: boolean
): ConditionCell | null {
  const key = normalized ? `${condition}:${domain}:normalized` : `${condition}:${domain}`;
  return entry.conditions[key] ?? null;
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
  const [showNormalized, setShowNormalized] = useState<boolean>(false);

  const hasNormalized = useMemo(
    () =>
      data.models.some((m) =>
        Object.keys(m.conditions).some((k) => k.endsWith(":normalized"))
      ),
    [data]
  );

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const out: {
      entry: ModelEntry;
      condition: string;
      domain: string;
      cell: ConditionCell;
      key: string;
    }[] = [];
    for (const entry of data.models) {
      const conds = condition === "all" ? CONDITIONS : ([condition] as const);
      const doms = domain === "all" ? DOMAINS : ([domain] as const);
      for (const c of conds) {
        for (const d of doms) {
          const cell = cellFor(entry, c, d, showNormalized);
          if (!cell) continue;
          if (
            q &&
            !`${entry.model} ${c} ${d} ${domainLabel(d)} ${Object.keys(cell.failures).join(" ")} ${Object.keys(cell.taxonomy_tags ?? {}).join(" ")}`
              .toLowerCase()
              .includes(q)
          ) {
            continue;
          }
          const key = showNormalized ? `${c}:${d}:normalized` : `${c}:${d}`;
          out.push({ entry, condition: c, domain: d, cell, key });
        }
      }
    }
    out.sort(
      (a, b) =>
        (b.cell.pass_hat["pass^4"] ?? b.cell.pass_hat["pass^1"] ?? 0) -
        (a.cell.pass_hat["pass^4"] ?? a.cell.pass_hat["pass^1"] ?? 0)
    );
    return out;
  }, [data, domain, condition, showNormalized, search]);

  const primaryModel = data.models[0] ?? null;
  const hasAny = data.models.some((m) => Object.keys(m.conditions).length > 0);

  return (
    <section className="space-y-6">
      {/* 5 Domains × C0-C8 Matrix Card */}
      <div className="lab-card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#0F172A]">
              5 Domains × C0–C8 Condition Matrix
            </h2>
            <p className="text-xs text-slate-600">
              Click any cell to inspect pass^k, 95% bootstrap CI, and judges.py taxonomy tags.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {hasNormalized && (
              <button
                type="button"
                onClick={() => setShowNormalized((v) => !v)}
                className={`lab-chip transition-colors ${
                  showNormalized
                    ? "border-blue-600 bg-blue-50 text-blue-700"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-slate-600 hover:text-[#0F172A]"
                }`}
              >
                {showNormalized ? "Showing: --pre-normalize" : "Showing: Baseline"}
              </button>
            )}
            {primaryModel && (
              <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] font-mono text-slate-700">
                {primaryModel.model.replace("ollama_chat/", "ollama:")}
              </span>
            )}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] border-separate border-spacing-1.5 text-left text-xs">
            <thead>
              <tr className="text-slate-500">
                <th className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider">
                  Domain
                </th>
                {CONDITIONS.map((c) => (
                  <th key={c} className="px-1.5 py-1">
                    <div className="flex items-center gap-1.5">
                      <CondBadge id={c} />
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {DOMAINS.map((d) => (
                <tr key={d}>
                  <td className="whitespace-nowrap px-2 py-2 font-mono text-xs font-semibold text-[#0F172A]">
                    {d === "cross_domain" ? "Cross-Domain" : d}
                  </td>
                  {CONDITIONS.map((c) => {
                    const key = showNormalized ? `${c}:${d}:normalized` : `${c}:${d}`;
                    const cell = primaryModel?.conditions[key] ?? null;
                    const isSelected = selectedKey === key;

                    if (cell) {
                      const p = cell.pass_hat["pass^4"] ?? cell.pass_hat["pass^1"] ?? 0;
                      const tone =
                        p >= 0.5
                          ? "border-emerald-200 bg-emerald-50/70 hover:border-emerald-400"
                          : p > 0
                          ? "border-blue-200 bg-blue-50/60 hover:border-blue-400"
                          : "border-[#E2E8F0] bg-[#F8FAFC] hover:border-slate-300";
                      return (
                        <td key={key} className="p-0">
                          <button
                            type="button"
                            onClick={() =>
                              onSelectCell({ key, condition: c, domain: d, cell })
                            }
                            className={`w-full rounded-lg border p-2.5 text-left transition-colors ${tone} ${
                              isSelected ? "ring-2 ring-blue-600 ring-offset-1" : ""
                            }`}
                          >
                            <div className="flex items-baseline justify-between gap-1">
                              <span className="font-mono text-sm font-bold text-[#0F172A] tabular-nums">
                                {fmt(cell.pass_hat["pass^1"])}
                              </span>
                              <span className="font-mono text-[10px] text-slate-500">
                                n={cell.n_tasks ?? "—"}
                              </span>
                            </div>
                            <div className="mt-1 truncate text-[10px] text-slate-600">
                              script {pct(cell.fidelity?.script_match)}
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
                          className={`w-full rounded-lg border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-left text-slate-400 transition-colors hover:border-slate-300 ${
                            isSelected ? "ring-2 ring-blue-600 ring-offset-1" : ""
                          }`}
                        >
                          <div className="font-mono text-xs">null</div>
                          <div className="mt-1 text-[10px]">unrun</div>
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
          labelFn={(o) => (o === "all" ? "All Domains" : domainLabel(o))}
        />
        <Filter
          label="Condition"
          value={condition}
          onChange={setCondition}
          options={["all", ...CONDITIONS]}
          labelFn={(o) => (o === "all" ? "All (C0–C8)" : o)}
        />
        <span className="ml-auto font-mono text-xs text-slate-500">
          {rows.length} measured cell{rows.length === 1 ? "" : "s"}
        </span>
      </div>

      {!hasAny ? (
        <div className="lab-card text-sm text-slate-600">
          No verified results yet. Run{" "}
          <code className="font-mono text-[#0F172A]">uv run banglatau run …</code> and{" "}
          <code className="font-mono text-[#0F172A]">
            uv run banglatau export-submission
          </code>{" "}
          to populate this table.
        </div>
      ) : (
        <div className="lab-card overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="sticky top-0 border-b border-[#E2E8F0] bg-[#F8FAFC] text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Model</th>
                  <th className="px-4 py-3.5">Cond</th>
                  <th className="px-4 py-3.5">Domain</th>
                  <th className="px-4 py-3.5 text-right">pass^1</th>
                  <th className="px-4 py-3.5 text-right">pass^4</th>
                  <th className="px-4 py-3.5 text-right">Script</th>
                  <th className="px-4 py-3.5 text-right">Address</th>
                  <th className="px-4 py-3.5 text-right">Taxonomy / Failure</th>
                  <th className="px-5 py-3.5 text-right">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {rows.map(({ entry, condition: c, domain: d, cell, key }) => {
                  const p1 = cell.pass_hat["pass^1"];
                  const p4 = cell.pass_hat["pass^4"];
                  const taxEntries = Object.entries(cell.taxonomy_tags ?? {})
                    .filter(([, cnt]) => cnt > 0)
                    .sort((a, b) => b[1] - a[1]);
                  const topTag =
                    taxEntries[0] ??
                    Object.entries(cell.failures).sort((a, b) => b[1] - a[1])[0];
                  const isSelected = selectedKey === key;

                  return (
                    <tr
                      key={`${entry.model}-${key}`}
                      onClick={() =>
                        onSelectCell({ key, condition: c, domain: d, cell })
                      }
                      className={`cursor-pointer transition-colors hover:bg-[#F8FAFC] ${
                        isSelected ? "bg-blue-50/40" : "bg-white"
                      }`}
                    >
                      <td className="px-5 py-3.5 font-medium text-[#0F172A]">
                        <div className="flex items-center gap-2">
                          <span
                            className={`h-2 w-2 rounded-full ${
                              (p1 ?? 0) >= 0.5
                                ? "bg-emerald-500"
                                : (p1 ?? 0) > 0
                                ? "bg-blue-600"
                                : "bg-slate-400"
                            }`}
                          />
                          <span>{entry.model.replace("ollama_chat/", "ollama:")}</span>
                          {entry.model_size_b && (
                            <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                              {entry.model_size_b}B
                            </span>
                          )}
                        </div>
                        <div className="pl-4 text-xs text-slate-500">
                          sim: {entry.user_model?.replace("ollama_chat/", "ollama:")}
                        </div>
                      </td>
                      <td className="px-4 py-3.5">
                        <CondBadge id={c} />
                      </td>
                      <td className="px-4 py-3.5 font-mono text-xs font-medium text-[#0F172A]">
                        {d === "cross_domain" ? "Cross-Domain" : d}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono font-semibold text-[#0F172A] tabular-nums">
                        {fmt(p1)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-slate-700 tabular-nums">
                        {fmt(p4)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-slate-600 tabular-nums">
                        {pct(cell.fidelity.script_match)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-slate-600 tabular-nums">
                        {pct(cell.fidelity.address_form_match)}
                      </td>
                      <td className="px-4 py-3.5 text-right text-xs text-slate-600">
                        {topTag ? (
                          <span className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[11px] text-[#0F172A]">
                            {topTag[0]} ×{topTag[1]}
                          </span>
                        ) : (
                          <span className="text-emerald-700">clean</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono text-xs text-slate-600 tabular-nums">
                        {cell.median_latency_ms !== null &&
                        cell.median_latency_ms !== undefined
                          ? `${cell.median_latency_ms.toFixed(0)} ms`
                          : "—"}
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

export function CondBadge({ id }: { id: string }) {
  const style: Record<string, string> = {
    C0: "border-sky-200 bg-sky-50 text-sky-700",
    C1: "border-emerald-200 bg-emerald-50 text-emerald-700",
    C2: "border-amber-200 bg-amber-50 text-amber-800",
    C3: "border-indigo-200 bg-indigo-50 text-indigo-700",
    C4: "border-cyan-200 bg-cyan-50 text-cyan-700",
    C5: "border-teal-200 bg-teal-50 text-teal-700",
    C6: "border-orange-200 bg-orange-50 text-orange-700",
    C7: "border-violet-200 bg-violet-50 text-violet-700",
    C8: "border-rose-200 bg-rose-50 text-rose-700",
  };
  return (
    <span
      className={`lab-chip font-mono ${
        style[id] ?? "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]"
      }`}
    >
      {id}
    </span>
  );
}

function Filter({
  label,
  value,
  onChange,
  options,
  labelFn,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: readonly string[];
  labelFn?: (o: string) => string;
}) {
  return (
    <label className="flex items-center gap-2 text-xs text-slate-600">
      <span className="font-semibold uppercase tracking-wider text-slate-500">
        {label}
      </span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] focus:border-blue-600 focus:outline-none"
      >
        {options.map((o) => (
          <option key={o} value={o}>
            {labelFn ? labelFn(o) : o}
          </option>
        ))}
      </select>
    </label>
  );
}
