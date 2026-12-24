import { Explain } from "@/components/Explain";
import { num } from "@/lib/format";
import { signed } from "@/lib/selection";
import type { SelectionReport, SelectionStability } from "@/lib/types";

const NTH = ["First", "Second", "Third"];
const PARTS = ["R", "Y", "P", "C", "H"];
const firstMoved = (m: { mean: number | null; questions: number; sometimes: number }) =>
  `${num(m.mean)} (${m.questions} q.)${m.sometimes ? `; came and went in ${m.sometimes}` : ""}`;
const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${Math.round(v)}%`);
const name = (r: SelectionReport, id: string) => r.arms.find((a) => a.arm_id === id)?.label ?? id;

export function Stability({ r, s }: { r: SelectionReport; s: SelectionStability | null }) {
  if (!s)
    return (
      <p className="empty">
        No repeats are attached to this run. After the 30-question stage, ten of its questions are asked three times with
        each prompt, to see how much of any difference is the AI answering differently.
      </p>
    );
  const moved = s.questions.filter((q) => new Set(q.places).size > 1).length;
  const setups = r.arms.filter((a) => s.setups[a.arm_id]);
  const row = (label: string, note: string, get: (x: SelectionStability["setups"][string]) => string) => (
    <tr key={label}>
      <td className="arm-meaning">
        {label}
        <div className="small muted">{note}</div>
      </td>
      {setups.map((a) => (
        <td key={a.arm_id} className="n">
          {get(s.setups[a.arm_id])}
        </td>
      ))}
    </tr>
  );
  return (
    <>
      <p className="small">
        {s.questions.length} questions were each answered {s.answers} times with identical candidates, order and
        settings. Repeated answers are not extra questions: they never enter the averages above. &ldquo;
        {name(r, "A-cohere-only")}&rdquo; asks the AI nothing, so it changes only when the number of cards does (
        {moved} of {s.questions.length} questions).
      </p>
      <h3>Did the passages change, and did the quality?</h3>
      <div className="scroll">
        <table className="wrap-head" data-testid="stability">
          <thead>
            <tr>
              <th>Between two answers to the same question</th>
              {setups.map((a) => (
                <th key={a.arm_id} className="n">
                  {a.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {row("Same cards shown", "in both lists, as a share of the longer one", (x) => pct(x.overlap.all))}
            {row("Same top 3", "in any order", (x) => pct(x.overlap.top3))}
            {row("Same top 5", "in any order", (x) => pct(x.overlap.top5))}
            {row("Cards replaced or added", "average per list; a longer list adds cards", (x) => num(x.swapped))}
            {row("Of those, a change in quality", "a card added, or replaced by one with another grade", (x) =>
              num(x.regraded),
            )}
            {row("Same exceptional cards", "in both lists, as a share of the longer set", (x) => pct(x.overlap.exceptional_kept))}
            {row("Same strong or better cards", "in both lists, as a share of the longer set", (x) => pct(x.overlap.strong_kept))}
            {row("First strong card moves by", "places, in the questions (q.) that always have one", (x) =>
              firstMoved(x.moves.first_strong),
            )}
            {row("First exceptional card moves by", "places, in the questions (q.) that always have one", (x) =>
              firstMoved(x.moves.first_exceptional),
            )}
            {["Q", "base", ...PARTS].map((m) =>
              row(`${r.measures[m].label}: typical wobble`, "points above or below the question's own average", (x) =>
                num(x.spread[m]),
              ),
            )}
          </tbody>
        </table>
      </div>
      <h3>Would another set of answers change the conclusion?</h3>
      {s.winners.questions === 0 ? (
        <p className="empty">The repeated lists are not all graded yet.</p>
      ) : (
        <>
          <ul data-testid="stability-winners">
            {s.winners.by_answer.map((w, i) => (
              <li key={i}>
                {NTH[i]} answers: best average is <strong>{name(r, w.best)}</strong> ({num(w.averages[w.best])})
                {w.level_with_best.length > 1 &&
                  `, level with ${w.level_with_best
                    .filter((a) => a !== w.best)
                    .map((a) => name(r, a))
                    .join(", ")}`}
                .
              </li>
            ))}
            <li>
              In {s.winners.same_question_winner} of {s.winners.questions} questions, one setup was best, or level with
              the best, every time.
            </li>
          </ul>
          <div className="scroll">
            <table className="wrap-head" data-testid="stability-comparisons">
              <thead>
                <tr>
                  <th>Change in overall score</th>
                  {Array.from({ length: s.answers }, (_, i) => (
                    <th key={i} className="n">
                      {NTH[i]} answers
                    </th>
                  ))}
                  <th className="n">Questions where the better setup switched</th>
                  <th className="n">Usual chance error in the full average</th>
                </tr>
              </thead>
              <tbody>
                {s.comparisons.map((c) => (
                  <tr key={`${c.first}>${c.second}`}>
                    <td className="arm-meaning">
                      From &ldquo;{name(r, c.first)}&rdquo; to &ldquo;{name(r, c.second)}&rdquo;
                    </td>
                    {Array.from({ length: s.answers }, (_, i) => (
                      <td key={i} className="n">
                        {signed(c.by_answer[i])}
                      </td>
                    ))}
                    <td className="n">
                      {c.flipped} of {c.questions}
                    </td>
                    <td className="n">{c.noise_in_average === null ? "—" : `±${num(c.noise_in_average)}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <Explain label="How to read this">
        <p>
          The cards can change while the quality stays the same, when one good passage takes another&apos;s place. That
          is harmless for a reader, so the two are shown apart.
        </p>
        <p>
          Variety and usefulness come from the judge reading each new list, so their wobble includes the judge&apos;s own.
          &ldquo;{r.measures.base.label}&rdquo; does not: every passage keeps the one grade it has, so its wobble is the
          AI&apos;s alone.
        </p>
        <p>
          The last column estimates, from the wobble in these questions, how close the average over all{" "}
          {s.comparisons[0]?.planned ?? "the"} open questions usually is to what many sets of answers would give. It
          includes the judge&apos;s own variation on new lists. A difference smaller than this may be nothing. Being
          larger is needed but not enough: the likely range in &ldquo;What each change does&rdquo;, which also covers
          the choice of questions, must stay off 0 too.
        </p>
      </Explain>
    </>
  );
}

function split(x: { same: number; opposite: number; score_level: number }) {
  const all = x.same + x.opposite + x.score_level;
  return all === 0
    ? "nothing to compare yet"
    : `agreed ${x.same} times, disagreed ${x.opposite}, and the score called it level ${x.score_level} (of ${all})`;
}

export function ScoreChecks({ r }: { r: SelectionReport }) {
  const m = r.methods;
  if (!m) return <p className="empty">Needs at least one fully graded question.</p>;
  const y = Object.entries(m.yield.after).filter(([, x]) => x.mean !== null);
  return (
    <>
      <p className="small">
        These check the scores, not the setups, over {m.questions} graded question{m.questions === 1 ? "" : "s"}. The
        formulas stay fixed during the experiment, whatever this shows.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="score-checks">
          <tbody>
            <tr>
              <td className="arm-meaning">Does the useful-passages score fill up too soon?</td>
              <td>
                {pct(m.yield.share_full)} of lists score {m.yield.full_from} or more out of 100. Under &ldquo;
                {name(r, "B-production")}&rdquo; it averages{" "}
                {y.map(([n, x]) => `${num(x.mean)} after ${n} cards (${x.questions} questions)`).join(", ") || "—"}. Only lists that long count.
              </td>
            </tr>
            <tr>
              <td className="arm-meaning">Is an exceptional passage worth enough?</td>
              <td>
                Swapping the last strong card for an exceptional passage that was left out adds{" "}
                {num(m.upgrade.strong_to_exceptional.mean, 2)} points ({m.upgrade.strong_to_exceptional.questions} questions
                allow it). Swapping the last supporting card for a strong one adds{" "}
                {num(m.upgrade.supporting_to_strong.mean, 2)} ({m.upgrade.supporting_to_strong.questions} questions).
              </td>
            </tr>
            <tr>
              <td className="arm-meaning">Is discovery rewarded?</td>
              <td>
                {pct(m.discovery.distinct_and_useful)} of shown cards add something different and worth reading. How
                closely that share follows the variety score: {num(m.discovery.with_variety, 2)}. The overall score:{" "}
                {num(m.discovery.with_overall, 2)}. (1 is in step, 0 is unrelated. Variety comes from the same reading by the judge, so some agreement is built in.)
              </td>
            </tr>
            <tr>
              <td className="arm-meaning">Does the overall score pick the list the judge would rather read?</td>
              <td>Head to head, where the judge had a steady preference: {split(m.agreement.head_to_head)}.</td>
            </tr>
            <tr>
              <td className="arm-meaning">Does it agree with the judge&apos;s grade of the whole list?</td>
              <td>
                Leaving that grade&apos;s own 10% out of the score (its variety grade, from the same reading, stays in): {split(m.agreement.whole_list)}.
              </td>
            </tr>
            <tr>
              <td className="arm-meaning">How big must a difference be to matter?</td>
              <td>
                Grading the same list again moved its overall score by about {num(m.judge_spread, 2)} points, measured on 20 lists. Asking
                the AI again moves it by the &ldquo;typical wobble&rdquo; in the section above.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <Explain label="Do the five parts measure different things?" testid="part-correlation">
        <p>
          How closely each pair of parts moves together when only the setup changes: 1 means always together (the score
          may be counting one thing twice), 0 unrelated, below 0 one rises as the other falls.
        </p>
        <div className="scroll">
          <table className="gradetable">
            <thead>
              <tr>
                <th />
                {PARTS.slice(1).map((p) => (
                  <th key={p} className="n">
                    {r.measures[p].label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {PARTS.slice(0, -1).map((a, i) => (
                <tr key={a}>
                  <td>{r.measures[a].label}</td>
                  {PARTS.slice(1).map((b, k) => (
                    <td key={b} className="n">
                      {k >= i ? num(m.correlation[a + b]?.across_setups, 2) : ""}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Explain>
    </>
  );
}

export function ContextCheck({ r }: { r: SelectionReport }) {
  const c = r.context;
  const known = c.comparisons.filter((x) => x.range !== null);
  return (
    <>
      <p className="small">
        Readers see some Summa passages with more text than the judge read: an objection with its answer, or an answer
        with its objection. The judge graded the passage alone, so its grade could be a little off.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="context-check">
          <thead>
            <tr>
              <th>Setup</th>
              <th className="n">Such cards</th>
              <th className="n">Of all cards shown</th>
              <th className="n">Questions with one</th>
            </tr>
          </thead>
          <tbody>
            {r.arms.map((a) => {
              const x = c.setups[a.arm_id];
              return (
                <tr key={a.arm_id}>
                  <td>{a.label}</td>
                  <td className="n">{x.attached}</td>
                  <td className="n">{x.cards ? pct((100 * x.attached) / x.cards) : "—"}</td>
                  <td className="n">{x.questions}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {known.length > 0 && (
        <Explain label="Could it change a result?" testid="context-bounds">
          <p>
            Each comparison worked out again with those passages graded one step off, in four ways: all of them higher,
            all lower, and the two worst cases, where one setup&apos;s were graded too low and the other&apos;s too
            high. If the whole range stays on one side of 0, a one-step error would not reverse that result. The
            whole-list grades stay as they were.
          </p>
          <ul>
            {known.map((x) => {
              const now = r.comparisons.find((k) => k.first === x.first && k.second === x.second)?.measures.Q.mean;
              return (
                <li key={`${x.first}>${x.second}`}>
                  From &ldquo;{name(r, x.first)}&rdquo; to &ldquo;{name(r, x.second)}&rdquo;: {signed(now ?? null)} as graded, between{" "}
                  {signed(x.range!.lowest)} and {signed(x.range!.highest)} if those grades were one step off.
                </li>
              );
            })}
          </ul>
        </Explain>
      )}
    </>
  );
}
