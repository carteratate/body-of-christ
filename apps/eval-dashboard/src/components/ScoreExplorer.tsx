"use client";

import { useEffect, useState } from "react";
import { COMPONENT_KEYS, DEFAULT_EXPLORE, type ExploreParams, exploreQuery, isDefault, num } from "@/lib/format";
import { EXPLORING_NOTE, PART, STANDARD_NOTE } from "@/lib/plain";
import type { Explore } from "@/lib/types";

type Frozen = { arm_id: string; label: string; original: number | null; position: number | null };

// Local, exploratory reweighting. Nothing is saved: the state lives in this page only, the
// read API recomputes from the same judgments with the same code as the frozen scores, and
// no model is called. Reset returns to the frozen profile.
export function ScoreExplorer({ runId, frozen, caseId }: { runId: string; frozen: Frozen[]; caseId?: string }) {
  const [params, setParams] = useState<ExploreParams>(DEFAULT_EXPLORE);
  const [yieldText, setYieldText] = useState(String(DEFAULT_EXPLORE.yieldScale));
  // Answers are kept with the query they answer, so a stale one is never shown.
  const [answer, setAnswer] = useState<{ query: string; data?: Explore; error?: string } | null>(null);
  const exploring = !isDefault(params);
  const query = exploreQuery(params);
  const current = exploring && answer?.query === query ? answer : null;
  const result = current?.data ?? null;
  const error = current?.error ?? null;

  useEffect(() => {
    if (!exploring) return;
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/explore?${query}`, { signal: ctrl.signal });
        const body = await res.json();
        if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : res.statusText);
        setAnswer({ query, data: body as Explore });
      } catch (e) {
        if (!ctrl.signal.aborted) setAnswer({ query, error: e instanceof Error ? e.message : String(e) });
      }
    }, 150);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [query, runId, exploring]);

  const value = (armId: string): number | null => {
    if (!result) return null;
    if (caseId) return result.cases.find((c) => c.arm_id === armId && c.case_id === caseId)?.value ?? null;
    return result.arms.find((a) => a.arm_id === armId)?.value ?? null;
  };
  const ranked = [...frozen].sort((a, b) => (value(b.arm_id) ?? -1) - (value(a.arm_id) ?? -1));
  const sum = COMPONENT_KEYS.reduce((s, k) => s + params.weights[k], 0);

  return (
    <section
      className={`explore ${exploring ? "" : "off"}`}
      aria-label="Try other weights for this question"
      data-testid="explorer"
    >
      <div className="controls">
        <strong>Try other weights for this question</strong>
        {exploring ? (
          <span className="explore-label" data-testid="exploratory-label">
            WHAT-IF · {EXPLORING_NOTE}
          </span>
        ) : (
          <span className="muted small">{STANDARD_NOTE} Change a weight to see a what-if.</span>
        )}
        <button
          type="button"
          onClick={() => {
            setParams(DEFAULT_EXPLORE);
            setYieldText(String(DEFAULT_EXPLORE.yieldScale));
          }}
          disabled={!exploring}
          data-testid="reset"
        >
          Reset
        </button>
      </div>
      <div className="controls">
        {COMPONENT_KEYS.map((k) => (
          <label key={k}>
            {PART[k].name}
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={params.weights[k]}
              aria-label={`Weight of ${PART[k].name}`}
              data-testid={`weight-${k}`}
              onChange={(e) => {
                const v = Math.min(1, Math.max(0, Number(e.target.value) || 0));
                setParams((p) => ({ ...p, weights: { ...p.weights, [k]: Number(v.toFixed(4)) } }));
              }}
            />
          </label>
        ))}
        <span className={`small ${Math.abs(sum - 1) > 1e-9 ? "explore-label" : "muted"}`}>
          weights add up to {num(sum, 2)}
        </span>
        <label>
          Precision counts
          <select
            value={params.signal}
            aria-label="How precision counts the cards"
            data-testid="signal"
            onChange={(e) => setParams((p) => ({ ...p, signal: e.target.value as ExploreParams["signal"] }))}
          >
            <option value="original">every card the same</option>
            <option value="position">top cards count more</option>
          </select>
        </label>
        <label>
          Strong passages that earn most of the useful-passages points:
          <input
            type="number"
            min={0.5}
            step={0.5}
            value={yieldText}
            aria-label="How many strong passages earn most of the useful-passages points"
            data-testid="yield-scale"
            onChange={(e) => {
              // Keep what is typed ("0." on the way to "0.5"); apply it once it is a positive number.
              setYieldText(e.target.value);
              const v = Number(e.target.value);
              if (e.target.value !== "" && Number.isFinite(v) && v > 0) setParams((p) => ({ ...p, yieldScale: v }));
            }}
            onBlur={() => setYieldText(String(params.yieldScale))}
          />
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Setup</th>
              <th className="n">Overall score</th>
              <th className="n">Overall, if top cards count more</th>
              <th className="n">{exploring ? "With your weights" : ""}</th>
              <th className="n">{exploring ? "Place" : ""}</th>
            </tr>
          </thead>
          <tbody>
            {frozen.map((f) => (
              <tr key={f.arm_id}>
                <td>
                  {f.arm_id}
                  <div className="muted small arm-meaning">{f.label}</div>
                </td>
                <td className="n">{num(f.original, 2)}</td>
                <td className="n">{num(f.position, 2)}</td>
                <td className="n" data-testid={`explore-q-${f.arm_id}`}>
                  {exploring ? num(value(f.arm_id), 2) : ""}
                </td>
                <td className="n">{exploring && result ? ranked.findIndex((r) => r.arm_id === f.arm_id) + 1 : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        &quot;Overall, if top cards count more&quot; is the score with &quot;Precision counts&quot; set to top cards
        count more. The useful-passages control sets how many strong passages earn most of that part&apos;s points (4 as
        standard): lower it and a setup that shows a few strong passages scores higher. Nothing here is saved.
      </p>
    </section>
  );
}
