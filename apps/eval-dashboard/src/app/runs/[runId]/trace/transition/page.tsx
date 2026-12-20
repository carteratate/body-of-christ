import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Grade, Hist } from "@/components/Grade";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import { num } from "@/lib/format";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

// G11: one stage of one arm, question by question. Every passage the stage saw, with its input
// and output ranks, decision and reason, its pool grade, and, for a strong passage it cut, the
// weakest kept passage that took its place; the instance's ceiling figures beside it.
const CUT = new Set(["dropped", "not_selected", "merged"]);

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
        <Link href={`/runs/${run}/trace?${back.toString()}`}>← Trace</Link> · arm <strong>{v.arm}</strong> · stage{" "}
        <strong>{v.stage}</strong>
        {v.case_id ? ` · question ${v.case_id}` : ""}
      </p>
      <nav className="controls" aria-label="Stage">
        <span className="small">Stage:</span>
        {v.stages.map((s) => (
          <Link
            key={s}
            href={`/runs/${run}/trace/transition?${withStage(s)}`}
            aria-current={s === v.stage ? "page" : undefined}
            className={s === v.stage ? "frontier" : ""}
          >
            {s}
          </Link>
        ))}
      </nav>
      <p className="small muted">{v.note}</p>
      {v.questions.length === 0 && <p>No completed attempt of this arm ran this stage.</p>}
      {v.questions.map((q, qi) => (
        <details key={q.attempt_id} open={qi < 3 || v.case_id !== null} className="transition" data-testid="tq">
          <summary>
            <strong>{q.case_id}</strong> {q.question}{" "}
            <Link href={`/runs/${run}/cases/${encodeURIComponent(q.case_id)}`} className="small">
              inspect
            </Link>
          </summary>
          {q.instances.map((i) => (
            <div key={i.stage_id} className="instance">
              {(i.collection || q.instances.length > 1) && (
                <p className="small">
                  Instance {i.stage_id}
                  {i.collection ? ` · ${i.collection}` : ""}
                </p>
              )}
              {i.figures && !v.retrieval && (
                <p className="small" data-testid="ceiling">
                  In {i.figures.n_in ?? "—"} → out {i.figures.n_out ?? "—"} · strong {i.figures.strong_in ?? "—"} →{" "}
                  {i.figures.strong_out ?? "—"} · gain kept {num(i.figures.retained_gain, 2)} of best reachable{" "}
                  {num(i.figures.legal_best_gain, 2)} (efficiency {num(i.figures.efficiency, 2)}) · cap cost{" "}
                  {num(i.figures.cap_cost, 2)}
                </p>
              )}
              {(i.in_grades || i.out_grades) && (
                <p className="small">
                  {i.in_grades && (
                    <>
                      Grades in <Hist h={i.in_grades} />{" "}
                    </>
                  )}
                  {i.out_grades && (
                    <>
                      Grades out <Hist h={i.out_grades} />
                    </>
                  )}
                </p>
              )}
              {i.approximations.length > 0 && <p className="small muted">Approximate: {i.approximations.join("; ")}</p>}
              <div className="scroll">
                <table data-testid="transition-passages">
                  <thead>
                    <tr>
                      <th className="n">In</th>
                      <th className="n">Out</th>
                      <th>Grade</th>
                      <th>Passage</th>
                      <th>Decision</th>
                      <th>Kept in its place</th>
                    </tr>
                  </thead>
                  <tbody>
                    {i.passages.map((p) => (
                      <tr key={`${p.passage_id}-${p.decision}`} className={CUT.has(p.decision) ? "cut" : undefined}>
                        <td className="n">{p.input_rank ?? "—"}</td>
                        <td className="n">{p.output_rank ?? "—"}</td>
                        <td>
                          <Grade g={p.grade} />
                        </td>
                        <td>
                          <span title={p.passage_id}>{p.reference ?? p.passage_id}</span>
                          {p.path_label ? <span className="small muted"> · {p.path_label}</span> : null}
                        </td>
                        <td>
                          {p.decision}
                          {p.reason ? <span className="small muted"> · {p.reason}</span> : null}
                          {p.merged_into ? <span className="small muted"> · into {p.merged_into}</span> : null}
                        </td>
                        <td>
                          {p.substitute ? (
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
