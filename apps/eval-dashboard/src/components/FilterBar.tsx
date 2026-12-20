"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

// Filters applied before the frontier (correctness, budget) and the compared arms (cohort).
// Kept in the URL like the profile; the cohort follows you to every tab, the filters are the
// Overview's. Clear drops them all. The checkboxes answer at once (local state); the page
// remounts this bar with the server's values when the URL changes (key={query}).
export function FilterBar({
  arms,
  filters,
  cohort,
}: {
  arms: string[];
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
  const go = (next: URLSearchParams) =>
    router.replace(`${path}${next.toString() ? `?${next}` : ""}`, { scroll: false });
  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params.toString());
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
    const next = new URLSearchParams(params.toString());
    if (list.length === 0 || list.length === arms.length) next.delete("arms");
    else next.set("arms", list.join(","));
    const b = next.get("baseline");
    if (b && list.length && !list.includes(b)) next.delete("baseline");
    go(next);
  };
  const active = ["blocked", "cost_cap", "latency_cap", "arms"].some((k) => params.get(k));
  const num = (v: string) => v === "" || (Number.isFinite(Number(v)) && Number(v) >= 0);
  return (
    <section className="explore off" aria-label="Filters before the frontier" data-testid="filter-bar">
      <div className="controls">
        <strong>Filters</strong>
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
          set aside arms with promotion blocks
        </label>
        <label>
          cost cap $
          <input
            type="number"
            min={0}
            step="any"
            inputMode="decimal"
            value={cost}
            aria-label="Cost cap per attempt in dollars"
            data-testid="filter-cost"
            onChange={(e) => setCost(e.target.value)}
            onBlur={() => (num(cost) ? set("cost_cap", cost) : setCost(params.get("cost_cap") ?? ""))}
            onKeyDown={(e) => {
              if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            }}
          />
        </label>
        <label>
          median time cap ms
          <input
            type="number"
            min={0}
            step="any"
            inputMode="numeric"
            value={latency}
            aria-label="Median time cap in milliseconds"
            data-testid="filter-latency"
            onChange={(e) => setLatency(e.target.value)}
            onBlur={() => (num(latency) ? set("latency_cap", latency) : setLatency(params.get("latency_cap") ?? ""))}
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
            const next = new URLSearchParams(params.toString());
            for (const k of ["blocked", "cost_cap", "latency_cap", "arms"]) next.delete(k);
            go(next);
          }}
        >
          Clear
        </button>
      </div>
      <fieldset className="controls cohort">
        <legend className="small">Compared arms (questions are paired over these)</legend>
        {arms.map((a) => (
          <label key={a}>
            <input
              type="checkbox"
              checked={chosen.includes(a)}
              onChange={() => toggleArm(a)}
              data-testid={`cohort-${a}`}
            />{" "}
            {a}
          </label>
        ))}
      </fieldset>
    </section>
  );
}
