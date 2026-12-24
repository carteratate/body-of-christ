import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Explain } from "@/components/Explain";
import { Grade } from "@/components/Grade";
import { Indicators } from "@/components/Indicators";
import { Rulebook } from "@/components/Rulebook";
import { LABEL, MakeUp, Profiles } from "@/components/StudyTables";
import { num } from "@/lib/format";
import { PART } from "@/lib/plain";
import { FEW, VERDICT_TEXT, range, signed, verdict } from "@/lib/selection";
import type { CardTally, FinalStudy, FinalStudyView, MovedCard, StudyComparison, StudyMove } from "@/lib/types";

export const dynamic = "force-dynamic";

const PARTS = ["R", "Y", "P", "C", "H"] as const;
const COUNTS: [string, string][] = [
  ["distinct", "Say something new"],
  ["corroboration", "Independent support"],
  ["repetition", "Repeat"],
  ["none", "Add nothing useful"],
  ["collections", "Collections"],
  ["works", "Works"],
  ["authors", "Named authors"],
  ["most_from_work", "Most from one work"],
  ["cards", "Cards shown"],
];
const AVERAGES: [string, string, number][] = [
  ["Q", "Overall score", 1],
  ["R", "Ranking", 1],
  ["ndcg3", "Ranking, top 3", 1],
  ["Y", "Useful passages", 1],
  ["P", "Precision", 1],
  ["C", "Variety", 1],
  ["H", "Usefulness as a whole", 1],
  ["length", "Cards shown", 1],
  ["exceptional_recall", "Exceptional passages shown, % of those available", 0],
  ["first_exceptional", "First exceptional card at", 1],
];

type Names = Record<string, string | null>;
const cards = (t: CardTally) =>
  (["exceptional", "strong", "supporting", "weak"] as const)
    .filter((k) => t[k])
    .map((k) => `${t[k]} ${k}`)
    .join(", ") || "none";

function Changes({ f, label }: { f: FinalStudy; label: (a: string) => string }) {
  const cut = new Map(f.matched?.comparisons.map((c) => [`${c.first}>${c.second}`, c]) ?? []);
  return (
    <div className="scroll">
      <table className="wrap-head" data-testid="study-changes">
        <thead>
          <tr>
            <th>What is being asked</th>
            <th className="n">Overall score, uncut lists</th>
            <th className="n">Overall score, equal length</th>
            <th>How sure (uncut)</th>
            <th className="n">Better / same / worse</th>
            {PARTS.map((p) => (
              <th key={p} className="n">
                {PART[p].name}
              </th>
            ))}
            <th>The judge, side by side</th>
          </tr>
        </thead>
        <tbody>
          {f.comparisons.map((c) => {
            const q = c.measures.Q;
            const m = cut.get(`${c.first}>${c.second}`);
            const j = c.judge;
            return (
              <tr key={`${c.first}>${c.second}`}>
                <td className="arm-meaning">
                  <strong>{c.asks}</strong>
                  <div className="small muted">
                    From &ldquo;{label(c.first)}&rdquo; to &ldquo;{label(c.second)}&rdquo;. The cards differ on {c.changed} of {c.questions}{" "}
                    questions.
                  </div>
                </td>
                <td className="n">
                  <strong>{signed(q.mean)}</strong>
                  <div className="small muted">likely range {range(q.interval)}</div>
                </td>
                <td className="n">
                  {m ? signed(m.measures.Q.mean) : "—"}
                  {m && <div className="small muted">{range(m.measures.Q.interval)}</div>}
                </td>
                <td className="sure">
                  {VERDICT_TEXT[verdict(q.n, q.interval, c.strict_interval)]}
                  {verdict(q.n, q.interval, c.strict_interval) === "clear" && Math.abs(q.mean ?? 0) < 0.5 && ", but under half a point"}
                </td>
                <td className="n">
                  {q.wins} / {q.ties} / {q.losses}
                </td>
                {PARTS.map((p) => (
                  <td key={p} className="n">
                    {signed(c.measures[p].mean)}
                    <div className="small muted">{range(c.measures[p].interval)}</div>
                  </td>
                ))}
                <td className="small arm-meaning">
                  {j ? (
                    <>
                      First {j.prefers_first}, second {j.prefers_second}
                      <div className="muted">
                        tie {j.tie}, flips with the order {j.depends_on_order}, same list {j.same_list}
                        {j.not_judged > 0 && `, not judged ${j.not_judged}`}
                      </div>
                    </>
                  ) : (
                    <span className="muted">not asked</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Factorial({ f, label, name }: { f: FinalStudy["factorials"][string]; label: (a: string) => string; name: string }) {
  const q = f.measures.Q;
  const sure = q.interaction.interval && (q.interaction.interval[0] > 0 || q.interaction.interval[1] < 0);
  const row = (what: string, e: typeof q.both) => (
    <tr>
      <td>{what}</td>
      <td className="n">{signed(e.mean)}</td>
      <td className="n">{range(e.interval)}</td>
    </tr>
  );
  return (
    <section className="panel" data-testid={`factorial-${name}`}>
      <div className="scroll">
      <table className="gradetable">
        <thead>
          <tr>
            <th>Overall score, uncut lists</th>
            <th className="n">Change</th>
            <th className="n">Likely range</th>
          </tr>
        </thead>
        <tbody>
          {row(`${f.first}, alone`, q.first_alone)}
          {row(`${f.second}, alone`, q.second_alone)}
          {row("Both together", q.both)}
          {row("Both, beyond the sum of the two", q.interaction)}
        </tbody>
      </table>
      </div>
      <p className="small">
        Averages: {f.cells.map((a) => `${label(a)} ${num(q.cells[a])}`).join("; ")}.{" "}
        {q.n < FEW
          ? "Too few questions to rely on."
          : sure
            ? "The two changes affect each other: that last range stays off 0."
            : "That last range includes 0, so the two changes may simply add up."}
      </p>
    </section>
  );
}

function CardList({ cards: list, names }: { cards: MovedCard[]; names: Names }) {
  if (!list.length) return <p className="small muted">None</p>;
  return (
    <ul className="small">
      {list.map((c) => (
        <li key={c.passage_id}>
          <Grade g={c.grade} /> {names[c.passage_id] ?? c.work} <span className="muted">({c.collection})</span>. AI score {c.ai_score.toFixed(2)}.
          {c.label && ` The judge: ${LABEL[c.label] ?? c.label}.`}
        </li>
      ))}
    </ul>
  );
}

function Moves({ title, moves, names, href }: { title: string; moves: StudyMove[]; names: Names; href: (id: string) => string }) {
  return (
    <div>
      <strong className="small">{title}</strong>
      {moves.length === 0 && <p className="small muted">None by more than half a point</p>}
      {moves.map((m) => (
        <details key={m.case_id} className="explain" style={{ display: "block" }}>
          <summary>
            {signed(m.change.Q)}: {m.question}
          </summary>
          <p className="small">
            {PARTS.map((p) => `${PART[p].name} ${signed(m.change[p])}`).join(", ")}. Cards {m.lengths[0]} → {m.lengths[1]}.
            {m.collections_lost.length > 0 && ` Collections that disappear: ${m.collections_lost.join(", ")}.`}{" "}
            <Link href={href(m.case_id)}>Open the two lists</Link> · <Link href={`${href(m.case_id)}&hide=1`}>open with grades hidden</Link>
          </p>
          <strong className="small">Gained</strong>
          <CardList cards={m.gained} names={names} />
          <strong className="small">Lost</strong>
          <CardList cards={m.lost} names={names} />
        </details>
      ))}
    </div>
  );
}

function Moved({ c, names, href }: { c: StudyComparison; names: Names; href: (id: string, setup: string, against: string) => string }) {
  const to = (id: string) => href(id, c.second, c.first);
  return (
    <section className="panel" data-testid="moved">
      <h3>{c.asks}</h3>
      <p className="small">
        <strong>Gained:</strong> {c.gained.cards} cards ({cards(c.gained)}; average grade {num(c.gained.mean_grade, 2)}).{" "}
        <strong>Lost:</strong> {c.lost.cards} cards ({cards(c.lost)}; average grade {num(c.lost.mean_grade, 2)}).
      </p>
      {c.counts && (
        <p className="small muted">
          Average change per question:{" "}
          {COUNTS.map(([k, name]) => `${name.toLowerCase()} ${signed(c.counts![k].mean)} (${range(c.counts![k].interval)})`).join("; ")}.
        </p>
      )}
      <div className="grid">
        <Moves title="Biggest improvements" moves={c.best} names={names} href={to} />
        <Moves title="Biggest regressions" moves={c.worst} names={names} href={to} />
      </div>
    </section>
  );
}

export default async function FinalStudyPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  let v: FinalStudyView;
  try {
    v = await api.finalStudy(runId);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const f = v.study;
  const run = encodeURIComponent(v.run.run_id);
  const here = f.arms.filter((a) => a.here);
  const arms = Object.fromEntries(here.map((a) => [a.arm_id, a.label]));
  const label = (a: string) => f.arms.find((x) => x.arm_id === a)?.label ?? a;
  const href = (id: string, setup: string, against: string) => `/runs/${run}/selection/${encodeURIComponent(id)}?setup=${setup}&against=${against}`;
  const byPair = (a: string, b: string) => f.comparisons.find((c) => c.first === a && c.second === b);
  const gone = [byPair("B-production", "C2-no-guarantee"), byPair("C1-no-source-cap", "C6-quota-only")].filter((c) => c !== undefined);
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <Link href={`/runs/${run}/selection`}>{v.run.run_id}, final selection</Link> / final study
      </p>
      <h1>Final study</h1>
      <p className="intro">
        <strong>With the reader&apos;s own limit per collection kept, are the site&apos;s two other rules, and the new prompt, worth having?</strong>{" "}
        {f.questions} questions, up to {f.quota.join(" or ")} passages per collection. These questions were already known when the setups were
        chosen, so read the results as strong hints, not proof.
      </p>
      <Indicators ind={v.indicators} />
      {v.run.corpus_publication === "rehearsal" && (
        <p className="empty">Rehearsal: these passages and grades are invented, so the numbers mean nothing.</p>
      )}

      <h2>The setups</h2>
      <Rulebook arms={f.arms} />

      <h2>What each change does</h2>
      <p className="small">
        <strong>Uncut lists</strong> are the main result: each list is as long as its own rules leave it, as a reader would get it.{" "}
        <strong>Equal length</strong> cuts every list to production&apos;s number of cards, as the earlier studies did.{" "}
        {f.matched_run && <Link href={`/runs/${encodeURIComponent(f.matched_run)}/selection`}>Open every setup at equal length</Link>}
      </p>
      <Changes f={f} label={label} />
      <Explain label="How to read this table">
        <p>
          Each row goes from one setup to another, question by question. A plus means the second did better. The small numbers are the likely
          range (95%): when it includes 0, the change may be chance. &ldquo;Clear&rdquo; needs a wider range, which allows for the number of
          comparisons made, to stay off 0. &ldquo;Same&rdquo; means within half a point. The judge read each pair twice, in both orders, without
          knowing which was which.
        </p>
      </Explain>

      <h2>Do the changes add up?</h2>
      <div className="grid">
        {Object.entries(f.factorials).map(([k, x]) => (
          <Factorial key={k} name={k} f={x} label={label} />
        ))}
      </div>

      <h2>Averages</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="study-averages">
          <thead>
            <tr>
              <th>Average per question, uncut lists</th>
              {here.map((a) => (
                <th key={a.arm_id} className="n">
                  {a.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {AVERAGES.map(([k, name, digits]) => (
              <tr key={k}>
                <td>{name}</td>
                {here.map((a) => (
                  <td key={a.arm_id} className="n">
                    {num(f.averages[a.arm_id][k], digits)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>What the lists are made of</h3>
      <MakeUp averages={f.composition.averages} arms={arms} />

      <h2>What a reader gains and loses</h2>
      {f.comparisons.map((c) => (
        <Moved key={`${c.first}>${c.second}`} c={c} names={v.references} href={href} />
      ))}

      <h2>Do worthwhile collections disappear without a guaranteed place?</h2>
      <p className="small">
        The rule brought {f.guaranteed["B-production"].cards} cards into production&apos;s lists ({cards(f.guaranteed["B-production"])}) and{" "}
        {f.guaranteed["F-holistic-constrained"].cards} into the new prompt&apos;s ({cards(f.guaranteed["F-holistic-constrained"])}). Every other
        collection in those lists is there on its own score.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="collections-lost">
          <thead>
            <tr>
              <th>Question</th>
              <th>Collection that disappears</th>
              <th>What the reader loses with it</th>
              <th className="n">Change in overall score</th>
            </tr>
          </thead>
          <tbody>
            {gone.flatMap((c) =>
              c.collections_lost.map((g) => (
                <tr key={`${c.first}-${g.case_id}-${g.collection}`}>
                  <td className="arm-meaning">
                    <Link href={href(g.case_id, c.second, c.first)}>{g.question}</Link>
                    <div className="small muted">{c.asks}</div>
                  </td>
                  <td>{g.collection}</td>
                  <td>
                    <CardList cards={g.cards} names={v.references} />
                  </td>
                  <td className="n">{signed(g.change)}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>

      <h2>By kind of question</h2>
      <p className="small">
        Change from production, uncut lists. Most kinds have one to three questions: read those as examples, not findings.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="study-kinds">
          <thead>
            <tr>
              <th>Kind of question</th>
              <th>Setup</th>
              <th className="n">Overall score</th>
              <th className="n">Variety</th>
              <th className="n">Usefulness as a whole</th>
              <th className="n">Cards that repeat</th>
              <th className="n">Cards that say something new</th>
              <th className="n">Most cards from one work</th>
            </tr>
          </thead>
          <tbody>
            {f.composition.types.flatMap((k) =>
              here
                .filter((a) => a.arm_id !== "B-production")
                .map((a, i) => {
                  const c = k.change[a.arm_id];
                  return (
                    <tr key={`${k.type}-${a.arm_id}`}>
                      <td className="arm-meaning">{i === 0 ? `${k.label} (${k.cases.length})` : ""}</td>
                      <td className="arm-meaning">{a.label}</td>
                      <td className="n">{signed(c.Q)}</td>
                      <td className="n">{signed(c.C)}</td>
                      <td className="n">{signed(c.H)}</td>
                      <td className="n">{signed(c.repetition)}</td>
                      <td className="n">{signed(c.distinct)}</td>
                      <td className="n">
                        {num(k.setups["B-production"].most_from_work)} → {num(k.setups[a.arm_id].most_from_work)}
                      </td>
                    </tr>
                  );
                }),
            )}
          </tbody>
        </table>
      </div>

      <h2>The same grades under three sets of weights</h2>
      <Profiles profiles={f.weights.profiles} arms={arms} />
      <p className="small">
        <Link href={`/runs/${run}/selection?weights=reader#weights`}>Try other weights yourself</Link>
      </p>

      {f.repeats && (
        <>
          <h2>Would another answer from the AI change this?</h2>
          <p className="small">
            {f.repeats.questions} questions were answered {f.repeats.answers} times with each prompt. The change in points from the passages alone
            (out of 75), under each answer. These lists were not graded as a whole, so variety and usefulness are missing here.
          </p>
          <div className="scroll">
            <table className="wrap-head" data-testid="study-repeats">
              <thead>
                <tr>
                  <th>What is being asked</th>
                  {f.repeats.comparisons[0].means.map((_, i) => (
                    <th key={i} className="n">
                      Answer {i + 1}
                    </th>
                  ))}
                  <th className="n">Questions where the better setup switched</th>
                </tr>
              </thead>
              <tbody>
                {f.repeats.comparisons.map((c) => (
                  <tr key={`${c.first}>${c.second}`}>
                    <td className="arm-meaning">{c.asks}</td>
                    {c.means.map((m, i) => (
                      <td key={i} className="n">
                        {signed(m)}
                      </td>
                    ))}
                    <td className="n">
                      {c.switched} of {f.repeats!.questions}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
