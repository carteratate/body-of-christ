import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Explain } from "@/components/Explain";
import { Indicators } from "@/components/Indicators";
import { ModelTradeoff } from "@/components/ModelTradeoff";
import { RunNav } from "@/components/RunNav";
import { WeightsPanel } from "@/components/WeightsPanel";
import { num } from "@/lib/format";
import { AXES, ranked, tradeoff, usdSmall } from "@/lib/models";
import { VIEW_INTRO } from "@/lib/plain";
import { FEW, VERDICT_TEXT, range, signed, verdict } from "@/lib/selection";
import type { ModelRow, ModelsView, SelectionWeights } from "@/lib/types";

export const dynamic = "force-dynamic";

const PARTS = ["R", "Y", "P", "C", "H"];
const LISTS = [
  "base", "ndcg3", "ndcg5", "exceptional", "strong", "supporting", "weak", "exceptional_retention", "first_exceptional", "repeats", "cautions", "length",
];
const MADE: [string, string][] = [
  ["distinct", "Cards adding something new"],
  ["corroboration", "Cards confirming another"],
  ["elaboration", "Cards developing another"],
  ["repetition", "Cards repeating another"],
  ["collections", "Collections shown"],
  ["works", "Works shown"],
  ["most_from_work", "Most cards from one work"],
];
const secs = (v: number | null) => (v === null ? "—" : `${v.toFixed(1)} s`);
const cash = (v: number | null) => (v === null ? "—" : usdSmall(v));
const pct = (v: number | null) => (v === null ? "—" : `${signed(v, 0)}%`);

export default async function ModelsPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  let v: ModelsView;
  let w: SelectionWeights;
  try {
    [v, w] = await Promise.all([api.models(runId), api.selectionWeights(runId)]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const c = v.models;
  const run = encodeURIComponent(v.run.run_id);
  const list = ranked(c.models);
  const base = c.models.find((m) => m.key === c.baseline)!;
  const title = (k: string) => c.models.find((m) => m.key === k)?.title ?? k;
  const text = (id: string) => v.questions.find((q) => q.case_id === id)?.question ?? id;
  const measured = list.filter((m) => m.kind === "measured");
  const left = Object.entries(c.questions.left_out);
  const open = v.questions.filter((q) => q.profile === "open");
  const intro = VIEW_INTRO.Models;
  const head = (cells: React.ReactNode) => (
    <thead>
      <tr>
        <th>Model</th>
        {cells}
      </tr>
    </thead>
  );
  const other = list.find((m) => !m.baseline)!;
  const name = (m: ModelRow) => (
    <td className="arm-meaning">
      <Link href={`/runs/${run}/models/${encodeURIComponent(m.key)}`}>{m.title}</Link>
      {m.baseline && <div className="small muted">the others are compared with this one</div>}
      {m.kind === "saved" && <div className="small muted">answers saved by {m.saved_from}</div>}
    </td>
  );
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <span style={{ overflowWrap: "anywhere" }}>{v.run.run_id}</span>
      </p>
      <h1>{c.title}</h1>
      <p className="intro" data-testid="view-intro">
        <strong>{intro.question}</strong> {intro.read}
      </p>
      <Indicators ind={v.indicators} />
      {v.run.corpus_publication === "rehearsal" && (
        <p className="empty">Rehearsal: these passages, answers and grades are invented, so the numbers mean nothing.</p>
      )}
      <RunNav runId={v.run.run_id} active="Models" query="" selection models thresholds={v.indicators.threshold_study} />

      <section className="panel" data-testid="provenance">
        <h3>Where the numbers come from</h3>
        <ul className="small">
          <li>
            <strong>Measured live:</strong> each model&apos;s answer, time and cost, from real requests made for this comparison, in turns.
          </li>
          {c.models.some((m) => m.kind === "saved") && (
            <li>
              <strong>Saved answers:</strong> {c.models.filter((m) => m.kind === "saved").map((m) => m.title).join(", ")}. They show how far
              apart two answers of one model can be. Their time and cost are left blank because they were measured on another day.
            </li>
          )}
          <li>
            <strong>Worked out offline:</strong> the lists. Production&apos;s own rules picked the cards from each answer. That took no time a
            reader would notice, and no speed on this page comes from it.
          </li>
          <li>
            <strong>Estimated:</strong> the cost and time of a whole search. It adds {cash(c.rest_of_search.usd)} and {secs(c.rest_of_search.seconds)} for the
            steps before and after, which were not run here ({c.rest_of_search.usd_source}; {c.rest_of_search.seconds_source}).
          </li>
        </ul>
      </section>

      <p className={c.questions.scored.length < FEW || left.length ? "empty" : "small"} data-testid="coverage">
        <strong>{c.questions.scored.length} questions</strong> are fully graded and answered by every model, and count in the scores.
        {c.questions.special.length > 0 && ` ${c.questions.special.length} special questions are listed below but never averaged.`}
        {left.length > 0 && ` Left out because a model gave no usable answer: ${left.map(([id, who]) => `“${text(id)}” (${who.map(title).join(", ")})`).join("; ")}.`}
        {c.questions.scored.length < 25 && " With this few, small differences are a first impression, not a finding."}
      </p>

      <h2>The models side by side</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="leaderboard">
          {head(
            <>
              <th className="n">Overall score</th>
              <th className="n">Against {base.title}</th>
              <th>How sure</th>
              <th className="n">Better / same / worse</th>
              <th className="n">Typical time</th>
              <th className="n">Slow-case time</th>
              <th className="n">Cost of this step</th>
              <th className="n">Whole search (estimate)</th>
              <th className="n">Right at the first try</th>
              <th>Best trade-off?</th>
            </>,
          )}
          <tbody>
            {list.map((m) => (
              <tr key={m.key} data-testid={`model-${m.key}`}>
                {name(m)}
                <td className="n">
                  <strong>{num(m.scores.Q)}</strong>
                </td>
                <td className="n">
                  {signed(m.change?.mean)}
                  {m.change?.interval && <div className="small muted">{range(m.change.interval)}</div>}
                </td>
                <td className="sure small">{m.change && VERDICT_TEXT[verdict(m.change.n, m.change.interval, m.change.strict_interval)]}</td>
                <td className="n">{m.change ? `${m.change.wins} / ${m.change.ties} / ${m.change.losses}` : "—"}</td>
                <td className="n">{secs(m.speed.median)}</td>
                <td className="n">{secs(m.speed.p95)}</td>
                <td className="n">
                  {cash(m.cost.per_answer_usd)}
                  {!m.baseline && m.cost.step_vs_baseline !== null && <div className="small muted">{pct(m.cost.step_vs_baseline)}</div>}
                </td>
                <td className="n">
                  {cash(m.cost.search_usd)}
                  {!m.baseline && m.cost.search_vs_baseline !== null && <div className="small muted">{pct(m.cost.search_vs_baseline)}</div>}
                </td>
                <td className="n">{m.reliability.questions ? `${m.reliability.first_try} of ${m.reliability.questions}` : "—"}</td>
                <td className="small arm-meaning">{tradeoff(m, title)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Explain label="How to read this table">
        <p>
          <strong>Overall score</strong>: out of 100, for the list a reader would get. <strong>Against</strong>: the average change per question; the
          small numbers are the likely range (a 95% confidence interval). When it includes 0, the change may be chance.{" "}
          <strong>How sure</strong> also allows for comparing several models at once, and claims nothing below {FEW} questions.{" "}
          <strong>Better / same / worse</strong> counts questions; &ldquo;same&rdquo; is within half a point.
        </p>
        <p>
          <strong>Typical time</strong>: half the answers came faster (the median). <strong>Slow-case time</strong>: 95 of 100 came faster; blank under 20
          answers. Both cover this step only. <strong>Cost of this step</strong> includes the share wasted on failed tries.{" "}
          <strong>Best trade-off</strong>: no other model did at least as well on score, time and cost, and better on one. It ignores the ranges, so
          it does not prove a difference.
        </p>
      </Explain>

      <h2>What each model gives for its time and cost</h2>
      <ModelTradeoff models={measured} />

      {c.questions.scored.length > 0 && (
        <>
          <h2 id="weights">The same grades, weighed otherwise</h2>
          <p className="small">Does the order of the models depend on how the score is put together? Pick ready-made weights or set your own.</p>
          <WeightsPanel runId={v.run.run_id} data={w} arms={c.models.map((m) => ({ arm_id: m.key, label: m.title }))} start={null} baseline={c.baseline} />
        </>
      )}

      <h2>What the lists are like</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="lists">
          <thead>
            <tr>
              <th>Average per question</th>
              {list.map((m) => (
                <th key={m.key} className="n">
                  {m.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...PARTS, ...LISTS].map((k) => (
              <tr key={k}>
                <td className="arm-meaning">
                  {v.measures[k].label}
                  <div className="small muted">{v.measures[k].plain}</div>
                </td>
                {list.map((m) => (
                  <td key={m.key} className="n">
                    {num(m.scores[k])}
                  </td>
                ))}
              </tr>
            ))}
            {MADE.map(([k, label]) => (
              <tr key={k}>
                <td className="arm-meaning">{label}</td>
                {list.map((m) => (
                  <td key={m.key} className="n">
                    {num(c.composition.averages[m.key]?.[k])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {c.equal_length.length > 0 && (
        <Explain label="Does a longer list explain it? The same comparison at equal length" testid="equal-length">
          <p>
            Every list is held to {base.title}&apos;s number of cards. Only the points from the passages (out of 75) can be compared, because the
            judge did not read these shorter lists as wholes.
          </p>
          <ul>
            {c.equal_length.map((e) => (
              <li key={e.key}>
                {title(e.key)}: {signed(e.mean)} ({range(e.interval)}, {e.n} questions)
              </li>
            ))}
          </ul>
        </Explain>
      )}

      {c.composition.types.length > 0 && (
        <>
          <h2>By kind of question</h2>
          <p className="small">Change in overall score against {base.title}. Most kinds hold only a few questions, so read these as hints.</p>
          <div className="scroll">
            <table className="wrap-head" data-testid="types">
              <thead>
                <tr>
                  <th>Kind</th>
                  <th className="n">Questions</th>
                  {list.filter((m) => !m.baseline).map((m) => (
                    <th key={m.key} className="n">
                      {m.title}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {c.composition.types.map((t) => (
                  <tr key={t.type}>
                    <td className="arm-meaning">{t.label}</td>
                    <td className="n">{t.cases.length}</td>
                    {list.filter((m) => !m.baseline).map((m) => (
                      <td key={m.key} className="n">
                        {signed(t.change[m.key]?.Q as number | null | undefined)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {c.fulfilment.length > 0 && (
        <>
          <h2>When a question names an author, a work or a passage</h2>
          <p className="small">How many cards from what was named each model&apos;s list shows. 0 while some were available is a failure the score can hide.</p>
          <div className="scroll">
            <table className="wrap-head" data-testid="fulfilment">
              <thead>
                <tr>
                  <th>The question asks for</th>
                  <th className="n">Available to the models</th>
                  {list.map((m) => (
                    <th key={m.key} className="n">
                      {m.title}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {c.fulfilment.map((f) => (
                  <tr key={`${f.case_id}${f.asks}`}>
                    <td className="arm-meaning">
                      {f.asks}
                      <div className="small muted">{f.question}</div>
                    </td>
                    <td className="n">{f.seated}</td>
                    {list.map((m) => (
                      <td key={m.key} className="n">
                        {f.shown[m.key]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <h2>Speed</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="speed">
          {head(
            <>
              <th className="n">Answers timed</th>
              <th className="n">Fastest</th>
              <th className="n">Typical</th>
              <th className="n">Average</th>
              <th className="n">9 of 10 within</th>
              <th className="n">95 of 100 within</th>
              <th className="n">Slowest</th>
              <th className="n">Whole search, typical (estimate)</th>
              <th className="n">Time lost to failed tries, in all</th>
            </>,
          )}
          <tbody>
            {measured.map((m) => (
              <tr key={m.key}>
                {name(m)}
                <td className="n">
                  {m.speed.n}
                  {m.speed.left_out > 0 && <div className="small muted">{m.speed.left_out} left out</div>}
                  {m.speed.over_production_limit > 0 && <div className="small explore-label">{m.speed.over_production_limit} took over 60 s</div>}
                </td>
                {[m.speed.min, m.speed.median, m.speed.mean, m.speed.p90, m.speed.p95, m.speed.max, m.search_seconds].map((s, i) => (
                  <td key={i} className="n">
                    {secs(s)}
                  </td>
                ))}
                <td className="n">{secs(m.speed.lost_to_failed_tries)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        The time runs from sending the request to holding the whole answer. Waiting in our own queue is not in it. Only answers every model gave are
        timed, so all are timed on the same questions; a repeat the provider still remembered is left out for all, since a reader&apos;s first
        search is never that fast. A live search gives up on this step after 60 s, so a slower answer here would have been lost there. The time to the first word is not known: production asks for
        the whole answer at once, and so does this test.
      </p>

      <h2>Cost</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="cost">
          {head(
            <>
              <th className="n">Tokens read</th>
              <th className="n">Tokens written</th>
              <th className="n">Of those, reasoning</th>
              <th className="n">This step, per search</th>
              <th className="n">Whole search (estimate)</th>
              {c.volumes.map((n) => (
                <th key={n} className="n">
                  {n.toLocaleString("en-US")} searches (estimate)
                </th>
              ))}
              <th className="n">Spent on this test</th>
            </>,
          )}
          <tbody>
            {measured.map((m) => (
              <tr key={m.key}>
                {name(m)}
                {[m.tokens.prompt, m.tokens.output, m.tokens.reasoning].map((t, i) => (
                  <td key={i} className="n">
                    {t === null ? "—" : Math.round(t).toLocaleString("en-US")}
                  </td>
                ))}
                <td className="n">{cash(m.cost.per_answer_usd)}</td>
                <td className="n">{cash(m.cost.search_usd)}</td>
                {c.volumes.map((n) => {
                  const at = m.cost.at[String(n)];
                  return (
                    <td key={n} className="n">
                      {at ? `$${Math.round(at.search).toLocaleString("en-US")}` : "—"}
                      {at && <div className="small muted">this step ${Math.round(at.step).toLocaleString("en-US")}</div>}
                    </td>
                  );
                })}
                <td className="n">
                  {m.cost.unknown_bills ? "up to " : ""}
                  {cash(m.cost.spent_usd)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        From the tokens each provider reported (a token is a word piece) and its public prices as read on {c.config.catalog.checked}. &ldquo;Up to&rdquo; means some requests broke off and
        we cannot know whether they were charged; those are left out of the cost per search. The judge&apos;s
        reading is not in any of these: it runs on a subscription, and a live search never pays for it.
      </p>

      <h2>Reliability</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="reliability">
          {head(
            <>
              <th className="n">Usable at the first try</th>
              <th className="n">Usable after asking again</th>
              <th className="n">Never usable</th>
              <th className="n">Provider trouble</th>
              <th>What went wrong</th>
            </>,
          )}
          <tbody>
            {measured.map((m) => (
              <tr key={m.key}>
                {name(m)}
                <td className="n">
                  {m.reliability.first_try} of {m.reliability.questions}
                </td>
                <td className="n">{m.reliability.after_retry}</td>
                <td className="n">{m.reliability.failed}</td>
                <td className="n">
                  {m.reliability.outside}
                  {m.reliability.too_slow > 0 && <div className="small explore-label">{m.reliability.too_slow} gave no answer in time</div>}
                </td>
                <td className="small">
                  {m.reliability.problems.length ? <Link href={`/runs/${run}/models/${encodeURIComponent(m.key)}#problems`}>{m.reliability.problems.length} failed tries</Link> : "nothing"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        A live search would not ask again: it would fall back to the order of the scoring step before this one. A failed answer never counts as a
        success here. Provider trouble (busy or broken off) is counted apart, because the model did not get to
        answer. &ldquo;No answer in time&rdquo; is listed there too, but it may be the model&apos;s own slowness.
      </p>

      {c.repeats.length > 0 && (
        <>
          <h2>Does it answer the same way twice?</h2>
          <ul data-testid="repeats">
            {c.repeats.map((r) => (
              <li key={r.key}>
                {title(r.key)}: {num(r.same_cards, 0)}% of cards the same between two answers, and the passage points (out of 75) move by{" "}
                {num(r.spread)} on average, over {r.questions} questions.
              </li>
            ))}
          </ul>
        </>
      )}

      <h2>Every question</h2>
      <p className="small">The overall score under each model. Open a question to see two models&apos; lists beside each other, with the grades and the reasons.</p>
      <div className="scroll">
        <table className="wrap-head" data-testid="questions">
          <thead>
            <tr>
              <th>Question</th>
              {list.map((m) => (
                <th key={m.key} className="n">
                  {m.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...open, ...v.questions.filter((q) => q.profile !== "open")].map((q) => (
              <tr key={q.case_id}>
                <td className="arm-meaning">
                  <Link href={`/runs/${run}/selection/${encodeURIComponent(q.case_id)}?${new URLSearchParams({ setup: other.key, against: c.baseline })}`}>{q.question}</Link>
                  {q.profile !== "open" && <div className="small muted">special question: not averaged</div>}
                </td>
                {list.map((m) => (
                  <td key={m.key} className="n">
                    {q.profile === "open" ? num(q.scores[m.key]?.Q) : "—"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Explain label="What this comparison cannot tell you">
        <ul>
          <li>It covers the last step only. A good passage the search never found cannot show up as missed.</li>
          <li>One AI judge, made by Anthropic, gave all the grades. It may lean toward some writers of lists, its own family included.</li>
          <li>The instructions were written for {base.title}. Another model might do better with its own, which this test does not try.</li>
          <li>Speed was measured in one sitting. Providers are faster and slower at other hours.</li>
          <li>
            &ldquo;{AXES.search_cost.short}&rdquo; and its time are sums, not measurements: no whole search was run with these models.
          </li>
        </ul>
        <p className="small muted" style={{ overflowWrap: "anywhere" }}>
          Configuration {c.fingerprint.slice(0, 12)}, prices {c.config.catalog.version}.
        </p>
      </Explain>
    </>
  );
}
