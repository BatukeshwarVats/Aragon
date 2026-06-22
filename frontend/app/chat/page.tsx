"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui";

type Msg = {
  role: "user" | "assistant";
  text: string;
  sources?: { conversation_id: string; score: number; preview: string }[];
};

const SUGGESTIONS = [
  "How many refund requests are there and what causes them?",
  "What features do customers want that we don't have yet?",
  "Which issues take the longest to resolve?",
  "Summarize the most common complaints about photo quality.",
];

export default function ChatPage() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [indexed, setIndexed] = useState<number | null>(null);
  const [indexing, setIndexing] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.indexStatus().then((s) => setIndexed(s.indexed)).catch(() => setIndexed(0));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, busy]);

  async function buildIndex() {
    setIndexing(true);
    try {
      await api.buildIndex();
      const poll = setInterval(async () => {
        const s = await api.indexStatus();
        setIndexed(s.indexed);
        if (!s.running) {
          clearInterval(poll);
          setIndexing(false);
        }
      }, 1500);
    } catch {
      setIndexing(false);
    }
  }

  async function send(q?: string) {
    const question = (q ?? input).trim();
    if (!question || busy) return;
    setInput("");
    setMsgs((m) => [...m, { role: "user", text: question }]);
    setBusy(true);
    try {
      const res = await api.chat(question);
      setMsgs((m) => [...m, { role: "assistant", text: res.answer, sources: res.sources }]);
    } catch (e: any) {
      const text =
        e.message === "index_empty"
          ? "No conversations are indexed yet. Click “Build index” above first."
          : `Something went wrong: ${e.message}`;
      setMsgs((m) => [...m, { role: "assistant", text }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex h-[calc(100vh-3.5rem)] flex-col">
      <PageHeader
        title="Chat with Data"
        subtitle="Ask anything across your uploaded conversations. Answers are grounded in real transcripts and cite their sources."
        action={
          <div className="flex items-center gap-3">
            <span className="chip">{indexed ?? "—"} indexed</span>
            <button
              onClick={buildIndex}
              disabled={indexing}
              className="rounded-xl border border-border bg-surface-2 px-3.5 py-2 text-sm transition hover:bg-surface disabled:opacity-50"
            >
              {indexing ? "Indexing…" : "Build index"}
            </button>
          </div>
        }
      />

      <div className="card flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {msgs.length === 0 && (
            <div className="grid h-full place-items-center text-center">
              <div className="max-w-lg">
                <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-surface-2 text-2xl text-accent-soft">✦</div>
                <h3 className="text-lg font-semibold">Ask about your support data</h3>
                <p className="mt-1 text-sm text-muted">Try one of these:</p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      onClick={() => send(s)}
                      className="rounded-xl border border-border bg-surface-2 px-3 py-2 text-left text-xs text-muted transition hover:border-accent/50 hover:text-ink"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {msgs.map((m, i) => (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm ${
                m.role === "user" ? "bg-accent text-white" : "bg-surface-2 text-ink"
              }`}>
                <div className="whitespace-pre-wrap leading-relaxed">{m.text}</div>
                {m.sources && m.sources.length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-border/60 pt-2.5">
                    <div className="text-[11px] uppercase tracking-wide text-muted">Sources</div>
                    {m.sources.slice(0, 4).map((s) => (
                      <div key={s.conversation_id} className="text-[11px] text-muted">
                        <span className="font-mono text-accent-soft">#{s.conversation_id.slice(-6)}</span>{" "}
                        · {s.preview}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {busy && (
            <div className="flex justify-start">
              <div className="rounded-2xl bg-surface-2 px-4 py-3 text-sm text-muted">Thinking…</div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <div className="border-t border-border p-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
            className="flex gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question about the conversations…"
              className="flex-1 rounded-xl border border-border bg-bg px-4 py-3 text-sm outline-none placeholder:text-muted focus:border-accent/60"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="rounded-xl bg-accent px-5 py-3 text-sm font-medium text-white transition hover:bg-accent/90 disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
