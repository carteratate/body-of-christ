"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Explain } from "./Explain";
import { COMPONENT_KEYS, DEFAULT_WEIGHTS, type ComponentKey } from "@/lib/format";
import { presetOf, scaled, totalOf } from "@/lib/weights";
import {
  COMPARE_WITH_HELP,
  EXPLORING_NOTE,
  PART,
  PRECISION_VARIANT_HELP,
  PRESETS,
  STANDARD_NOTE,
  WEIGHTS_HELP,
} from "@/lib/plain";

const defaults = () => Object.fromEntries(COMPONENT_KEYS.map((k) => [k, String(DEFAULT_WEIGHTS[k])]));

// How the overall score is weighted, for every view, kept in the URL and never saved. A change
// recomputes rankings, ranges and the best-trade-off set from the same records; the server
// says whether the result is a what-if.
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
  const typed = Object.fromEntries(COMPONENT_KEYS.map((k) => [k, Number(draft[k]) || 0])) as Record<ComponentKey, number>;
  const total = totalOf(typed);
  const setAll = (w: Record<ComponentKey, number>) => {
    const next = new URLSearchParams(params.toString());
    for (const k of COMPONENT_KEYS)
      if (w[k] === DEFAULT_WEIGHTS[k]) next.delete(k);
      else next.set(k, String(w[k]));
    setDraft(Object.fromEntries(COMPONENT_KEYS.map((k) => [k, String(w[k])])));
    apply(next);
  };
  return (
    <section
      className={`explore ${exploratory ? "" : "off"}`}
      aria-label="How the score is weighted"
      data-testid="profile-bar"
    >
      <div className="controls">
        <strong>How the overall score is weighted</strong>
        {exploratory ? (
          <span className="explore-label" data-testid="exploratory-label">
            WHAT-IF · {EXPLORING_NOTE}
          </span>
        ) : (
          <span className="muted small">{STANDARD_NOTE}</span>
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
      <div className="controls" role="group" aria-label="Ready-made weights">
        {Object.entries(PRESETS).map(([k, p]) => (
          <button
            key={k}
            type="button"
            aria-pressed={presetOf(typed) === k}
            data-testid={`preset-${k}`}
            onClick={() => setAll(p.weights)}
          >
            {p.label}
          </button>
        ))}
        <span className="small muted" data-testid="weight-total">
          The weights add up to {Math.round(total * 100)}%.
        </span>
        {Math.abs(total - 1) > 1e-6 && total > 0 && (
          <button type="button" data-testid="scale" onClick={() => setAll(scaled(typed, 1, 4))}>
            Scale to 100%
          </button>
        )}
      </div>
      <div className="controls">
        {COMPONENT_KEYS.map((k) => (
          <label key={k} title={PART[k].help}>
            {PART[k].name}
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              inputMode="decimal"
              value={draft[k]}
              aria-label={`Weight of ${PART[k].name}`}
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
          Precision counts
          <select
            value={params.get("signal") ?? "original"}
            aria-label="How precision counts the cards"
            onChange={(e) => set("signal", e.target.value === "original" ? null : e.target.value)}
          >
            <option value="original">every card the same</option>
            <option value="position">top cards count more</option>
          </select>
        </label>
        <label>
          Compare with
          <select
            value={params.get("baseline") ?? baseline ?? ""}
            aria-label="The setup the others are compared with"
            onChange={(e) => set("baseline", e.target.value)}
          >
            {arms.map((a) => (
              <option key={a} value={a}>
                {a === "control" ? "control (today's production)" : a}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Explain label="What do these do?" testid="weights-help">
        <p>{WEIGHTS_HELP}</p>
        <ul>
          {COMPONENT_KEYS.map((k) => (
            <li key={k}>
              <strong>
                {PART[k].name} ({Math.round(DEFAULT_WEIGHTS[k] * 100)}% as standard)
              </strong>
              : {PART[k].help}
            </li>
          ))}
        </ul>
        <p>{PRECISION_VARIANT_HELP}</p>
        <p>
          <strong>Compare with</strong>: {COMPARE_WITH_HELP}
        </p>
      </Explain>
    </section>
  );
}
