import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { Judging } from "@/components/Judging";
import { toQuery } from "@/components/RunNav";
import { Explain } from "@/components/Explain";
import { degradationText, plainReason, questionText } from "@/lib/plain";
import { ViewShell } from "@/components/ViewShell";
import { cohortArms, num } from "@/lib/format";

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
        Grades by outcome:{" "}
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
      <Judging j={v.judging} defs={defs} />
    </ViewShell>
  );
}
