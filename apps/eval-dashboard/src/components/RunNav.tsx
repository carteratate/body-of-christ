import Link from "next/link";
import { TAB_LABEL } from "@/lib/plain";

const TABS = [
  ["", "Overview"],
  ["/quality", "Quality"],
  ["/trace", "Trace"],
  ["/latency", "Latency"],
  ["/cost", "Cost"],
  ["/reliability", "Reliability"],
  ["/citations", "Citations"],
  ["/selection", "Selection"],
] as const;

export type Tab = (typeof TABS)[number][1];

// The views. The scoring profile and baseline travel in the query string, so a
// reweighting follows you from view to view, and Reset (or dropping the query) ends it.
// The Selection tab appears only on a run that has a saved final-selection study.
export function RunNav({
  runId,
  active,
  query,
  selection = false,
}: {
  runId: string;
  active: Tab;
  query: string;
  selection?: boolean;
}) {
  const base = `/runs/${encodeURIComponent(runId)}`;
  return (
    <nav className="tabs" aria-label="Views">
      {TABS.filter(([, label]) => label !== "Selection" || selection).map(([path, label]) => (
        <Link
          key={label}
          href={`${base}${path}${query ? `?${query}` : ""}`}
          aria-current={active === label ? "page" : undefined}
          className={active === label ? "on" : ""}
        >
          {TAB_LABEL[label]}
        </Link>
      ))}
    </nav>
  );
}

// Turns Next's searchParams into the query string the read API takes.
export function toQuery(sp: Record<string, string | string[] | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(sp)) {
    if (typeof v === "string" && v !== "") q.set(k, v);
  }
  return q.toString();
}
