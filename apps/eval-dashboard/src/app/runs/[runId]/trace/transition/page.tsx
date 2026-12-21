import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Grade, Hist } from "@/components/Grade";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import { num } from "@/lib/format";
import { DECISION, pathName, questionText, reasonText, stageName } from "@/lib/plain";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

// G11: one step of one setup, question by question. Every passage the stage saw, with its input
// and output ranks, decision and reason, its pool grade, and, for a strong passage it cut, the
// weakest kept passage that took its place; the instance's ceiling figures beside it.
const CUT = new Set(["dropped", "not_selected", "merged"]);
const pct = (x: number | null | undefined) => (x === null || x === undefined ? "—" : `${num(x * 100, 0)}%`);

export default async function TransitionPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const sp = await searchParams;
  const query = toQuery(sp);
  let v;
  try {
    v = await api.view(runId, "transition", query);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  // Repetitions of one question are labelled, so two tries never look like one question twice.
  const tries = new Map<string, number>();
  for (const q of v.questions) tries.set(q.case_id, (tries.get(q.case_id) ?? 0) + 1);
  const back = new URLSearchParams(query);
  back.delete("stage");
  back.delete("case");
  const withStage = (stage: string) => {
    const q = new URLSearchParams(query);
    q.set("stage", stage);
    q.delete("case");
    return q.toString();
  };
  return (
    <ViewShell head={v} active="Trace" query={back.toString()}>
      <p className="small">
        <Link href={`/runs/${run}/trace?${back.toString()}`}>← Search steps</Link> · setup <strong>{v.arm}</strong> ·
        step <strong>{stageName(v.stage)}</strong>
        {v.case_id ? ` · question "${questionText(v, v.case_id)}"` : ""}
      </p>
      <p className="intro">
        Every passage this step received or found, question by question: where it stood going in and coming out, its
        grade, and what the step did with it.
      </p>
      <nav className="controls" aria-label="Step">
        <span className="small">Step:</span>
        {v.stages.map((s) => (
          <Link
            key={s}
            href={`/runs/${run}/trace/transition?${withStage(s)}`}
            aria-current={s === v.stage ? "page" : undefined}
            className={s === v.stage ? "frontier" : ""}
          >
            {stageName(s)}
          </Link>
        ))}
      </nav>
      <p className="small muted">{v.note}</p>
      {v.questions.length === 0 && <p className="empty">No finished search of this setup ran this step.</p>}
      {v.questions.map((q, qi) => (
        <details key={q.attempt_id} open={qi < 3 || v.case_id !== null} className="transition" data-testid="tq">
          <summary>
            <strong>{q.question ?? q.case_id}</strong>
            {tries.get(q.case_id)! > 1 ? <span className="small muted"> (try {q.repetition + 1})</span> : null}{" "}
            <Link href={`/runs/${run}/cases/${encodeURIComponent(q.case_id)}`} className="small">
              open this question
            </Link>
          </summary>
          {q.instances.map((i) => (
            <div key={i.stage_id} className="instance">
              {(i.collection || q.instances.length > 1) && (
                <p className="small">
                  {i.collection ? `In the ${i.collection} collection` : "One run of this step"}
                  <span className="muted"> ({i.stage_id})</span>
                </p>
              )}
              {i.figures && !v.retrieval && (
                <p className="small" data-testid="ceiling">
                  {i.figures.n_in ?? "—"} passages in, {i.figures.n_out ?? "—"} out; strong ones (graded 3 or 4){" "}
                  {i.figures.strong_in ?? "—"} in, {i.figures.strong_out ?? "—"} out. How well it chose: it kept{" "}
                  {pct(i.figures.efficiency)} of the value it could have kept from what it was given (a better grade is
                  worth much more: 4 counts 15, 3 counts 7, 2 counts 3, 1 counts 1). The limit on passages per
                  collection cost {pct(i.figures.cap_cost)} of that value.
                </p>
              )}
              {(i.in_grades || i.out_grades) && (
                <p className="small">
                  {i.in_grades && (
                    <>
                      Grades going in <Hist h={i.in_grades} />{" "}
                    </>
                  )}
                  {i.out_grades && (
                    <>
                      Grades coming out <Hist h={i.out_grades} />
                    </>
                  )}
                </p>
              )}
              {i.approximations.length > 0 && <p className="small muted">{i.approximations.join("; ")}</p>}
              <p className="small muted">On a narrow screen the table scrolls sideways.</p>
              <div className="scroll">
                <table data-testid="transition-passages">
                  <thead>
                    <tr>
                      <th className="n">Place in</th>
                      <th className="n">Place out</th>
                      <th>Grade</th>
                      <th>Passage</th>
                      <th>What the step did</th>
                      <th>Kept in its place</th>
                    </tr>
                  </thead>
                  <tbody>
                    {i.passages.map((p, pi) => (
                      <tr
                        key={`${p.passage_id}-${p.decision}-${pi}`}
                        className={CUT.has(p.decision) ? "cut" : undefined}
                      >
                        <td className="n">{p.input_rank ?? "—"}</td>
                        <td className="n">{p.output_rank ?? "—"}</td>
                        <td>
                          <Grade g={p.grade} />
                        </td>
                        <td>
                          <span title={p.passage_id}>{p.reference ?? p.passage_id}</span>
                          {p.path_label ? <span className="small muted"> · {pathName(p.path_label)}</span> : null}
                        </td>
                        <td>
                          {DECISION[p.decision] ?? p.decision}
                          {p.reason ? <span className="small muted"> · {reasonText(p.reason)}</span> : null}
                          {p.merged_into ? (
                            <span className="small muted"> · folded into a near-duplicate ({p.merged_into})</span>
                          ) : null}
                        </td>
                        <td>
                          {p.substitute && !p.merged_into ? (
                            <>
                              <Grade g={p.substitute.grade} />{" "}
                              {p.substitute.reference ?? p.substitute.passage_id ?? "—"}
                              {p.substitute.contribution ? (
                                <span className="small muted"> · {p.substitute.contribution}</span>
                              ) : null}
                            </>
                          ) : (
                            ""
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </details>
      ))}
    </ViewShell>
  );
}
