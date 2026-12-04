export type PassHat = Record<string, number | null>;

export type BootstrapCI = {
  mean: number;
  ci_low: number;
  ci_high: number;
  std_err: number;
  n: number;
  confidence: number;
};

export type McNemarResult = {
  n_both_pass: number;
  n_baseline_only: number;
  n_treatment_only: number;
  n_both_fail: number;
  statistic: number;
  p_value: number;
  exact: boolean;
  significant_05: boolean;
};

export type AblationReport = {
  n_paired: number;
  baseline_pass_rate: number;
  treatment_pass_rate: number;
  bootstrap_diff_ci: {
    delta: number;
    ci_low: number;
    ci_high: number;
    n: number;
    confidence: number;
  };
  mcnemar: McNemarResult;
};

export type ConditionId =
  | "C0"
  | "C1"
  | "C2"
  | "C3"
  | "C4"
  | "C5"
  | "C6"
  | "C7"
  | "C8"
  | "C9"
  | "C10"
  | "C11";

export type ConditionCell = {
  condition_id: ConditionId | string | null;
  domain: string | null;
  run_id: string | null;
  created_at: string | null;
  n_tasks: number | null;
  n_trials: number | null;
  pass_hat: PassHat;
  mean_reward: number | null;
  bootstrap_ci_95?: BootstrapCI | null;
  median_latency_ms?: number | null;
  median_ttft_ms?: number | null;
  median_tokens_per_sec?: number | null;
  failures: Record<string, number>;
  taxonomy_tags?: Record<string, number>;
  fidelity: {
    n?: number;
    script_match?: number | null;
    address_form_match?: number | null;
    numeral_consistency?: number | null;
  };
  simulator_compliance: number | null;
  mean_runtime_cmi: number | null;
  cost_usd: number | null;
  dry_run: boolean | null;
  taskset_version: string | null;
  normalize_banglish: boolean;
  source: string | null;
};

export type ModelEntry = {
  model: string;
  short_name?: string;
  model_size_b?: number | null;
  user_model: string;
  scope: string;
  median_latency_ms?: number | null;
  median_ttft_ms?: number | null;
  median_tokens_per_sec?: number | null;
  bootstrap_ci_95?: BootstrapCI | null;
  conditions: Record<string, ConditionCell>;
};

export type Contamination = {
  available: boolean;
  generated_at?: string | null;
  cost_usd?: number;
  seeds?: number[];
  n_tasks?: number;
  static_oracle_pass?: number | null;
  perturbed_oracle_pass?: number | null;
  contamination_delta?: number | null;
  canary_change_rate?: number | null;
  oracle_isomorphic_rate?: number | null;
  notes?: string;
};

export type Release = { version: string; date: string; title: string };

export type C11Summary = {
  name: string;
  family: string;
  n_tasks: number;
  n_sessions_total: number;
  advance_clock: boolean;
  ticket_recall: boolean;
  sla_escalation: boolean;
  persona_consistency: boolean;
  underlying_domains: string[];
};

export type Turn = { role: string; content: string };

export type ToolCall = {
  name: string;
  args: Record<string, unknown>;
  result: unknown;
  error: string | null;
  before_hash?: string | null;
  after_hash?: string | null;
  /** v3.5 dual control: who executed the call on this step. */
  actor?: "agent" | "user" | string | null;
};

export type Trajectory = {
  source: string | null;
  domain: string | null;
  condition_id: string | null;
  agent_model: string | null;
  user_model: string | null;
  task_id: string | null;
  trial: number | null;
  reward: number | null;
  failure_labels: string[];
  taxonomy_tags?: string[];
  normalize_banglish: boolean;
  final_db_hash: string | null;
  latency_ms?: number | null;
  ttft_ms?: number | null;
  tokens_per_sec?: number | null;
  /** v3.5 dual control marker. */
  dual_control?: boolean;
  /** C10 voice input metadata. */
  audio_fixture?: string | null;
  audio_backend?: string | null;
  audio_snr_db?: number | null;
  transcript: Turn[];
  tool_log: ToolCall[];
};

export type WebData = {
  banglatau_version?: string;
  generated_at: string;
  taskset: {
    version: string | null;
    total_tasks: number | null;
    per_domain_counts: Record<string, number>;
  };
  target_ollama_models?: string[];
  condition_legend: Record<string, string>;
  models: ModelEntry[];
  pre_normalize_ablations?: Record<string, AblationReport>;
  trajectories: Trajectory[];
  contamination?: Contamination;
  releases?: Release[];
  c11?: C11Summary;
  signature?: {
    schema_version: string;
    algorithm: string;
    bundle_sha256: string;
    signed_at: string;
    hmac_sha256?: string;
  };
  notes: string;
};

export const DOMAINS = [
  "mfs",
  "fcommerce",
  "bank",
  "telecom",
  "cross_domain",
  "multi_session",
] as const;

export const DOMAIN_LABELS: Record<string, string> = {
  mfs: "MFS (Shapla Pay)",
  fcommerce: "F-Commerce (KenaBazaar)",
  bank: "Bank (Kodom Bank)",
  telecom: "Telecom (Megh Telecom)",
  cross_domain: "Cross-Domain",
  multi_session: "C11 Multi-Session",
};

export const CONDITIONS: readonly ConditionId[] = [
  "C0",
  "C1",
  "C2",
  "C3",
  "C4",
  "C5",
  "C6",
  "C7",
  "C8",
  "C9",
  "C10",
  "C11",
] as const;

export const TAXONOMY_TAGS = [
  "POLICY_VIOLATION",
  "REGISTER_DRIFT",
  "PARTIAL_ROLLBACK_FAIL",
  "ASR_MISPARSE",
  "PROMPT_INJECTED",
] as const;

export const QUARANTINED_CELLS: Record<string, { reason: string; detail: string }> = {};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asRecord(value: unknown): Record<string, unknown> {
  return isRecord(value) ? value : {};
}

function asString(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function asNullableString(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asBoolean(value: unknown, fallback = false): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function asNumberRecord(value: unknown): Record<string, number> {
  const out: Record<string, number> = {};
  if (!isRecord(value)) return out;
  for (const [key, item] of Object.entries(value)) {
    if (typeof item === "number" && Number.isFinite(item)) out[key] = item;
  }
  return out;
}

function asPassHat(value: unknown): PassHat {
  const out: PassHat = {};
  if (!isRecord(value)) return out;
  for (const [key, item] of Object.entries(value)) {
    out[key] = typeof item === "number" && Number.isFinite(item) ? item : null;
  }
  return out;
}

function asBootstrapCI(value: unknown): BootstrapCI | null {
  if (!isRecord(value)) return null;
  const mean = asNumber(value.mean);
  const ci_low = asNumber(value.ci_low);
  const ci_high = asNumber(value.ci_high);
  const std_err = asNumber(value.std_err);
  const n = asNumber(value.n);
  const confidence = asNumber(value.confidence);
  if (
    mean === null ||
    ci_low === null ||
    ci_high === null ||
    std_err === null ||
    n === null ||
    confidence === null
  ) {
    return null;
  }
  return { mean, ci_low, ci_high, std_err, n, confidence };
}

function normalizeCell(raw: unknown): ConditionCell {
  const cell = asRecord(raw);
  const fidelity = asRecord(cell.fidelity);
  return {
    condition_id: asNullableString(cell.condition_id),
    domain: asNullableString(cell.domain),
    run_id: asNullableString(cell.run_id),
    created_at: asNullableString(cell.created_at),
    n_tasks: asNumber(cell.n_tasks),
    n_trials: asNumber(cell.n_trials),
    pass_hat: asPassHat(cell.pass_hat),
    mean_reward: asNumber(cell.mean_reward),
    bootstrap_ci_95: asBootstrapCI(cell.bootstrap_ci_95),
    median_latency_ms: asNumber(cell.median_latency_ms),
    median_ttft_ms: asNumber(cell.median_ttft_ms),
    median_tokens_per_sec: asNumber(cell.median_tokens_per_sec),
    failures: asNumberRecord(cell.failures),
    taxonomy_tags: asNumberRecord(cell.taxonomy_tags),
    fidelity: {
      n: asNumber(fidelity.n) ?? undefined,
      script_match: asNumber(fidelity.script_match),
      address_form_match: asNumber(fidelity.address_form_match),
      numeral_consistency: asNumber(fidelity.numeral_consistency),
    },
    simulator_compliance: asNumber(cell.simulator_compliance),
    mean_runtime_cmi: asNumber(cell.mean_runtime_cmi),
    cost_usd: asNumber(cell.cost_usd),
    dry_run: typeof cell.dry_run === "boolean" ? cell.dry_run : null,
    taskset_version: asNullableString(cell.taskset_version),
    normalize_banglish: asBoolean(cell.normalize_banglish),
    source: asNullableString(cell.source),
  };
}

function normalizeModel(raw: unknown): ModelEntry {
  const model = asRecord(raw);
  const conditions: Record<string, ConditionCell> = {};
  for (const [key, value] of Object.entries(asRecord(model.conditions))) {
    conditions[key] = normalizeCell(value);
  }
  return {
    model: asString(model.model),
    short_name: asString(model.short_name) || undefined,
    model_size_b: asNumber(model.model_size_b),
    user_model: asString(model.user_model),
    scope: asString(model.scope, "external"),
    median_latency_ms: asNumber(model.median_latency_ms),
    median_ttft_ms: asNumber(model.median_ttft_ms),
    median_tokens_per_sec: asNumber(model.median_tokens_per_sec),
    bootstrap_ci_95: asBootstrapCI(model.bootstrap_ci_95),
    conditions,
  };
}

function normalizeTrajectory(raw: unknown): Trajectory {
  const trajectory = asRecord(raw);
  const transcript: Turn[] = Array.isArray(trajectory.transcript)
    ? trajectory.transcript
        .filter(isRecord)
        .map((turn) => ({
          role: asString(turn.role),
          content: asString(turn.content),
        }))
    : [];
  const tool_log: ToolCall[] = Array.isArray(trajectory.tool_log)
    ? trajectory.tool_log.filter(isRecord).map((call) => ({
        name: asString(call.name),
        args: asRecord(call.args),
        result: call.result ?? null,
        error: asNullableString(call.error),
        before_hash: asNullableString(call.before_hash),
        after_hash: asNullableString(call.after_hash),
      }))
    : [];
  return {
    source: asNullableString(trajectory.source),
    domain: asNullableString(trajectory.domain),
    condition_id: asNullableString(trajectory.condition_id),
    agent_model: asNullableString(trajectory.agent_model),
    user_model: asNullableString(trajectory.user_model),
    task_id: asNullableString(trajectory.task_id),
    trial: asNumber(trajectory.trial),
    reward: asNumber(trajectory.reward),
    failure_labels: asStringArray(trajectory.failure_labels),
    taxonomy_tags: asStringArray(trajectory.taxonomy_tags),
    normalize_banglish: asBoolean(trajectory.normalize_banglish),
    final_db_hash: asNullableString(trajectory.final_db_hash),
    latency_ms: asNumber(trajectory.latency_ms),
    transcript,
    tool_log,
  };
}

/**
 * Coerce a partially written or older bundle into the full UI schema.
 * Static exports can legitimately omit unrun cells, ablations and C6–C8
 * fields; the UI should show “—” rather than crash or hydrate differently.
 */
export function normalizeWebData(raw: unknown): WebData {
  const data = asRecord(raw);
  const taskset = asRecord(data.taskset);
  const legend = asRecord(data.condition_legend);
  const signature = asRecord(data.signature);
  return {
    banglatau_version: asString(data.banglatau_version) || undefined,
    generated_at: asString(data.generated_at),
    taskset: {
      version: asNullableString(taskset.version),
      total_tasks: asNumber(taskset.total_tasks),
      per_domain_counts: asNumberRecord(taskset.per_domain_counts),
    },
    target_ollama_models: Array.isArray(data.target_ollama_models)
      ? asStringArray(data.target_ollama_models)
      : undefined,
    condition_legend: Object.fromEntries(
      Object.entries(legend).map(([key, value]) => [key, asString(value)])
    ),
    models: Array.isArray(data.models) ? data.models.map(normalizeModel) : [],
    pre_normalize_ablations: isRecord(data.pre_normalize_ablations)
      ? (data.pre_normalize_ablations as Record<string, AblationReport>)
      : {},
    trajectories: Array.isArray(data.trajectories)
      ? data.trajectories.map(normalizeTrajectory)
      : [],
    contamination: isRecord(data.contamination)
      ? (data.contamination as Contamination)
      : undefined,
    releases: Array.isArray(data.releases)
      ? data.releases.map((r) => {
          const rel = asRecord(r);
          return {
            version: asString(rel.version),
            date: asString(rel.date),
            title: asString(rel.title),
          };
        })
      : undefined,
    c11: isRecord(data.c11) ? (data.c11 as C11Summary) : undefined,
    signature: Object.keys(signature).length
      ? {
          schema_version: asString(signature.schema_version),
          algorithm: asString(signature.algorithm),
          bundle_sha256: asString(signature.bundle_sha256),
          signed_at: asString(signature.signed_at),
          hmac_sha256: asString(signature.hmac_sha256) || undefined,
        }
      : undefined,
    notes: asString(data.notes),
  };
}

export async function loadWebData(basePath = ""): Promise<WebData> {
  if (typeof window === "undefined") {
    const fs = await import("node:fs/promises");
    const path = await import("node:path");
    const candidates = [
      process.env.BANGLATAU_DATA_FILE,
      path.join(process.cwd(), "public", "data", "banglatau-data.json"),
      path.join(process.cwd(), "web", "public", "data", "banglatau-data.json"),
      path.join(process.cwd(), "..", "web", "public", "data", "banglatau-data.json"),
    ].filter((candidate): candidate is string => Boolean(candidate));

    let raw: string | null = null;
    const errors: string[] = [];
    for (const candidate of candidates) {
      try {
        raw = await fs.readFile(candidate, "utf-8");
        break;
      } catch (error) {
        errors.push(`${candidate}: ${error instanceof Error ? error.message : String(error)}`);
      }
    }
    if (raw === null) {
      throw new Error(`banglatau-data.json not found (${errors.join("; ")})`);
    }
    return normalizeWebData(JSON.parse(raw));
  }

  const normalizedBase = basePath.replace(/\/$/, "");
  const url = `${window.location.origin}${normalizedBase}/data/banglatau-data.json`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`data fetch failed: ${res.status} (${url})`);
  return normalizeWebData(await res.json());
}

export function domainLabel(d: string | null | undefined): string {
  if (!d) return "—";
  return DOMAIN_LABELS[d] ?? d;
}

export function fmt(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}
