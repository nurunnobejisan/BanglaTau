/**
 * Local-only daily routine model.
 *
 * This file deliberately contains no network calls. Everything here operates on
 * plain data that the browser keeps in localStorage.
 */

export const ROUTINE_STORAGE_KEY = "banglatau:daily-routine:v1";
export const ROUTINE_STORAGE_VERSION = 1 as const;
export const MAX_LOG_LINE_LENGTH = 600;

export type EveningLog = {
  didToday: string;
  planTomorrow: string;
};

export type DayRecord = {
  contribution: boolean;
  issueOrReview: boolean;
  linkedin: boolean;
  difficultDay: boolean;
  difficultContribution: boolean;
  difficultComment: boolean;
  eveningLog: EveningLog;
  updatedAt: string | null;
};

export type RoutineStore = {
  version: typeof ROUTINE_STORAGE_VERSION;
  days: Record<string, DayRecord>;
};

const DATE_KEY_RE = /^\d{4}-\d{2}-\d{2}$/;

export function createEmptyDay(): DayRecord {
  return {
    contribution: false,
    issueOrReview: false,
    linkedin: false,
    difficultDay: false,
    difficultContribution: false,
    difficultComment: false,
    eveningLog: {
      didToday: "",
      planTomorrow: "",
    },
    updatedAt: null,
  };
}

export function createEmptyStore(): RoutineStore {
  return {
    version: ROUTINE_STORAGE_VERSION,
    days: {},
  };
}

export function isLogLineComplete(value: string): boolean {
  return value.trim().length > 0;
}

export function isEveningLogComplete(day: DayRecord): boolean {
  return (
    isLogLineComplete(day.eveningLog.didToday) &&
    isLogLineComplete(day.eveningLog.planTomorrow)
  );
}

export function countFullRoutine(day: DayRecord): number {
  return [
    day.contribution,
    day.issueOrReview,
    day.linkedin,
    isEveningLogComplete(day),
  ].filter(Boolean).length;
}

export function isFullRoutineComplete(day: DayRecord): boolean {
  return countFullRoutine(day) === 4;
}

export function countDifficultMinimum(day: DayRecord): number {
  return [day.difficultContribution, day.difficultComment].filter(Boolean).length;
}

export function isDifficultMinimumComplete(day: DayRecord): boolean {
  return day.difficultContribution && day.difficultComment;
}

/**
 * A day counts when either the full routine is done, or difficult-day mode is
 * on and both minimum items were recorded.
 */
export function isDayComplete(day: DayRecord | null | undefined): boolean {
  if (!day) return false;
  return (
    isFullRoutineComplete(day) ||
    (day.difficultDay && isDifficultMinimumComplete(day))
  );
}

export function isDayEmpty(day: DayRecord): boolean {
  return (
    !day.contribution &&
    !day.issueOrReview &&
    !day.linkedin &&
    !day.difficultDay &&
    !day.difficultContribution &&
    !day.difficultComment &&
    !isLogLineComplete(day.eveningLog.didToday) &&
    !isLogLineComplete(day.eveningLog.planTomorrow)
  );
}

/** Local calendar date, not UTC: a routine day ends at the user's midnight. */
export function localDateKey(date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function parseDateKey(key: string): Date | null {
  if (!DATE_KEY_RE.test(key)) return null;
  const [year, month, day] = key.split("-").map(Number);
  const date = new Date(year, month - 1, day, 12, 0, 0, 0);
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  return date;
}

export function addDays(key: string, delta: number): string {
  const date = parseDateKey(key);
  if (!date) throw new Error(`Invalid date key: ${key}`);
  date.setDate(date.getDate() + delta);
  return localDateKey(date);
}

export function formatDateHeading(key: string): string {
  const date = parseDateKey(key);
  if (!date) return "";
  return new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

export function formatSavedTime(date: Date): string {
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

/**
 * Current streak ending today when today is complete, or ending yesterday when
 * today is still open. A gap resets it; there is no backfill logic.
 */
export function calculateCurrentStreak(
  days: Record<string, DayRecord>,
  today = localDateKey(),
): number {
  let cursor = today;

  if (!isDayComplete(days[cursor])) {
    cursor = addDays(cursor, -1);
  }

  let streak = 0;
  while (isDayComplete(days[cursor])) {
    streak += 1;
    cursor = addDays(cursor, -1);
  }
  return streak;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function readBoolean(source: Record<string, unknown>, key: string): boolean {
  return source[key] === true;
}

function readText(value: unknown): string {
  return typeof value === "string" ? value.slice(0, MAX_LOG_LINE_LENGTH) : "";
}

function normalizeDay(value: unknown): DayRecord | null {
  if (!isObject(value)) return null;
  const log = isObject(value.eveningLog) ? value.eveningLog : {};

  return {
    contribution: readBoolean(value, "contribution"),
    issueOrReview: readBoolean(value, "issueOrReview"),
    linkedin: readBoolean(value, "linkedin"),
    difficultDay: readBoolean(value, "difficultDay"),
    difficultContribution: readBoolean(value, "difficultContribution"),
    difficultComment: readBoolean(value, "difficultComment"),
    eveningLog: {
      didToday: readText(log.didToday),
      planTomorrow: readText(log.planTomorrow),
    },
    updatedAt: typeof value.updatedAt === "string" ? value.updatedAt : null,
  };
}

/**
 * Parse localStorage defensively. Unknown fields are dropped, malformed days
 * are ignored, and unexpected data can never crash the tracker.
 */
export function parseRoutineStore(raw: string | null | undefined): RoutineStore | null {
  if (!raw) return null;

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }

  if (
    !isObject(parsed) ||
    parsed.version !== ROUTINE_STORAGE_VERSION ||
    !isObject(parsed.days)
  ) {
    return null;
  }

  const days: Record<string, DayRecord> = {};
  for (const [key, value] of Object.entries(parsed.days)) {
    if (!parseDateKey(key)) continue;
    const day = normalizeDay(value);
    if (day) days[key] = day;
  }

  return {
    version: ROUTINE_STORAGE_VERSION,
    days,
  };
}
