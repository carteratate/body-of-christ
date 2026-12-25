"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Explain } from "./Explain";
import { COMPONENT_KEYS, num } from "@/lib/format";
import { EXPLORING_NOTE, PART, PART_MATH } from "@/lib/plain";
import { VERDICT_TEXT, range, signed, verdict } from "@/lib/selection";
import type { SelectionWeights, WeightView } from "@/lib/types";
import { changes, comparable, presetOf, scaled, standings, totalOf, type Weights } from "@/lib/weights";

const WAIT = 400; // ms after the last change before the ranges are worked out
const percent = (w: Weights) => scaled(w, 100, 0);

// The overall score under weights the reader chooses. Scores and places follow every movement;
// the ranges are asked for once the controls rest. Nothing is saved anywhere.
export function WeightsPanel({
  runId,
  data,
  arms,
  start,
  baseline: TODAY = "B-production",
}: {
  runId: string;
  data: SelectionWeights;
  arms: { arm_id: string; label: string }[];
  start: string | null;
  /** The setup every other is compared with. */
  baseline?: string;
}) {
  const official = data.presets.original.weights;
  const [raw, setRaw] = useState<Weights>(() => percent((data.presets[start ?? ""] ?? data.presets.original).weights));
  const ids = useMemo(() => arms.map((a) => a.arm_id), [arms]);
  const label = (id: string) => arms.find((a) => a.arm_id === id)?.label ?? id;
  const [pair, setPair] = useState<[string, string]>(() => [
    ids.includes(TODAY) ? TODAY : ids[0],
    ids.includes("C5-guarantee-only") ? "C5-guarantee-only" : ids.includes("C4-relaxed") ? "C4-relaxed" : ids[ids.length - 1],
  ]);

  const total = totalOf(raw);
  const usable = total > 0;
  const w = useMemo(() => (usable ? scaled(raw) : official), [raw, usable, official]);
  const preset = presetOf(raw);
  const exploring = preset !== "original";
  const rows = useMemo(() => comparable(data.rows, ids), [data.rows, ids]);
  const now = useMemo(() => standings(rows, ids, w), [rows, ids, w]);
  const was = useMemo(() => new Map(standings(rows, ids, official).map((s) => [s.arm, s])), [rows, ids, official]);
  const each = useMemo(() => changes(rows, pair[0], pair[1], w), [rows, pair, w]);

  // An answer is kept with the weights it is for, so a range never stands beside other weights.
  const query = useMemo(() => new URLSearchParams(COMPONENT_KEYS.map((k) => [k, String(w[k])])).toString(), [w]);
  const [answer, setAnswer] = useState<{ query: string; view?: WeightView; error?: string } | null>(null);
  useEffect(() => {
    if (!exploring) return;
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      try {
        const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/selection/weights?${query}`, { signal: ctrl.signal });
        const body = await res.json();
        if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : res.statusText);
        setAnswer({ query, view: (body as SelectionWeights).view });
      } catch (e) {
        if (!ctrl.signal.aborted) setAnswer({ query, error: e instanceof Error ? e.message : String(e) });
      }
    }, WAIT);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [query, runId, exploring]);
  const settled = exploring ? (answer?.query === query ? answer : null) : { view: data.view, error: undefined };
  const view = settled?.view ?? null;
  const against = new Map(view?.setups.map((s) => [s.arm_id, s.against_production]) ?? []);
  const agree = view
    ? Object.values(view.agreement).reduce(
        (t, a) => ({ same: t.same + a.same, opposite: t.opposite + a.opposite, level: t.level + a.score_level }),
        { same: 0, opposite: 0, level: 0 },
      )
    : null;
  const set = (k: keyof Weights, v: number) =>
    setRaw((r) => ({ ...r, [k]: Number.isFinite(v) ? Math.min(100, Math.max(0, Math.round(v))) : 0 }));

  if (!rows.length) return <p className="empty">Needs questions where every setup is fully graded.</p>;
  return (
    <section className={`explore ${exploring ? "" : "off"}`} aria-label="Weigh the score yourself" data-testid="weights-panel">
      <div className="controls">
        {exploring ? (
          <span className="explore-label" data-testid="weights-exploring">
            WHAT-IF · {EXPLORING_NOTE}
          </span>
        ) : (
          <span className="muted small" data-testid="weights-official">
            These are the official weights and the experiment&apos;s official scores.
          </span>
        )}
        <button type="button" data-testid="weights-reset" disabled={!exploring && total === 100} onClick={() => setRaw(percent(official))}>
          Reset to the official weights
        </button>
      </div>
      <div className="controls" role="group" aria-label="Ready-made weights">
        {Object.entries(data.presets).map(([k, p]) => (
          <button key={k} type="button" aria-pressed={preset === k} data-testid={`weights-${k}`} onClick={() => setRaw(percent(p.weights))}>
            {p.label}
          </button>
        ))}
        <span className="small muted">{preset ? data.presets[preset].plain : "Your own weights."}</span>
      </div>
      <div className="weights">
        {COMPONENT_KEYS.map((k) => (
          <div key={k} className="weight">
            <label htmlFor={`w-${k}`}>{PART[k].name}</label>
            <input
              id={`w-${k}`}
              type="range"
              min={0}
              max={100}
              step={1}
              value={raw[k]}
              data-testid={`slide-${k}`}
              aria-valuetext={`${raw[k]}%`}
              onChange={(e) => set(k, Number(e.target.value))}
            />
            <input
              type="number"
              min={0}
              max={100}
              step={1}
              inputMode="numeric"
              value={raw[k]}
              data-testid={`number-${k}`}
              aria-label={`Weight of ${PART[k].name}, in percent`}
              onChange={(e) => set(k, Number(e.target.value))}
            />
            <span className="small muted">%{exploring && ` (official ${Math.round(official[k] * 100)}%)`}</span>
          </div>
        ))}
      </div>
      <div className="controls">
        <span className={total === 100 ? "small" : "small explore-label"} data-testid="weights-total">
          Total: {total}%.{" "}
          {!usable
            ? "Give at least one part some weight. The official scores are shown until then."
            : total !== 100 && "The scores below use the same proportions, scaled to 100%."}
        </span>
        {usable && total !== 100 && (
          <button type="button" data-testid="weights-scale" onClick={() => setRaw(percent(raw))}>
            Scale to 100%
          </button>
        )}
      </div>

      <div className="scroll">
        <table className="wrap-head" data-testid="weights-standings">
          <thead>
            <tr>
              <th className="n">Place</th>
              <th>Setup</th>
              <th className="n">Score with these weights</th>
              {exploring && <th className="n">Official score (place)</th>}
              <th className="n">Against {ids.includes(TODAY) && TODAY !== "B-production" ? label(TODAY) : "production"}</th>
              <th>How sure</th>
              <th>Where the points come from</th>
            </tr>
          </thead>
          <tbody>
            {now.map((s) => {
              const o = was.get(s.arm)!;
              const d = against.get(s.arm);
              const gap = now.find((x) => x.arm === TODAY);
              return (
                <tr key={s.arm} data-testid={`standing-${s.arm}`}>
                  <td className="n">{s.place}</td>
                  <td className="arm-meaning">{label(s.arm)}</td>
                  <td className="n">
                    <strong>{num(s.score)}</strong>
                  </td>
                  {exploring && (
                    <td className="n">
                      {num(o.score)} ({o.place})
                    </td>
                  )}
                  <td className="n">
                    {s.arm === TODAY || !gap ? "—" : signed(s.score - gap.score)}
                    {d && <div className="small muted">{range(d.interval)}</div>}
                  </td>
                  <td className="sure small">
                    {s.arm === TODAY ? "" : d ? VERDICT_TEXT[verdict(d.n, d.interval, d.strict_interval)] : "working it out…"}
                  </td>
                  <td>
                    <div className="stack" role="img" aria-label={COMPONENT_KEYS.map((k) => `${PART[k].name} ${num(s.points[k])}`).join(", ")}>
                      {COMPONENT_KEYS.map((k) => (
                        <span key={k} className={`part-${k}`} style={{ width: `${s.points[k]}%` }} title={`${PART[k].name}: ${num(s.points[k])} points`} />
                      ))}
                    </div>
                    <div className="small muted nums">
                      {COMPONENT_KEYS.map((k) => (
                        <span key={k}>
                          <i className={`key part-${k}`} /> {num(s.points[k])}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="small muted nums">
        {COMPONENT_KEYS.map((k) => (
          <span key={k}>
            <i className={`key part-${k}`} /> {PART[k].name}
          </span>
        ))}
      </p>
      {settled?.error && <p className="error">The ranges could not be worked out: {settled.error}</p>}
      {agree && (
        <p className="small" data-testid="weights-agreement">
          Where the judge steadily preferred one of two lists, these weights score that list higher {agree.same} times, lower {agree.opposite},
          and level {agree.level}. The same judge also graded the lists, so this is not a second opinion.{" "}
          {exploring &&
            (view!.winner_changes.length
              ? `The top setup changes on ${view!.winner_changes.length} of ${view!.questions} questions; on ${view!.winner_changes.filter((m) => m.level).length} of those the two were within half a point.`
              : `The top setup is the same on all ${view!.questions} questions.`)}
        </p>
      )}

      <Explain label="How each comparison looks with these weights" testid="weights-comparisons">
        {view ? (
          <div className="scroll">
            <table className="wrap-head">
              <thead>
                <tr>
                  <th>What is being asked</th>
                  <th className="n">Change</th>
                  <th>How sure</th>
                  <th className="n">Better / same / worse</th>
                </tr>
              </thead>
              <tbody>
                {view.comparisons.map((c) => (
                  <tr key={`${c.first}>${c.second}`}>
                    <td className="arm-meaning">{c.asks}</td>
                    <td className="n">
                      {signed(c.mean)}
                      <div className="small muted">{range(c.interval)}</div>
                    </td>
                    <td className="sure">{VERDICT_TEXT[verdict(c.n, c.interval, c.strict_interval)]}</td>
                    <td className="n">
                      {c.wins} / {c.ties} / {c.losses}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>Working out the ranges for these weights…</p>
        )}
        <p>The likely ranges are worked out afresh for these weights. Official ranges are never reused.</p>
      </Explain>

      <Explain label="Question by question" testid="weights-questions">
        <div className="controls">
          {([0, 1] as const).map((i) => (
            <label key={i}>
              {i ? "to" : "From"}
              <select value={pair[i]} onChange={(e) => setPair((p) => (i ? [p[0], e.target.value] : [e.target.value, p[1]]))}>
                {arms.map((a) => (
                  <option key={a.arm_id} value={a.arm_id}>
                    {a.label}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        <div className="scroll">
          <table className="wrap-head">
            <thead>
              <tr>
                <th>Question</th>
                <th className="n">From</th>
                <th className="n">To</th>
                <th className="n">Change</th>
                {exploring && <th className="n">Change, official weights</th>}
              </tr>
            </thead>
            <tbody>
              {each.map((q) => (
                <tr key={q.case_id}>
                  <td className="arm-meaning">
                    <Link href={`/runs/${encodeURIComponent(runId)}/selection/${encodeURIComponent(q.case_id)}?${new URLSearchParams({ setup: pair[1], against: pair[0] })}`}>{q.question}</Link>
                  </td>
                  <td className="n">{num(q.from)}</td>
                  <td className="n">{num(q.to)}</td>
                  <td className="n">{signed(q.by)}</td>
                  {exploring && <td className="n">{signed(q.official)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Explain>

      <Explain label="What does each part measure, and what does more weight reward?" testid="weights-parts">
        <ul>
          {COMPONENT_KEYS.map((k) => (
            <li key={k}>
              <strong>{PART[k].name}</strong>: {PART[k].help} <span className="muted">{PART_MATH[k].formula}</span> More weight rewards{" "}
              {PART_MATH[k].rewards}
            </li>
          ))}
        </ul>
      </Explain>
    </section>
  );
}
