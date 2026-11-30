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

  if (error || !data) {
    return (
      <main className="mx-auto flex min-h-screen max-w-3xl items-center justify-center p-6">
        <div className="lab-card w-full border-red-200 bg-red-50/60">
          <div className="text-xs font-semibold uppercase tracking-wider text-red-600">
            Data Load Error
          </div>
          <h1 className="mt-1 text-lg font-semibold text-[#09090B]">
            Could not load <code>public/data/banglatau-data.json</code>
          </h1>
          <p className="mt-2 text-sm text-[#475569]">
            {error ?? "Unknown error"}. Run{" "}
            <code className="rounded bg-white px-1.5 py-0.5 font-mono text-xs text-[#09090B] ring-1 ring-[#E2E8F0]">
              uv run banglatau export-web --out web/public/data/banglatau-data.json
            </code>{" "}
            in the repository root, then refresh.
          </p>
        </div>
      </main>
    );
  }

  return <Arena data={data} />;
}
