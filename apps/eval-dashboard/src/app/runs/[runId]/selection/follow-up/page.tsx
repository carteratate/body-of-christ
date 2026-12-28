import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Explain } from "@/components/Explain";
import { Grade } from "@/components/Grade";
import { Indicators } from "@/components/Indicators";
import { LABEL, MakeUp, Profiles } from "@/components/StudyTables";
import { COMPONENT_KEYS, num } from "@/lib/format";
import { PART } from "@/lib/plain";
import { range, signed } from "@/lib/selection";
import type { FollowUp, FollowUpView, Swap, SwapCard, SwapTally } from "@/lib/types";

export const dynamic = "force-dynamic";

const TODAY = "B-production";
const FREE = "C4-relaxed";
const C5 = "C5-guarantee-only";
const STAGE: Record<string, string> = {
  shown: "Every setup showed it",
  discarded: "The final step had it; some setups left it out",
  cut_before_final_step: "The search found it, but it was cut before the final AI step",
  not_found: "The search did not find it",
};

function Tally({ name, t }: { name: string; t: SwapTally }) {
  return (
    <tr>
      <td className="arm-meaning">{name}</td>
      <td className="n">{t.cards}</td>
      <td className="n">{num(t.mean_grade, 2)}</td>
      <td className="n">{t.strong}</td>
      <td className="n">{t.supporting}</td>
      <td className="n">{t.weak}</td>
      <td className="n">{t.useful_and_different}</td>
      <td className="n">{t.redundant}</td>
    </tr>
  );
}

function Cards({ cards, names }: { cards: SwapCard[]; names: Record<string, string | null> }) {
  return (
    <ul className="small">
      {cards.map((c) => (
        <li key={c.passage_id}>
          <Grade g={c.grade} /> {names[c.passage_id] ?? c.work} <span className="muted">({c.collection})</span>. AI score{" "}
          {c.luna_score.toFixed(2)}, ranked {c.luna_rank}.{" "}
          {c.label ? `The judge: ${LABEL[c.label] ?? c.label}${c.insight ? `, ${c.insight}` : ""}.` : ""}
          {c.how === "brought_in" && <strong> Brought in by production&apos;s own guarantee.</strong>}
        </li>
      ))}
    </ul>
  );
}

function Swaps({ swaps, names, to }: { swaps: Swap[]; names: Record<string, string | null>; to: (id: string) => string }) {
  return (
    <>
      {swaps.map((s) => (
        <details key={s.case_id} className="explain" data-testid="swap">
          <summary>
            {signed(s.change.Q)} points: {s.question}
          </summary>
          <p className="small">
            Collections: {s.collections[0]} → {s.collections[1]}. Variety {signed(s.change.C, 0)}, usefulness as a whole{" "}
            {signed(s.change.H, 0)}, passages alone {signed(s.change.base)}. Side by side the judge{" "}
            {s.prefers === FREE
              ? "preferred the list without the guarantee"
              : s.prefers === C5
                ? "preferred the list with it"
                : "had no steady preference"}
            . <Link href={to(s.case_id)}>Open the two lists</Link>
          </p>
          <div className="grid">
            <div>
              <strong className="small">Came in</strong>
              <Cards cards={s.introduced} names={names} />
            </div>
            <div>
              <strong className="small">Made way</strong>
              <Cards cards={s.displaced} names={names} />
            </div>
          </div>
        </details>
      ))}
    </>
  );
}

function Effects({ f }: { f: FollowUp }) {
  const rows: [string, string][] = [
    ["all", "All questions"],
    ["changed", "Only questions whose cards changed"],
    ["acted", "Only questions where production's own guarantee brought a card in"],
    ["only_the_cut", "Only questions changed by the cut to a matched number of cards"],
  ];
  return (
    <div className="scroll">
      <table className="wrap-head" data-testid="guarantee-effect">
        <thead>
          <tr>
            <th>Putting back a place for every collection</th>
            <th className="n">Questions</th>
            {(["Q", ...COMPONENT_KEYS] as const).map((m) => (
              <th key={m} className="n">
                {m === "Q" ? "Overall score" : PART[m].name}
              </th>
            ))}
            <th className="n">Better / same / worse</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, name]) => {
            const e = f.guarantee.effect[k];
            return (
              <tr key={k}>
                <td className="arm-meaning">{name}</td>
                <td className="n">{e.Q.n}</td>
                {(["Q", ...COMPONENT_KEYS] as const).map((m) => (
                  <td key={m} className="n">
                    {signed(e[m].mean)}
                    <div className="small muted">{e[m].interval ? range(e[m].interval) : ""}</div>
                  </td>
                ))}
                <td className="n">
                  {e.Q.wins} / {e.Q.ties} / {e.Q.losses}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default async function FollowUpPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  let v: FollowUpView;
  try {
    v = await api.followUp(runId);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const f = v.study;
  const g = f.guarantee;
  const s = f.score;
  const run = encodeURIComponent(v.run.run_id);
  const to = (id: string, setup = C5, against = FREE) => `/runs/${run}/selection/${encodeURIComponent(id)}?setup=${setup}&against=${against}`;
  const byChange = [...g.swaps].filter((x) => x.change.Q !== null).sort((a, b) => b.change.Q! - a.change.Q!);
  const helped = byChange.filter((x) => x.change.Q! > 0.5);
  const hurt = byChange.filter((x) => x.change.Q! < -0.5).reverse();
  const level = byChange.filter((x) => Math.abs(x.change.Q!) <= 0.5);
  const kinds = f.composition.types;
  const pairs = Object.entries(s.correlation).filter((x): x is [string, { across_lists: number; across_setups: number; in_changes: number }] => typeof x[1] === "object");
  const all = s.saturation.lists.all;
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <Link href={`/runs/${run}/selection`}>{v.run.run_id}, final selection</Link> / follow-up study
      </p>
      <h1>Follow-up study</h1>
      <p className="intro">
        <strong>Is a place for every collection worth what it costs, and does the score measure the right thing?</strong> Everything here was
        proposed after the {f.questions} questions were first read, so it suggests what to test next. It proves nothing by itself.
      </p>
      <Indicators ind={v.indicators} />

      <h2>What a place for every collection does</h2>
      <p className="small">
        Both setups start from today&apos;s AI ranking, without the limits per work and per collection, and show the same number of cards. One
        also keeps a place for every collection. The lists differ on {g.changed} of {g.questions} questions.
      </p>
      <Effects f={f} />
      <Explain label="Two different things keep a collection in the list">
        <p>
          <strong>Production&apos;s own guarantee</strong> adds the best passage of a collection that would otherwise be missing, if the AI gave
          it at least 0.25. Passages normally need 0.30. It brought in {g.by_how.brought_in.cards} cards here.
        </p>
        <p>
          <strong>The cut to a matched number of cards</strong> exists only in this experiment, so that no setup wins by showing more. It drops
          the lowest-ranked cards but spares a collection&apos;s last one. That kept {g.by_how.held_at_cut.cards} cards that had passed on their
          own. Production has no such step.
        </p>
        <p>
          <strong>So the cost above depends on the cut.</strong> Without it, the guarantee pushes nothing out and costs almost nothing, but lists
          without the two limits are far longer than production&apos;s. Dropping those limits for readers would need a new rule for length.
        </p>
      </Explain>

      <h3>The cards that came in, and the ones that made way</h3>
      <div className="scroll">
        <table className="wrap-head" data-testid="swap-totals">
          <thead>
            <tr>
              <th>Cards</th>
              <th className="n">Number</th>
              <th className="n">Average grade (0 to 4)</th>
              <th className="n">Strong or exceptional</th>
              <th className="n">Supporting</th>
              <th className="n">Weak or irrelevant</th>
              <th className="n">Useful and new, or independent support</th>
              <th className="n">Repeats or adds nothing</th>
            </tr>
          </thead>
          <tbody>
            <Tally name="Came in" t={g.introduced} />
            <Tally name="… through production's own guarantee" t={g.by_how.brought_in} />
            <Tally name="… spared by the cut" t={g.by_how.held_at_cut} />
            <Tally name="Made way" t={g.displaced} />
            {g.by_score.map((b) => (
              <Tally key={b.from} name={`Came in, with an AI score of ${b.from.toFixed(2)} ${b.to > 1 ? "or more" : `to ${b.to.toFixed(2)}`}`} t={b} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="small">
        {g.breadth_only} of the {g.new_collections} collections gained came with a card that was weak, repeated another or added nothing useful: more
        collections, not more substance. What a card adds is the judge&apos;s label from reading that whole list.
      </p>

      <h3>Where it helped most ({helped.length} questions)</h3>
      <Swaps swaps={helped} names={v.references} to={to} />
      <h3>Where it hurt most ({hurt.length} questions)</h3>
      <Swaps swaps={hurt} names={v.references} to={to} />
      <h3>Where the score stayed level ({level.length} questions)</h3>
      <Swaps swaps={level} names={v.references} to={to} />

      <h2>The same grades under three sets of weights</h2>
      <Profiles profiles={f.weights.profiles} arms={f.arms} />
      <p className="small">
        <Link href={`/runs/${run}/selection?weights=reader#weights`}>Try other weights yourself</Link>
      </p>

      <h2>What the lists are made of</h2>
      <MakeUp averages={f.composition.averages} arms={f.arms} />
      <p className="small muted">
        A work is one stored document: each book of the Bible counts as one, and so does the whole Summa Theologiae.
      </p>

      <h3>Does concentration help? By kind of question</h3>
      <p className="small">From production to each setup. Several kinds have one to three questions, so read them as examples, not findings.</p>
      <div className="scroll">
        <table className="wrap-head" data-testid="kinds">
          <thead>
            <tr>
              <th>Kind of question</th>
              <th>Setup</th>
              <th className="n">Top collection&apos;s share of the list</th>
              <th className="n">Top work&apos;s share</th>
              <th className="n">Cards that repeat</th>
              <th className="n">Variety</th>
              <th className="n">Usefulness as a whole</th>
              <th className="n">Overall score</th>
              <th>The judge, side by side</th>
            </tr>
          </thead>
          <tbody>
            {kinds.flatMap((k) =>
              [FREE, C5].map((a, i) => {
                const c = k.change[a];
                const was = k.setups[TODAY];
                const is = k.setups[a];
                return (
                  <tr key={`${k.type}-${a}`}>
                    <td className="arm-meaning">{i === 0 ? `${k.label} (${k.cases.length})` : ""}</td>
                    <td className="arm-meaning">{f.arms[a]}</td>
                    <td className="n">
                      {num(was.collection_share, 0)}% → {num(is.collection_share, 0)}%
                    </td>
                    <td className="n">
                      {num(was.work_share, 0)}% → {num(is.work_share, 0)}%
                    </td>
                    <td className="n">{signed(c.repetition)}</td>
                    <td className="n">{signed(c.C)}</td>
                    <td className="n">{signed(c.H)}</td>
                    <td className="n">{signed(c.Q)}</td>
                    <td className="small">
                      {c.judge.setup} for it, {c.judge.production} for production, {c.judge.neither} neither
                    </td>
                  </tr>
                );
              }),
            )}
          </tbody>
        </table>
      </div>

      <h2>Did the reader get what the question named?</h2>
      <p className="small">
        Only questions that name a work, an author, a period, a council, two things to compare, or what the Church teaches. A match means the
        reader was shown something from it, not that it answered them. Nothing here enters the score.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="fulfilment">
          <thead>
            <tr>
              <th>Question</th>
              <th>It names</th>
              <th>How far passages from it got</th>
              <th className="n">Found by the search</th>
              <th className="n">Reached the final step</th>
              {[TODAY, FREE, C5].map((a) => (
                <th key={a} className="n">
                  Shown (strong): {f.arms[a]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...f.fulfilment]
              .sort((a, b) => Number(a.stage === "shown") - Number(b.stage === "shown"))
              .map((r) => (
                <tr key={`${r.case_id}-${r.asks}`}>
                  <td className="arm-meaning">
                    <Link href={to(r.case_id, FREE, TODAY)}>{r.question}</Link>
                  </td>
                  <td className="small">
                    {r.asks}
                    <div className="muted">Counted: {r.how}</div>
                  </td>
                  <td className="small">
                    {STAGE[r.stage]}
                    {r.generous.length > 0 && (
                      <div className="explore-label">
                        Yet it scores {r.generous.map((a) => `${num(r.scores[a])} (${f.arms[a]})`).join(", ")}
                      </div>
                    )}
                  </td>
                  <td className="n">{r.found}</td>
                  <td className="n">{r.seated}</td>
                  {[TODAY, FREE, C5].map((a) => (
                    <td key={a} className="n">
                      {r.shown[a]} ({r.strong_shown[a]})
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>

      <h2>How the score behaves</h2>
      <h3>One more good card is worth less and less</h3>
      <p className="small">
        Points added to the overall score by one more card, when production&apos;s list already has this many. Ranking is left out, so
        these figures are too low for a card that would stand in the first ten places, where ranking also counts it.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="saturation">
          <thead>
            <tr>
              <th className="n">Cards already shown</th>
              <th className="n">Useful-passages score by then</th>
              <th className="n">An exceptional card</th>
              <th className="n">A strong card</th>
              <th className="n">A supporting card</th>
              <th className="n">A strong card becomes exceptional</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(all)
              .sort((a, b) => Number(a[0]) - Number(b[0]))
              .map(([n, x]) => (
                <tr key={n}>
                  <td className="n">{n}</td>
                  <td className="n">{num(x.useful_passages)}</td>
                  {["exceptional", "strong", "supporting", "strong_to_exceptional"].map((k) => (
                    <td key={k} className="n">
                      {signed(x.gain[k]?.score, 2)}
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <p className="small">
        The useful-passages part reaches 95 of 100 with {s.saturation.full["95"].exceptional} exceptional cards, or {s.saturation.full["95"].strong}{" "}
        strong ones.
      </p>

      <h3>Parts that move together</h3>
      <div className="scroll">
        <table data-testid="correlations">
          <thead>
            <tr>
              <th>Two parts</th>
              <th className="n">Between questions and setups</th>
              <th className="n">Between setups of one question</th>
              <th className="n">In the change between two setups</th>
            </tr>
          </thead>
          <tbody>
            {pairs
              .sort((a, b) => b[1].in_changes - a[1].in_changes)
              .map(([k, c]) => (
                <tr key={k}>
                  <td>
                    {PART[k[0] as "R"].name} and {PART[k[1] as "R"].name}
                  </td>
                  <td className="n">{num(c.across_lists, 2)}</td>
                  <td className="n">{num(c.across_setups, 2)}</td>
                  <td className="n">{num(c.in_changes, 2)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">1 means the two always move together, 0 means they are unrelated.</p>

      <h3>More exceptional cards, no better score</h3>
      <p className="small">
        A strong and an exceptional card count the same for precision, and the {num(s.exceptional.share_after_ten, 0)}% of exceptional cards shown
        after the tenth place earn nothing for ranking. So a list can show at least two more exceptional passages and gain a point or less:
      </p>
      <ul className="small" data-testid="exceptional-level">
        {s.exceptional.level_despite_more.map((x) => (
          <li key={`${x.case_id}-${x.more}-${x.fewer}`}>
            <Link href={to(x.case_id, x.more, x.fewer)}>{x.question}</Link> &ldquo;{f.arms[x.more]}&rdquo; shows {x.exceptional[1]}, &ldquo;
            {f.arms[x.fewer]}&rdquo; {x.exceptional[0]}: score {signed(x.score_change)}.
          </li>
        ))}
      </ul>

      <h3>Is a lone card from a collection a discovery?</h3>
      <div className="scroll">
        <table className="wrap-head" data-testid="discovery">
          <thead>
            <tr>
              <th>Cards from a collection with</th>
              <th className="n">Cards</th>
              <th className="n">Strong or exceptional</th>
              <th className="n">New, or independent support</th>
              <th className="n">Both</th>
            </tr>
          </thead>
          <tbody>
            {[
              ["alone", "no other card in the list"],
              ["two_or_three", "two or three cards"],
              ["four_or_more", "four or more cards"],
            ].map(([k, name]) => {
              const x = s.discovery[k];
              return (
                <tr key={k}>
                  <td>{name}</td>
                  <td className="n">{x.cards}</td>
                  <td className="n">{num(x.strong, 0)}%</td>
                  <td className="n">{num(x.different, 0)}%</td>
                  <td className="n">{num(x.strong_and_different, 0)}%</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        No saved grade says whether a reader would have met a source anyway. That needs a new question to the judge, or real readers.
      </p>

      <h3>The score rose, the judge&apos;s grade of the whole list did not</h3>
      <ul className="small" data-testid="disagreements">
        {s.disagreements.map((x) => (
          <li key={`${x.case_id}-${x.second}`}>
            <Link href={to(x.case_id, x.second, x.first)}>{x.question}</Link> &ldquo;{f.arms[x.second]}&rdquo;: {signed(x.score_change)} points, with
            variety {x.variety[0]} → {x.variety[1]} and usefulness {x.usefulness[0]} → {x.usefulness[1]} of 4.{" "}
            {x.judge === x.second
              ? "Side by side, the judge still preferred it."
              : x.judge === x.first
                ? "Side by side, the judge preferred production."
                : ""}
          </li>
        ))}
      </ul>
    </>
  );
}
