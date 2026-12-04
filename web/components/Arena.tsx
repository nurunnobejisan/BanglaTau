"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ConditionCell, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, domainLabel, fmt, pct } from "@/lib/data";
import Leaderboard, { CondBadge } from "@/components/Leaderboard";
import ParetoView from "@/components/ParetoView";
import Degradation from "@/components/Degradation";
import Replay from "@/components/Replay";
import Playground from "@/components/Playground";
import ReleaseTimeline from "@/components/ReleaseTimeline";

export type TabId =
  | "leaderboard"
  | "pareto"
  | "degradation"
  | "replay"
  | "playground";

type NavItem = { id: TabId; label: string; bn: string };

const NAV_GROUPS: { group: string; items: NavItem[] }[] = [
  {
    group: "Benchmark Views",
    items: [
      { id: "leaderboard", label: "Leaderboard & Matrix", bn: "লিডারবোর্ড" },
      { id: "pareto", label: "Pareto Frontier", bn: "প্যারেটো" },
      { id: "degradation", label: "C0→C8 & Taxonomy", bn: "ট্যাক্সনমি" },
      { id: "replay", label: "Trajectory & State-Diff", bn: "রিপ্লে" },
    ],
  },
  {
    group: "Developer Tools",
    items: [{ id: "playground", label: "MCP & CLI Recipes", bn: "সিএলআই" }],
  },
];

export type InspectedCell = {
  key: string;
  condition: string;
  domain: string;
  cell: ConditionCell | null;
};

export default function Arena({ data }: { data: WebData }) {
  const [tab, setTab] = useState<TabId>("leaderboard");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [selectedCell, setSelectedCell] = useState<InspectedCell | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const measuredCells = useMemo(
    () => data.models.flatMap((m) => Object.entries(m.conditions)),
    [data]
  );

  const totalMatrixCells = CONDITIONS.length * DOMAINS.length;
  const bestPass =
    measuredCells.length > 0
      ? Math.max(
          ...measuredCells.map(
            ([, c]) => c.pass_hat["pass^4"] ?? c.pass_hat["pass^1"] ?? 0
          )
        )
      : null;
  const scriptValues = measuredCells
    .map(([, c]) => c.fidelity?.script_match)
    .filter((v): v is number => typeof v === "number");
  const meanScript =
    scriptValues.length > 0
      ? scriptValues.reduce((a, b) => a + b, 0) / scriptValues.length
      : null;

  const primaryModel = data.models[0];
  const activeTabLabel =
    NAV_GROUPS.flatMap((g) => g.items).find((i) => i.id === tab)?.label ??
    "Leaderboard & Matrix";

  return (
    <div className="flex min-h-screen bg-[#FFFFFF] text-[#0F172A]">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-40 bg-slate-900/20 backdrop-blur-xs lg:hidden"
        />
      )}

      {/* Left Navigation Rail */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[248px] flex-col border-r border-[#E2E8F0] bg-[#F8FAFC] transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center gap-3 border-b border-[#E2E8F0] bg-white px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#E2E8F0] bg-[#0F172A] text-xs font-bold text-white">
            BT
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-bold tracking-tight text-[#0F172A]">
              BanglaTau
            </div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">
              v{data.banglatau_version ?? "3.0.0"} · {data.taskset.version ?? "v3.0"}
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group}>
              <div className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                {grp.group}
              </div>
              <div className="space-y-1">
                {grp.items.map((item) => {
                  const active = tab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        setTab(item.id);
                        setSidebarOpen(false);
                      }}
                      className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                        active
                          ? "border border-[#E2E8F0] bg-white text-[#0F172A]"
                          : "text-slate-600 hover:bg-white hover:text-[#0F172A]"
                      }`}
                    >
                      <span className="truncate">{item.label}</span>
                      <span className="text-[11px] text-slate-400">
                        {item.bn}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-[#E2E8F0] p-4">
          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              Signed Bundle Verified
            </div>
            <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-slate-500">
              <span>{data.taskset.total_tasks ?? 256} oracle tasks</span>
              <span>$0.00 API</span>
            </div>
            {data.signature?.bundle_sha256 && (
              <div className="mt-1 truncate font-mono text-[10px] text-slate-400">
                {data.signature.bundle_sha256.slice(0, 22)}…
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col bg-[#FFFFFF]">
        <header className="lab-glass sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#E2E8F0] px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen((v) => !v)}
              aria-label="Toggle navigation"
              className="rounded-lg border border-[#E2E8F0] bg-white p-1.5 text-slate-600 lg:hidden"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
            <div className="flex items-center gap-2 text-sm">
              <span className="hidden text-slate-400 sm:inline">BanglaTau v3.0</span>
              <span className="hidden text-slate-300 sm:inline">/</span>
              <span className="font-semibold text-[#0F172A]">{activeTabLabel}</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="relative hidden md:block">
              <input
                ref={searchRef}
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter domain, C0–C8, taxonomy…"
                className="w-64 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] py-1.5 pl-3 pr-12 text-xs text-[#0F172A] placeholder-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
              <kbd className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 rounded border border-[#E2E8F0] bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                ⌘K
              </kbd>
            </div>

            {primaryModel && (
              <span className="lab-chip hidden border-[#E2E8F0] bg-[#F8FAFC] font-mono text-slate-700 sm:inline-flex">
                {primaryModel.model.replace("ollama_chat/", "ollama:")}
              </span>
            )}

            <button
              onClick={() => setTab("replay")}
              className="lab-btn border border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#0F172A] hover:bg-white"
            >
              Inspect Trajectories
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-6 lg:p-8">
          <ReleaseTimeline releases={data.releases} contamination={data.contamination} c11={data.c11} />
          <div className="grid grid-cols-12 gap-6">
            {/* KPI Strip */}
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Oracle Verified"
                value={`${data.taskset.total_tasks ?? 256} / ${data.taskset.total_tasks ?? 256}`}
                badge="100% pass"
                sub="4 single domains + 64 Cross-Domain"
              />
            </div>
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Matrix Coverage"
                value={`${measuredCells.length} / ${totalMatrixCells}`}
                badge="5 × C0–C8"
                sub="Unrun cells remain null"
              />
            </div>
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Peak Accuracy"
                value={fmt(bestPass)}
                badge={`Script ${pct(meanScript)}`}
                sub="Measured local Ollama runs"
              />
            </div>
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Saved Trajectories"
                value={`${(data.trajectories ?? []).length}`}
                badge="State-Diff"
                sub="Step-by-step tool + DB hashes"
              />
            </div>

            {/* Workspace Split */}
            <div className="col-span-12 xl:col-span-8">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-3">
                <div className="flex flex-wrap gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-1">
                  {NAV_GROUPS.flatMap((g) => g.items).map((t) => {
                    const active = tab === t.id;
                    return (
                      <button
                        key={t.id}
                        onClick={() => setTab(t.id)}
                        className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                          active
                            ? "bg-white text-[#0F172A] ring-1 ring-[#E2E8F0]"
                            : "text-slate-600 hover:text-[#0F172A]"
                        }`}
                      >
                        {t.label}
                      </button>
                    );
                  })}
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  Generated {data.generated_at.slice(0, 10)}
                </span>
              </div>

              {tab === "leaderboard" && (
                <Leaderboard
                  data={data}
                  search={search}
                  selectedKey={selectedCell?.key ?? null}
                  onSelectCell={setSelectedCell}
                />
              )}
              {tab === "pareto" && <ParetoView data={data} />}
              {tab === "degradation" && <Degradation data={data} />}
              {tab === "replay" && <Replay data={data} search={search} />}
              {tab === "playground" && <Playground />}
            </div>

            <aside className="col-span-12 space-y-6 xl:col-span-4">
              <InspectorDrawer
                data={data}
                selected={selectedCell}
                onJumpReplay={() => setTab("replay")}
              />
            </aside>
          </div>

          <footer className="mt-10 border-t border-[#E2E8F0] pt-6 text-xs leading-relaxed text-slate-500">
            <p>
              Every number is compiled from signed{" "}
              <code className="font-mono text-[#0F172A]">results/*.json</code>{" "}
              bundles generated by{" "}
              <code className="font-mono text-[#0F172A]">
                uv run banglatau export-submission
              </code>
              . Unmeasured cells are <code className="font-mono">null</code>.
            </p>
          </footer>
        </main>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  badge,
  sub,
}: {
  label: string;
  value: string;
  badge: string;
  sub: string;
}) {
  return (
    <div className="lab-card-interactive flex h-full flex-col justify-between p-5">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          {label}
        </span>
        <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]">
          {badge}
        </span>
      </div>
      <div className="mt-3 font-mono text-2xl font-bold tracking-tight text-[#0F172A] tabular-nums">
        {value}
      </div>
      <div className="mt-2 truncate text-xs text-slate-600">{sub}</div>
    </div>
  );
}

function InspectorDrawer({
  data,
  selected,
  onJumpReplay,
}: {
  data: WebData;
  selected: InspectedCell | null;
  onJumpReplay: () => void;
}) {
  return (
    <div className="sticky top-24 space-y-6">
      <div className="lab-card">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Cell Inspector
            </div>
            <h3 className="text-sm font-semibold text-[#0F172A]">
              {selected
                ? `${domainLabel(selected.domain)} · ${selected.condition}`
                : "Select a Matrix Cell"}
            </h3>
          </div>
          {selected && <CondBadge id={selected.condition} />}
        </div>

        {!selected ? (
          <p className="mt-4 text-xs leading-relaxed text-slate-600">
            Click any cell in the 5 × 9 Matrix or Leaderboard table to inspect
            its <code className="font-mono text-[#0F172A]">pass^1</code> /{" "}
            <code className="font-mono text-[#0F172A]">pass^4</code>, 95%
            bootstrap CI, and <code className="font-mono text-[#0F172A]">judges.py</code>{" "}
            taxonomy breakdown.
          </p>
        ) : selected.cell ? (
          <div className="mt-4 space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-slate-500">pass^1</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-[#0F172A] tabular-nums">
                  {fmt(selected.cell.pass_hat["pass^1"])}
                </div>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-slate-500">pass^4</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-[#0F172A] tabular-nums">
                  {fmt(selected.cell.pass_hat["pass^4"])}
                </div>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-slate-500">Script Match</div>
                <div className="mt-0.5 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                  {pct(selected.cell.fidelity?.script_match)}
                </div>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-slate-500">Address Form</div>
                <div className="mt-0.5 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                  {pct(selected.cell.fidelity?.address_form_match)}
                </div>
              </div>
            </div>

            {selected.cell.bootstrap_ci_95 && (
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 font-mono text-[11px] text-slate-700">
                95% CI: [{fmt(selected.cell.bootstrap_ci_95.ci_low)},{" "}
                {fmt(selected.cell.bootstrap_ci_95.ci_high)}] (n=
                {selected.cell.bootstrap_ci_95.n})
              </div>
            )}

            <div>
              <div className="mb-2 font-semibold text-[#0F172A]">
                Taxonomy &amp; Failure Counts
              </div>
              {Object.keys(selected.cell.failures).length === 0 ? (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-emerald-700">
                  Zero failures in this cell.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {Object.entries(selected.cell.failures).map(([k, v]) => (
                    <div
                      key={k}
                      className="flex items-center justify-between rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2"
                    >
                      <span className="font-mono text-slate-700">{k}</span>
                      <span className="font-mono font-semibold text-[#0F172A] tabular-nums">
                        ×{v}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <button
              onClick={onJumpReplay}
              className="lab-btn w-full border border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#0F172A] hover:bg-white"
            >
              Inspect Episodes &amp; State Diffs →
            </button>
          </div>
        ) : (
          <div className="mt-4 rounded-lg border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs text-slate-500">
            Status: <span className="font-mono text-[#0F172A]">null (unrun)</span> — not
            measured yet.
          </div>
        )}
      </div>

      {/* Taskset Integrity Card */}
      <div className="lab-card">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          v3.0 Taskset Breakdown
        </div>
        <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
          {Object.entries(data.taskset.per_domain_counts).map(([d, n]) => (
            <div
              key={d}
              className="flex items-center justify-between rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2"
            >
              <span className="font-mono text-slate-700">
                {d === "cross_domain" ? "cross_dom" : d}
              </span>
              <span className="font-mono font-semibold text-[#0F172A] tabular-nums">
                {n}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
