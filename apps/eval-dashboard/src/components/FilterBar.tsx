"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Explain } from "./Explain";

// Filters applied before the frontier (correctness, budget) and the compared arms (cohort).
// Kept in the URL like the profile; the cohort follows you to every tab, the filters are the
// Overview's. Clear drops them all. The controls answer at once (local state) and follow the
// URL when it changes (back, forward, Clear) except a box being typed in. Edits made before the
// last one has reached the URL build on it (`pending`), so a quick second edit never drops one.
export function FilterBar({
  arms,
  filters,
  cohort,
  meanings = {},
}: {
  arms: string[];
  // Each setup's switches in words, by setup id.
  meanings?: Record<string, string>;
  filters: { exclude_blocked: boolean; cost_cap: number | null; latency_cap: number | null };
  cohort: string[];
}) {
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();
  const [cost, setCost] = useState(filters.cost_cap === null ? "" : String(filters.cost_cap));
  const [latency, setLatency] = useState(filters.latency_cap === null ? "" : String(filters.latency_cap));
  const [blocked, setBlocked] = useState(filters.exclude_blocked);
  const [chosen, setChosen] = useState<string[]>(cohort);
  const [editing, setEditing] = useState<"cost" | "latency" | null>(null);
  const shown = params.toString();
  const [seen, setSeen] = useState(shown);
  if (seen !== shown) {
    // The URL moved: show what the server applied, but never overwrite a box mid-edit.
    setSeen(shown);
    setBlocked(filters.exclude_blocked);
    setChosen(cohort);
    if (editing !== "cost") setCost(filters.cost_cap === null ? "" : String(filters.cost_cap));
    if (editing !== "latency") setLatency(filters.latency_cap === null ? "" : String(filters.latency_cap));
  }
  const pending = useRef<URLSearchParams | null>(null);
  useEffect(() => {
    pending.current = null;
  }, [shown]);
  const current = () => new URLSearchParams((pending.current ?? params).toString());
  const go = (next: URLSearchParams) => {
    pending.current = next;
    router.replace(`${path}${next.toString() ? `?${next}` : ""}`, { scroll: false });
  };
  const set = (k: string, v: string | null) => {
    const next = current();
    if (v === null || v === "") next.delete(k);
    else next.set(k, v);
    go(next);
  };
  const toggleArm = (arm: string) => {
    const now = new Set(chosen);
    if (now.has(arm)) now.delete(arm);
    else now.add(arm);
    const list = arms.filter((a) => now.has(a));
    setChosen(list.length ? list : arms);
    // Every arm (or none) is no cohort at all; a baseline outside the cohort is dropped.
    const next = current();
    if (list.length === 0 || list.length === arms.length) next.delete("arms");
    else next.set("arms", list.join(","));
    const b = next.get("baseline");
    if (b && list.length && !list.includes(b)) next.delete("baseline");
    go(next);
  };
  const active = ["blocked", "cost_cap", "latency_cap", "arms"].some((k) => params.get(k));
  const num = (v: string) => v === "" || (Number.isFinite(Number(v)) && Number(v) >= 0);
  return (
    <section className="explore off" aria-label="Set setups aside" data-testid="filter-bar">
      <div className="controls">
        <strong>Set setups aside</strong>
        <label>
          <input
            type="checkbox"
            checked={blocked}
            onChange={(e) => {
              setBlocked(e.target.checked);
              set("blocked", e.target.checked ? "exclude" : null);
            }}
            data-testid="filter-blocked"
          />{" "}
          set aside setups with a problem that rules them out
        </label>
        <label>
          dearer than $
          <input
            type="number"
            min={0}
            step="any"
            inputMode="decimal"
            value={cost}
            aria-label="Set aside setups whose cost per search is above this many dollars"
            data-testid="filter-cost"
            onChange={(e) => setCost(e.target.value)}
            onFocus={() => setEditing("cost")}
            onBlur={() => {
              setEditing(null);
              if (num(cost)) set("cost_cap", cost);
              else setCost(current().get("cost_cap") ?? "");
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            }}
          />
        </label>
        <label>
          slower than (ms)
          <input
            type="number"
            min={0}
            step="any"
            inputMode="numeric"
            value={latency}
            aria-label="Set aside setups whose typical time is above this many milliseconds"
            data-testid="filter-latency"
            onChange={(e) => setLatency(e.target.value)}
            onFocus={() => setEditing("latency")}
            onBlur={() => {
              setEditing(null);
              if (num(latency)) set("latency_cap", latency);
              else setLatency(current().get("latency_cap") ?? "");
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            }}
          />
        </label>
        <button
          type="button"
          disabled={!active}
          data-testid="filter-clear"
          onClick={() => {
            setCost("");
            setLatency("");
            setBlocked(false);
            setChosen(arms);
            const next = current();
            for (const k of ["blocked", "cost_cap", "latency_cap", "arms"]) next.delete(k);
            go(next);
          }}
        >
          Clear
        </button>
        <Explain label="What do these do?">
          A setup set aside stays in the table with the reason, but it is never a best trade-off and never counts as
          beating another. &quot;Dearer than&quot; uses the cost per search; &quot;slower than&quot; uses the typical
          (middle) time. Clear puts everything back.
        </Explain>
      </div>
      <fieldset className="controls cohort">
        <legend className="small">
          Setups to compare. Untick one to leave it out of every view; setups are then compared on the questions the
          ticked ones all answered, so the list of shared questions can grow. Grades stay the same.
        </legend>
        {arms.map((a) => (
          <label key={a}>
            <input
              type="checkbox"
              checked={chosen.includes(a)}
              onChange={() => toggleArm(a)}
              data-testid={`cohort-${a}`}
            />{" "}
            {a}
            {meanings[a] ? <span className="small muted"> ({meanings[a]})</span> : null}
          </label>
        ))}
      </fieldset>
    </section>
  );
}
