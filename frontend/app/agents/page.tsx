"use client";

import { useEffect, useState } from "react";
import { api, fmtDuration, type Agent } from "@/lib/api";
import { PageHeader, Panel, EmptyState } from "@/components/ui";

export default function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .agents()
      .then(setAgents)
      .catch(() => setAgents([]))
      .finally(() => setLoading(false));
  }, []);

  if (!loading && agents.length === 0) {
    return (
      <>
        <PageHeader title="Agent Performance" />
        <EmptyState title="No agent data" body="Upload conversations on the Overview tab first." />
      </>
    );
  }

  const maxConv = Math.max(1, ...agents.map((a) => a.conversations));

  return (
    <>
      <PageHeader
        title="Agent Performance"
        subtitle="Speed, resolution and satisfaction per support agent. Metrics are exact (from Intercom statistics)."
      />

      <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {agents.map((a) => (
          <Panel key={a.agent_id} title={a.name} right={<span className="chip">{a.conversations} convos</span>}>
            <div className="grid grid-cols-2 gap-4 pt-1">
              <Metric label="Median first reply" value={fmtDuration(a.median_first_reply_sec)} />
              <Metric label="P90 first reply" value={fmtDuration(a.p90_first_reply_sec)} />
              <Metric label="Median resolution" value={fmtDuration(a.median_resolution_sec)} />
              <Metric
                label="Reopen rate"
                value={a.reopen_rate != null ? `${Math.round(a.reopen_rate * 100)}%` : "—"}
              />
              <Metric
                label="Avg CSAT"
                value={a.avg_csat ?? "—"}
                accent={a.avg_csat != null && a.avg_csat >= 4.5 ? "positive" : undefined}
              />
              <Metric label="Rated" value={a.rated_count} />
            </div>
            <div className="mt-4">
              <div className="mb-1 text-[11px] text-muted">share of volume</div>
              <div className="h-2 overflow-hidden rounded-full bg-surface-2">
                <div
                  className="h-full rounded-full bg-accent"
                  style={{ width: `${Math.round((a.conversations / maxConv) * 100)}%` }}
                />
              </div>
            </div>
          </Panel>
        ))}
      </div>

      <Panel title="Side-by-side comparison">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted">
                <th className="py-2 pr-4 font-medium">Agent</th>
                <th className="py-2 pr-4 font-medium">Conversations</th>
                <th className="py-2 pr-4 font-medium">Median reply</th>
                <th className="py-2 pr-4 font-medium">Median resolution</th>
                <th className="py-2 pr-4 font-medium">Reopen %</th>
                <th className="py-2 pr-4 font-medium">CSAT</th>
              </tr>
            </thead>
            <tbody>
              {agents.map((a) => (
                <tr key={a.agent_id} className="border-b border-border/50">
                  <td className="py-3 pr-4 font-medium">{a.name}</td>
                  <td className="py-3 pr-4 tabular-nums">{a.conversations}</td>
                  <td className="py-3 pr-4 tabular-nums">{fmtDuration(a.median_first_reply_sec)}</td>
                  <td className="py-3 pr-4 tabular-nums">{fmtDuration(a.median_resolution_sec)}</td>
                  <td className="py-3 pr-4 tabular-nums">
                    {a.reopen_rate != null ? `${Math.round(a.reopen_rate * 100)}%` : "—"}
                  </td>
                  <td className="py-3 pr-4 tabular-nums">{a.avg_csat ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}

function Metric({
  label,
  value,
  accent,
}: {
  label: string;
  value: React.ReactNode;
  accent?: "positive";
}) {
  return (
    <div>
      <div className="text-[11px] text-muted">{label}</div>
      <div className={`mt-0.5 text-lg font-semibold tabular-nums ${accent === "positive" ? "text-positive" : "text-ink"}`}>
        {value}
      </div>
    </div>
  );
}
