import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Indicators } from "@/components/Indicators";
import { Def } from "@/components/Def";
import { CardText } from "@/components/CardText";
import { Grade, Hist } from "@/components/Grade";
import { LostPassages } from "@/components/LostPassages";
import { ScoreExplorer } from "@/components/ScoreExplorer";
import { num } from "@/lib/format";
import type { CaseView } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function Inspector({
  params,
  searchParams,
}: {
  params: Promise<{ runId: string; caseId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { runId, caseId } = await params;
  const sp = await searchParams;
  const reweighted = ["R", "Y", "P", "C", "H", "signal", "yield_scale", "base"].some((k) => typeof sp[k] === "string");
  let v: CaseView, defs;
  try {
    [v, defs] = await Promise.all([api.case(runId, caseId), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <Link href={`/runs/${run}`}>{v.run.run_id}</Link> / {v.case.case_id}
      </p>
      <h1>{v.case.question ?? v.case.case_id}</h1>
      <Indicators ind={v.indicators} />
      {v.case.intent && <p className="muted">Intent: {v.case.intent}</p>}
      <p className="small muted">
        Scoring profile {v.case.profile ?? "open"} · {v.pool.length} passages in the judged pool (every passage any arm
        saw) · grades{" "}
        {v.pool.map((p) => (
          <span key={p.passage_id} title={p.reference ?? p.document_title}>
            <Grade g={p.grade} />{" "}
          </span>
        ))}
      </p>

      {reweighted && (
        <p className="small explore-label" data-testid="profile-not-applied">
          The exploratory profile from the views is not applied on this page: the scores here are the frozen
          profiles&apos;. Use the panel below to explore this question.
        </p>
      )}
      <ScoreExplorer
        runId={v.run.run_id}
        caseId={v.case.case_id}
        frozen={v.arms
          .filter((a, i) => v.arms.findIndex((b) => b.arm_id === a.arm_id) === i)
          .map((a) => ({
            arm_id: a.arm_id,
            label: a.label,
            original: a.scores["original-v1"]?.value ?? null,
            position: a.scores["position-v1"]?.value ?? null,
          }))}
      />

      <div className="grid">
        {v.arms.map((a) => {
          const s = a.scores["original-v1"];
          return (
            <section className="panel" key={a.attempt_id} data-testid={`arm-${a.arm_id}`}>
              <h2 style={{ marginTop: 0 }}>
                {a.arm_id} <span className="muted small">{a.code}</span>
              </h2>
              <div className="small muted">
                {a.label} · {a.completion} · source {a.source} · rep {a.repetition}
              </div>
              {a.excluded && (
                <p className="small explore-label" data-testid={`excluded-${a.arm_id}`}>
                  Not scored: {a.excluded}
                </p>
              )}
              <div className="scroll">
                <table style={{ margin: "0.5rem 0" }}>
                  <thead>
                    <tr>
                      <th className="n">
                        <Def k="Q" defs={defs} />
                      </th>
                      {(["R", "Y", "P", "C", "H", "ndcg3", "ndcg5"] as const).map((k) => (
                        <th className="n" key={k}>
                          <Def k={k} defs={defs} label={k.replace("ndcg", "@")} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td className="n">
                        <strong>{num(s?.value, 2)}</strong>
                      </td>
                      {(["R", "Y", "P", "C", "H", "ndcg3", "ndcg5"] as const).map((k) => (
                        <td className="n" key={k}>
                          {num(s?.components[k])}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
              <div className="small muted">
                Position-sensitive P: {num(a.scores["position-v1"]?.components.P)} (Q{" "}
                {num(a.scores["position-v1"]?.value, 2)}) · set judge: complementarity {a.set?.complementarity ?? "—"},
                holistic {a.set?.holistic ?? "—"}
              </div>

              <h3>Displayed ({a.displayed.length})</h3>
              <ol className="cards" data-testid={`displayed-${a.arm_id}`}>
                {a.displayed.map((c) => (
                  <li key={`${c.rank}-${c.passage_id}`}>
                    <span className="muted small">{c.rank}.</span> <Grade g={c.grade} />{" "}
                    <span className="ref">{c.reference ?? c.document_title}</span>
                    <div className="meta">
                      {c.author ?? "—"} · {c.document_title} · {c.collection}
                      {c.voice ? ` · voice ${c.voice}` : ""}
                    </div>
                    <CardText c={c} />
                    {c.attached.length > 0 && (
                      <ul className="attached" aria-label={`Context shown with card ${c.rank}`} data-testid="attached">
                        {c.attached.map((x) => (
                          <li key={x.passage_id}>
                            <span className="relation">{x.relation ?? "attached"}</span>{" "}
                            {x.missing ? (
                              <span className="meta">{x.passage_id}: not in this run&apos;s passages</span>
                            ) : (
                              <>
                                <Grade g={x.grade} /> <span className="ref">{x.reference ?? x.document_title}</span>
                                <div className="meta">
                                  {x.author ?? "—"} · {x.document_title}
                                  {x.voice ? ` · voice ${x.voice}` : ""}
                                  {x.lifecycle !== "live" ? ` · ${x.lifecycle}` : ""}
                                </div>
                                <CardText c={x} label={`${x.relation ?? "Context"} text`} />
                              </>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ol>

              <h3>Lost ({a.lost.length})</h3>
              <LostPassages runId={v.run.run_id} arm={a} />

              <h3>Stage flow</h3>
              <div className="scroll">
                <table data-testid={`stages-${a.arm_id}`}>
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Stage</th>
                      <th className="n">Events</th>
                      <th className="n">Out</th>
                      <th className="n">Cut</th>
                      <th>Surviving grades</th>
                      <th>Cut grades</th>
                    </tr>
                  </thead>
                  <tbody>
                    {a.stages.map((st) => (
                      <tr key={st.stage_id}>
                        <td>{st.stage_seq}</td>
                        <td>{st.stage}</td>
                        <td className="n">{st.events}</td>
                        <td className="n">{st.out}</td>
                        <td className="n">{st.dropped + st.merged + st.not_selected || ""}</td>
                        <td>
                          <Hist h={st.out_grades} />
                        </td>
                        <td>{st.dropped + st.merged + st.not_selected ? <Hist h={st.cut_grades} /> : null}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="small">
                <a href={`/runs/${run}/latency?attempt=${encodeURIComponent(a.attempt_id)}`}>Timing of this attempt</a>
              </p>
            </section>
          );
        })}
      </div>
    </>
  );
}
