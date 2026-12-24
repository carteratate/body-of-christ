"use client";

import { useCallback, useRef, useState } from "react";
import { FunnelDrawer, type Picked } from "./FunnelDrawer";
import {
  band,
  bar,
  collectionTitle,
  flowText,
  groupReasons,
  keptLine,
  lanes,
  partHelp,
  partName,
  percent,
  problemText,
  scaleOf,
  slices,
  WIDTH,
  type Span,
} from "@/lib/funnel";
import type { CaseArm, CorpusCounts, FunnelCounts, FunnelPart, FunnelProblem, GradeHistogram } from "@/lib/types";

const JOIN = 22; // height of the slope between two bars
const BAR = 22;

function Bar({ at, grades }: { at: Span; grades: GradeHistogram }) {
  return slices(at, grades).map((s) => (
    <rect key={s.grade} x={s.x} y={JOIN} width={s.w} height={BAR} className={`fg-${s.grade}`} />
  ));
}

function Tip({ children }: { children: React.ReactNode }) {
  return (
    <span className="ftip" role="presentation">
      {children}
      <span className="muted">Click for the passages.</span>
    </span>
  );
}

// One funnel: the collection (or all of them), the searches side by side, then every step.
function Chart({
  title,
  counts,
  problems,
  corpus,
  scale,
  collection,
  picked,
  onPick,
}: {
  title: string;
  counts: FunnelCounts;
  problems: FunnelProblem[];
  corpus: number | null;
  scale: number;
  collection: string | null;
  picked: Picked | null;
  onPick: (p: Picked, from: HTMLElement) => void;
}) {
  const at = lanes(counts.paths, scale);
  const seen = at.filter((l) => l.w > 0);
  const spread: Span = seen.length
    ? { x: seen[0].x, w: seen[seen.length - 1].x + seen[seen.length - 1].w - seen[0].x }
    : { x: WIDTH / 2, w: 0 };
  const finds = counts.paths.reduce((n, p) => n + p.out, 0);
  const shown = counts.parts.at(-1)?.out ?? 0;
  const pick = (part: string) => (e: React.MouseEvent<HTMLElement>) => onPick({ part, collection }, e.currentTarget);
  const on = (part: string) => picked?.part === part && picked.collection === collection;
  const id = collection ?? "all";
  const keys = counts.parts.map((p) => p.key);
  const trouble = (part: string) => problemText(problems, part, collection);
  return (
    <section className="panel funnel" data-testid={`funnel-${id}`}>
      <h3>
        {title}{" "}
        <span className="muted small">
          {corpus === null ? "" : `${corpus.toLocaleString("en-US")} → `}
          {counts.found} found → {shown} shown
        </span>
      </h3>
      <button type="button" className="frow" aria-pressed={on("corpus")} onClick={pick("corpus")}>
        <span className="fname">Whole collection{collection ? "" : "s"}</span>
        <svg viewBox={`0 0 ${WIDTH} ${BAR}`} preserveAspectRatio="none" style={{ height: BAR }} aria-hidden>
          <rect x={0} y={0} width={WIDTH} height={BAR} className="fcorpus" />
        </svg>
        <span className="fcount">
          <b>{corpus === null ? "?" : corpus.toLocaleString("en-US")}</b>
          <span>searchable</span>
        </span>
      </button>

      <div className="frow flanes">
        <span className="fpaths">
          {counts.paths.map((p) => (
            <button key={p.key} type="button" aria-pressed={on(p.key)} onClick={pick(p.key)} data-testid={`funnel-${id}-${p.key}`}>
              {partName(p.key)} <b>{p.out}</b>
              {trouble(p.key) && <span className="fwarn"> {p.out ? "partly failed" : "failed"}</span>}
              <Tip>
                {trouble(p.key)} {partHelp(p.key, keys)} Found {p.out}; {p.only_here} that no other search found.
              </Tip>
            </button>
          ))}
        </span>
        <span className="fname">Found by each search</span>
        <svg viewBox={`0 0 ${WIDTH} ${JOIN + BAR}`} preserveAspectRatio="none" style={{ height: JOIN + BAR }} aria-hidden>
          <polygon points={band({ x: 0, w: WIDTH }, spread, JOIN)} className="fjoin far" />
          {counts.paths.map((p, i) => (
            <g key={p.key} className="flane" onClick={(e) => {
                // Closing returns the focus to the search's button: a drawing cannot hold it.
                const button = e.currentTarget.closest(".flanes")?.querySelectorAll<HTMLElement>(".fpaths button")[i];
                if (button) onPick({ part: p.key, collection }, button);
              }}>
              <Bar at={at[i]} grades={p.out_grades} />
            </g>
          ))}
        </svg>
        <span className="fcount">
          <b>{counts.found.toLocaleString("en-US")}</b>
          <span>different{corpus ? `, ${percent(counts.found, corpus)} of it` : " passages"}</span>
        </span>
      </div>

      {counts.parts.map((p: FunnelPart, i) => {
        const here = bar(p.out, scale);
        const from = i === 0 ? at : [bar(counts.parts[i - 1].out, scale)];
        return (
          <button
            key={p.key}
            type="button"
            className="frow"
            aria-pressed={on(p.key)}
            onClick={pick(p.key)}
            data-testid={`funnel-${id}-${p.key}`}
          >
            <span className="fname">
              {partName(p.key)}
              {trouble(p.key) && <span className="fwarn"> did not fully run</span>}
            </span>
            <svg viewBox={`0 0 ${WIDTH} ${JOIN + BAR}`} preserveAspectRatio="none" style={{ height: JOIN + BAR }} aria-hidden>
              {from
                .filter((f) => f.w > 0)
                .map((f, j) => (
                  <polygon key={j} points={band(f, here, JOIN)} className={p.cut ? "fjoin cuts" : "fjoin"} />
                ))}
              <Bar at={here} grades={p.out_grades} />
            </svg>
            <span className="fcount">
              <b>{p.out}</b>
              <span>{p.key === "merge" && p.cut === 0 && finds > p.out ? `from ${finds.toLocaleString("en-US")} finds` : keptLine(p)}</span>
            </span>
            <Tip>
              {trouble(p.key)}{" "}
              {p.key === "merge" && finds > counts.found
                ? `${finds} finds were ${counts.found} different passages. `
                : ""}
              {flowText(p)}.
              {p.reasons.length > 0 &&
                ` Cut: ${groupReasons(p.reasons)
                  .map((r) => `${r.text} (${r.count})`)
                  .join("; ")}.`}{" "}
            </Tip>
          </button>
        );
      })}
    </section>
  );
}

export function Funnel({ runId, arms, corpus }: { runId: string; arms: CaseArm[]; corpus: CorpusCounts }) {
  // The setup with every switch on first: it is production's shape.
  const [attempt, setAttempt] = useState(
    () => (arms.find((a) => a.code === "111" && a.funnel.all.parts.length) ?? arms.find((a) => a.funnel.all.parts.length) ?? arms[0])?.attempt_id,
  );
  const [picked, setPicked] = useState<Picked | null>(null);
  const from = useRef<HTMLElement | null>(null);
  const arm = arms.find((a) => a.attempt_id === attempt);
  const close = useCallback(() => {
    setPicked(null);
    from.current?.focus?.();
  }, []);
  if (!arm) return null;
  const { all, collections, problems } = arm.funnel;
  const total = collections.every((c) => corpus.counts[c.collection] !== undefined)
    ? collections.reduce((n, c) => n + corpus.counts[c.collection], 0)
    : null;
  const scale = scaleOf(collections);
  const onPick = (p: Picked, el: HTMLElement) => {
    from.current = el;
    setPicked((was) => (was?.part === p.part && was.collection === p.collection ? null : p));
  };
  return (
    <section data-testid="funnel">
      <h2>How the search narrowed to these cards</h2>
      <p className="muted">
        Each funnel starts with everything a collection holds and ends with the cards shown. The searches find a few
        passages, their lists merge, and each step after that keeps fewer. Hover over a step for its numbers; click it for
        every passage it kept or cut, and why.
      </p>
      <div className="controls" role="group" aria-label="Setup">
        <span className="small">Setup:</span>
        {arms.map((a) => (
          <button
            key={a.attempt_id}
            type="button"
            className="fsetup"
            aria-pressed={a.attempt_id === attempt}
            onClick={() => {
              setAttempt(a.attempt_id);
              setPicked(null);
            }}
          >
            {a.arm_id}
            {a.repetition ? ` · repeat ${a.repetition}` : ""}
          </button>
        ))}
        <span className="small muted">{arm.meaning ?? arm.label}</span>
      </div>
      <p className="small fkey">
        Colour is the judge&apos;s grade:{" "}
        {(["4", "3", "2", "1", "0"] as const).map((g) => (
          <span key={g}>
            <i className={`fk-${g}`} /> {g}
          </span>
        ))}
        <span>
          <i className="fk-unjudged" /> not graded
        </span>
        <span>
          <i className="fk-corpus" /> whole collection in the live corpus (counted {corpus.as_of}), not to scale
        </span>
        <span>
          <i className="fk-cut" /> passages were cut here
        </span>
      </p>
      {all.parts.length === 0 ? (
        <p className="muted">This search recorded no steps, so there is nothing to draw.</p>
      ) : (
        <>
          <Chart
            title="All collections together"
            counts={all}
            problems={problems}
            corpus={total}
            scale={scaleOf([all])}
            collection={null}
            picked={picked}
            onPick={onPick}
          />
          <h3>Each collection</h3>
          <p className="small muted">Below the top bar, these share one scale, so a wider bar means more passages.</p>
          <div className="fgrid">
            {collections.map((c) => (
              <Chart
                key={c.collection}
                title={collectionTitle(c.collection)}
                counts={c}
                problems={problems}
                corpus={corpus.counts[c.collection] ?? null}
                scale={scale}
                collection={c.collection}
                picked={picked}
                onPick={onPick}
              />
            ))}
          </div>
        </>
      )}
      {picked && <FunnelDrawer key={`${picked.part}|${picked.collection}`} runId={runId} arm={arm} picked={picked} corpus={corpus} total={total} onClose={close} />}
    </section>
  );
}
