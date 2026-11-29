export type PassHat = Record<string, number | null>;

export type ConditionCell = {
  condition_id: "C0" | "C1" | "C2" | "C3" | null;
  domain: string | null;
  run_id: string | null;
  created_at: string | null;
  n_tasks: number | null;
  n_trials: number | null;
  pass_hat: PassHat;
  mean_reward: number | null;
  failures: Record<string, number>;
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
  source: string | null;
};

export type ModelEntry = {
  model: string;
  user_model: string;
  scope: string;
  conditions: Record<string, ConditionCell>;
};

export type Turn = { role: string; content: string };

export type ToolCall = {
  name: string;
  args: Record<string, unknown>;
  result: unknown;
  error: string | null;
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
  transcript: Turn[];
  tool_log: ToolCall[];
};

export type WebData = {
  generated_at: string;
  taskset: {
    version: string | null;
    total_tasks: number | null;
    per_domain_counts: Record<string, number>;
  };
  condition_legend: Record<string, string>;
  models: ModelEntry[];
  trajectories: Trajectory[];
  notes: string;
};

export const DOMAINS = ["mfs", "fcommerce", "bank", "telecom"] as const;
export const CONDITIONS = ["C0", "C1", "C2", "C3"] as const;

export async function loadWebData(basePath = ""): Promise<WebData> {
  const res = await fetch(`${basePath}/data/banglatau-data.json`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`data fetch failed: ${res.status}`);
  return res.json();
}

export function cellsFor(entry: ModelEntry): { key: string; cell: ConditionCell }[] {
  return Object.entries(entry.conditions).map(([key, cell]) => ({ key, cell }));
}

export function fmt(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}
