"use client";

import { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtDuration, type Overview, type ReplyDist } from "@/lib/api";
import { PageHeader, StatCard, Panel, UploadButton, ClearButton, EmptyState } from "@/components/ui";
import { VolumeChart, BucketChart, CsatChart } from "@/components/charts";

export default function OverviewPage() {
  const [ov, setOv] = useState<Overview | null>(null);
  const [reply, setReply] = useState<ReplyDist | null>(null);
  const [volume, setVolume] = useState<{ date: string; count: number }[]>([]);
  const [csat, setCsat] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [o, r, v, c] = await Promise.all([
        api.overview(),
        api.replyTimes(),
        api.volume(),
        api.csat(),
      ]);
      setOv(o);
      setReply(r);
      setVolume(v);
      setCsat(c);
    } catch {
      setOv(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const empty = !loading && (!ov || ov.total_conversations === 0);

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle={
          ov && ov.total_conversations > 0
            ? `${ov.total_conversations} conversations · ${fmtDate(ov.date_range[0])} – ${fmtDate(
                ov.date_range[1]
              )}`
            : "Support analytics across your uploaded conversations"
        }
        action={
          <div className="flex items-center gap-2">
            {ov && ov.total_conversations > 0 && <ClearButton onDone={load} />}
            <UploadButton onDone={load} />
          </div>
        }
      />

      {empty ? (
        <EmptyState
          title="No data yet"
          body="Upload one or more Intercom JSON exports to populate the dashboard. Numbers compute instantly — no AI required for these metrics."
        />
      ) : (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatCard label="Conversations" value={ov?.total_conversations ?? "—"} hint={`${ov?.customers ?? 0} customers`} />
            <StatCard label="Avg first reply" value={fmtDuration(ov?.avg_first_reply_sec)} hint={`P90 ${fmtDuration(reply?.p90_sec)}`} />
            <StatCard
              label="Avg CSAT"
              value={ov?.avg_csat ?? "—"}
              hint={`${ov?.rated_count ?? 0} rated`}
              tone={ov?.avg_csat && ov.avg_csat >= 4 ? "positive" : "default"}
            />
            <StatCard
              label="Reopen rate"
              value={ov ? `${Math.round((ov.avg_reopens ?? 0) * 100)}%` : "—"}
              hint="lower is better"
              tone={ov && (ov.avg_reopens ?? 0) < 0.1 ? "positive" : "warning"}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <Panel title="Conversation volume" right={<span className="chip">daily</span>}>
                <VolumeChart data={volume} />
              </Panel>
            </div>
            <Panel
              title="States"
              right={<span className="chip">{ov?.total_conversations ?? 0} total</span>}
            >
              <div className="space-y-3 pt-2">
                <StateBar label="Closed" value={ov?.closed ?? 0} total={ov?.total_conversations ?? 1} color="#34d399" />
                <StateBar label="Open" value={ov?.open ?? 0} total={ov?.total_conversations ?? 1} color="#6d7cff" />
                <StateBar label="Snoozed" value={ov?.snoozed ?? 0} total={ov?.total_conversations ?? 1} color="#fbbf24" />
              </div>
            </Panel>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Panel
              title="First-response time distribution"
              right={<span className="chip">P50 {fmtDuration(reply?.p50_sec)}</span>}
            >
              <BucketChart
                data={Object.entries(reply?.buckets ?? {}).map(([name, value]) => ({ name, value }))}
              />
            </Panel>
            <Panel
              title="CSAT distribution"
              right={<span className="chip">real ratings</span>}
            >
              <CsatChart data={Object.entries(csat).map(([name, value]) => ({ name: `${name}★`, value }))} />
            </Panel>
          </div>
        </div>
      )}
    </>
  );
}

function StateBar({ label, value, total, color }: { label: string; value: number; total: number; color: string }) {
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs">
        <span className="text-muted">{label}</span>
        <span className="tabular-nums text-ink">
          {value} <span className="text-muted">· {pct}%</span>
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-surface-2">
        <div className="h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
      </div>
    </div>
  );
}
