"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  MAX_LOG_LINE_LENGTH,
  ROUTINE_STORAGE_KEY,
  ROUTINE_STORAGE_VERSION,
  calculateCurrentStreak,
  countDifficultMinimum,
  countFullRoutine,
  createEmptyDay,
  createEmptyStore,
  formatDateHeading,
  formatSavedTime,
  isDayComplete,
  isDayEmpty,
  isDifficultMinimumComplete,
  isEveningLogComplete,
  isFullRoutineComplete,
  localDateKey,
  parseRoutineStore,
  type DayRecord,
  type RoutineStore,
} from "@/lib/routine";

type StandardKey = "contribution" | "issueOrReview" | "linkedin";
type MinimumKey = "difficultContribution" | "difficultComment";

const STANDARD_ITEMS: {
  key: StandardKey;
  number: string;
  title: string;
  description: string;
}[] = [
  {
    key: "contribution",
    number: "01",
    title: "Ship one small task",
    description:
      "Push a branch, open a PR, and merge it into the default branch.",
  },
  {
    key: "issueOrReview",
    number: "02",
    title: "Write, update, or review",
    description: "One issue written or updated, or one PR reviewed.",
  },
  {
    key: "linkedin",
    number: "03",
    title: "LinkedIn, 15 focused minutes",
    description:
      "Leave thoughtful comments on 3–5 posts in your niche and reply to comments on your own posts.",
  },
];

const MINIMUM_ITEMS: {
  key: MinimumKey;
  number: string;
  title: string;
  description: string;
}[] = [
  {
    key: "difficultContribution",
    number: "01",
    title: "One meaningful contribution",
    description:
      "Any real step that moves work forward: a small task, branch, PR, issue update, or review.",
  },
  {
    key: "difficultComment",
    number: "02",
    title: "One thoughtful comment",
    description:
      "A genuine comment on a post in your niche, or a reply to a comment on your own post.",
  },
];

const EMPTY_DAY = createEmptyDay();

type CheckItemProps = {
  id: string;
  number: string;
  title: string;
  description: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  tone?: "blue" | "green";
};

function CheckItem({
  id,
  number,
  title,
  description,
  checked,
  onChange,
  tone = "blue",
}: CheckItemProps) {
  const activeClasses =
    tone === "green"
      ? "border-emerald-300 bg-emerald-50/60"
      : "border-blue-300 bg-blue-50/50";
  const checkedChip =
    tone === "green"
      ? "border-emerald-200 bg-white text-emerald-700"
      : "border-blue-200 bg-white text-blue-700";

  return (
    <label
      htmlFor={id}
      className={`group flex cursor-pointer gap-4 rounded-xl border p-4 transition-colors duration-150 focus-within:ring-2 focus-within:ring-[#2563EB] focus-within:ring-offset-2 motion-reduce:transition-none sm:p-5 ${
        checked
          ? activeClasses
          : "border-[#E2E8F0] bg-white hover:border-blue-300"
      }`}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className={`mt-0.5 h-5 w-5 shrink-0 cursor-pointer rounded border-[#CBD5E1] focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 ${
          tone === "green"
            ? "accent-[#059669] focus-visible:ring-[#059669]"
            : "accent-[#2563EB] focus-visible:ring-[#2563EB]"
        }`}
      />
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <span className="font-mono text-[11px] font-semibold tracking-wider text-[#64748B]">
            {number}
          </span>
          <span className="text-sm font-semibold text-[#09090B]">{title}</span>
          {checked && (
            <span
              className={`lab-chip ${checkedChip}`}
              aria-hidden="true"
            >
              Done
            </span>
          )}
        </span>
        <span className="mt-1 block text-sm leading-6 text-[#475569]">
          {description}
        </span>
      </span>
    </label>
  );
}

function PageFrame({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-white">
      <a
        href="#routine"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-[#09090B] focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to routine
      </a>

      <header className="lab-glass sticky top-0 z-30 border-b border-[#E2E8F0]">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <Link
            href="/"
            className="flex min-w-0 items-center gap-3 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-sm font-bold text-white shadow-sm">
              BT
            </span>
            <span className="min-w-0">
              <span className="block truncate text-sm font-bold tracking-tight text-[#09090B]">
                BanglaTau
              </span>
              <span className="block font-mono text-[10px] uppercase tracking-wider text-[#64748B]">
                Daily practice
              </span>
            </span>
          </Link>

          <div className="flex items-center gap-2">
            <span className="lab-chip hidden border-emerald-200 bg-emerald-50 text-emerald-700 sm:inline-flex">
              <span
                className="h-1.5 w-1.5 rounded-full bg-[#059669]"
                aria-hidden="true"
              />
              Private · local only
            </span>
            <Link
              href="/"
              className="lab-btn border border-[#E2E8F0] bg-white text-xs text-[#475569] hover:border-blue-300 hover:text-[#09090B]"
            >
              Benchmark
              <span aria-hidden="true">↗</span>
            </Link>
          </div>
        </div>
      </header>

      <main
        id="routine"
        className="mx-auto w-full max-w-6xl px-5 pb-12 pt-10 sm:px-8 sm:pt-12"
      >
        {children}
      </main>

      <footer className="border-t border-[#E2E8F0]">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-2 px-5 py-6 text-xs text-[#64748B] sm:flex-row sm:items-center sm:justify-between sm:px-8">
          <p>Local-only routine tracker · No activity is ever generated for you.</p>
          <p className="font-mono">banglatau:daily-routine:v1</p>
        </div>
      </footer>
    </div>
  );
}

export default function RoutineTracker() {
  const [today, setToday] = useState<string | null>(null);
  const [store, setStore] = useState<RoutineStore | null>(null);
  const [storageNotice, setStorageNotice] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [hasInteracted, setHasInteracted] = useState(false);

  useEffect(() => {
    setToday(localDateKey());
    try {
      const raw = window.localStorage.getItem(ROUTINE_STORAGE_KEY);
      const parsed = parseRoutineStore(raw);
      setStore(parsed ?? createEmptyStore());
      if (raw && !parsed) {
        setStorageNotice(
          "Saved routine data could not be read, so a fresh local record was started.",
        );
      }
    } catch {
      setStore(createEmptyStore());
      setStorageNotice(
        "This browser is blocking local storage. The tracker still works in this tab, but changes will not survive a reload.",
      );
    }
  }, []);

  useEffect(() => {
    const syncDate = () => setToday(localDateKey());
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") syncDate();
    };
    const interval = window.setInterval(syncDate, 60_000);

    window.addEventListener("focus", syncDate);
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      window.clearInterval(interval);
      window.removeEventListener("focus", syncDate);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, []);

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key !== ROUTINE_STORAGE_KEY) return;
      setStore(parseRoutineStore(event.newValue) ?? createEmptyStore());
      setSavedAt(null);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  useEffect(() => {
    setSavedAt(null);
  }, [today]);

  useEffect(() => {
    if (!hasInteracted || !store) return;
    try {
      window.localStorage.setItem(ROUTINE_STORAGE_KEY, JSON.stringify(store));
      setSavedAt(new Date());
      setStorageNotice(null);
    } catch {
      setSavedAt(null);
      setStorageNotice(
        "Changes could not be saved to this browser. Keep this tab open or check your browser storage settings.",
      );
    }
  }, [hasInteracted, store]);

  const updateToday = useCallback(
    (updater: (current: DayRecord) => DayRecord) => {
      if (!today) return;
      setStore((previous) => {
        const base = previous ?? createEmptyStore();
        const current = base.days[today] ?? createEmptyDay();
        const next = updater(current);
        const days = { ...base.days };

        if (isDayEmpty(next)) {
          delete days[today];
        } else {
          days[today] = {
            ...next,
            updatedAt: new Date().toISOString(),
          };
        }

        return {
          version: ROUTINE_STORAGE_VERSION,
          days,
        };
      });
      setHasInteracted(true);
    },
    [today],
  );

  const clearAllData = useCallback(() => {
    const confirmed = window.confirm(
      "Delete all local routine data, including every saved evening log, from this browser? This cannot be undone.",
    );
    if (!confirmed) return;

    try {
      window.localStorage.removeItem(ROUTINE_STORAGE_KEY);
      setStorageNotice(null);
    } catch {
      setStorageNotice(
        "The browser blocked local-storage access, so the saved records could not be removed.",
      );
    }

    setStore(createEmptyStore());
    setHasInteracted(false);
    setSavedAt(null);
    setToday(localDateKey());
  }, []);

  if (today === null || store === null) {
    return (
      <PageFrame>
        <div
          className="flex min-h-[50vh] items-center justify-center"
          aria-busy="true"
        >
          <div className="lab-card flex items-center gap-3">
            <span
              className="h-2.5 w-2.5 rounded-full bg-[#2563EB]"
              aria-hidden="true"
            />
            <p className="text-sm text-[#475569]">
              Loading your local routine…
            </p>
          </div>
        </div>
      </PageFrame>
    );
  }

  const day = store.days[today] ?? EMPTY_DAY;
  const fullDone = countFullRoutine(day);
  const fullComplete = isFullRoutineComplete(day);
  const minimumDone = countDifficultMinimum(day);
  const minimumComplete = isDifficultMinimumComplete(day);
  const logComplete = isEveningLogComplete(day);
  const todayComplete = isDayComplete(day);
  const streak = calculateCurrentStreak(store.days, today);
  const activeDone = day.difficultDay ? minimumDone : fullDone;
  const activeTotal = day.difficultDay ? 2 : 4;
  const completedPercent = todayComplete
    ? 100
    : Math.round((activeDone / activeTotal) * 100);

  const progressHeadline = fullComplete
    ? "4 of 4 · full routine"
    : day.difficultDay && minimumComplete
      ? "2 of 2 · difficult-day minimum"
      : day.difficultDay
        ? `${minimumDone} of 2 · minimum mode`
        : `${fullDone} of 4 · full routine`;

  const progressDetail = todayComplete
    ? fullComplete
      ? "All four items are done. Today counts."
      : "One meaningful contribution and one comment are recorded. Today counts."
    : day.difficultDay
      ? `${activeDone} of 2 minimum items complete. One real contribution and one comment is enough today.`
      : !logComplete && fullDone === 3
        ? "Three of four complete. Fill both evening-log lines to finish item 04."
        : `${fullDone} of 4 complete. Today stays open until local midnight.`;

  const progressValueText = todayComplete
    ? fullComplete
      ? "Today complete: the full routine is finished."
      : "Today complete: the difficult-day minimum is recorded."
    : `Today in progress: ${activeDone} of ${activeTotal} required items complete.`;

  const streakMessage = todayComplete
    ? "Today is locked in. Come back tomorrow for the next one."
    : streak > 0
      ? "Today is still open. Finish before local midnight to keep the streak."
      : "Complete today to start a new streak. Missed days are never backfilled.";

  return (
    <PageFrame>
      <section aria-labelledby="page-heading">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.2em] text-[#2563EB]">
              Daily routine · local only
            </p>
            <h1
              id="page-heading"
              className="mt-2 max-w-2xl text-3xl font-bold tracking-tight text-[#09090B] sm:text-4xl"
            >
              Small, real progress.
              <span className="block text-[#2563EB]">Every day.</span>
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-[#475569]">
              A private check-in for the work that compounds: shipping, writing,
              showing up, and reflecting. No fake activity, no backfill, no
              server.
            </p>
          </div>
          <div className="inline-flex w-fit items-center gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2 font-mono text-xs text-[#475569]">
            <svg
              className="h-4 w-4 text-[#2563EB]"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.8}
                d="M6.75 3v2.25M17.25 3v2.25M3.75 8.25h16.5M5.25 5.25h13.5A1.5 1.5 0 0 1 20.25 6.75v12A1.5 1.5 0 0 1 18.75 20.25H5.25a1.5 1.5 0 0 1-1.5-1.5v-12a1.5 1.5 0 0 1 1.5-1.5Z"
              />
            </svg>
            <span>{formatDateHeading(today)}</span>
          </div>
        </div>
      </section>

      {storageNotice && (
        <div
          className="mt-6 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950"
          role="alert"
        >
          <svg
            className="mt-0.5 h-4 w-4 shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            aria-hidden="true"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={1.8}
              d="M12 9v4m0 4h.01M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z"
            />
          </svg>
          <p>{storageNotice}</p>
        </div>
      )}

      <div className="mt-8 grid gap-4 md:grid-cols-2">
        <section aria-labelledby="progress-heading" className="lab-card">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2
                id="progress-heading"
                className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#64748B]"
              >
                Today’s progress
              </h2>
              <p className="mt-2 text-2xl font-bold tracking-tight text-[#09090B]">
                {progressHeadline}
              </p>
            </div>
            <span
              className={`lab-chip ${
                todayComplete
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : activeDone > 0
                    ? "border-blue-200 bg-blue-50 text-blue-700"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  todayComplete ? "bg-emerald-500" : "bg-blue-500"
                }`}
                aria-hidden="true"
              />
              {todayComplete
                ? "Complete"
                : activeDone > 0
                  ? "In progress"
                  : "Not started"}
            </span>
          </div>

          <p
            className="mt-2 text-sm leading-6 text-[#475569]"
            role="status"
            aria-live="polite"
          >
            {progressDetail}
          </p>

          <div
            className="mt-4 h-2.5 overflow-hidden rounded-full bg-[#E2E8F0]"
            role="progressbar"
            aria-label="Today’s routine progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={completedPercent}
            aria-valuetext={progressValueText}
          >
            <div
              className="h-full rounded-full bg-gradient-to-r from-[#2563EB] to-[#059669] transition-[width] duration-300 motion-reduce:transition-none"
              style={{ width: `${completedPercent}%` }}
            />
          </div>
          <div className="mt-2 flex items-center justify-between gap-3 font-mono text-[11px] text-[#64748B]">
            <span>
              {fullComplete
                ? "Full routine"
                : day.difficultDay
                  ? "Difficult-day minimum"
                  : "Standard day"}
            </span>
            <span>{completedPercent}%</span>
          </div>
        </section>

        <section aria-labelledby="streak-heading" className="lab-card">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2
                id="streak-heading"
                className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#64748B]"
              >
                Current streak
              </h2>
              <p className="mt-2 flex items-baseline gap-2">
                <span className="tabular-nums text-4xl font-bold tracking-tight text-[#09090B]">
                  {streak}
                </span>
                <span className="text-sm font-semibold text-[#475569]">
                  {streak === 1 ? "day" : "days"}
                </span>
              </p>
            </div>
            <span
              className={`flex h-11 w-11 items-center justify-center rounded-2xl ${
                streak > 0
                  ? "bg-amber-50 text-amber-600"
                  : "bg-[#F8FAFC] text-[#64748B]"
              }`}
              aria-hidden="true"
            >
              <svg
                className="h-5 w-5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={1.8}
                  d="M15.36 3.5c.62 3.24-1.19 4.53-2.36 5.64-1.09 1.04-2 2.14-1.48 4.06.75-.4 1.4-1.02 1.8-1.96 2.28 1.95 3.43 4.02 2.66 6.4-.55 1.7-2.1 2.86-3.98 2.86-2.9 0-5.25-2.3-5.25-5.14 0-3.02 2.1-4.77 3.55-6.36C11.89 7.28 13.4 5.58 13 3c1.06.2 1.9.67 2.36 1.5Z"
                />
              </svg>
            </span>
          </div>
          <p
            className="mt-2 text-sm leading-6 text-[#475569]"
            role="status"
            aria-live="polite"
          >
            {streakMessage}
          </p>
          <div className="mt-4 flex items-center gap-2 border-t border-[#F1F5F9] pt-3 text-xs text-[#64748B]">
            <span
              className="h-1.5 w-1.5 rounded-full bg-[#10B981]"
              aria-hidden="true"
            />
            Uses this device’s local date
          </div>
        </section>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <section className="lab-card" aria-labelledby="checklist-heading">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2
                    id="checklist-heading"
                    className="text-lg font-bold tracking-tight text-[#09090B]"
                  >
                    {day.difficultDay
                      ? "Difficult-day minimum"
                      : "The daily standard"}
                  </h2>
                  <span className="lab-chip border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]">
                    {day.difficultDay ? "2 items" : "4 items"}
                  </span>
                </div>
                <p className="mt-1 max-w-xl text-sm leading-6 text-[#475569]">
                  {day.difficultDay
                    ? "One genuine contribution and one thoughtful comment. That is enough for today."
                    : "Real work only. Check each item after you have actually done it."}
                </p>
              </div>

              <label className="flex w-fit cursor-pointer items-center gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 transition-colors hover:border-blue-300 focus-within:ring-2 focus-within:ring-[#2563EB] focus-within:ring-offset-2 motion-reduce:transition-none">
                <input
                  id="difficult-day-toggle"
                  type="checkbox"
                  checked={day.difficultDay}
                  onChange={(event) => {
                    const checked = event.target.checked;
                    updateToday((current) => ({
                      ...current,
                      difficultDay: checked,
                    }));
                  }}
                  className="peer sr-only"
                />
                <span
                  aria-hidden="true"
                  className={`relative h-6 w-11 shrink-0 rounded-full transition-colors duration-150 peer-focus-visible:ring-2 peer-focus-visible:ring-[#2563EB] peer-focus-visible:ring-offset-2 motion-reduce:transition-none ${
                    day.difficultDay ? "bg-[#059669]" : "bg-[#CBD5E1]"
                  }`}
                >
                  <span
                    className={`absolute top-1 h-4 w-4 rounded-full bg-white shadow-sm transition-transform duration-150 motion-reduce:transition-none ${
                      day.difficultDay
                        ? "translate-x-[22px]"
                        : "translate-x-1"
                    }`}
                  />
                </span>
                <span>
                  <span className="block text-xs font-semibold text-[#09090B]">
                    Difficult day?
                  </span>
                  <span className="block text-[11px] text-[#64748B]">
                    Use the 2-item minimum
                  </span>
                </span>
              </label>
            </div>

            {day.difficultDay ? (
              <div className="mt-5">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4">
                  <p className="text-sm font-semibold text-emerald-950">
                    The minimum still counts.
                  </p>
                  <p className="mt-1 text-sm leading-6 text-emerald-900">
                    {fullComplete
                      ? "The full routine is already complete, so today is locked in no matter which minimum items you add."
                      : "The full routine is not required today. Record one real contribution and one comment, and the day remains complete."}
                  </p>
                </div>

                <fieldset className="mt-4 space-y-3">
                  <legend className="sr-only">
                    Difficult-day minimum checklist
                  </legend>
                  {MINIMUM_ITEMS.map((item) => (
                    <CheckItem
                      key={item.key}
                      id={`minimum-${item.key}`}
                      number={item.number}
                      title={item.title}
                      description={item.description}
                      checked={day[item.key]}
                      onChange={(checked) =>
                        updateToday((current) => ({
                          ...current,
                          [item.key]: checked,
                        }))
                      }
                      tone="green"
                    />
                  ))}
                </fieldset>

                <p className="mt-3 text-xs text-[#64748B]">
                  The evening log is optional for the minimum, but stays
                  available below.{" "}
                  <a
                    href="#evening-log"
                    className="font-semibold text-[#2563EB] underline-offset-2 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2"
                  >
                    Open the log
                  </a>
                  .
                </p>
              </div>
            ) : (
              <div className="mt-5 space-y-3">
                <fieldset className="space-y-3">
                  <legend className="sr-only">Daily standard checklist</legend>
                  {STANDARD_ITEMS.map((item) => (
                    <CheckItem
                      key={item.key}
                      id={`standard-${item.key}`}
                      number={item.number}
                      title={item.title}
                      description={item.description}
                      checked={day[item.key]}
                      onChange={(checked) =>
                        updateToday((current) => ({
                          ...current,
                          [item.key]: checked,
                        }))
                      }
                    />
                  ))}
                </fieldset>

                <a
                  href="#evening-log"
                  className={`flex gap-4 rounded-xl border p-4 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2 motion-reduce:transition-none sm:p-5 ${
                    logComplete
                      ? "border-emerald-300 bg-emerald-50/60 hover:bg-emerald-50"
                      : "border-[#E2E8F0] bg-white hover:border-blue-300"
                  }`}
                >
                  <span
                    className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border font-mono text-[9px] ${
                      logComplete
                        ? "border-emerald-700 bg-emerald-700 text-white"
                        : "border-[#CBD5E1] bg-white text-[#64748B]"
                    }`}
                    aria-hidden="true"
                  >
                    {logComplete ? "✓" : "04"}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                      <span className="font-mono text-[11px] font-semibold tracking-wider text-[#64748B]">
                        04
                      </span>
                      <span className="text-sm font-semibold text-[#09090B]">
                        Evening log
                      </span>
                      <span
                        className={`lab-chip ${
                          logComplete
                            ? "border-emerald-200 bg-white text-emerald-700"
                            : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
                        }`}
                        aria-hidden="true"
                      >
                        {logComplete ? "Done" : "Open"}
                      </span>
                    </span>
                    <span className="mt-1 block text-sm leading-6 text-[#475569]">
                      Two lines: what you did today and what you plan to do
                      tomorrow.
                    </span>
                  </span>
                  <span
                    className="mt-1 text-[#64748B]"
                    aria-hidden="true"
                  >
                    ↓
                  </span>
                </a>

                <p className="text-xs text-[#64748B]">
                  Item 04 completes automatically when both evening-log lines
                  are filled in.
                </p>
              </div>
            )}
          </section>

          <section
            id="evening-log"
            aria-labelledby="log-heading"
            className="lab-card scroll-mt-24"
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[11px] font-semibold tracking-wider text-[#64748B]">
                    04
                  </span>
                  <h2
                    id="log-heading"
                    className="text-lg font-bold tracking-tight text-[#09090B]"
                  >
                    Evening log
                  </h2>
                  <span
                    className={`lab-chip ${
                      logComplete
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
                    }`}
                  >
                    {logComplete ? "Complete" : "2 lines"}
                  </span>
                </div>
                <p
                  id="log-description"
                  className="mt-1 max-w-xl text-sm leading-6 text-[#475569]"
                >
                  Close the loop with two honest lines. None of this is sent to
                  a server.
                </p>
              </div>
              <span className="lab-chip w-fit border-emerald-200 bg-emerald-50 text-emerald-700">
                <svg
                  className="h-3.5 w-3.5"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={1.8}
                    d="M16.5 10.5V7.5a4.5 4.5 0 0 0-9 0v3M6.75 10.5h10.5A1.5 1.5 0 0 1 18.75 12v7.5a1.5 1.5 0 0 1-1.5 1.5H6.75a1.5 1.5 0 0 1-1.5-1.5V12a1.5 1.5 0 0 1 1.5-1.5Z"
                  />
                </svg>
                Private · local only
              </span>
            </div>

            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="log-did-today"
                  className="block text-xs font-semibold text-[#09090B]"
                >
                  What I did today
                </label>
                <textarea
                  id="log-did-today"
                  value={day.eveningLog.didToday}
                  onChange={(event) => {
                    const value = event.target.value;
                    updateToday((current) => ({
                      ...current,
                      eveningLog: {
                        ...current.eveningLog,
                        didToday: value,
                      },
                    }));
                  }}
                  rows={3}
                  maxLength={MAX_LOG_LINE_LENGTH}
                  placeholder="One honest line…"
                  aria-describedby="log-description"
                  className="mt-2 w-full resize-y rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5 text-sm leading-6 text-[#09090B] placeholder:text-[#64748B] focus:border-[#2563EB] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
                />
                <p className="mt-1 text-right font-mono text-[10px] text-[#64748B]">
                  {day.eveningLog.didToday.length}/{MAX_LOG_LINE_LENGTH}
                </p>
              </div>

              <div>
                <label
                  htmlFor="log-plan-tomorrow"
                  className="block text-xs font-semibold text-[#09090B]"
                >
                  What I plan to do tomorrow
                </label>
                <textarea
                  id="log-plan-tomorrow"
                  value={day.eveningLog.planTomorrow}
                  onChange={(event) => {
                    const value = event.target.value;
                    updateToday((current) => ({
                      ...current,
                      eveningLog: {
                        ...current.eveningLog,
                        planTomorrow: value,
                      },
                    }));
                  }}
                  rows={3}
                  maxLength={MAX_LOG_LINE_LENGTH}
                  placeholder="The next small move…"
                  aria-describedby="log-description"
                  className="mt-2 w-full resize-y rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5 text-sm leading-6 text-[#09090B] placeholder:text-[#64748B] focus:border-[#2563EB] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
                />
                <p className="mt-1 text-right font-mono text-[10px] text-[#64748B]">
                  {day.eveningLog.planTomorrow.length}/{MAX_LOG_LINE_LENGTH}
                </p>
              </div>
            </div>

            <div className="mt-4 flex flex-col gap-2 border-t border-[#F1F5F9] pt-3 sm:flex-row sm:items-center sm:justify-between">
              <p
                className="text-xs leading-5 text-[#475569]"
                role="status"
                aria-live="polite"
              >
                {logComplete
                  ? "Both lines are complete. Item 04 is done."
                  : day.difficultDay
                    ? "Optional on a difficult day, but saved just the same."
                    : "Both lines are needed to complete item 04."}
              </p>
              <p className="flex items-center gap-1.5 text-xs text-[#64748B]">
                <span
                  className="h-1.5 w-1.5 rounded-full bg-[#10B981]"
                  aria-hidden="true"
                />
                {storageNotice
                  ? "Save status: check the notice above"
                  : savedAt
                    ? `Saved locally at ${formatSavedTime(savedAt)}`
                    : "Autosaves on this device only"}
              </p>
            </div>
          </section>
        </div>

        <aside className="space-y-6 lg:sticky lg:top-24 lg:self-start">
          <section className="lab-card" aria-labelledby="rules-heading">
            <h2
              id="rules-heading"
              className="text-lg font-bold tracking-tight text-[#09090B]"
            >
              How it counts
            </h2>
            <ol className="mt-4 space-y-3">
              {[
                {
                  number: "01",
                  title: "Standard day",
                  body: "All four items, including both lines of the evening log.",
                },
                {
                  number: "02",
                  title: "Difficult day",
                  body: "Use the two-item minimum: one meaningful contribution and one comment.",
                },
                {
                  number: "03",
                  title: "Streaks",
                  body: "A missed day resets the streak. No backfill prompts — just start again today.",
                },
                {
                  number: "04",
                  title: "Real only",
                  body: "This app has no GitHub or LinkedIn integration. It records only what you actually did.",
                },
              ].map((rule) => (
                <li key={rule.number} className="flex gap-3">
                  <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-[#F8FAFC] font-mono text-[10px] font-semibold text-[#64748B]">
                    {rule.number}
                  </span>
                  <span className="text-sm leading-6 text-[#475569]">
                    <strong className="font-semibold text-[#09090B]">
                      {rule.title}.
                    </strong>{" "}
                    {rule.body}
                  </span>
                </li>
              ))}
            </ol>
          </section>

          <section className="lab-card" aria-labelledby="privacy-heading">
            <div className="flex items-center gap-2">
              <span
                className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700"
                aria-hidden="true"
              >
                <svg
                  className="h-4 w-4"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={1.8}
                    d="M16.5 10.5V7.5a4.5 4.5 0 0 0-9 0v3M6.75 10.5h10.5A1.5 1.5 0 0 1 18.75 12v7.5a1.5 1.5 0 0 1-1.5 1.5H6.75a1.5 1.5 0 0 1-1.5-1.5V12a1.5 1.5 0 0 1 1.5-1.5Z"
                  />
                </svg>
              </span>
              <h2
                id="privacy-heading"
                className="text-lg font-bold tracking-tight text-[#09090B]"
              >
                Private by design
              </h2>
            </div>
            <p className="mt-3 text-sm leading-6 text-[#475569]">
              Checkboxes, streak history, and both evening-log lines live in
              this browser’s <code className="rounded bg-[#F8FAFC] px-1 py-0.5 font-mono text-[11px] text-[#09090B] ring-1 ring-[#E2E8F0]">localStorage</code>.
              There is no account, server, analytics, or sync.
            </p>
            <p className="mt-2 text-xs leading-5 text-[#64748B]">
              Clearing site data deletes the log. Nothing here is written to
              the repository or sent over the network.
            </p>
            <button
              type="button"
              onClick={clearAllData}
              className="mt-4 inline-flex min-h-[40px] items-center justify-center rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 transition-colors hover:border-red-300 hover:bg-red-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2 motion-reduce:transition-none"
            >
              Delete all local routine data
            </button>
          </section>
        </aside>
      </div>
    </PageFrame>
  );
}
