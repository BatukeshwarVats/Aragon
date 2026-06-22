"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, fmtDuration, type Insights, type EnrichStatus } from "@/lib/api";
import { PageHeader, Panel, StatCard } from "@/components/ui";
import { DonutChart } from "@/components/charts";

const SENT_COLORS = { positive: "#34d399", neutral: "#6d7cff", negative: "#fb7185" };
const RES_COLORS = { resolved: "#34d399", unresolved: "#fb7185", escalated: "#fbbf24" };

export default function InsightsPage() {
  const [data, setData] = useState<Insights | null>(null);
  const [features, setFeatures] = useState<{ request: string; context: string }[]>([]);
  const [unhappy, setUnhappy] = useState<any[]>([]);
  const [enrich, setEnrich] = useState<EnrichStatus | null>(null);
  const [llmOk, setLlmOk] = useState<boolean | null>(null);
  const poll = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async () => {
    const [i, f, u] = await Promise.all([
      api.insights(),
      api.featureRequests().catch(() => []),
      api.unhappyCustomers().catch(() => []),
    ]);
    setData(i);
    setFeatures(f);
    setUnhappy(u);
  }, []);

  useEffect(() => {
    api.llmStatus().then((s) => setLlmOk(s.reachable)).catch(() => setLlmOk(false));
    load();
    api.enrichStatus().then(setEnrich).catch(() => {});
  }, [load]);

  // poll while a job runs, then refresh the data
  useEffect(() => {
    if (enrich?.running && !poll.current) {
      poll.current = setInterval(async () => {
        const s = await api.enrichStatus();
        setEnrich(s);
        if (!s.running) {
          clearInterval(poll.current!);
          poll.current = null;
          load();
        }
      }, 2000);
    }
    return () => {
      if (poll.current && !enrich?.running) {
        clearInterval(poll.current);
        poll.current = null;
      }
    };
  }, [enrich?.running, load]);

  async function runEnrich() {
    await api.startEnrich();
    const s = await api.enrichStatus();
    setEnrich({ ...s, running: true });
  }

  const cov = data?.coverage;
  const progressPct = enrich && enrich.total ? Math.round((enrich.done / enrich.total) * 100) : 0;

  return (
    <>
      <PageHeader
        title="Org & Product Insights"
        subtitle="Products, issues, feature requests and satisfaction extracted from conversation text."
        action={
          <button
            onClick={runEnrich}
            disabled={enrich?.running || llmOk === false}
            className="rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white transition hover:bg-accent/90 disabled:opacity-50"
          >
            {enrich?.running ? "Enriching…" : "Run enrichment"}
          </button>
        }
      />

      {llmOk === false && (
        <div className="mb-5 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">
          LLM endpoint not reachable. Set <code>LLM_BASE_URL</code> in the backend and ensure Ollama is up.
        </div>
      )}

      {enrich?.running && (
        <Panel title="Enrichment in progress">
          <div className="mb-2 flex justify-between text-xs text-muted">
            <span>{enrich.done} / {enrich.total} conversations</span>
            <span>{progressPct}%{enrich.failed ? ` · ${enrich.failed} failed` : ""}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-2">
            <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${progressPct}%` }} />
          </div>
        </Panel>
      )}

      {cov && cov.enriched === 0 ? (
        <div className="card mt-5 grid place-items-center px-6 py-16 text-center">
          <div className="max-w-md">
            <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-surface-2 text-2xl text-accent-soft">✦</div>
            <h3 className="text-lg font-semibold">No insights yet</h3>
            <p className="mt-2 text-sm text-muted">
              Click <b>Run enrichment</b> to analyze conversations with the LLM. Products, issues,
              sentiment and feature requests will populate here.
            </p>
          </div>
        </div>
      ) : (
        data && (
          <div className="mt-5 space-y-5">
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <StatCard label="Enriched" value={`${cov?.enriched ?? 0}`} hint={`of ${cov?.total ?? 0} · ${cov?.pct ?? 0}%`} />
              <StatCard
                label="Real CSAT"
                value={data.satisfaction.real.avg ?? "—"}
                hint={`${data.satisfaction.real.count} rated`}
                tone="positive"
              />
              <StatCard
                label="Inferred CSAT"
                value={data.satisfaction.inferred.avg ?? "—"}
                hint={`${data.satisfaction.inferred.count} unrated · AI-estimated`}
              />
              <StatCard
                label="Resolved"
                value={`${pct(data.resolution, "resolved")}%`}
                hint="of enriched conversations"
                tone="positive"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <Panel title="Top issue categories">
                  <BarList items={data.issues.map((i) => ({ label: i.category, value: i.count, sub: `${fmtDuration(i.avg_resolution_sec)} avg · CSAT ${i.avg_csat ?? "—"}` }))} />
                </Panel>
              </div>
              <Panel title="Customer sentiment">
                <DonutChart data={toData(data.sentiment)} colors={SENT_COLORS} />
              </Panel>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Panel title="Products & plans mentioned" right={<span className="chip">extracted</span>}>
                <BarList items={data.products.map((p) => ({ label: p.value, value: p.count }))} empty="No products extracted yet" />
              </Panel>
              <Panel title="Features discussed" right={<span className="chip">extracted</span>}>
                <BarList items={data.features.map((p) => ({ label: p.value, value: p.count }))} empty="No features extracted yet" />
              </Panel>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <Panel title="Resolution status">
                <DonutChart data={toData(data.resolution)} colors={RES_COLORS} />
              </Panel>
              <div className="lg:col-span-2">
                <Panel title="Solution quality by agent" right={<span className="chip">AI-scored 1–5</span>}>
                  <div className="space-y-3 pt-1">
                    {data.agent_quality.map((a) => (
                      <div key={a.name}>
                        <div className="mb-1 flex justify-between text-sm">
                          <span>{a.name} <span className="text-muted">· {a.conversations} convos</span></span>
                          <span className="tabular-nums">
                            {a.avg_solution_quality ?? "—"}/5 · {a.resolved_rate != null ? Math.round(a.resolved_rate * 100) : "—"}% resolved
                          </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-surface-2">
                          <div className="h-full rounded-full bg-accent" style={{ width: `${((a.avg_solution_quality ?? 0) / 5) * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </Panel>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Panel title="Feature requests (voice of customer)">
                <ul className="space-y-3 text-sm">
                  {features.length === 0 && <li className="text-muted">None extracted yet.</li>}
                  {features.slice(0, 8).map((f, i) => (
                    <li key={i} className="border-b border-border/40 pb-2 last:border-0">
                      <div className="font-medium text-ink">{f.request}</div>
                      {f.context && <div className="mt-0.5 text-xs text-muted">“{f.context}”</div>}
                    </li>
                  ))}
                </ul>
              </Panel>
              <Panel title="At-risk customers" right={<span className="chip">low CSAT / negative</span>}>
                <ul className="space-y-3 text-sm">
                  {unhappy.length === 0 && <li className="text-muted">None flagged yet.</li>}
                  {unhappy.slice(0, 8).map((u, i) => (
                    <li key={i} className="border-b border-border/40 pb-2 last:border-0">
                      <div className="flex justify-between">
                        <span className="font-medium text-ink">{u.name}</span>
                        <span className={`text-xs ${u.sentiment === "negative" ? "text-danger" : "text-muted"}`}>
                          {u.csat != null ? `${u.csat}★` : u.sentiment}
                        </span>
                      </div>
                      <div className="mt-0.5 text-xs text-muted">{u.summary}</div>
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>
          </div>
        )
      )}
    </>
  );
}

function toData(rec: Record<string, number>) {
  return Object.entries(rec).map(([name, value]) => ({ name, value }));
}

function pct(rec: Record<string, number>, key: string) {
  const total = Object.values(rec).reduce((s, n) => s + n, 0);
  return total ? Math.round(((rec[key] ?? 0) / total) * 100) : 0;
}

function BarList({
  items,
  empty,
}: {
  items: { label: string; value: number; sub?: string }[];
  empty?: string;
}) {
  if (!items.length) return <div className="py-6 text-center text-sm text-muted">{empty ?? "No data"}</div>;
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <div className="space-y-3 pt-1">
      {items.map((it) => (
        <div key={it.label}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
            <span className="truncate capitalize">{it.label}</span>
            <span className="shrink-0 tabular-nums text-muted">
              {it.sub ? <span className="mr-2 text-xs">{it.sub}</span> : null}
              {it.value}
            </span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-2">
            <div className="h-full rounded-full bg-accent" style={{ width: `${(it.value / max) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}
