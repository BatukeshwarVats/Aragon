"use client";

import { useState } from "react";

export function PageHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
  tone?: "default" | "positive" | "warning" | "danger";
}) {
  const toneColor = {
    default: "text-ink",
    positive: "text-positive",
    warning: "text-warning",
    danger: "text-danger",
  }[tone];
  return (
    <div className="card p-5">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className={`mt-2 text-3xl font-semibold tabular-nums ${toneColor}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function Panel({
  title,
  children,
  right,
}: {
  title: string;
  children: React.ReactNode;
  right?: React.ReactNode;
}) {
  return (
    <div className="card p-5">
      <div className="mb-4 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-ink">{title}</h3>
        {right}
      </div>
      {children}
    </div>
  );
}

export function UploadButton({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "info" | "err" } | null>(null);

  async function handle(e: React.ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    const files = input.files;
    if (!files || !files.length) return;
    setBusy(true);
    setMsg(null);
    try {
      const { api } = await import("@/lib/api");
      const res = await api.upload(files);
      const added = res.results
        .filter((r: any) => r.status === "ingested")
        .reduce((s: number, r: any) => s + r.conversations, 0);
      const dup = res.results.filter((r: any) => r.status === "already_ingested").length;
      if (added > 0) {
        setMsg({ text: `✓ Added ${added} new conversation${added > 1 ? "s" : ""}${dup ? ` (${dup} file already loaded)` : ""}`, tone: "ok" });
      } else if (dup > 0) {
        setMsg({ text: "Already loaded — these conversations are already in the dashboard. Use “Clear data” to start fresh.", tone: "info" });
      } else {
        setMsg({ text: "No conversations found in that file.", tone: "info" });
      }
      onDone();
    } catch (err: any) {
      setMsg({ text: `Upload failed: ${err.message}`, tone: "err" });
    } finally {
      setBusy(false);
      input.value = ""; // allow re-selecting the same file
    }
  }

  const toneClass = { ok: "text-positive", info: "text-muted", err: "text-danger" };

  return (
    <div className="flex items-center gap-3">
      {msg && <span className={`max-w-xs text-right text-xs ${toneClass[msg.tone]}`}>{msg.text}</span>}
      {/* Bulletproof: a real <input type=file> overlaid (opacity-0) ON TOP of the styled
          button. A click lands on the actual input element, so the OS picker always opens —
          no <label> proxy, no programmatic .click(), nothing that can get "unbound". */}
      <div className="relative inline-flex">
        <span
          aria-hidden
          className={`pointer-events-none rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white transition ${busy ? "opacity-60" : ""}`}
        >
          {busy ? "Uploading…" : "Upload JSON"}
        </span>
        <input
          type="file"
          accept=".json,application/json"
          multiple
          onChange={handle}
          disabled={busy}
          aria-label="Upload JSON"
          className="absolute inset-0 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
        />
      </div>
    </div>
  );
}

export function ClearButton({ onDone }: { onDone: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  async function clear() {
    setBusy(true);
    try {
      const { api } = await import("@/lib/api");
      await api.reset();
      setConfirming(false);
      onDone();
    } catch (e: any) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (confirming) {
    return (
      <div className="flex items-center gap-2">
        <span className="text-xs text-muted">Clear all uploaded data?</span>
        <button
          onClick={clear}
          disabled={busy}
          className="rounded-xl bg-danger px-3 py-2 text-sm font-medium text-white transition hover:bg-danger/90 disabled:opacity-60"
        >
          {busy ? "Clearing…" : "Yes, clear"}
        </button>
        <button
          onClick={() => setConfirming(false)}
          className="rounded-xl border border-border px-3 py-2 text-sm text-muted hover:text-ink"
        >
          Cancel
        </button>
      </div>
    );
  }
  return (
    <button
      onClick={() => setConfirming(true)}
      className="rounded-xl border border-border bg-surface-2 px-3.5 py-2.5 text-sm text-muted transition hover:border-danger/50 hover:text-danger"
    >
      Clear data
    </button>
  );
}

export function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="card grid place-items-center px-6 py-20 text-center">
      <div className="max-w-md">
        <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-surface-2 text-2xl text-accent-soft">
          ⤓
        </div>
        <h3 className="text-lg font-semibold">{title}</h3>
        <p className="mt-2 text-sm text-muted">{body}</p>
      </div>
    </div>
  );
}
