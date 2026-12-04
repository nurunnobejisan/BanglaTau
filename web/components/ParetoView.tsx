"use client";

import { useMemo, useState } from "react";
import type { WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, domainLabel, fmt } from "@/lib/data";

type XAxisMode = "size" | "latency" | "ttft";

type ParetoPoint = {
  id: string;
  label: string;
  model: string;
  sizeB: number | null;
  latencyMs: number | null;
  ttftMs: number | null;
  tokensPerSec: number | null;
  xVal: number;
  accuracy: number;
  metricLabel: string;
  ciLow: number | null;
  ciHigh: number | null;
  nCells: number;
  paretoOptimal: boolean;
};

const X_AXIS_LABEL: Record<XAxisMode, string> = {
  size: "Model Size (B)",
  latency: "Median Latency (ms)",
  ttft: "Median TTFT (ms)",
};

function computeParetoFrontier(points: ParetoPoint[]): ParetoPoint[] {
  // Minimize xVal (latency or size), maximize accuracy
  const sorted = [...points].sort((a, b) => a.xVal - b.xVal || b.accuracy - a.accuracy);
  let bestAcc = -Infinity;
  const optimalIds = new Set<string>();
  for (const pt of sorted) {
    if (pt.accuracy >= bestAcc) {
      optimalIds.add(pt.id);
      bestAcc = pt.accuracy;
    }
  }
  return points.map((p) => ({ ...p, paretoOptimal: optimalIds.has(p.id) }));
}

export default function ParetoView({ data }: { data: WebData }) {
  const [xAxis, setXAxis] = useState<XAxisMode>("size");
  const [condFilter, setCondFilter] = useState<string>("all");
  const [domFilter, setDomFilter] = useState<string>("all");
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const rawPoints = useMemo(() => {
    const out: ParetoPoint[] = [];
    for (const m of data.models) {
      const cells = Object.values(m.conditions).filter((c) => {
        if (condFilter !== "all" && c.condition_id !== condFilter) return false;
        if (domFilter !== "all" && c.domain !== domFilter) return false;
        return true;
      });
      if (cells.length === 0) continue;

      const pass4Vals = cells
        .map((c) => c.pass_hat["pass^4"])
        .filter((v): v is number => typeof v === "number");
      const pass1Vals = cells
        .map((c) => c.pass_hat["pass^1"])
        .filter((v): v is number => typeof v === "number");

      const usesPass4 = pass4Vals.length > 0;
      const accVals = usesPass4 ? pass4Vals : pass1Vals;
      if (accVals.length === 0) continue;

      const accuracy = accVals.reduce((a, b) => a + b, 0) / accVals.length;
      const latencies = cells
        .map((c) => c.median_latency_ms)
        .filter((v): v is number => typeof v === "number");
      const latencyMs =
        latencies.length > 0
          ? latencies.reduce((a, b) => a + b, 0) / latencies.length
          : m.median_latency_ms ?? null;
      const sizeB = m.model_size_b ?? null;
      const ttfts = cells
        .map((c) => c.median_ttft_ms)
        .filter((v): v is number => typeof v === "number");
      const ttftMs =
        ttfts.length > 0
          ? ttfts.reduce((a, b) => a + b, 0) / ttfts.length
          : m.median_ttft_ms ?? null;
      const tpsVals = cells
        .map((c) => c.median_tokens_per_sec)
        .filter((v): v is number => typeof v === "number");
      const tokensPerSec =
        tpsVals.length > 0
          ? tpsVals.reduce((a, b) => a + b, 0) / tpsVals.length
          : m.median_tokens_per_sec ?? null;
      const xVal =
        xAxis === "size" ? sizeB : xAxis === "ttft" ? ttftMs : latencyMs;
      if (xVal === null || xVal === undefined) continue;

      out.push({
        id: `${m.model}|${m.user_model}`,
        label: (m.short_name ?? m.model).replace("ollama_chat/", ""),
        model: m.model,
        sizeB,
        latencyMs,
        ttftMs,
        tokensPerSec,
        xVal,
        accuracy,
        metricLabel: usesPass4 ? "pass^4" : "pass^1 (n<4 fallback)",
        ciLow: m.bootstrap_ci_95?.ci_low ?? null,
        ciHigh: m.bootstrap_ci_95?.ci_high ?? null,
        nCells: cells.length,
        paretoOptimal: false,
      });
    }
    return computeParetoFrontier(out);
  }, [data, xAxis, condFilter, domFilter]);

  const frontier = useMemo(
    () =>
      rawPoints
        .filter((p) => p.paretoOptimal)
        .sort((a, b) => a.xVal - b.xVal),
    [rawPoints]
  );

  const width = 680;
  const height = 300;
  const pad = { top: 24, right: 32, bottom: 44, left: 56 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const minX = rawPoints.length > 0 ? Math.min(...rawPoints.map((p) => p.xVal)) : 0;
  const maxX = rawPoints.length > 0 ? Math.max(...rawPoints.map((p) => p.xVal)) : 10;
  const spanX = Math.max(1, maxX - minX);
  const xStart = Math.max(0, minX - spanX * 0.15);
  const xEnd = maxX + spanX * 0.15;

  function toSvgX(x: number): number {
    return pad.left + ((x - xStart) / Math.max(1e-6, xEnd - xStart)) * innerW;
  }

  function toSvgY(acc: number): number {
    return pad.top + (1 - Math.max(0, Math.min(1, acc))) * innerH;
  }

  const activePoint =
    rawPoints.find((p) => p.id === hoveredId) ?? rawPoints[0] ?? null;
  const ablations = Object.entries(data.pre_normalize_ablations ?? {});

  return (
    <section className="space-y-6">
      <div className="lab-card">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-4">
          <div>
            <h2 className="text-base font-semibold text-[#0F172A]">
              Accuracy (pass^4) vs. {X_AXIS_LABEL[xAxis]} Pareto Frontier
            </h2>
            <p className="mt-0.5 text-xs text-slate-600">
              Non-dominated models sit on the upper-left frontier (higher accuracy, lower compute/latency).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setXAxis("size")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  xAxis === "size"
                    ? "bg-white text-[#0F172A] ring-1 ring-[#E2E8F0]"
                    : "text-slate-600 hover:text-[#0F172A]"
                }`}
              >
                Model Size (B)
              </button>
              <button
                type="button"
                onClick={() => setXAxis("latency")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  xAxis === "latency"
                    ? "bg-white text-[#0F172A] ring-1 ring-[#E2E8F0]"
                    : "text-slate-600 hover:text-[#0F172A]"
                }`}
              >
                Median Latency (ms)
              </button>
              <button
                type="button"
                onClick={() => setXAxis("ttft")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  xAxis === "ttft"
                    ? "bg-white text-[#0F172A] ring-1 ring-[#E2E8F0]"
                    : "text-slate-600 hover:text-[#0F172A]"
                }`}
              >
                TTFT (ms)
              </button>
            </div>

            <select
              aria-label="Filter Pareto domain"
              value={domFilter}
              onChange={(e) => setDomFilter(e.target.value)}
              className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F172A] focus:border-blue-600 focus:outline-none"
            >
              <option value="all">All Domains</option>
              {DOMAINS.map((d) => (
                <option key={d} value={d}>
                  {domainLabel(d)}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter Pareto condition"
              value={condFilter}
              onChange={(e) => setCondFilter(e.target.value)}
              className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F172A] focus:border-blue-600 focus:outline-none"
            >
              <option value="all">All Conditions</option>
              {CONDITIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>

        {rawPoints.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-6 text-xs text-slate-600">
            No models with measured {xAxis === "latency" ? "latency" : "size"} metrics match the current filter.
            {xAxis === "latency" && (
              <span>
                {" "}
                Run <code className="font-mono text-[#0F172A]">uv run banglatau run</code> in v3.0 to record per-episode{" "}
                <code className="font-mono text-[#0F172A]">latency_ms</code>, or switch X-axis to Model Size (B).
              </span>
            )}
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="lg:col-span-8">
              <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <svg
                  viewBox={`0 0 ${width} ${height}`}
                  className="h-auto w-full min-w-[460px]"
                  role="img"
                  aria-label="Pareto frontier scatter plot"
                >
                  {/* Grid lines */}
                  {[0, 0.25, 0.5, 0.75, 1.0].map((tick) => {
                    const y = toSvgY(tick);
                    return (
                      <g key={tick}>
                        <line
                          x1={pad.left}
                          x2={width - pad.right}
                          y1={y}
                          y2={y}
                          stroke="#E2E8F0"
                          strokeDasharray="3 3"
                        />
                        <text
                          x={pad.left - 8}
                          y={y + 4}
                          textAnchor="end"
                          className="fill-slate-500 font-mono text-[10px]"
                        >
                          {tick.toFixed(2)}
                        </text>
                      </g>
                    );
                  })}

                  {/* Axes */}
                  <line
                    x1={pad.left}
                    x2={pad.left}
                    y1={pad.top}
                    y2={height - pad.bottom}
                    stroke="#CBD5E1"
                  />
                  <line
                    x1={pad.left}
                    x2={width - pad.right}
                    y1={height - pad.bottom}
                    y2={height - pad.bottom}
                    stroke="#CBD5E1"
                  />

                  <text
                    x={pad.left + innerW / 2}
                    y={height - 10}
                    textAnchor="middle"
                    className="fill-[#0F172A] text-[11px] font-medium"
                  >
                    {xAxis === "size" ? "Model Size (Billions of Parameters)" : "Median Episode Latency (ms)"}
                  </text>
                  <text
                    x={16}
                    y={pad.top + innerH / 2}
                    textAnchor="middle"
                    transform={`rotate(-90 16 ${pad.top + innerH / 2})`}
                    className="fill-[#0F172A] text-[11px] font-medium"
                  >
                    Accuracy ({rawPoints[0]?.metricLabel ?? "pass^4"})
                  </text>

                  {/* Pareto Frontier Line */}
                  {frontier.length >= 2 && (
                    <polyline
                      fill="none"
                      stroke="#2563EB"
                      strokeWidth={2}
                      strokeDasharray="4 3"
                      points={frontier
                        .map((p) => `${toSvgX(p.xVal)},${toSvgY(p.accuracy)}`)
                        .join(" ")}
                    />
                  )}

                  {/* Data Points */}
                  {rawPoints.map((pt) => {
                    const cx = toSvgX(pt.xVal);
                    const cy = toSvgY(pt.accuracy);
                    const active = activePoint?.id === pt.id;
                    return (
                      <g
                        key={pt.id}
                        className="cursor-pointer"
                        onMouseEnter={() => setHoveredId(pt.id)}
                        onClick={() => setHoveredId(pt.id)}
                      >
                        <circle
                          cx={cx}
                          cy={cy}
                          r={active ? 8 : 6}
                          fill={pt.paretoOptimal ? "#2563EB" : "#FFFFFF"}
                          stroke={pt.paretoOptimal ? "#1D4ED8" : "#64748B"}
                          strokeWidth={2}
                        />
                        <text
                          x={cx}
                          y={cy - 11}
                          textAnchor="middle"
                          className="fill-[#0F172A] font-mono text-[10px] font-semibold"
                        >
                          {pt.label}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>
            </div>

            <div className="space-y-3 lg:col-span-4">
              {activePoint && (
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[#0F172A]">
                      {activePoint.label}
                    </span>
                    {activePoint.paretoOptimal && (
                      <span className="lab-chip border-blue-200 bg-blue-50 text-blue-700">
                        Pareto Optimal
                      </span>
                    )}
                  </div>
                  <dl className="mt-3 space-y-2">
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Metric</dt>
                      <dd className="font-mono font-semibold text-[#0F172A]">
                        {activePoint.metricLabel}: {fmt(activePoint.accuracy)}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">95% Bootstrap CI</dt>
                      <dd className="font-mono text-[#0F172A]">
                        {activePoint.ciLow !== null && activePoint.ciHigh !== null
                          ? `[${fmt(activePoint.ciLow)}, ${fmt(activePoint.ciHigh)}]`
                          : "—"}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Model Size</dt>
                      <dd className="font-mono text-[#0F172A]">
                        {activePoint.sizeB !== null ? `${activePoint.sizeB}B` : "—"}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Median Latency</dt>
                      <dd className="font-mono text-[#0F172A]">
                        {activePoint.latencyMs !== null ? `${activePoint.latencyMs.toFixed(1)} ms` : "—"}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Measured Cells</dt>
                      <dd className="font-mono text-[#0F172A]">{activePoint.nCells}</dd>
                    </div>
                  </dl>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Pre-normalize McNemar Ablation Table */}
      <div className="lab-card">
        <h3 className="text-sm font-semibold text-[#0F172A]">
          Paired McNemar&apos;s Test — <code className="font-mono">--pre-normalize</code> Ablations
        </h3>
        <p className="mt-0.5 text-xs text-slate-600">
          Paired comparison of baseline vs. <code className="font-mono text-[#0F172A]">banglish-normalizer</code> pre-normalized runs.
        </p>

        {ablations.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">
            No paired <code className="font-mono text-[#0F172A]">--pre-normalize</code> ablation pairs exported yet. Run{" "}
            <code className="font-mono text-[#0F172A]">uv run banglatau stats</code> or export paired runs via{" "}
            <code className="font-mono text-[#0F172A]">uv run banglatau export-submission</code>.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Model</th>
                  <th className="px-4 py-2.5 text-right">Paired Tasks</th>
                  <th className="px-4 py-2.5 text-right">Baseline</th>
                  <th className="px-4 py-2.5 text-right">Pre-Normalized</th>
                  <th className="px-4 py-2.5 text-right">Δ (95% CI)</th>
                  <th className="px-4 py-2.5 text-right">McNemar p</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {ablations.map(([modelName, rep]) => (
                  <tr key={modelName} className="bg-white">
                    <td className="px-4 py-3 font-mono font-semibold text-[#0F172A]">
                      {modelName.replace("ollama_chat/", "")}
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {rep.n_paired}
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {fmt(rep.baseline_pass_rate)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono font-semibold text-[#0F172A] tabular-nums">
                      {fmt(rep.treatment_pass_rate)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {rep.bootstrap_diff_ci.delta >= 0 ? "+" : ""}
                      {fmt(rep.bootstrap_diff_ci.delta)} [{fmt(rep.bootstrap_diff_ci.ci_low)},{" "}
                      {fmt(rep.bootstrap_diff_ci.ci_high)}]
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      <span
                        className={`lab-chip ${
                          rep.mcnemar.significant_05
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                            : "border-[#E2E8F0] bg-[#F8FAFC] text-slate-600"
                        }`}
                      >
                        p={rep.mcnemar.p_value.toFixed(4)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
