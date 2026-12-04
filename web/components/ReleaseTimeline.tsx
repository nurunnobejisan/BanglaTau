"use client";

import type { C11Summary, Contamination, Release } from "@/lib/data";

export default function ReleaseTimeline({
  releases,
  contamination,
  c11,
}: {
  releases?: Release[];
  contamination?: Contamination;
  c11?: C11Summary;
}) {
  const rel = releases ?? [
    { version: "v2.1", date: "2026-10-27", title: "BanglaTau-Reality" },
    { version: "v3.0", date: "2026-12-03", title: "Cross-domain + C6-C8" },
    { version: "v4.0", date: "2026-12-04", title: "BanglaTau-Live" },
    { version: "v4.5", date: "2026-12-04", title: "Persist + anti-contamination" },
    { version: "v5.0", date: "2026-12-04", title: "C11 + init-domain + paper + Spaces" },
  ];
  return (
    <div className="mb-6 space-y-3">
      <div className="flex flex-wrap gap-2">
        {rel.map((r) => (
          <span
            key={r.version}
            className="rounded-full border border-[#E2E8F0] bg-white px-3 py-1 font-mono text-[11px] text-slate-600"
            title={r.title}
          >
            <b className="text-[#0F172A]">{r.version}</b> · {r.title}
          </span>
        ))}
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-[#E2E8F0] bg-white p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            C11 · Multi-Session
          </div>
          <div className="mt-1 text-sm text-[#0F172A]">
            {c11?.n_tasks ?? 0} tasks · advance_clock · ticket recall · SLA escalation · persona consistency
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-500">
            {(c11?.underlying_domains ?? ["mfs", "fcommerce", "bank", "telecom", "gov"]).join(" · ")}
          </div>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-white p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Anti-Contamination (static vs perturbed)
          </div>
          <div className="mt-1 text-sm text-[#0F172A]">
            Δ contamination: {contamination?.contamination_delta ?? "n/a"} ·
            static {contamination?.static_oracle_pass ?? "n/a"} ·
            perturbed {contamination?.perturbed_oracle_pass ?? "n/a"}
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-500">
            canary {contamination?.canary_change_rate ?? "n/a"} · isomorphic {contamination?.oracle_isomorphic_rate ?? "n/a"} · $0
          </div>
        </div>
      </div>
    </div>
  );
}
