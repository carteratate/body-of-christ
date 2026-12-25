import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Explain } from "@/components/Explain";
import { Grade } from "@/components/Grade";
import { Indicators } from "@/components/Indicators";
import { ContextCheck, ScoreChecks, Stability } from "@/components/SelectionChecks";
import { Rulebook } from "@/components/Rulebook";
import { RunNav } from "@/components/RunNav";
import { WeightsPanel } from "@/components/WeightsPanel";
import { MeasureName } from "@/components/MeasureName";
import { num } from "@/lib/format";
import { GRADE_HELP, TAB_LABEL, VIEW_INTRO } from "@/lib/plain";
import { FEW, GRADE_ROWS, VERDICT_TEXT, range, signed, swings, verdict } from "@/lib/selection";
import type { PairedDifference, SelectionReport, SelectionRule, SelectionView, SelectionWeights } from "@/lib/types";

export const dynamic = "force-dynamic";

const RULE_NAME: Record<string, string> = {
  source_cap: "At most 2 passages from one work",
  guarantee: "A place for every collection",
  quota: "At most 3 passages from one collection",
};
const RULE_ACT: Record<string, string> = {
  source_cap: "passages it stopped",
  guarantee: "passages it brought in",
  quota: "passages it stopped",
};
const PROMPT_NAME: Record<string, string> = { production: "Today's prompt", "holistic-v2": "The new prompt" };
const PARTS = ["R", "Y", "P", "C", "H"];
const AVERAGES = [
  "Q", ...PARTS, "base", "ndcg3", "exceptional", "strong", "supporting", "weak", "exceptional_retention", "first_exceptional",
  "avoidable_misses", "regret", "repeats", "cautions",
];

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

function Diff({ d }: { d: PairedDifference }) {
  return (
    <td className="n">
      {signed(d.mean)}
      <div className="small muted">{d.interval ? range(d.interval) : d.n === 1 ? "one question, no range" : ""}</div>
    </td>
  );
}

function Comparisons({ r }: { r: SelectionReport }) {
  const label = (id: string) => r.arms.find((a) => a.arm_id === id)?.label ?? id;
  return (
    <>
      <div className="scroll">
        <table className="wrap-head" data-testid="comparisons">
          <thead>
            <tr>
              <th>What is being asked</th>
              <th className="n">Change in overall score</th>
              <th>How sure</th>
              <th className="n">Better / same / worse</th>
              {PARTS.map((p) => (
                <th key={p} className="n">
                  {r.measures[p].label}
                </th>
              ))}
              <th className="n">{r.measures.exceptional.label} (count)</th>
            </tr>
          </thead>
          <tbody>
            {r.comparisons.map((c) => {
              const q = c.measures.Q;
              return (
                <tr key={`${c.first}>${c.second}`}>
                  <td className="arm-meaning">
                    <strong>{c.asks}</strong>
                    {c.exploratory && <span className="explore-label small"> Added after the results were read</span>}
                    <div className="small muted">
                      From &ldquo;{label(c.first)}&rdquo; to &ldquo;{label(c.second)}&rdquo;
                    </div>
                  </td>
                  <td className="n">
                    <strong>{signed(q.mean)}</strong>
                    <div className="small muted">likely range {range(q.interval)}</div>
                  </td>
                  <td className="sure">
                    {VERDICT_TEXT[verdict(q.n, q.interval, c.strict_interval)]}
                    <div className="small muted">
                      {plural(q.n, "question")}
                      {q.effect !== null && q.n >= FEW && `, effect size ${signed(q.effect, 2)}`}
                    </div>
                  </td>
                  <td className="n">
                    {q.wins} / {q.ties} / {q.losses}
                  </td>
                  {PARTS.map((p) => (
                    <Diff key={p} d={c.measures[p]} />
                  ))}
                  <Diff d={c.measures.exceptional} />
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <Explain label="How to read this table">
        <p>
          Each row compares two setups question by question. A plus means the second setup did better. The small numbers
          are the likely range (a 95% confidence interval): if we drew another set of questions like these, the average
          would probably land in it. When the range includes 0, the change may be chance.
        </p>
        <p>
          <strong>How sure</strong> is stricter. With {r.comparisons.length} comparisons made at once, one can look real
          by luck, so &ldquo;clear&rdquo; needs a wider range (Bonferroni correction) to stay away from 0. Below {FEW}{" "}
          questions it never claims a difference.
        </p>
        <p>
          <strong>Effect size</strong> is the average change divided by how much the change varies between questions:
          about 0.2 is small, 0.5 medium, 0.8 large. &ldquo;Same&rdquo; means within half a point.
        </p>
      </Explain>
    </>
  );
}

function Averages({ r }: { r: SelectionReport }) {
  return (
    <>
      <div className="scroll">
        <table className="wrap-head" data-testid="averages">
          <thead>
            <tr>
              <th>Average per question</th>
              {r.arms.map((a) => (
                <th key={a.arm_id} className="n">
                  {a.label}
                </th>
              ))}
              <th className="n">{r.reference_arm.label}</th>
            </tr>
          </thead>
          <tbody>
            {AVERAGES.map((m) => (
              <tr key={m}>
                <td>
                  <MeasureName m={r.measures[m]} />
                </td>
                {r.arms.map((a) => {
                  const x = r.averages[a.arm_id][m];
                  return (
                    <td key={a.arm_id} className="n">
                      {num(x.mean)}
                      {x.n > 0 && x.n < r.coverage.scored && <div className="small muted">{plural(x.n, "question")}</div>}
                    </td>
                  );
                })}
                <td className="n muted">{num(r.reference?.[m])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        {r.reference_arm.label}: {r.reference_arm.plain} No setup can beat its &ldquo;{r.measures.base.label.toLowerCase()}&rdquo;, because it was built from the same
        grades that score them. On a single part, such as useful passages, a setup can still come out ahead. It shows how much room there is, not a design to copy.
      </p>
    </>
  );
}

function Stages({ r }: { r: SelectionReport }) {
  const first = r.arms[0];
  return (
    <div className="scroll">
      <table className="wrap-head" data-testid="stage-totals">
        <thead>
          <tr>
            <th>The judge&apos;s grade</th>
            <th className="n">Available</th>
            {r.arms.map((a) => (
              <th key={a.arm_id} className="n">
                {a.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {GRADE_ROWS.filter(([g]) => g !== "ungraded" || r.stages[first.arm_id][g].available > 0).map(([g, label]) => (
            <tr key={g}>
              <td>
                <Grade g={g === "ungraded" ? null : Number(g)} /> {label}
              </td>
              <td className="n">{r.stages[first.arm_id][g].available}</td>
              {r.arms.map((a) => {
                const s = r.stages[a.arm_id][g];
                return (
                  <td key={a.arm_id} className="n">
                    <strong>{s.shown}</strong>
                    <div className="small muted">{s.passed} passed</div>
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

function Losses({ r }: { r: SelectionReport }) {
  return (
    <div className="scroll">
      <table className="wrap-head" data-testid="losses">
        <thead>
          <tr>
            <th>Setup</th>
            <th className="n">Exceptional passages not shown</th>
            <th className="n">Of those, a weaker card was shown</th>
            <th>Why they were left out</th>
          </tr>
        </thead>
        <tbody>
          {r.arms.map((a) => {
            const l = r.losses[a.arm_id];
            const why = Object.entries(l.by_fate["4"]).sort((x, y) => y[1] - x[1]);
            return (
              <tr key={a.arm_id}>
                <td>{a.label}</td>
                <td className="n">
                  {why.reduce((n, [, k]) => n + k, 0)} of {l.available["4"]}
                </td>
                <td className="n">{l.avoidable["4"] ?? 0}</td>
                <td>
                  {why.map(([f, n]) => (
                    <div key={f} className="small">
                      {n}: {r.fates[f]}
                    </div>
                  ))}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Rules({ r }: { r: SelectionReport }) {
  const grades = (g: Record<string, number>) =>
    GRADE_ROWS.filter(([k]) => g[k])
      .map(([k, label]) => `${g[k]} ${label.toLowerCase()}`)
      .join(", ") || "nothing";
  const total = (x: SelectionRule) => Object.values(x.swapped_in).reduce((a, b) => a + b, 0);
  return (
    <div className="scroll">
      <table className="wrap-head" data-testid="rules">
        <thead>
          <tr>
            <th>Production&apos;s rule</th>
            <th className="n">Questions where it acted</th>
            <th className="n">Questions where the cards change without it</th>
            <th>Without it, the reader gains</th>
            <th>Without it, the reader loses</th>
            <th className="n">Change in overall score without it</th>
            <th className="n">The same, counting only questions whose cards change</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(r.rules).map(([k, x]) => (
            <tr key={k}>
              <td className="arm-meaning">{RULE_NAME[k] ?? k}</td>
              <td className="n">
                {x.acted} of {x.questions}
                <div className="small muted">
                  {x.passages_stopped} {RULE_ACT[k]}
                </div>
              </td>
              <td className="n">{x.changed.length}</td>
              <td>{total(x) ? grades(x.swapped_in) : "nothing"}</td>
              <td>{grades(x.swapped_out)}</td>
              <Diff d={x.all.Q} />
              <Diff d={x.when_changed.Q} />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Interaction({ r }: { r: SelectionReport }) {
  const i = r.interaction?.Q;
  if (!i || !i.n) return <p className="empty">Needs both prompts&apos; answers and full grades. Not available yet.</p>;
  return (
    <>
      <div className="scroll">
        <table className="gradetable" data-testid="interaction">
          <thead>
            <tr>
              <th>Average overall score</th>
              <th className="n">With the three rules</th>
              <th className="n">Without them</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Today&apos;s prompt</td>
              <td className="n">{num(i.cells.today_rules)}</td>
              <td className="n">{num(i.cells.today_free)}</td>
            </tr>
            <tr>
              <td>The new prompt</td>
              <td className="n">{num(i.cells.new_rules)}</td>
              <td className="n">{num(i.cells.new_free)}</td>
            </tr>
            <tr>
              <td>What the new prompt adds</td>
              <td className="n">{signed(i.prompt_with_rules)}</td>
              <td className="n">{signed(i.prompt_without_rules)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>
        The new prompt&apos;s gain is {signed(i.interaction)} points different without the rules (likely range{" "}
        {range(i.interval)}, {plural(i.n, "question")}).{" "}
        {i.interval && i.interval[0] <= 0 && i.interval[1] >= 0
          ? "That range includes 0, so the prompt and the rules may simply add up."
          : i.n < FEW
            ? "Too few questions to rely on."
            : "So the prompt and the rules change each other's effect."}
      </p>
    </>
  );
}

function Prompts({ r }: { r: SelectionReport }) {
  const lines = r.prompt_diff.filter((l) => !/^(---|\+\+\+|@@)/.test(l) && l.slice(1).trim() !== "");
  return (
    <>
      <Explain label="What changed, line by line" testid="prompt-diff">
        <p>Green lines are only in the new prompt. Red lines are only in today&apos;s. The rest is the same in both.</p>
        <div className="diff">
          {lines.map((l, i) => (
            <p key={i} className={l[0] === "+" ? "add" : l[0] === "-" ? "del" : ""}>
              <span className="sr-only">{l[0] === "+" ? "Added: " : l[0] === "-" ? "Removed: " : ""}</span>
              {l.slice(1)}
            </p>
          ))}
        </div>
      </Explain>
      {Object.entries(r.prompts).map(([k, p]) => (
        <div key={k}>
          <Explain label={`${PROMPT_NAME[k] ?? k}, in full (${p.words} words, version ${k})`}>
            <pre className="prompt">{p.text}</pre>
          </Explain>
        </div>
      ))}
    </>
  );
}

function Online({ r }: { r: SelectionReport }) {
  const rows = Object.entries(r.online_cost);
  if (!rows.length)
    return <p className="empty">This run asked the AI nothing: it reuses the rankings of earlier searches.</p>;
  return (
    <>
      <div className="scroll">
        <table className="wrap-head">
          <thead>
            <tr>
              <th>The final AI step</th>
              <th className="n">Cost per search</th>
              <th className="n">Typical time</th>
              <th className="n">Slowest</th>
              <th className="n">Tokens read</th>
              <th className="n">Tokens written</th>
              <th className="n">Answers refused and asked again</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([k, x]) => (
              <tr key={k}>
                <td>{PROMPT_NAME[k] ?? k}</td>
                <td className="n">${x.cost_per_search.toFixed(4)}</td>
                <td className="n">{x.seconds_median.toFixed(1)} s</td>
                <td className="n">{x.seconds_slowest.toFixed(1)} s</td>
                <td className="n">{Math.round(x.input_tokens).toLocaleString()}</td>
                <td className="n">{Math.round(x.output_tokens).toLocaleString()}</td>
                <td className="n">
                  {x.refused_answers} (of {x.answers + x.refused_answers})
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        From the provider&apos;s own token counts (a token is a word piece). &ldquo;No final AI ranking&rdquo; skips this
        cost and wait entirely. Grading is separate: it runs on a subscription and a live search never pays for it.
      </p>
    </>
  );
}

export default async function SelectionPage({
  params,
  searchParams,
}: {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { runId } = await params;
  const { weights: start } = await searchParams;
  let v: SelectionView;
  let w: SelectionWeights;
  try {
    [v, w] = await Promise.all([api.selection(runId), api.selectionWeights(runId)]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const r = v.report;
  const c = r.coverage;
  const run = encodeURIComponent(v.run.run_id);
  const intro = VIEW_INTRO.Selection;
  const has = (id: string) => r.arms.some((a) => a.arm_id === id);
  const label = (id: string) => r.arms.find((a) => a.arm_id === id)?.label ?? id;
  const uncut = r.length === "natural";
  const today = r.baseline ?? "B-production";
  const rival = !has("B-production") ? (r.comparisons[0]?.second ?? today) : uncut && has("G-holistic-quota-only") ? "G-holistic-quota-only" : has("E-holistic-relaxed") ? "E-holistic-relaxed" : "C4-relaxed";
  const top = has(today) && has(rival) ? swings(r, today, rival) : [];
  const missed = r.questions
    .filter((q) => (q.avoidable ?? 0) > 0)
    .sort((a, b) => b.avoidable! - a.avoidable!)
    .slice(0, 5);
  const to = (id: string, q = "") => `/runs/${run}/selection/${encodeURIComponent(id)}${q}`;
  const madeUp = v.run.corpus_publication === "rehearsal";
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <span style={{ overflowWrap: "anywhere" }}>{v.run.run_id}</span>
      </p>
      <h1>{TAB_LABEL.Selection}</h1>
      <p className="intro" data-testid="view-intro">
        <strong>{intro.question}</strong> {intro.read}
      </p>
      <Explain label="What are the setups?" testid="setup-help">
        <ul>
          {r.arms.map((a) => (
            <li key={a.arm_id}>
              <strong>{a.label}.</strong> {a.plain}
            </li>
          ))}
          <li>
            <strong>{r.reference_arm.label}.</strong> {r.reference_arm.plain}
          </li>
        </ul>
        <p>{GRADE_HELP}</p>
      </Explain>
      <Indicators ind={v.indicators} />
      {madeUp && c.graded > 0 && (
        <p className="empty">Rehearsal: these passages and grades are invented, so the numbers mean nothing.</p>
      )}
      <RunNav runId={v.run.run_id} active="Selection" query="" selection models={v.models} thresholds={v.indicators.threshold_study} />

      <h2>Which rules each setup keeps</h2>
      <Rulebook arms={r.arms.map((a) => ({ ...a, source_cap: !a.dropped.includes("source_cap"), guarantee: !a.dropped.includes("guarantee"), quota: !a.dropped.includes("quota") }))} />
      <p className="small" data-testid="length-note">
        {uncut ? (
          <>
            <strong>Uncut lists.</strong> Every list is as long as its setup&apos;s own rules leave it: what a reader would get. Lengths may
            differ between setups.
          </>
        ) : (
          <>
            <strong>Lists at equal length.</strong> Every list is cut to production&apos;s number of cards for the question. A reader would not
            get exactly these lists.
          </>
        )}
      </p>

      {v.final_study && (
        <p>
          <Link href={`/runs/${run}/selection/final-study`} data-testid="final-study-link">
            Final study: are the site&apos;s own two rules, and the new prompt, worth having?
          </Link>
        </p>
      )}
      {v.follow_up && (
        <p>
          <Link href={`/runs/${run}/selection/follow-up`} data-testid="follow-up-link">
            Follow-up study: is a place for every collection worth it, and does the score measure the right thing?
          </Link>
        </p>
      )}

      <p className={c.scored < c.open ? "empty" : "small"} data-testid="coverage">
        {c.graded.toLocaleString()} of {c.passages.toLocaleString()} candidate passages are graded.{" "}
        <strong>
          {c.scored} of {c.open} open questions are fully graded
        </strong>{" "}
        and count in the scores below.
        {c.scored < c.open &&
          " Any other is left out until every one of its candidates has a grade, because an ungraded passage is unknown, not bad."}
        {c.special.length > 0 &&
          ` ${plural(c.special.length, "question")} that ask for one exact passage, or about something the library lacks, are kept out of every average.`}
      </p>

      {c.scored > 0 && (
        <>
          <h2>What each change does</h2>
          <Comparisons r={r} />

          <h2 id="weights">Weigh the score yourself</h2>
          <p className="small">
            The overall score is one opinion about what matters. Move the weights to see which results depend on it. Everything else on this
            page keeps the official score.
          </p>
          <WeightsPanel runId={v.run.run_id} data={w} arms={r.arms} start={typeof start === "string" ? start : null} baseline={today} />

          <h2>Setups in full</h2>
          <Averages r={r} />
        </>
      )}

      <h2>From available to shown</h2>
      <p className="small">
        All open questions together. &ldquo;Available&rdquo; is what every setup had to choose from; the bold number is
        how many of them it showed. The small number is how many passed the ranking&apos;s minimum score. A setup can
        show more than passed: the rule that gives every collection a place may bring in one that scored just too low.
      </p>
      {c.scored < c.open && (
        <p className="empty">
          This table includes questions that are only partly graded. Do not compare setups with it yet: some show many
          more ungraded cards than others.
        </p>
      )}
      <Stages r={r} />

      {c.scored > 0 && (
        <>
          <h2>Exceptional passages that did not reach the reader</h2>
          <p className="small">
            Nearly identical passages are merged in every setup. That is not one of the three rules under test.
          </p>
          <Losses r={r} />

          {Object.keys(r.rules).length > 0 && (
            <>
              <h2>What production&apos;s three rules do</h2>
              <Rules r={r} />
            </>
          )}
        </>
      )}

      {!uncut && (
        <>
          <h2>Does the new prompt make the rules unnecessary?</h2>
          <Interaction r={r} />
        </>
      )}

      {r.preferences.length > 0 && (
        <>
          <h2>Which list the judge would rather read</h2>
          <p className="small">
            The judge reads both lists without knowing which is which, twice, in both orders. A choice that flips with the
            order counts as no steady preference.
          </p>
          <ul>
            {r.preferences.map((p) => (
              <li key={`${p.first}>${p.second}`}>
                {p.not_judged === c.open ? (
                  <>
                    &ldquo;{label(p.first)}&rdquo; or &ldquo;{label(p.second)}&rdquo;: not judged yet.
                  </>
                ) : (
                  <>
                {label(p.first)}: <strong>{p.prefers_first}</strong>. {label(p.second)}:{" "}
                <strong>{p.prefers_second}</strong>. No preference {p.tie}, no steady preference {p.depends_on_order}, same
                list {p.same_list}, not judged yet {p.not_judged}.
                  </>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      <h2>Would the AI choose the same way twice?</h2>
      <Stability r={r} s={v.stability} />

      <h2>Can these scores be trusted?</h2>
      <ScoreChecks r={r} />
      <h3>Passages the judge saw only in part</h3>
      <ContextCheck r={r} />

      <h2>The two prompts</h2>
      <Prompts r={r} />

      <h2>Cost and wait</h2>
      <Online r={r} />

      {(top.length > 0 || missed.length > 0) && (
        <>
          <h2>Questions worth opening first</h2>
          <div className="grid">
            {top.length > 0 && (
              <section className="panel">
                <h3>
                  Biggest score changes from &ldquo;{label(today)}&rdquo; to &ldquo;{label(rival)}&rdquo;
                </h3>
                <ul>
                  {top.map((q) => (
                    <li key={q.case_id}>
                      <Link href={to(q.case_id, `?setup=${rival}&against=${today}`)}>{q.question}</Link> ({signed(q.by)}
                      {!q.whole && ", passages only"})
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {missed.length > 0 && (
              <section className="panel">
                <h3>Production passed over the most strong passages</h3>
                <ul>
                  {missed.map((q) => (
                    <li key={q.case_id}>
                      <Link href={to(q.case_id)}>{q.question}</Link> ({q.avoidable})
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </>
      )}

      <h2>Every question</h2>
      <p className="small">
        Under each setup is its overall score, out of 100. A dash means the question or that setup&apos;s whole list is
        not graded yet, or the score does not apply to the question.
      </p>
      <div className="scroll">
        <table className="wrap-head" data-testid="questions">
          <thead>
            <tr>
              <th>Question</th>
              <th className="n">Candidates graded</th>
              <th className="n">Exceptional found so far</th>
              <th className="n">Cards shown</th>
              {r.arms.map((a) => (
                <th key={a.arm_id} className="n">
                  {a.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {r.questions.map((q) => (
              <tr key={q.case_id}>
                <td className="arm-meaning">
                  <Link href={to(q.case_id)}>{q.question}</Link>
                  {q.profile !== "open" && (
                    <div className="small muted">
                      {q.profile === "gap" ? "about something the library lacks" : "asks for one exact passage"}: not
                      averaged
                    </div>
                  )}
                </td>
                <td className="n">
                  {q.pool.graded} of {q.pool.size}
                </td>
                <td className="n">{q.pool.by_grade["4"] ?? 0}</td>
                <td className="n">{q.matched_count}</td>
                {r.arms.map((a) => (
                  <td key={a.arm_id} className="n">
                    {q.profile === "open" ? num(q.scores[a.arm_id]?.Q) : "—"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Explain label="What this study cannot tell you">
        <ul>
          <li>
            It only covers the last step. A good passage the search never found is not in the shared list, so it cannot
            show up here as missed.
          </li>
          <li>
            {uncut
              ? "Lists may differ in length. A longer list can earn more for useful passages and lose on precision, so read the number of cards beside the score."
              : "Every setup is cut to production's number of cards for each question, so that a longer list cannot win by length. Without that cut some setups would show more."}
          </li>
          <li>One AI judge made all the grades. It can be consistently wrong in ways these ranges do not show.</li>
          <li>
            The new prompt asks for a priority: how much a passage adds beside the others. A very relevant passage that
            repeats another can score low. So even if the new prompt chooses better, its scores may not suit the
            relevance percentage readers see.
          </li>
          {r.cohere_only.passages > 0 && (
            <li>
              A real search without the final AI step could also reach past the shared list. It would have on{" "}
              {r.cohere_only.outside_pool.length} of {r.cohere_only.questions} questions, for {r.cohere_only.passages}{" "}
              passages in all.
            </li>
          )}
        </ul>
      </Explain>
    </>
  );
}
