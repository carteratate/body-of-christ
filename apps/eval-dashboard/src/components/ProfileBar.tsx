"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { COMPONENT_KEYS, DEFAULT_WEIGHTS } from "@/lib/format";

const defaults = () => Object.fromEntries(COMPONENT_KEYS.map((k) => [k, String(DEFAULT_WEIGHTS[k])]));

// The scoring profile for every view, kept in the URL and never saved. A change recomputes
// rankings, intervals and the frontier from the same records; the server says whether the
// result is exploratory.
export function ProfileBar({
  exploratory,
  arms,
  baseline,
}: {
  exploratory: boolean;
  arms: string[];
  baseline: string | null;
}) {
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();
  const [draft, setDraft] = useState<Record<string, string>>(() => ({
    ...defaults(),
    ...Object.fromEntries(COMPONENT_KEYS.flatMap((k) => (params.get(k) ? [[k, params.get(k) as string]] : []))),
  }));
  const apply = (next: URLSearchParams) =>
    router.replace(`${path}${next.toString() ? `?${next}` : ""}`, { scroll: false });
  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params.toString());
    if (v === null || v === "") next.delete(k);
    else next.set(k, v);
    apply(next);
  };
  return (
    <section className={`explore ${exploratory ? "" : "off"}`} aria-label="Scoring profile" data-testid="profile-bar">
      <div className="controls">
        <strong>Profile</strong>
        {exploratory ? (
          <span className="explore-label" data-testid="exploratory-label">
            EXPLORATORY · local only, not saved, not a frozen result
          </span>
        ) : (
          <span className="muted small">Frozen profile. Change a weight to explore.</span>
        )}
        <button
          type="button"
          data-testid="reset"
          disabled={!params.toString()}
          onClick={() => {
            setDraft(defaults());
            apply(new URLSearchParams());
          }}
        >
          Reset
        </button>
      </div>
      <div className="controls">
        {COMPONENT_KEYS.map((k) => (
          <label key={k}>
            {k}
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              inputMode="decimal"
              value={draft[k]}
              aria-label={`Weight of ${k}`}
              data-testid={`weight-${k}`}
              onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))}
              onBlur={() => {
                const v = Number(draft[k]);
                if (draft[k] !== "" && Number.isFinite(v) && v >= 0 && v <= 1) set(k, String(v));
                else setDraft((d) => ({ ...d, [k]: params.get(k) ?? defaults()[k] }));
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") (e.target as HTMLInputElement).blur();
              }}
            />
          </label>
        ))}
        <label>
          P
          <select
            value={params.get("signal") ?? "original"}
            aria-label="Signal variant"
            onChange={(e) => set("signal", e.target.value === "original" ? null : e.target.value)}
          >
            <option value="original">original</option>
            <option value="position">position-weighted</option>
          </select>
        </label>
        <label>
          Baseline
          <select
            value={params.get("baseline") ?? baseline ?? ""}
            aria-label="Baseline arm"
            onChange={(e) => set("baseline", e.target.value)}
          >
            {arms.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </label>
      </div>
    </section>
  );
}
