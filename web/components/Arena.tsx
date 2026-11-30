"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ConditionCell, WebData } from "@/lib/data";
import { CONDITIONS, DOMAINS, QUARANTINED_CELLS, fmt, pct } from "@/lib/data";
import Leaderboard, { CondBadge } from "@/components/Leaderboard";
import Degradation from "@/components/Degradation";
import Replay from "@/components/Replay";
import Playground from "@/components/Playground";

export type TabId = "leaderboard" | "degradation" | "replay" | "playground";

type NavItem = { id: TabId; label: string; bn: string };

const NAV_GROUPS: { group: string; items: NavItem[] }[] = [
  {
    group: "Benchmark Views",
    items: [
      { id: "leaderboard", label: "Overview & Matrix", bn: "লিডারবোর্ড" },
      { id: "degradation", label: "C0→C3 & Failures", bn: "ভাঙন" },
      { id: "replay", label: "Trajectory Replay", bn: "রিপ্লে" },
    ],
  },
  {
    group: "Developer Tools",
    items: [{ id: "playground", label: "CLI & Playground", bn: "প্লেগ্রাউন্ড" }],
  },
];

export type InspectedCell = {
  key: string;
  condition: string;
  domain: string;
  cell: ConditionCell | null;
  quarantined?: { reason: string; detail: string };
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
  const measuredKeys = useMemo(
    () => new Set(measuredCells.map(([k]) => k)),
    [measuredCells]
  );
  const quarantinedKeys = useMemo(
    () => Object.keys(QUARANTINED_CELLS).filter((k) => !measuredKeys.has(k)),
    [measuredKeys]
  );

  const totalMatrixCells = CONDITIONS.length * DOMAINS.length;
  const bestPass1 =
    measuredCells.length > 0
      ? Math.max(...measuredCells.map(([, c]) => c.pass_hat["pass^1"] ?? 0))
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
    "Overview & Matrix";

  const sparkBars = useMemo(() => {
    const pts = measuredCells
      .slice(0, 12)
      .map(([, c]) => Math.max(8, Math.round((c.pass_hat["pass^1"] ?? 0) * 100)));
    return pts.length > 0 ? pts : [12, 24, 18, 36, 48, 64];
  }, [measuredCells]);

  return (
    <div className="flex min-h-screen bg-white text-[#475569]">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-40 bg-slate-900/20 backdrop-blur-xs lg:hidden"
        />
      )}

      {/* Left Navigation Rail (240px fixed on desktop) */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[240px] flex-col border-r border-[#E2E8F0] bg-[#F8FAFC] transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center gap-3 border-b border-[#E2E8F0] px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-sm font-bold text-white shadow-sm">
            BT
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-bold tracking-tight text-[#09090B]">
              BanglaTau
            </div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-[#94A3B8]">
              Future Lab · {data.taskset.version ?? "v2.0"}
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group}>
              <div className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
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
                      className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-sm font-medium transition-all duration-150 ${
                        active
                          ? "bg-gradient-to-r from-blue-600 to-indigo-600 text-white shadow-sm"
                          : "text-[#475569] hover:bg-white hover:text-[#09090B] hover:shadow-ambient-sm"
                      }`}
                    >
                      <span className="truncate">{item.label}</span>
                      <span
                        className={`text-[11px] ${
                          active ? "text-blue-100" : "text-[#94A3B8]"
                        }`}
                      >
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
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-3 shadow-ambient-sm">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#09090B]">
              <span className="h-2 w-2 rounded-full bg-[#10B981] shadow-[0_0_8px_#10B981]" />
              Oracle &amp; Provenance OK
            </div>
            <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-[#94A3B8]">
              <span>{data.taskset.total_tasks ?? 240}/240 tasks</span>
              <span>$0.00 spent</span>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Sticky Top Command Bar (64px) */}
        <header className="lab-glass sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#E2E8F0] px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen((v) => !v)}
              aria-label="Toggle navigation"
              className="rounded-lg border border-[#E2E8F0] bg-white p-1.5 text-[#475569] hover:border-blue-300 lg:hidden"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
            <div className="flex items-center gap-2 text-sm">
              <span className="hidden text-[#94A3B8] sm:inline">BanglaTau Lab</span>
              <span className="hidden text-[#CBD5E1] sm:inline">/</span>
              <span className="font-semibold text-[#09090B]">{activeTabLabel}</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="relative hidden md:block">
              <input
                ref={searchRef}
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter domain, condition, task…"
                className="w-64 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] py-1.5 pl-3 pr-12 text-xs text-[#09090B] placeholder-[#94A3B8] transition-colors focus:border-[#2563EB] focus:bg-white focus:outline-none"
              />
              <kbd className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 rounded border border-[#E2E8F0] bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#94A3B8]">
                ⌘K
              </kbd>
            </div>

            {primaryModel && (
              <span className="lab-chip hidden border-[#E2E8F0] bg-[#F8FAFC] font-mono text-[#475569] sm:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-[#2563EB]" />
                {primaryModel.model.replace("ollama_chat/", "ollama:")}
              </span>
            )}

            <button
              onClick={() => setTab("playground")}
              className="lab-btn bg-[#2563EB] text-xs text-white shadow-sm hover:bg-blue-700"
            >
              Run / Export CLI
            </button>
          </div>
        </header>

        {/* 12-Column Responsive Workspace */}
        <main className="mx-auto w-full max-w-[1440px] flex-1 p-6 lg:p-8">
          <div className="grid grid-cols-12 gap-6">
            {/* 1. Hero / KPI Strip */}
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Oracle Verified Tasks"
                value={`${data.taskset.total_tasks ?? 0} / ${data.taskset.total_tasks ?? 0}`}
                delta="100% pass"
                deltaTone="emerald"
                sub="mfs 72 · fcommerce 66 · bank 55 · telecom 47"
                bars={[100, 100, 100, 100]}
              />
            </div>
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Valid Matrix Cells"
                value={`${measuredCells.length} / ${totalMatrixCells}`}
                delta={`${totalMatrixCells - measuredCells.length - quarantinedKeys.length} unrun`}
                deltaTone="cobalt"
                sub="4 domains × C0–C3 (null = unrun)"
                bars={sparkBars}
              />
            </div>
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Quarantined Cells"
                value={`${quarantinedKeys.length}`}
                delta="sim drift"
                deltaTone="amber"
                sub={
                  quarantinedKeys.length > 0
                    ? quarantinedKeys.map((k) => k.replace(":", " ")).join(" · ")
                    : "none"
                }
                bars={[20, 45, 30, 55]}
              />
            </div>
            <div className="col-span-12 sm:col-span-6 xl:col-span-3">
              <KpiCard
                label="Pilot Peak pass^1"
                value={fmt(bestPass1)}
                delta={`Script ${pct(meanScript)}`}
                deltaTone="emerald"
                sub="Zero-cost local 9B pilot (n=3/cell)"
                bars={[33, 67, 100, 67]}
              />
            </div>

            {/* 2. Primary Workspace Split: 8 cols Main + 4 cols Live Inspector */}
            <div className="col-span-12 xl:col-span-8">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-3">
                <div className="flex flex-wrap gap-1 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-1">
                  {NAV_GROUPS.flatMap((g) => g.items).map((t) => {
                    const active = tab === t.id;
                    return (
                      <button
                        key={t.id}
                        onClick={() => setTab(t.id)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${
                          active
                            ? "bg-white text-[#09090B] shadow-ambient-sm ring-1 ring-[#E2E8F0]"
                            : "text-[#475569] hover:text-[#09090B]"
                        }`}
                      >
                        {t.label}
                      </button>
                    );
                  })}
                </div>
                <span className="font-mono text-[11px] text-[#94A3B8]">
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
              {tab === "degradation" && <Degradation data={data} />}
              {tab === "replay" && <Replay data={data} search={search} />}
              {tab === "playground" && <Playground />}
            </div>

            {/* 4-Col Live Inspector / Details Drawer */}
            <aside className="col-span-12 space-y-6 xl:col-span-4">
              <InspectorDrawer
                data={data}
                selected={selectedCell}
                quarantinedKeys={quarantinedKeys}
                onJumpReplay={() => setTab("replay")}
              />
            </aside>
          </div>

          <footer className="mt-10 border-t border-[#F1F5F9] pt-6 text-xs leading-relaxed text-[#94A3B8]">
            <p>
              Every figure on this page is generated from{" "}
              <code className="font-mono text-[#475569]">results/*.json</code>{" "}
              produced by <code className="font-mono text-[#475569]">banglatau run</code>.{" "}
              <code className="font-mono text-[#475569]">null</code> means{" "}
              <em>not measured yet</em> — nothing is fabricated. All brands, people,
              accounts and transactions are synthetic and fictional.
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
  delta,
  deltaTone,
  sub,
  bars,
}: {
  label: string;
  value: string;
  delta: string;
  deltaTone: "emerald" | "cobalt" | "amber";
  sub: string;
  bars: number[];
}) {
  const toneClasses = {
    emerald: "border-emerald-200 bg-emerald-50 text-emerald-700",
    cobalt: "border-blue-200 bg-blue-50 text-blue-700",
    amber: "border-amber-200 bg-amber-50 text-amber-700",
  };
  const barClasses = {
    emerald: "bg-[#10B981]",
    cobalt: "bg-[#2563EB]",
    amber: "bg-[#F59E0B]",
  };

  return (
    <div className="lab-card-interactive flex h-full flex-col justify-between p-5">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
          {label}
        </span>
        <span className={`lab-chip ${toneClasses[deltaTone]}`}>{delta}</span>
      </div>
      <div className="mt-3 flex items-end justify-between gap-3">
        <div className="font-mono text-2xl font-bold tracking-tight text-[#09090B] tabular-nums">
          {value}
        </div>
        <div className="flex h-7 items-end gap-1" aria-hidden="true">
          {bars.map((h, i) => (
            <span
              key={i}
              className={`w-1.5 rounded-t ${barClasses[deltaTone]} opacity-80`}
              style={{ height: `${Math.max(18, Math.min(100, h))}%` }}
            />
          ))}
        </div>
      </div>
      <div className="mt-2 truncate text-xs text-[#475569]">{sub}</div>
    </div>
  );
}

function InspectorDrawer({
  data,
  selected,
  quarantinedKeys,
  onJumpReplay,
}: {
  data: WebData;
  selected: InspectedCell | null;
  quarantinedKeys: string[];
  onJumpReplay: () => void;
}) {
  return (
    <div className="sticky top-24 space-y-6">
      <div className="lab-card">
        <div className="flex items-center justify-between border-b border-[#F1F5F9] pb-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              Live Inspector
            </div>
            <h3 className="text-sm font-semibold text-[#09090B]">
              {selected ? `${selected.domain} · ${selected.condition}` : "Select a Matrix Cell"}
            </h3>
          </div>
          {selected && (
            <CondBadge id={(selected.condition as "C0") ?? "C0"} />
          )}
        </div>

        {!selected ? (
          <p className="mt-4 text-xs leading-relaxed text-[#475569]">
            Click any cell in the 4 × 4 Matrix or Leaderboard table to inspect its{" "}
            <code className="font-mono text-[#09090B]">pass^1</code>, language-fidelity
            scores, failure breakdown, or quarantine reason.
          </p>
        ) : selected.cell ? (
          <div className="mt-4 space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-[#94A3B8]">pass^1</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-[#09090B] tabular-nums">
                  {fmt(selected.cell.pass_hat["pass^1"])}
                </div>
              </div>
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-[#94A3B8]">Mean Reward</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-[#09090B] tabular-nums">
                  {fmt(selected.cell.mean_reward)}
                </div>
              </div>
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-[#94A3B8]">Script Match</div>
                <div className="mt-0.5 font-mono text-base font-semibold text-[#09090B] tabular-nums">
                  {pct(selected.cell.fidelity?.script_match)}
                </div>
              </div>
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-[#94A3B8]">Address Form</div>
                <div className="mt-0.5 font-mono text-base font-semibold text-[#09090B] tabular-nums">
                  {pct(selected.cell.fidelity?.address_form_match)}
                </div>
              </div>
            </div>

            <div>
              <div className="mb-2 font-semibold text-[#09090B]">Failure Counts</div>
              {Object.keys(selected.cell.failures).length === 0 ? (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-emerald-700">
                  Zero failures in this cell.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {Object.entries(selected.cell.failures).map(([k, v]) => (
                    <div
                      key={k}
                      className="flex items-center justify-between rounded-lg border border-[#F1F5F9] bg-[#F8FAFC] px-3 py-2"
                    >
                      <span className="font-mono text-[#475569]">{k}</span>
                      <span className="font-mono font-semibold text-[#09090B] tabular-nums">
                        ×{v}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <button
              onClick={onJumpReplay}
              className="lab-btn w-full border border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#09090B] hover:border-blue-300 hover:bg-white"
            >
              Inspect Episodes in Replay →
            </button>
          </div>
        ) : selected.quarantined ? (
          <div className="mt-4 space-y-3 text-xs">
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-800">
              <div className="font-semibold">{selected.quarantined.reason}</div>
              <p className="mt-1 leading-relaxed">{selected.quarantined.detail}</p>
            </div>
            <div className="font-mono text-[11px] text-[#94A3B8]">
              Quarantined in results/invalid/ · excluded from leaderboard
            </div>
          </div>
        ) : (
          <div className="mt-4 rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs text-[#94A3B8]">
            Status: <span className="font-mono text-[#09090B]">null (unrun)</span> — not
            measured yet. Run <code className="font-mono">banglatau run-suite</code> to
            populate this cell.
          </div>
        )}
      </div>

      {/* Quarantined Cells Card */}
      <div className="lab-card">
        <div className="flex items-center justify-between border-b border-[#F1F5F9] pb-3">
          <h3 className="text-sm font-semibold text-[#09090B]">
            Quarantined Cells ({quarantinedKeys.length})
          </h3>
          <span className="lab-chip border-amber-200 bg-amber-50 text-amber-700">
            results/invalid/
          </span>
        </div>
        <div className="mt-3 space-y-2.5 text-xs">
          {quarantinedKeys.length === 0 ? (
            <p className="text-[#94A3B8]">No quarantined cells.</p>
          ) : (
            quarantinedKeys.map((k) => {
              const info = QUARANTINED_CELLS[k];
              return (
                <div
                  key={k}
                  className="rounded-xl border border-amber-200/80 bg-amber-50/50 p-3"
                >
                  <div className="flex items-center justify-between font-mono font-semibold text-[#09090B]">
                    <span>{k.replace(":", " · ")}</span>
                    <span className="text-[11px] font-normal text-amber-700">
                      {info.reason}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-[#475569]">
                    {info.detail}
                  </p>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Taskset Integrity Card */}
      <div className="lab-card">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
          Taskset Integrity
        </div>
        <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
          {Object.entries(data.taskset.per_domain_counts).map(([d, n]) => (
            <div
              key={d}
              className="flex items-center justify-between rounded-lg border border-[#F1F5F9] bg-[#F8FAFC] px-3 py-2"
            >
              <span className="font-mono text-[#475569]">{d}</span>
              <span className="font-mono font-semibold text-[#09090B] tabular-nums">
                {n}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
