"use client";

import { useState } from "react";
import { Explain } from "./Explain";
import { Grade } from "./Grade";
import { num } from "@/lib/format";
import { signed } from "@/lib/selection";
import { at2, fateText, listAt, moved, place } from "@/lib/thresholds";
import type { LossKind, ThresholdsCaseView } from "@/lib/types";

// One question: move the threshold for one model and see which passages come and go.
export function ThresholdQuestion({ view, start, model }: { view: ThresholdsCaseView; start: number | null; model: string | null }) {
  const { question: q, guide } = view;
  const keys = Object.keys(q.setups);
  const [key, setKey] = useState(model && keys.includes(model) ? model : (keys.find((k) => k !== keys[0]) ?? keys[0]));
  const s = q.setups[key];
  const [from, setFrom] = useState(s.cutoff);
  const [to, setTo] = useState(start !== null && start !== s.cutoff ? start : 0.45);
  const [a, b] = [listAt(s, from), listAt(s, to)];
  const change = moved(s, from, to);
  const points = (t: number) => s.points[place(guide.grid, t)];
  const kept = (i: number) => (b.guaranteed.includes(i) ? "kept as its collection's only card" : null);
  const lostGood = Object.entries(s.lost)
    .map(([i, why]) => ({ p: q.passages[Number(i)], why: why as LossKind }))
    .filter((x) => x.p.grade >= 4)
    .sort((x, y) => y.p.scores[key] - x.p.scores[key]);
  const line = (i: number, note: string | null) => {
    const p = q.passages[i];
    return (
      <li key={i} data-testid="passage">
        <Grade g={p.grade} /> <span className="ref">{p.reference ?? p.work}</span>{" "}
        <span className="meta">
          {p.work} · {p.collection} · scored {at2(p.scores[key])}
          {note && ` · ${note}`}
        </span>
      </li>
    );
  };
  const slide = (label: string, id: string, v: number, set: (t: number) => void) => (
    <div className="controls" style={{ margin: "0.25rem 0" }}>
      <label htmlFor={id} style={{ minWidth: "9.5rem" }}>
        {label} <strong>{at2(v)}</strong>
      </label>
      <input id={id} data-testid={id} type="range" min={0} max={guide.grid[guide.grid.length - 1]} step={0.01} value={v} style={{ flex: "1 1 160px" }} onChange={(e) => set(Number(e.target.value))} />
    </div>
  );
  return (
    <>
      <section className="panel">
        <div className="controls">
          <label>
            Model{" "}
            <select value={key} data-testid="question-model" style={{ maxWidth: "100%" }} onChange={(e) => setKey(e.target.value)}>
              {keys.map((k) => (
                <option key={k} value={k}>
                  {guide.titles[k] ?? k}
                </option>
              ))}
            </select>
          </label>
        </div>
        {slide("From threshold", "from", from, setFrom)}
        {slide("To threshold", "to", to, setTo)}
        <p data-testid="summary">
          <strong>
            {a.shown.length} → {b.shown.length} cards
          </strong>
          : {change.gained.length} gained, {change.lost.length} lost, {change.kept} kept. Points from the passages {num(points(from))} → {num(points(to))} of 75 (
          {signed(points(to) - points(from))}).
        </p>
      </section>
      <div className="grid" style={{ marginTop: "1rem" }}>
        <section className="panel" data-testid="gained">
          <h3>Gained ({change.gained.length})</h3>
          {change.gained.length ? <ol className="cards">{change.gained.map((i) => line(i, a.why[i] ? `before: ${fateText(a.why[i])}` : null))}</ol> : <p className="small muted">Nothing new is shown.</p>}
        </section>
        <section className="panel" data-testid="lost">
          <h3>Lost ({change.lost.length})</h3>
          {change.lost.length ? <ol className="cards">{change.lost.map((i) => line(i, b.why[i] ? fateText(b.why[i]) : null))}</ol> : <p className="small muted">Nothing is taken away.</p>}
        </section>
      </div>
      <Explain>
        <p>
          The number in the coloured box is the judge&apos;s grade, 0 to 4; it does not depend on the threshold. Lowering the threshold does not show every passage
          that now passes: each collection and each work still has its limit. A collection with nothing above the threshold keeps one card if its best passage scores{" "}
          {at2(guide.place_kept_from)} or more.
        </p>
      </Explain>
      <h2>The whole list at {at2(to)}</h2>
      <ol className="cards panel" data-testid="whole-list">
        {b.shown.map((i) => line(i, [change.gained.includes(i) ? "new" : null, kept(i)].filter(Boolean).join(" · ") || null))}
      </ol>
      <h2>Exceptional passages not shown at {at2(s.cutoff)}</h2>
      {lostGood.length ? (
        <ol className="cards panel" data-testid="exceptional-lost">
          {lostGood.map(({ p, why }) => (
            <li key={p.passage_id}>
              <Grade g={p.grade} /> <span className="ref">{p.reference ?? p.work}</span>{" "}
              <span className="meta">
                {p.work} · {p.collection} · scored {at2(p.scores[key])}
              </span>
              <div className="small">{guide.losses[why]}.</div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="small muted">None: every exceptional passage this model was offered is shown.</p>
      )}
    </>
  );
}
