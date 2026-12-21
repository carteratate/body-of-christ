import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { Grade } from "@/components/Grade";
import { Judging } from "@/components/Judging";
import { toQuery } from "@/components/RunNav";
import { Explain } from "@/components/Explain";
import { degradationText, plainReason, questionText } from "@/lib/plain";
import { ViewShell } from "@/components/ViewShell";
import { cohortArms, num } from "@/lib/format";
import type { ReliabilityView } from "@/lib/types";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

// A search's outcome and a grade's status, in plain words (records.Attempt.completion, Judgment.status).
const COMPLETION: Record<string, string> = {
  completed: "finished",
  degraded: "finished with a fallback",
  failed: "failed",
  abandoned: "given up",
};
const STATUS: Record<string, string> = {
  valid: "usable",
  invalid: "unusable output",
  uncertain: "judge unsure",
  abstained: "judge declined",
  unjudgeable: "could not be graded",
};

export default async function ReliabilityPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const query = toQuery(await searchParams);
  let v, defs;
  try {
    [v, defs] = await Promise.all([api.view(runId, "reliability", query), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  const qs = query ? `?${query}` : "";
  const events = v.arms_data.flatMap((a) => [
    ...a.failures.map((f) => ({
      arm: a.arm_id,
      kind: f.completion,
      case_id: f.case_id,
      detail: f.reason ? plainReason(f.reason) : "",
      id: f.attempt_id,
    })),
    ...a.retries.map((r) => ({
      arm: a.arm_id,
      kind: "retried",
      case_id: r.case_id,
      detail: `the second try ${COMPLETION[r.completion] ?? r.completion}`,
      id: r.attempt_id,
    })),
    ...a.degraded.map((d) => ({
      arm: a.arm_id,
      kind: "fell back",
      case_id: d.case_id,
      detail: d.degradations.map(degradationText).join("; "),
      id: d.attempt_id,
    })),
  ]);
  const byCase = new Map<string, typeof v.stability>();
  for (const s of v.stability) byCase.set(s.case_id, [...(byCase.get(s.case_id) ?? []), s]);
  return (
    <ViewShell head={v} active="Reliability" query={query}>
      <h2>Did the searches finish?</h2>
      <Explain label="What do the columns mean?" testid="reliability-help">
        <ul>
          <li>
            <strong>Worked first time</strong>: {defs.reliability?.plain}
          </li>
          <li>
            <strong>Worked in the end</strong>: {defs.experienced_success?.plain} A search that fell back does not count
            as worked; one that failed and then worked on a second try does.
          </li>
          <li>
            <strong>Retried</strong>: searches run a second time after a failure.
          </li>
          <li>
            <strong>Fell back</strong>: searches that finished, but with a step replaced by a simpler one (for example
            when a provider did not answer). Their results may be worse.
          </li>
          <li>
            <strong>Cards not graded</strong> and <strong>sets not graded</strong>: what the judge has not graded yet. A
            search with either cannot get an overall score.
          </li>
        </ul>
      </Explain>
      <div className="scroll">
        <table data-testid="reliability">
          <thead>
            <tr>
              <th>Setup</th>
              <th className="n">Searches</th>
              <th className="n">Worked first time</th>
              <th className="n">Worked in the end</th>
              <th className="n">Retried</th>
              <th className="n">Failed</th>
              <th className="n">Fell back</th>
              <th className="n">Cards not graded</th>
              <th className="n">Sets not graded</th>
            </tr>
          </thead>
          <tbody>
            {v.arms_data.map((a) => (
              <tr key={a.arm_id}>
                <td>{a.arm_id}</td>
                <td className="n">{a.first_attempts}</td>
                <td className="n">
                  <Fig f={a.first_attempt_success} defs={defs} />
                </td>
                <td className="n">
                  <Fig f={a.experienced_success} defs={defs} />
                </td>
                <td className="n">{a.retries.length}</td>
                <td className="n">{a.failures.length}</td>
                <td className="n">{a.degraded.length}</td>
                <td className="n">{a.unjudged_cards}</td>
                <td className="n">{a.missing_set_judgments.length}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {events.length > 0 && (
        <ul className="small" data-testid="reliability-events">
          {events.map((e) => (
            <li key={`${e.kind}-${e.id}`}>
              <strong>{e.arm}</strong> {COMPLETION[e.kind] ?? e.kind} on{" "}
              <Link href={`/runs/${run}/cases/${encodeURIComponent(e.case_id)}${qs}`}>
                {questionText(v, e.case_id)}
              </Link>
              {e.detail ? `: ${e.detail}` : ""}
            </li>
          ))}
        </ul>
      )}

      <h2>How close each setup&apos;s results are to {v.baseline}&apos;s</h2>
      <p className="small muted">
        For each question, three things per setup: the share of cards it has in common with {v.baseline}, whether its
        first strong card is the same passage (&quot;same&quot;, &quot;other&quot;, or &quot;–&quot; when {v.baseline}{" "}
        has none), and its overall score minus {v.baseline}&apos;s.
      </p>
      <div className="scroll">
        <table data-testid="stability">
          <thead>
            <tr>
              <th>Question</th>
              {cohortArms(v)
                .filter((a) => a.arm_id !== v.baseline)
                .map((a) => (
                  <th key={a.arm_id} className="n">
                    {a.arm_id}
                  </th>
                ))}
            </tr>
          </thead>
          <tbody>
            {[...byCase.entries()].map(([c, rows]) => (
              <tr key={c}>
                <td>
                  <Link href={`/runs/${run}/cases/${encodeURIComponent(c)}${qs}`}>{questionText(v, c)}</Link>
                </td>
                {cohortArms(v)
                  .filter((a) => a.arm_id !== v.baseline)
                  .map((a) => {
                    const s = rows.find((r) => r.arm_id === a.arm_id);
                    return (
                      <td key={a.arm_id} className="n small">
                        {s
                          ? `${num(s.overlap === null ? null : s.overlap * 100, 0)}% · ${s.same_first_strong === null ? "–" : s.same_first_strong ? "same" : "other"} · ${s.q_diff === null ? "—" : (s.q_diff > 0 ? "+" : "") + s.q_diff.toFixed(1)}`
                          : "—"}
                      </td>
                    );
                  })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>Grading</h2>
      <p className="small">
        Grades by outcome (this count includes the grades made with context, shown below):{" "}
        {Object.entries(v.judge.statuses)
          .map(([k, n]) => `${n} ${STATUS[k] ?? k}`)
          .join(", ") || "none yet"}
        .{" "}
        {v.judge.calibration
          ? `${v.judge.calibration.items} passages were graded twice to check the judge is consistent: the same grade ${num(v.judge.calibration.exact * 100, 0)}% of the time, within one grade ${num(v.judge.calibration.within_one * 100, 0)}%, and ${v.judge.calibration.severe} big disagreement(s).`
          : v.judge.calibration_note}{" "}
        Head-to-head comparisons among this run&apos;s grades: {v.judge.preferences} ({v.judge.swapped} shown with the
        two sides swapped, to check the judge does not favour one side). {v.quota_note}
      </p>
      <ContextGrades v={v} run={encodeURIComponent(v.run.run_id)} />
      <Judging j={v.judging} defs={defs} />
    </ViewShell>
  );
}

// G6: grades of the same passage read alone and read with the context the reader shows beside it.
function ContextGrades({ v, run }: { v: ReliabilityView; run: string }) {
  const c = v.judge.context;
  const same = c.judged_both - c.disagreements.length;
  return (
    <section data-testid="context-grades">
      <h3>Does the context shown beside a passage change its grade?</h3>
      <Explain label="What are the two grades?" testid="context-help">
        <p>
          Some cards (search results) come with a second passage shown beside them, its context: for an objection in the
          Summa, the reply that answers it; for a reply, the objection it answers. The judge grades such a passage
          twice, in two separate requests:
        </p>
        <ul>
          <li>
            <strong>Alone</strong> (the raw grade): the passage as the search found it. This measures the search itself:
            did it find a good passage?
          </li>
          <li>
            <strong>As shown</strong> (the displayed-context grade): the passage with the context beside it, as the
            reader sees the card. This measures what the reader finally gets.
          </li>
        </ul>
        <p>
          They can differ because the context changes what the passage means. An objection read alone can seem to argue
          against the Church&apos;s teaching and read as weak; with the reply beside it, the card gives the whole answer
          and can read as stronger. Context can also make a passage look less on point.
        </p>
        <p>
          Both grades are kept so you can look at them, and they are never added together.{" "}
          <strong>Useful passages</strong> and <strong>Precision</strong> use the grade <strong>as shown</strong> for a
          card that was shown with context, because they measure what the reader gets; a card that has no usable grade
          as shown uses its grade alone instead, and the search is flagged (the Overview&apos;s list of things left out
          or flagged names it). Everything else uses the grade <strong>alone</strong>: <strong>Ranking</strong> and the
          ideal order it is compared with, and every other figure on these tabs, because they measure the search.{" "}
          <strong>Variety</strong> and <strong>Usefulness as a whole</strong> use neither: the judge grades the whole
          set of cards together. A disagreement does not mean the judge is inconsistent (the &quot;graded twice&quot;
          check further up this tab compares the same request twice). It marks a card the search and the reader see
          differently. A few are expected; there is no fixed limit, so read the counts below: many in one direction mean
          those cards read better or worse to the reader than their grade alone says.
        </p>
      </Explain>
      {c.judged_both === 0 ? (
        <p className="small muted">
          No passage in this run was graded both alone and as shown with its context, so there is nothing to compare.
        </p>
      ) : (
        <>
          <p className="small">
            {c.judged_both} passage{c.judged_both === 1 ? " was" : "s were"} graded alone and with their context
            (counting a passage once for each context it was shown with): {same} got the same grade, {c.higher} a higher
            grade with the context and {c.lower} a lower one. Grades run from 0 (irrelevant) to 4 (exceptional).{" "}
            {c.higher !== c.lower &&
              (c.lower > c.higher
                ? `Here the context lowered more grades than it raised (${c.lower} against ${c.higher}): those cards read worse to the reader than their grade alone (the one Ranking uses) says; Useful passages and Precision give them less credit where they were shown with context.`
                : `Here the context raised more grades than it lowered (${c.higher} against ${c.lower}): those cards read better to the reader than their grade alone (the one Ranking uses) says; Useful passages and Precision give them more credit where they were shown with context.`)}
          </p>
          {c.disagreements.length > 0 && (
            <p className="small">
              The table has one row per passage and context, and lists only the {c.disagreements.length}{" "}
              {c.disagreements.length === 1 ? "one" : "ones"} whose two grades differ; ↑ means the grade with the
              context is higher, ↓ lower.
            </p>
          )}
          {c.disagreements.length > 0 && (
            <div className="scroll">
              <table data-testid="context-disagreements">
                <thead>
                  <tr>
                    <th>Question</th>
                    <th>Passage</th>
                    <th>Alone</th>
                    <th>As shown</th>
                  </tr>
                </thead>
                <tbody>
                  {c.disagreements.map((d) => (
                    <tr key={`${d.case_id}-${d.subject_hash}`}>
                      <td>
                        <Link href={`/runs/${run}/cases/${encodeURIComponent(d.case_id)}`}>
                          {questionText(v, d.case_id)}
                        </Link>
                      </td>
                      <td>{d.reference ?? d.passage_id}</td>
                      <td>
                        <Grade g={d.raw} />
                      </td>
                      <td>
                        <Grade g={d.displayed} />{" "}
                        <span title={d.displayed > d.raw ? "higher with the context" : "lower with the context"}>
                          {d.displayed > d.raw ? "↑" : "↓"}
                        </span>
                        <span className="sr-only">{d.displayed > d.raw ? "higher" : "lower"}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
