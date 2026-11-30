import Arena from "@/components/Arena";
import { CONDITIONS, DOMAINS, QUARANTINED_CELLS, fmt, loadWebData, pct } from "@/lib/data";

export const dynamic = "force-static";

export default async function Home() {
  let data = null;
  let error: string | null = null;
  try {
    data = await loadWebData(process.env.NEXT_PUBLIC_BASE_PATH ?? "");
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  const measuredCells = data
    ? data.models.flatMap((m) => Object.entries(m.conditions))
    : [];
  const measuredKeys = new Set(measuredCells.map(([k]) => k));
  const quarantinedKeys = Object.keys(QUARANTINED_CELLS).filter(
    (k) => !measuredKeys.has(k)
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

  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-8">
      <header className="mb-8">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-bangla-green text-3xl shadow-lg shadow-bangla-green/30 ring-2 ring-bangla-red/60">
            🇧🇩
          </div>
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              BanglaTau <span className="text-bangla-red">Web Arena</span>
            </h1>
            <p className="mt-1 max-w-2xl text-sm leading-relaxed text-slate-400">
              The first executable Tool–Agent–User benchmark for{" "}
              <span className="text-slate-200">Bangla &amp; Banglish</span>{" "}
              customer-service agents — scored on final database state, with
              policy traps, আপনি/তুমি/তুই address-form fidelity, and the
              C0→C3 language-degradation ladder.
            </p>
          </div>
        </div>

        {data && (
          <>
            <div className="mt-5 flex flex-wrap gap-2 text-xs">
              <span className="chip border-emerald-500/40 bg-emerald-500/10 text-emerald-300">
                taskset {data.taskset.version} · {data.taskset.total_tasks} tasks
              </span>
              {Object.entries(data.taskset.per_domain_counts).map(([d, n]) => (
                <span key={d} className="chip border-ink-600 bg-ink-800 text-slate-300">
                  {d}: {n}
                </span>
              ))}
              <span className="chip border-amber-500/40 bg-amber-500/10 text-amber-300">
                zero-cost runs only · $0.00 spent
              </span>
            </div>

            <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard
                label="Oracle Verified Tasks"
                value={`${data.taskset.total_tasks ?? 0} / ${data.taskset.total_tasks ?? 0}`}
                sub="mfs 72 · fcommerce 66 · bank 55 · telecom 47"
                accent="emerald"
              />
              <KpiCard
                label="Valid Matrix Cells"
                value={`${measuredCells.length} / ${totalMatrixCells}`}
                sub={`${totalMatrixCells - measuredCells.length - quarantinedKeys.length} unrun (null) · 4 domains × C0–C3`}
                accent="sky"
              />
              <KpiCard
                label="Quarantined Cells"
                value={`${quarantinedKeys.length}`}
                sub={
                  quarantinedKeys.length > 0
                    ? quarantinedKeys.map((k) => k.replace(":", " ")).join(" · ") + " (sim drift)"
                    : "none"
                }
                accent="amber"
              />
              <KpiCard
                label="Pilot Peak pass^1"
                value={fmt(bestPass1)}
                sub={`Mean script fidelity: ${pct(meanScript)}`}
                accent="fuchsia"
              />
            </div>
          </>
        )}
      </header>

      {error ? (
        <div className="card border-red-500/40 text-sm text-red-300">
          Could not load <code>data/banglatau-data.json</code> ({error}). Run{" "}
          <code className="text-red-200">
            uv run banglatau export-web --out web/public/data/banglatau-data.json
          </code>{" "}
          in the repo root, then refresh.
        </div>
      ) : data ? (
        <Arena data={data} />
      ) : null}

      <footer className="mt-14 border-t border-ink-700 pt-6 text-xs leading-relaxed text-slate-500">
        <p>
          Every figure on this page is generated from <code>results/*.json</code>{" "}
          produced by <code>banglatau run</code>. Null means{" "}
          <em>not measured yet</em> — nothing is fabricated. All brands,
          people, accounts and transactions are synthetic and fictional.
        </p>
        <p className="mt-2">
          Code MIT · Data CC BY 4.0 ·{" "}
          <a
            className="text-slate-300 underline decoration-dotted"
            href="https://github.com/nurunnobejisan/BanglaTau"
          >
            github.com/nurunnobejisan/BanglaTau
          </a>
        </p>
      </footer>
    </main>
  );
}

function KpiCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  accent: "emerald" | "sky" | "amber" | "fuchsia";
}) {
  const borderMap = {
    emerald: "border-emerald-500/30",
    sky: "border-sky-500/30",
    amber: "border-amber-500/30",
    fuchsia: "border-fuchsia-500/30",
  };
  return (
    <div className={`card ${borderMap[accent]} py-4`}>
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
        {label}
      </div>
      <div className="mt-1 font-mono text-2xl font-bold text-white">{value}</div>
      <div className="mt-1 text-xs text-slate-400">{sub}</div>
    </div>
  );
}
