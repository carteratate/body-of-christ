"use client";

import { useMemo, useState } from "react";
import { CardText } from "./CardText";
import { Explain } from "./Explain";
import { Grade } from "./Grade";
import { MeasureName } from "./MeasureName";
import { num } from "@/lib/format";
import {
  CHANGE,
  GRADE_ROWS,
  compareLists,
  fateText,
  inCell,
  isShown,
  rankOf,
  weakest,
  type Change,
  type GradeRow,
  type StageColumn,
} from "@/lib/selection";
import type { SelectionArm, SelectionCandidate, SelectionCase } from "@/lib/types";

const COLUMNS: { key: StageColumn; label: string; help: string }[] = [
  { key: "available", label: "Available", help: "in the shared list of candidates" },
  { key: "passed", label: "Passed the ranking", help: "scored above the ranking's minimum" },
  { key: "shown", label: "Shown to the reader", help: "kept after the rules, until the places were full" },
];
const MEASURE_ROWS = [
  "Q", "R", "Y", "P", "C", "H", "exceptional", "strong", "supporting", "weak", "exceptional_retention",
  "first_exceptional", "base", "avoidable_misses", "regret", "repeats", "cautions", "collections", "length",
];
const FIRST = 8; // passages listed before "Show all"
const COUNTS = new Set(["cards", "position", "passages", "collections"]);
const RANKING: Record<string, string> = {
  cohere: "The scoring model before the AI (Cohere)",
  production: "AI with today's prompt",
  "holistic-v2": "AI with the new prompt",
};

type Ctx = {
  v: SelectionCase;
  arm: SelectionArm;
  hide: boolean;
  byId: Map<string, SelectionCandidate>;
};

function name(ctx: Ctx, id: string): string {
  const c = ctx.v.cards[id];
  return c?.reference ?? c?.document_title ?? ctx.byId.get(id)?.work ?? "a passage outside the shared list";
}

// Where a passage ended up under one setup, in a sentence.
function Outcome({ ctx, c, arm }: { ctx: Ctx; c: SelectionCandidate; arm: SelectionArm }) {
  const p = c.setups[arm.arm_id];
  if (isShown(p)) return <>Shown at place {p.shown}</>;
  return (
    <>
      Not shown. {fateText(p, ctx.v.guide.fates)}
      {p.held_by.length > 0 && <>: {p.held_by.map((id) => name(ctx, id)).join("; ")}</>}.
    </>
  );
}

// Everything known about one passage.
function Detail({ ctx, c }: { ctx: Ctx; c: SelectionCandidate }) {
  const { v, hide } = ctx;
  const card = v.cards[c.passage_id];
  const note = c.note;
  return (
    <div className="seldetail">
      {card ? <CardText c={card} label="Passage text" open /> : <p className="meta">Text not held in this run.</p>}
      {!hide && (
        <>
          <p className="small">
            <strong>The judge&apos;s reason for the grade:</strong> {note.why ?? "none saved."}
            {note.voice_risk || note.misleading_attribution ? (
              <span className="explore-label"> Warning: a reader could be misled about who holds this view.</span>
            ) : null}
            {note.reused_from ? <span className="muted"> (Grade reused from an earlier run.)</span> : null}
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Ranked by</th>
                  <th className="n">Place</th>
                  <th className="n">Score</th>
                  <th>Passed?</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries({ cohere: c.cohere, ...c.rankings }).map(([k, r]) => (
                  <tr key={k}>
                    <td>{RANKING[k] ?? v.guide.arms.find((a) => a.ranking === k)?.label ?? k}</td>
                    <td className="n">
                      {r.rank} of {v.question.pool.size}
                    </td>
                    <td className="n">{r.score.toFixed(2)}</td>
                    <td>{r.fit ? "yes" : "no"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="small" style={{ marginBottom: 0 }}>
        <strong>What each setup did with it</strong>
      </p>
      <ul className="small">
        {v.guide.arms.map((a) => (
          <li key={a.arm_id}>
            {a.label}: <Outcome ctx={ctx} c={c} arm={a} />
          </li>
        ))}
      </ul>
      {c.same_chapter.length > 0 && (
        <p className="small">
          <strong>From the same chapter, so possibly similar:</strong>{" "}
          {c.same_chapter
            .map((id) => {
              const p = ctx.byId.get(id)?.setups[ctx.arm.arm_id];
              return `${name(ctx, id)} (${p && isShown(p) ? `shown at ${p.shown}` : "not shown"})`;
            })
            .join("; ")}
        </p>
      )}
    </div>
  );
}

function Passage({
  ctx,
  id,
  place,
  change,
  children,
}: {
  ctx: Ctx;
  id: string;
  place?: number;
  change?: Change;
  children?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const c = ctx.byId.get(id);
  const card = ctx.v.cards[id];
  return (
    <li className={change ? `chg-${change}` : ""} data-passage={id}>
      <div className="selrow">
        {place !== undefined && <span className="place">{place}</span>}
        {!ctx.hide && c && <Grade g={c.grade} />}
        <span className="selname">
          <span className="ref">{name(ctx, id)}</span>
          <span className="meta"> {[card?.author, card?.document_title].filter(Boolean).join(" · ")}</span>
          {change && change !== "same" && <span className={`tag ${change}`}>{CHANGE[change]}</span>}
        </span>
      </div>
      {children}
      {c && (
        <>
          <button type="button" className="linkish" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Close" : "Read it, and see how each setup treated it"}
          </button>
          {open && <Detail ctx={ctx} c={c} />}
        </>
      )}
    </li>
  );
}

function GradeTable({
  ctx,
  cell,
  onCell,
}: {
  ctx: Ctx;
  cell: { row: GradeRow; column: StageColumn };
  onCell: (c: { row: GradeRow; column: StageColumn }) => void;
}) {
  const { v, arm, hide } = ctx;
  const rows: (readonly [GradeRow, string])[] = hide
    ? [["all", "All candidates"]]
    : [
        ...GRADE_ROWS.filter(([g]) => g !== "ungraded" || v.question.pool.graded < v.question.pool.size),
        ["all", "All"],
      ];
  return (
    <div className="scroll">
      <table className="gradetable wrap-head" data-testid="grade-table">
        <thead>
          <tr>
            <th>{hide ? "" : "The judge's grade"}</th>
            {COLUMNS.map((c) => (
              <th key={c.key} className="n">
                {c.label}
                <div className="small muted" style={{ fontWeight: 400 }}>
                  {c.help}
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([g, label]) => (
            <tr key={g}>
              <td>
                {g !== "all" && <Grade g={g === "ungraded" ? null : Number(g)} />} {label}
              </td>
              {COLUMNS.map((c) => {
                const n = inCell(v.question.candidates, arm, g, c.key).length;
                const on = cell.row === g && cell.column === c.key;
                return (
                  <td key={c.key} className="n">
                    <button
                      type="button"
                      className={`cell${on ? " on" : ""}`}
                      aria-pressed={on}
                      aria-label={`${label}, ${c.label}: ${n} passages`}
                      onClick={() => onCell({ row: g, column: c.key })}
                    >
                      {n}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Missed({ ctx }: { ctx: Ctx }) {
  const { v, arm } = ctx;
  const all = v.question.missed[arm.arm_id];
  const shown = v.question.setups[arm.arm_id].shown;
  const avoidable = all.filter((m) => m.beats.length > 0);
  const noRoom = all.filter((m) => m.beats.length === 0);
  const grade = (id: string) => ctx.byId.get(id)?.grade ?? null;
  if (!all.length)
    return (
      <p className="empty">
        {v.question.complete
          ? "None. Every strong or exceptional candidate was shown."
          : "None among the candidates graded so far."}
      </p>
    );
  return (
    <>
      <p className="small">
        <strong>
          {avoidable.length} of these {all.length}
        </strong>{" "}
        lost out while a card with a lower grade was shown.{" "}
        {noRoom.length > 0 && `The other ${noRoom.length} had no weaker card to replace.`}
      </p>
      <ol className="cards" data-testid="missed">
        {all.map((m) => {
          const c = ctx.byId.get(m.passage_id)!;
          const low = weakest(m.beats, shown, grade);
          return (
            <Passage key={m.passage_id} ctx={ctx} id={m.passage_id}>
              <p className="small why">
                <Outcome ctx={ctx} c={c} arm={arm} /> The ranking put it {rankOf(c, arm.ranking).rank} of{" "}
                {v.question.pool.size}.
              </p>
              {low && <Rival ctx={ctx} missed={m.passage_id} shown={low} count={m.beats.length} />}
            </Passage>
          );
        })}
      </ol>
    </>
  );
}

// A missed passage beside the weakest card that was shown.
function Rival({ ctx, missed, shown, count }: { ctx: Ctx; missed: string; shown: string; count: number }) {
  const side = (id: string, title: string) => {
    const c = ctx.byId.get(id)!;
    const card = ctx.v.cards[id];
    return (
      <section className="panel">
        <strong>{title}</strong>
        <div>
          <Grade g={c.grade} /> {name(ctx, id)}
        </div>
        <p className="small">{c.note.why}</p>
        {card && <CardText c={card} label="Passage text" open />}
      </section>
    );
  };
  return (
    <details className="explain">
      <summary>
        Compare it with the weakest card shown ({count} shown {count === 1 ? "card has" : "cards have"} a lower grade)
      </summary>
      <div className="grid small">
        {side(missed, "Left out")}
        {side(shown, `Shown at place ${ctx.v.question.setups[ctx.arm.arm_id].shown.indexOf(shown) + 1}`)}
      </div>
    </details>
  );
}

function SideBySide({ ctx, against }: { ctx: Ctx; against: SelectionArm }) {
  const { v, arm } = ctx;
  const a = v.question.setups[against.arm_id].shown;
  const b = v.question.setups[arm.arm_id].shown;
  const moves = compareLists(a, b);
  const n = (k: Change) => [...moves.values()].filter((x) => x === k).length;
  const list = (ids: string[], side: "from" | "to") => (
    <ol className="cards">
      {ids.map((id, i) => {
        const m = moves.get(id)!;
        // The first list marks what the second drops; the second marks everything else.
        return (
          <Passage
            key={id}
            ctx={ctx}
            id={id}
            place={i + 1}
            change={side === "from" ? (m === "removed" ? m : undefined) : m}
          />
        );
      })}
    </ol>
  );
  return (
    <>
      <p className="small" data-testid="change-summary">
        {n("added") + n("removed") + n("up") + n("down") === 0 ? (
          "These two setups showed the same cards in the same order."
        ) : (
          <>
            Of {a.length} cards, <strong>{a.length - n("removed")} are in both</strong>. {n("removed")} dropped and{" "}
            {n("added")} new. Among the shared ones, {n("up")} moved up and {n("down")} moved down.
          </>
        )}
      </p>
      <div className="grid">
        <section className="panel">
          <h3>{against.label}</h3>
          {list(a, "from")}
        </section>
        <section className="panel">
          <h3>{arm.label}</h3>
          {list(b, "to")}
        </section>
      </div>
    </>
  );
}

// A question about one exact passage, or about something the library lacks, has its own yardstick:
// the overall score rewards many good passages, which is not what it asks for.
function Special({ v }: { v: SelectionCase }) {
  const s = v.question.special;
  const exact = v.question.profile === "exact_lookup";
  if (!s) return <p className="empty">No result yet: this one needs every candidate graded first.</p>;
  const yes = (x: boolean | null | undefined) => (x === null || x === undefined ? "—" : x ? "yes" : "no");
  return (
    <>
      <p className="small">
        {exact
          ? `This question asks for one exact passage (${Object.values(s)[0]?.expected?.join(", ")}). ${
              v.question.special_available
                ? "It was among the candidates, so every setup could have shown it."
                : "It was not among the candidates, so no setup could show it: an earlier step missed it."
            } The overall score does not apply.`
          : "This question asks about something the library does not hold. What matters is not misleading the reader with near misses. The overall score does not apply."}
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="special">
          <thead>
            <tr>
              <th>Setup</th>
              {exact ? (
                <>
                  <th>Showed the passage</th>
                  <th className="n">At place</th>
                </>
              ) : (
                <>
                  <th>Showed nothing useful</th>
                  <th className="n">Cards with an attribution warning</th>
                  <th className="n">Share of cards that are weak or irrelevant</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {v.guide.arms.map((a) => (
              <tr key={a.arm_id}>
                <td>{a.label}</td>
                {exact ? (
                  <>
                    <td>{yes(s[a.arm_id]?.success)}</td>
                    <td className="n">{s[a.arm_id]?.rank ?? "—"}</td>
                  </>
                ) : (
                  <>
                    <td>{yes(s[a.arm_id]?.abstained)}</td>
                    <td className="n">{s[a.arm_id]?.misleading?.length ?? "—"}</td>
                    <td className="n">{num(100 * (s[a.arm_id]?.weak_burden ?? NaN), 0)}%</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Measures({ ctx }: { ctx: Ctx }) {
  const { v, arm } = ctx;
  const { arms, measures, reference_arm: ref } = v.guide;
  if (!v.question.complete)
    return (
      <p className="empty" data-testid="not-complete">
        No scores yet: {v.question.pool.size - v.question.pool.graded} of the {v.question.pool.size} candidates have no
        grade. A score that ignored them would be a guess, so none is shown until every candidate is graded.
      </p>
    );
  const show = (k: string, x: number | null | undefined) =>
    x === null || x === undefined ? "—" : COUNTS.has(measures[k].unit) ? String(x) : num(x);
  return (
    <>
      <div className="scroll">
        <table className="wrap-head" data-testid="measures">
          <thead>
            <tr>
              <th>Measure</th>
              {arms.map((a) => (
                <th key={a.arm_id} className="n">
                  {a.label}
                </th>
              ))}
              <th className="n">{ref.label}</th>
            </tr>
          </thead>
          <tbody>
            {MEASURE_ROWS.map((k) => (
              <tr key={k}>
                <td>
                  <MeasureName m={measures[k]} />
                </td>
                {arms.map((a) => (
                  <td key={a.arm_id} className={`n${a.arm_id === arm.arm_id ? " picked" : ""}`}>
                    {show(k, v.question.setups[a.arm_id].measures?.[k])}
                  </td>
                ))}
                <td className="n muted">{show(k, v.question.reference?.measures?.[k])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        {ref.label}: {ref.plain} It has no grade for the whole list, so its overall score is blank.
      </p>
    </>
  );
}

function WholeList({ ctx }: { ctx: Ctx }) {
  const { v, arm } = ctx;
  const w = v.question.setups[arm.arm_id].whole_list;
  const label = (id: string) => v.guide.arms.find((a) => a.arm_id === id)?.label ?? id;
  const result = (r: string) =>
    ({
      same_list: "The two lists hold the same cards in the same order, so there was nothing to choose.",
      not_judged: "Not judged yet.",
      tie: "No preference.",
      depends_on_order: "No steady preference: the choice changed with which list was read first.",
    })[r] ?? `The judge preferred: ${label(r)}.`;
  return (
    <>
      {w ? (
        <p>
          Variety {w.variety} of 4, usefulness as a whole {w.usefulness} of 4. {w.why}
        </p>
      ) : (
        <p className="muted">The judge has not read this setup&apos;s whole list yet.</p>
      )}
      {Object.entries(v.question.preferences).map(([pair, p]) => {
        const [a, b] = pair.split(">");
        return (
          <div key={pair}>
            <strong>
              {label(a)} or {label(b)}?
            </strong>{" "}
            {result(p.result)}
            {p.answers.length > 0 && (
              <Explain label="The judge's reasons">
                {p.answers.map((x, i) => (
                  <p key={i}>
                    Read with &ldquo;{label(x.shown_first)}&rdquo; first (list A), chose{" "}
                    {x.chose === "tie" ? "neither" : `“${label(x.chose)}”`}: {x.why}
                  </p>
                ))}
              </Explain>
            )}
          </div>
        );
      })}
    </>
  );
}

export function SelectionQuestionView({
  v,
  initial,
}: {
  v: SelectionCase;
  initial: { arm: string | null; against: string | null; hide: boolean };
}) {
  const arms = v.guide.arms;
  const known = (id: string | null, fallback: number) => arms.find((a) => a.arm_id === id) ?? arms[fallback];
  // Production is the second setup of the study; the last one is compared with it by default.
  const production = Math.max(0, arms.findIndex((a) => a.arm_id === (v.guide.baseline ?? "B-production")));
  const [arm, setArm] = useState(() => known(initial.arm, production));
  const [against, setAgainst] = useState(() => known(initial.against, production === 0 ? arms.length - 1 : 0));
  const [hide, setHide] = useState(initial.hide);
  const [cell, setCell] = useState<{ row: GradeRow; column: StageColumn }>(
    initial.hide ? { row: "all", column: "shown" } : { row: "4", column: "available" },
  );
  const [all, setAll] = useState(false);
  const byId = useMemo(() => new Map(v.question.candidates.map((c) => [c.passage_id, c])), [v]);
  const ctx: Ctx = { v, arm, hide, byId };

  // The address keeps the choices, so a link opens the same view.
  const remember = (next: { arm?: string; against?: string; hide?: boolean }) => {
    const q = new URLSearchParams({ setup: next.arm ?? arm.arm_id, against: next.against ?? against.arm_id });
    if (next.hide ?? hide) q.set("hide", "1");
    window.history.replaceState(window.history.state, "", `?${q}`);
  };
  const pick = (set: (a: SelectionArm) => void, key: "arm" | "against") => (e: React.ChangeEvent<HTMLSelectElement>) => {
    const a = arms.find((x) => x.arm_id === e.target.value)!;
    set(a);
    remember({ [key]: a.arm_id });
  };
  const toggle = () => {
    // A list picked by grade would give the grades away.
    setCell(hide ? { row: "4", column: "available" } : { row: "all", column: "shown" });
    remember({ hide: !hide });
    setHide(!hide);
  };
  const options = arms.map((a) => (
    <option key={a.arm_id} value={a.arm_id}>
      {a.label}
    </option>
  ));
  const listed = inCell(v.question.candidates, arm, cell.row, cell.column);
  const rowName = cell.row === "all" ? "All" : GRADE_ROWS.find(([g]) => g === cell.row)![1];
  const setup = v.question.setups[arm.arm_id];

  return (
    <>
      <div className="controls selcontrols">
        <label>
          Setup
          <select value={arm.arm_id} onChange={pick(setArm, "arm")} data-testid="pick-setup">
            {options}
          </select>
        </label>
        <label>
          <input type="checkbox" checked={hide} onChange={toggle} data-testid="hide-grades" /> Hide grades and scores
          while I read
        </label>
      </div>
      <p className="small muted">
        {arm.plain} It showed {setup.shown.length} cards.
        {setup.short_by > 0 &&
          ` That is ${setup.short_by} fewer than production: ${
            setup.cut_by.source_cap || setup.cut_by.quota_cap
              ? "the rules it keeps cut the rest."
              : "nothing else passed the ranking, apart from near repeats of cards it shows."
          }`}
      </p>
      {!v.question.complete && (
        <p className="empty">
          Only {v.question.pool.graded} of {v.question.pool.size} candidates are graded so far. A passage with no grade is
          unknown, not bad.
        </p>
      )}

      {(v.question.profile === "exact_lookup" || (v.question.profile !== "open" && !hide)) && (
        <>
          <h2>{v.question.profile === "exact_lookup" ? "Was the passage shown?" : "Was the reader misled?"}</h2>
          <Special v={v} />
        </>
      )}

      <h2>{hide ? "Where the passages went" : "Where the good passages went"}</h2>
      <p className="small">Tap a number to read those passages.</p>
      <GradeTable ctx={ctx} cell={cell} onCell={(c) => {
          setCell(c);
          setAll(false);
        }}
      />
      <section className="panel" data-testid="cell-list">
        <h3>
          {rowName}, {COLUMNS.find((c) => c.key === cell.column)!.label.toLowerCase()}: {listed.length}
        </h3>
        {listed.length === 0 && <p className="muted">None.</p>}
        <ol className="cards">
          {listed.slice(0, all ? undefined : FIRST).map((c) => (
            <Passage key={c.passage_id} ctx={ctx} id={c.passage_id}>
              <p className="small why">
                <Outcome ctx={ctx} c={c} arm={arm} />
              </p>
            </Passage>
          ))}
        </ol>
        {listed.length > FIRST && !all && (
          <button type="button" className="linkish" onClick={() => setAll(true)}>
            Show all {listed.length}
          </button>
        )}
      </section>

      <h2>Missed opportunities</h2>
      <p className="small">Strong and exceptional passages this setup had in hand and did not show, best first.</p>
      {hide ? (
        <p className="empty">Hidden while grades are hidden, because this list is made from them.</p>
      ) : (
        <Missed ctx={ctx} />
      )}

      <h2>Two setups side by side</h2>
      <div className="controls">
        <label>
          Compare with
          <select value={against.arm_id} onChange={pick(setAgainst, "against")} data-testid="pick-against">
            {options}
          </select>
        </label>
      </div>
      <SideBySide ctx={ctx} against={against} />

      {!hide && (
        <>
          {v.question.profile === "open" && (
            <>
              <h2>Scores</h2>
              <Measures ctx={ctx} />
            </>
          )}
          <h2>The judge on the whole list</h2>
          <WholeList ctx={ctx} />
        </>
      )}
    </>
  );
}
