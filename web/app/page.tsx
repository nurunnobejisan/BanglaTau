import Arena from "@/components/Arena";
import { loadWebData } from "@/lib/data";

export const dynamic = "force-static";

export default async function Home() {
  let data = null;
  let error: string | null = null;
  try {
    data = await loadWebData(process.env.NEXT_PUBLIC_BASE_PATH ?? "");
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-8">
      <header className="mb-10">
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
        )}
      </header>

      {error ? (
        <div className="card border-red-500/40 text-sm text-red-300">
          Could not load <code>data/banglatau-data.json</code> ({error}). Run{" "}
          <code className="text-red-200">uv run banglatau export-web</code> in
          the repo root, then rebuild.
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
