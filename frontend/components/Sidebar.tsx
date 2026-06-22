"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const nav: { href: string; label: string; icon: string; soon?: boolean }[] = [
  { href: "/", label: "Overview", icon: "◳" },
  { href: "/agents", label: "Agent Performance", icon: "◑" },
  { href: "/insights", label: "Org & Product Insights", icon: "✦" },
  { href: "/chat", label: "Chat with Data", icon: "✦" },
];

export function Sidebar() {
  const path = usePathname();
  return (
    <aside className="hidden w-64 shrink-0 border-r border-border bg-surface/40 px-4 py-6 md:flex md:flex-col">
      <div className="mb-8 px-2">
        <div className="flex items-center gap-2.5">
          <div className="grid h-8 w-8 place-items-center rounded-lg bg-accent/20 text-accent-soft">▲</div>
          <div className="text-sm font-semibold leading-tight">
            Aragon
            <div className="text-[11px] font-normal text-muted">Support Intelligence</div>
          </div>
        </div>
      </div>
      <nav className="flex flex-col gap-1">
        {nav.map((n) => {
          const active = path === n.href;
          return (
            <Link
              key={n.href}
              href={n.href}
              className={`group flex items-center justify-between rounded-xl px-3 py-2.5 text-sm transition ${
                active ? "bg-accent/15 text-ink" : "text-muted hover:bg-surface-2 hover:text-ink"
              }`}
            >
              <span className="flex items-center gap-3">
                <span className={active ? "text-accent-soft" : "text-muted"}>{n.icon}</span>
                {n.label}
              </span>
              {n.soon && <span className="rounded-md bg-surface-2 px-1.5 py-0.5 text-[10px] text-muted">soon</span>}
            </Link>
          );
        })}
      </nav>
      <div className="mt-auto px-2 pt-6 text-[11px] leading-relaxed text-muted">
        Upload Intercom JSON exports to populate the dashboard. Re-uploads dedupe automatically.
      </div>
    </aside>
  );
}
