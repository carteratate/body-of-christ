"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Explain } from "./Explain";
import { GradeBar, GradeKey, ScoreBars, ThresholdCurves } from "./ThresholdCharts";
import { num } from "@/lib/format";
import { range, signed } from "@/lib/selection";
import { at2, place, shared } from "@/lib/thresholds";
import type { LossKind, ThresholdStudy as Study } from "@/lib/types";

const TABLE = ["points", "exceptional", "strong", "supporting", "weak", "length", "collections", "exceptional_recall", "ndcg3"];
const pct = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? "—" : `${v.toFixed(d)}%`);
const LOSS_ORDER: LossKind[] = ["threshold", "ranking", "rules", "duplicate"];
const LOSS_HEAD: Record<LossKind, string> = { threshold: "The threshold", ranking: "The ranking", rules: "The site's limits", duplicate: "Merged" };

export function ThresholdStudy({ study: d }: { study: Study }) {
  const [cutoff, setCutoff] = useState(d.site_cutoff);
  const [measure, setMeasure] = useState("points");
  const [hidden, setHidden] = useState<string[]>([]);
  const [one, setOne] = useState((d.setups.find((s) => !s.baseline) ?? d.setups[0]).key);
  const order = useMemo(() => d.setups.map((s) => s.key), [d.setups]);
  const visible = d.setups.filter((s) => !hidden.includes(s.key));
  const picked = d.setups.find((s) => s.key === one)!;
  const k = place(d.grid, cutoff);
  const own = (s: Study["setups"][number]) => place(d.grid, s.cutoff);
  const top = Math.max(...d.setups.flatMap((s) => Array.from({ length: 20 }, (_, i) => Object.values(s.meaning.bars).reduce((t, b) => t + b[i], 0))));
  const common = shared(d.setups);
  const widest = Math.max(1, ...picked.admitted.map((a) => a.cards));
  const run = encodeURIComponent(d.run_id);
  const chooser = (id: string) => (
    <label htmlFor={id}>
      Model{" "}
      <select id={id} value={one} data-testid={id} style={{ maxWidth: "100%" }} onChange={(e) => setOne(e.target.value)}>
        {d.setups.map((s) => (
          <option key={s.key} value={s.key}>
            {s.title}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      <section className="panel" data-testid="threshold-picker" style={{ position: "sticky", top: 0, zIndex: 4 }}>
        <div className="controls" style={{ margin: 0 }}>
          <label htmlFor="cutoff">
            <strong>Threshold {at2(cutoff)}</strong>
          </label>
          <input
            id="cutoff"
            type="range"
            min={0}
            max={d.grid[d.grid.length - 1]}
            step={0.01}
            value={cutoff}
            data-testid="cutoff"
            style={{ flex: "1 1 180px" }}
            aria-valuetext={`Passages need a score of ${at2(cutoff)}`}
            onChange={(e) => setCutoff(Number(e.target.value))}
          />
          <button type="button" disabled={cutoff === d.site_cutoff} onClick={() => setCutoff(d.site_cutoff)} data-testid="cutoff-reset">
            Back to the site&apos;s {at2(d.site_cutoff)}
          </button>
        </div>
        <p className="small muted" style={{ margin: "0.25rem 0 0" }}>
          A passage scoring {at2(cutoff)} or more can be shown. Everything on this page marked “at the threshold” follows this control. Nothing is saved.
        </p>
      </section>

      <h2>What each threshold does</h2>
      <div className="controls">
        <label>
          Measure{" "}
          <select value={measure} data-testid="measure" style={{ maxWidth: "100%" }} onChange={(e) => setMeasure(e.target.value)}>
            {Object.entries(d.measures).map(([key, m]) => (
              <option key={key} value={key}>
                {m.label} ({m.unit})
              </option>
            ))}
          </select>
        </label>
        {d.setups.map((s) => (
          <label key={s.key} className="small">
            <input
              type="checkbox"
              checked={!hidden.includes(s.key)}
              onChange={(e) => setHidden((h) => (e.target.checked ? h.filter((x) => x !== s.key) : visible.length > 1 ? [...h, s.key] : h))}
            />{" "}
            {s.title}
          </label>
        ))}
      </div>
      <p className="small">
        <strong>{d.measures[measure].label}:</strong> {d.measures[measure].plain}
        {d.measures[measure].better === "up" && " Higher is better."}
        {d.measures[measure].better === "down" && " Lower is better."} Averages over {d.questions.length} questions. Point at the chart to read it; click to move the threshold.
      </p>
      <div className="panel">
        <ThresholdCurves
          grid={d.grid}
          setups={visible}
          order={order}
          measure={{ key: measure, ...d.measures[measure] }}
          cutoff={cutoff}
          limit={d.possible[measure] ?? null}
          onPick={setCutoff}
        />
        {d.possible[measure] !== null && d.possible[measure] !== undefined && (
          <p className="small muted">
            If the candidates were ordered perfectly by their grades, the site&apos;s rules would give {num(d.possible[measure])} here (at the site&apos;s threshold).
          </p>
        )}
      </div>

      <h2>The trade-off at {at2(cutoff)}</h2>
      <p className="small">Averages for one question&apos;s list. The small number is the change from the threshold the run used.</p>
      <div className="scroll">
        <table className="wrap-head" data-testid="at-threshold">
          <thead>
            <tr>
              <th>Model</th>
              {TABLE.filter((m) => d.measures[m]).map((m) => (
                <th key={m} className="n">
                  {d.measures[m].label}
                </th>
              ))}
              <th className="n">Candidates that pass</th>
            </tr>
          </thead>
          <tbody>
            {d.setups.map((s) => (
              <tr key={s.key} data-testid={`row-${s.key}`}>
                <td className="arm-meaning">{s.title}</td>
                {TABLE.filter((m) => d.measures[m]).map((m) => {
                  const [now, was] = [s.curves[m]?.[k] ?? null, s.curves[m]?.[own(s)] ?? null];
                  const change = now !== null && was !== null ? now - was : null;
                  return (
                    <td key={m} className="n">
                      {num(now)}
                      {change !== null && Math.abs(change) >= 0.05 && <div className="small muted">{signed(change)}</div>}
                    </td>
                  );
                })}
                <td className="n">{num(s.passing[k])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Explain>
        <ul>
          <li>
            <strong>Points from the passages</strong> are 75 of the overall score&apos;s 100: ranking, useful passages and precision. The other 25 need a
            judge to read the whole list, which was not done at every threshold.
          </li>
          <li>
            A shorter list of good passages scores better on precision by construction, so a small rise in points as lists shrink is weak evidence on its own.
          </li>
          <li>
            <strong>Candidates that pass</strong> is much larger than the cards shown: each collection and each work has a limit, so most passing
            candidates are not shown anyway.
          </li>
          <li>A collection with nothing above the threshold still keeps one card if its best passage scores {at2(d.place_kept_from)} or more.</li>
        </ul>
      </Explain>

      <h2>Which threshold suits each model</h2>
      {common && (
        <p data-testid="shared">
          Any threshold from <strong>{at2(common[0])}</strong> to <strong>{at2(common[1])}</strong> is within {d.setups[0].choice.level_within} points of the best for every model here, so these
          questions do not ask for a different threshold for each.
        </p>
      )}
      <div className="scroll">
        <table className="wrap-head" data-testid="choice">
          <thead>
            <tr>
              <th>Model</th>
              <th className="n">Points now</th>
              <th className="n">Best threshold</th>
              <th className="n">Points there</th>
              <th>Just as good</th>
              <th>Gain on questions it was not chosen on</th>
              <th className="n">Better in random halves</th>
              <th className="n">Best possible, question by question</th>
              <th className="n">Lists as long as today&apos;s</th>
            </tr>
          </thead>
          <tbody>
            {d.setups.map((s) => (
              <tr key={s.key}>
                <td className="arm-meaning">{s.title}</td>
                <td className="n">
                  {num(s.choice.at_now)} <div className="small muted">at {at2(s.choice.now)}</div>
                </td>
                <td className="n">
                  <button type="button" onClick={() => setCutoff(s.choice.best)} title="Move the page's threshold here">
                    {at2(s.choice.best)}
                  </button>
                </td>
                <td className="n">{num(s.choice.at_best)}</td>
                <td>
                  {at2(s.choice.level[0])} to {at2(s.choice.level[1])}
                </td>
                <td>
                  {s.choice.left_out ? signed(s.choice.left_out.mean) : "—"}
                  {s.choice.left_out?.interval && <div className="small muted">{range(s.choice.left_out.interval as [number, number])}</div>}
                </td>
                <td className="n">{pct(s.choice.halves?.better)}</td>
                <td className="n">{num(s.choice.perfect)}</td>
                <td className="n">{s.as_long === null ? "—" : at2(s.as_long)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Explain>
        <ul>
          <li>
            <strong>Just as good:</strong> the stretch of thresholds within {d.setups[0].choice.level_within} points of the best. A wide stretch is a safe choice; a narrow one may be luck.
          </li>
          <li>
            <strong>Gain on questions it was not chosen on:</strong> the best threshold is picked without one question (and its close relatives), then
            read on that question, for each in turn. The range shows how far the average moves when the questions are drawn again; one that includes 0 is no clear gain.
          </li>
          <li>
            <strong>Better in random halves:</strong> how often a threshold picked on half the questions beat today&apos;s on the other half.
          </li>
          <li>
            <strong>Best possible, question by question:</strong> the points if someone picked the ideal threshold for each question with the grades in
            hand. No rule for choosing thresholds can beat it, so what still separates two models here is how they order passages.
          </li>
          <li>
            <strong>Lists as long as today&apos;s:</strong> the threshold that gives each model lists as long as production&apos;s.
          </li>
        </ul>
      </Explain>

      <h2>What the scores mean</h2>
      <p className="small">
        Every candidate passage, by the score the model gave it and the grade the judge gave it. Readers see this score on each card as a percentage. The dashed
        line is the threshold above.
      </p>
      <GradeKey />
      <div className="grid" data-testid="score-bars">
        {d.setups.map((s) => (
          <figure key={s.key} className="panel" style={{ margin: 0 }}>
            <figcaption>
              <strong>{s.title}</strong>
            </figcaption>
            <ScoreBars setup={s} cutoff={cutoff} top={top} />
          </figure>
        ))}
      </div>
      <h3>The usual score of each grade</h3>
      <div className="scroll">
        <table className="wrap-head" data-testid="grade-scores">
          <thead>
            <tr>
              <th>Model</th>
              {[4, 3, 2, 1, 0].map((g) => (
                <th key={g} className="n">
                  Grade {g}
                </th>
              ))}
              <th className="n">Strong passages above weaker ones</th>
              <th className="n">Different scores used on a question</th>
            </tr>
          </thead>
          <tbody>
            {d.setups.map((s) => (
              <tr key={s.key}>
                <td className="arm-meaning">{s.title}</td>
                {[4, 3, 2, 1, 0].map((g) => {
                  const x = s.meaning.grades.find((y) => y.grade === g);
                  return (
                    <td key={g} className="n">
                      {x?.median === null || !x ? "—" : at2(x.median)}
                      {x && x.low !== null && x.high !== null && (
                        <div className="small muted">
                          {at2(x.low)}–{at2(x.high)}
                        </div>
                      )}
                    </td>
                  );
                })}
                <td className="n">{pct(s.ability.strong, 1)}</td>
                <td className="n">{num(s.ability.different_scores, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Explain>
        <p>
          The large number is the middle score; eight in ten passages of that grade lie between the two small ones. “Strong passages above weaker ones” takes a strong or
          exceptional passage and a weaker one from the same question and asks how often the better one has the higher score: 50% is guessing, 100% is perfect. No
          threshold and no rescaling of the scores can change it, so it is a clean measure of how well a model orders passages.
        </p>
      </Explain>

      <h2>One model, step by step</h2>
      <div className="controls">{chooser("one-model")}</div>
      <div className="grid">
        <section className="panel">
          <h3>What a score of … is worth</h3>
          <div className="scroll">
            <table data-testid="bands">
              <thead>
                <tr>
                  <th>Score</th>
                  <th className="n">Candidates</th>
                  <th className="n">Worth reading</th>
                  <th className="n">Strong or better</th>
                  <th className="n">Exceptional</th>
                </tr>
              </thead>
              <tbody>
                {[...picked.meaning.bands].reverse().map((b) => (
                  <tr key={b.from}>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {b.from.toFixed(1)}–{b.to.toFixed(1)}
                    </td>
                    <td className="n">{b.n}</td>
                    <td className="n">{pct(b.supporting)}</td>
                    <td className="n">{pct(b.strong)}</td>
                    <td className="n">{pct(b.exceptional)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">Worth reading means graded 2 or more; strong or better, 3 or more.</p>
        </section>
        <section className="panel">
          <h3>What each lower step lets in</h3>
          <div className="scroll">
            <table data-testid="admitted">
              <thead>
                <tr>
                  <th>From → to</th>
                  <th className="n">New cards</th>
                  <th>Their grades</th>
                  <th className="n">Worth reading</th>
                  <th className="n">Strong or better</th>
                </tr>
              </thead>
              <tbody>
                {picked.admitted.map((a) => (
                  <tr key={a.from} style={cutoff > a.to - 0.001 && cutoff < a.from - 0.001 ? { background: "color-mix(in srgb, var(--accent) 10%, transparent)" } : undefined}>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {at2(a.from)} → {at2(a.to)}
                    </td>
                    <td className="n">{a.cards}</td>
                    <td>
                      <GradeBar grades={a.grades} scale={widest} />
                    </td>
                    <td className="n">{pct(a.worth_reading)}</td>
                    <td className="n">{pct(a.strong)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            Cards over all {d.questions.length} questions that appear when the threshold drops by one step. They are what the lower threshold really buys, after the site&apos;s limits.
          </p>
        </section>
      </div>

      <h2>Why good passages are not shown</h2>
      <p className="small">At the threshold the run used. Each passage left out is counted under one cause.</p>
      <div className="scroll">
        <table className="wrap-head" data-testid="losses">
          <thead>
            <tr>
              <th>Model</th>
              <th>Passages</th>
              <th className="n">Offered</th>
              <th className="n">Shown</th>
              {LOSS_ORDER.map((w) => (
                <th key={w} className="n">
                  {LOSS_HEAD[w]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.setups.flatMap((s) =>
              (["4", "3"] as const).map((g) => (
                <tr key={`${s.key}-${g}`}>
                  <td className="arm-meaning">{s.title}</td>
                  <td>{g === "4" ? "Exceptional" : "Strong"}</td>
                  <td className="n">{s.lost[g].offered}</td>
                  <td className="n">{s.lost[g].shown}</td>
                  {LOSS_ORDER.map((w) => (
                    <td key={w} className="n">
                      {s.lost[g].why[w]}
                    </td>
                  ))}
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
      <Explain>
        <ul>
          {LOSS_ORDER.map((w) => (
            <li key={w}>{d.losses[w]}.</li>
          ))}
        </ul>
      </Explain>

      <h2>Question by question</h2>
      <p className="small">Open a question to see exactly which passages come and go as the threshold moves.</p>
      <ul data-testid="questions">
        {d.questions.map((q) => (
          <li key={q.case_id} style={{ margin: "0.35rem 0" }}>
            <Link href={`/runs/${run}/thresholds/${encodeURIComponent(q.case_id)}?to=${at2(cutoff)}`}>{q.question}</Link>
          </li>
        ))}
      </ul>
    </>
  );
}
