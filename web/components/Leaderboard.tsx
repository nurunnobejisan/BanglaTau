"use client";

import { useMemo, useState } from "react";
import type { ConditionCell, ModelEntry, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, QUARANTINED_CELLS, fmt, pct } from "@/lib/data";

function cellFor(
  entry: ModelEntry,
  condition: string,
  domain: string
): ConditionCell | null {
  return entry.conditions[`${condition}:${domain}`] ?? null;
}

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

  const primaryModel = data.models[0] ?? null;
  const hasAny = data.models.some((m) => Object.keys(m.conditions).length > 0);

  return (
    <section className="space-y-6">
      <div className="card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white">
              4 × 4 Condition × Domain Matrix
            </h2>
            <p className="text-xs text-slate-400">
              Measured cells show real <code>pass^1</code>; quarantined cells
              failed user-simulator compliance; unrun cells remain{" "}
              <code>null</code>.
            </p>
          </div>
          {primaryModel && (
            <span className="chip border-ink-600 bg-ink-800 text-slate-300">
              {primaryModel.model.replace("ollama_chat/", "ollama:")}
            </span>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-separate border-spacing-2 text-left text-xs">
            <thead>
              <tr className="text-slate-400">
                <th className="px-2 py-1 uppercase tracking-wider">Domain</th>
                {CONDITIONS.map((c) => (
                  <th key={c} className="px-2 py-1">
                    <div className="flex items-center gap-1.5">
                      <CondBadge id={c} />
                      <span className="font-normal text-slate-500">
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
                  <td className="px-2 py-2 font-mono font-semibold text-slate-200">
                    {d}
                  </td>
                  {CONDITIONS.map((c) => {
                    const key = `${c}:${d}`;
                    const cell = primaryModel?.conditions[key] ?? null;
                    const quarantined = !cell ? QUARANTINED_CELLS[key] : undefined;

                    if (cell) {
                      const p1 = cell.pass_hat["pass^1"] ?? 0;
                      const tone =
                        p1 >= 0.5
                          ? "border-emerald-500/40 bg-emerald-500/10"
                          : p1 > 0
                          ? "border-amber-500/40 bg-amber-500/10"
                          : "border-ink-700 bg-ink-800/70";
                      return (
                        <td
                          key={key}
                          className={`rounded-xl border p-3 align-top ${tone}`}
                        >
                          <div className="flex items-baseline justify-between">
                            <span className="font-mono text-base font-bold text-white">
                              {fmt(p1)}
                            </span>
                            <span className="text-[11px] text-slate-400">
                              n={cell.n_tasks ?? "—"}
                            </span>
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            script {pct(cell.fidelity?.script_match)} · addr{" "}
                            {pct(cell.fidelity?.address_form_match)}
                          </div>
                        </td>
                      );
                    }

                    if (quarantined) {
                      return (
                        <td
                          key={key}
                          title={quarantined.detail}
                          className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 align-top"
                        >
                          <div className="font-semibold text-amber-300">
                            Quarantined
                          </div>
                          <div className="mt-1 text-[11px] text-amber-200/70">
                            sim drift · results/invalid/
                          </div>
                        </td>
                      );
                    }

                    return (
                      <td
                        key={key}
                        className="rounded-xl border border-dashed border-ink-700 bg-ink-950/40 p-3 align-top text-slate-500"
                      >
                        <div className="font-mono">null</div>
                        <div className="mt-1 text-[11px]">unrun</div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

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
                    <td className="px-4 py-3 text-right font-mono">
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
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {fmt(cell.mean_reward)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {pct(cell.fidelity.script_match)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-300">
                      {pct(cell.fidelity.address_form_match)}
                    </td>
                    <td className="px-4 py-3 text-right text-xs text-slate-400">
                      {topFailure
                        ? `${topFailure[0]} ×${topFailure[1]}`
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-400">
                      {cell.n_tasks ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-emerald-400/80">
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
  const present = new Set(
    data.models.flatMap((m) => Object.keys(m.conditions))
  );
  const quarantined: string[] = [];
  const unrun: string[] = [];
  for (const c of CONDITIONS) {
    for (const d of DOMAINS) {
      const key = `${c}:${d}`;
      if (!present.has(key)) {
        if (QUARANTINED_CELLS[key]) quarantined.push(key);
        else unrun.push(key);
      }
    }
  }
  return (
    <tr className="border-t border-ink-700">
      <td colSpan={10} className="px-4 py-3 text-xs text-slate-500">
        {quarantined.length > 0 && (
          <span className="mr-3 text-amber-300/80">
            Quarantined ({quarantined.length}): {quarantined.join(", ")} ·{" "}
          </span>
        )}
        Unrun ({unrun.length}): {unrun.join(", ") || "none"} —{" "}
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
