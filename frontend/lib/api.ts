// Single API surface for the dashboard. Calls are same-origin (/api/*) and
// proxied to FastAPI via next.config rewrites, so no CORS juggling in the browser.

export type Overview = {
  total_conversations: number;
  open: number;
  closed: number;
  snoozed: number;
  avg_first_reply_sec: number | null;
  avg_median_reply_sec: number | null;
  avg_resolution_sec: number | null;
  avg_reopens: number | null;
  rated_count: number;
  avg_csat: number | null;
  customers: number;
  date_range: [number, number];
};

export type Agent = {
  agent_id: string;
  name: string;
  conversations: number;
  median_first_reply_sec: number | null;
  p90_first_reply_sec: number | null;
  median_resolution_sec: number | null;
  reopen_rate: number | null;
  rated_count: number;
  avg_csat: number | null;
};

export type ReplyDist = {
  buckets: Record<string, number>;
  p50_sec: number | null;
  p90_sec: number | null;
};

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`/api${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} → ${res.status}`);
  return res.json();
}

export type Insights = {
  coverage: { total: number; enriched: number; pct: number };
  issues: { category: string; count: number; avg_resolution_sec: number | null; avg_csat: number | null }[];
  products: { value: string; count: number; avg_quantity: number | null }[];
  features: { value: string; count: number; avg_quantity: number | null }[];
  prices: { value: string; count: number; avg_quantity: number | null }[];
  quantities: { value: string; count: number; avg_quantity: number | null }[];
  sentiment: Record<string, number>;
  resolution: Record<string, number>;
  satisfaction: {
    real: { avg: number | null; count: number };
    inferred: { avg: number | null; count: number };
  };
  agent_quality: { name: string; conversations: number; avg_solution_quality: number | null; resolved_rate: number | null }[];
};

export type EnrichStatus = {
  running: boolean;
  total: number;
  done: number;
  failed: number;
  started_at: string | null;
  finished_at: string | null;
};

export const api = {
  health: () => get<{ status: string }>("/health"),
  overview: () => get<Overview>("/overview"),
  agents: () => get<Agent[]>("/agents"),
  replyTimes: () => get<ReplyDist>("/analytics/reply-times"),
  volume: () => get<{ date: string; count: number }[]>("/analytics/volume"),
  csat: () => get<Record<string, number>>("/analytics/csat"),
  llmStatus: () => get<{ reachable: boolean; chat_model_present?: boolean }>("/llm/status"),
  insights: () => get<Insights>("/insights"),
  featureRequests: () => get<{ request: string; context: string; conversation_id: string }[]>("/insights/feature-requests"),
  unhappyCustomers: () =>
    get<{ name: string; email: string | null; conversation_id: string; topic: string; csat: number | null; sentiment: string; summary: string }[]>(
      "/insights/unhappy-customers"
    ),
  enrichStatus: () => get<EnrichStatus>("/enrich/status"),
  startEnrich: async () => {
    const res = await fetch("/api/enrich", { method: "POST" });
    if (!res.ok) throw new Error(`enrich → ${res.status}`);
    return res.json();
  },
  indexStatus: () => get<{ running: boolean; total: number; done: number; indexed: number }>("/chat/index/status"),
  buildIndex: async () => {
    const res = await fetch("/api/chat/index", { method: "POST" });
    if (!res.ok) throw new Error(`index → ${res.status}`);
    return res.json();
  },
  chat: async (question: string) => {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (res.status === 409) throw new Error("index_empty");
    if (!res.ok) throw new Error(`chat → ${res.status}`);
    return res.json() as Promise<{ answer: string; sources: { conversation_id: string; score: number; preview: string }[] }>;
  },
  upload: async (files: FileList) => {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    if (!res.ok) throw new Error(`upload → ${res.status}`);
    return res.json();
  },
  reset: async () => {
    const res = await fetch("/api/reset", { method: "POST" });
    if (res.status === 409) throw new Error("A job is running; wait for it to finish.");
    if (!res.ok) throw new Error(`reset → ${res.status}`);
    return res.json();
  },
};

// ── formatting helpers ──────────────────────────────────────────────
export function fmtDuration(sec: number | null | undefined): string {
  if (sec == null) return "—";
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  if (sec < 86400) return `${(sec / 3600).toFixed(1)}h`;
  return `${(sec / 86400).toFixed(1)}d`;
}

export function fmtDate(epoch: number): string {
  return new Date(epoch * 1000).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
