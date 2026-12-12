// Typed client for the FraudShield API (same origin in production, proxied in dev).
export type Txn = { txn_id: number; Time: number; Amount: number; Class: 0 | 1; segment: "normal" | "shifted" } & Record<`V${number}`, number>;
export type Reason = { feature: string; contribution: number; value: number };
export type Prediction = {
  transaction_id: string | null; fraud_probability: number; decision: "approve" | "review"; threshold: number;
  model_version: number; served_by: string; latency_ms: number; reasons: Reason[];
  shadow: { model_version: number; alias: string; fraud_probability: number; decision: "approve" | "review"; agrees: boolean } | null;
};
export type Evaluation = { rows: number; frauds: number; pr_auc: number; roc_auc: number; recall: number; precision: number; threshold: number;
  flagged: number; fraud_amount: number; fraud_amount_caught: number; review_cost: number; net_savings: number; recall_at_1pct_fpr: number };
export type Version = { version: number; created_at: string; aliases: string[]; scenario: string; gate: string; gate_reasons: string[]; run_id: string;
  threshold: number; train_rows: number; metrics: Partial<Evaluation>; baseline: { pr_auc: number; recall: number }; data_sha256: string };
export type HistoryEvent = { at: string; kind: string; version?: number; [k: string]: unknown };
export type DriftWindow = { rows: number; evaluation: Evaluation; triggers: string[]; report: string;
  psi: { features: Record<string, number>; drifted: string[]; warning: string[]; drift_share: number; score_psi?: number; status: string };
  evidently: { drift_share: number; drifted: string[]; scores: Record<string, number>; retrain: boolean } };
export type Summary = { generated_at: string; model_name: string; versions: Version[]; history: HistoryEvent[];
  latest_drift?: { production_version: number; windows: { normal: DriftWindow; shifted: DriftWindow }; triggers: string[];
    feedback: { rows: number; frauds: number; evaluation: Evaluation; expected_pr_auc: number } } };
export type DriftSim = { features: Record<string, number>; drifted: string[]; warning: string[]; drift_share: number; score_psi?: number; status: string; rows: number; segment: string };
export type Stats = { uptime_s: number; latency_ms: { p50: number | null; p95: number | null; p99: number | null; count: number };
  decisions: { approve: number; review: number }; served_by: Record<string, number>; routing: { mode: string; canary_share: number };
  models: Record<string, { version: number; threshold: number }>; shadow_disagreements: number };

async function j<T>(path: string, init?: RequestInit, timeoutMs = 70_000): Promise<T> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(path, { ...init, signal: ctl.signal, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
    if (!r.ok) throw new Error(`${path} → ${r.status}`);
    return (await r.json()) as T;
  } finally {
    clearTimeout(t);
  }
}

export const api = {
  ready: () => j<{ status: string; models: Record<string, number>; routing: string }>("/readyz"),
  summary: () => j<Summary>("/api/models"),
  stats: () => j<Stats>("/api/stats"),
  stream: (segment: string, offset: number, limit = 80) => j<{ total: number; offset: number; transactions: Txn[] }>(`/api/stream?segment=${segment}&offset=${offset}&limit=${limit}`),
  drift: (segment: string) => j<DriftSim>(`/api/drift/simulate?segment=${segment}`),
  predict: (t: Partial<Txn> & Record<string, unknown>, explain = false) => {
    const body: Record<string, unknown> = { Time: t.Time, Amount: t.Amount };
    for (let i = 1; i <= 28; i++) body[`V${i}`] = (t as Record<string, number>)[`V${i}`] ?? 0;
    if (t.txn_id !== undefined) body.transaction_id = `t${t.txn_id}`;
    return j<Prediction>(`/v1/predict${explain ? "?explain=true" : ""}`, { method: "POST", body: JSON.stringify(body) }, 20_000);
  },
};

export const eur = (n: number, d = 2) => `€${n.toLocaleString("en-IE", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
export const pct = (n: number, d = 0) => `${(n * 100).toFixed(d)}%`;
export const clock = (t: number) => { const s = Math.floor(t % 86400); return `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`; };
export const prob = (p: number) => {
  const x = p * 100;
  if (x >= 10) return `${x.toFixed(0)}%`;
  if (x >= 1) return `${x.toFixed(1)}%`;
  if (x >= 0.01) return `${x.toFixed(2)}%`;
  return "<0.01%";
};
