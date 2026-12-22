import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Indicators } from "@/components/Indicators";
import { Def } from "@/components/Def";
import { Funnel } from "@/components/Funnel";
import { Attached, placeAbove } from "@/components/Attached";
import { CardText } from "@/components/CardText";
import { Grade, Hist } from "@/components/Grade";
import { LostPassages } from "@/components/LostPassages";
import { ScoreExplorer } from "@/components/ScoreExplorer";
import { num } from "@/lib/format";
import { COMPLETION, plainExclusion, stageName } from "@/lib/plain";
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
        <Link href="/">Runs</Link> / <Link href={`/runs/${run}`}>{v.run.run_id}</Link> / this question
      </p>
      <h1>{v.case.question ?? v.case.case_id}</h1>
      <Indicators ind={v.indicators} />
      <p className="intro">
        <strong>What each setup showed for this question, and why.</strong> Each panel is one setup: its scores, the
        cards it showed with their grades, the good passages it found but dropped, and what each step did.
      </p>
      {v.case.intent && <p className="muted">What a good answer covers: {v.case.intent}</p>}
      <p className="small muted">
        {v.case.profile && v.case.profile !== "open"
          ? `Scored as a ${v.case.profile.replace("_", " ")} question · `
          : ""}
        {v.pool.length} passages graded for this question (everything any setup found) · their grades{" "}
        {v.pool.map((p) => (
          <span key={p.passage_id} title={p.reference ?? p.document_title}>
            <Grade g={p.grade} />{" "}
          </span>
        ))}
      </p>

      <Funnel runId={v.run.run_id} arms={v.arms} corpus={v.corpus} />

      <h2>The cards and their scores</h2>
      {reweighted && (
        <p className="small explore-label" data-testid="profile-not-applied">
          The weights you changed on the other views are not used here: these are the standard scores. Use the panel
          below to try other weights for this question.
        </p>
      )}
      <ScoreExplorer
        runId={v.run.run_id}
        caseId={v.case.case_id}
        frozen={v.arms
          .filter((a, i) => v.arms.findIndex((b) => b.arm_id === a.arm_id) === i)
          .map((a) => ({
            arm_id: a.arm_id,
            label: a.meaning ?? a.label,
            original: a.scores["original-v1"]?.value ?? null,
            position: a.scores["position-v1"]?.value ?? null,
          }))}
      />

      <div className="grid">
        {v.arms.map((a) => {
          const s = a.scores["original-v1"];
          return (
            <section className="panel" key={a.attempt_id} data-testid={`arm-${a.arm_id}`}>
              <h2 style={{ marginTop: 0 }}>{a.arm_id}</h2>
              <div className="small muted">
                {a.meaning ?? a.label} · {COMPLETION[a.completion] ?? a.completion}
                {a.repetition ? ` · repeat ${a.repetition}` : ""}
              </div>
              {a.excluded && (
                <p className="small explore-label" data-testid={`excluded-${a.arm_id}`}>
                  No score: {plainExclusion(a.excluded)}
                </p>
              )}
              <div className="scroll">
                <table style={{ margin: "0.5rem 0" }} className="wrap-head">
                  <thead>
                    <tr>
                      <th className="n">
                        <Def k="Q" defs={defs} label={defs.Q?.label} />
                      </th>
                      {(["R", "Y", "P", "C", "H", "ndcg3", "ndcg5"] as const).map((k) => (
                        <th className="n" key={k}>
                          <Def k={k} defs={defs} label={defs[k]?.label ?? k} />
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
                If top cards count more: precision {num(a.scores["position-v1"]?.components.P)}, overall{" "}
                {num(a.scores["position-v1"]?.value, 2)} · the judge&apos;s grades for the whole set, 0-4: variety{" "}
                {a.set?.complementarity ?? "—"}, usefulness {a.set?.holistic ?? "—"}
              </div>

              <h3>Cards shown ({a.displayed.length})</h3>
              <ol className="cards" data-testid={`displayed-${a.arm_id}`}>
                {a.displayed.map((c) => (
                  <li key={`${c.rank}-${c.passage_id}`}>
                    <Attached items={c.attached.filter(placeAbove)} rank={c.rank} where="above" />
                    <span className="muted small">{c.rank}.</span> <Grade g={c.grade} />{" "}
                    <span className="ref">{c.reference ?? c.document_title}</span>
                    <div className="meta">
                      {[c.author, c.document_title, c.collection].filter(Boolean).join(" · ")}
                      {c.voice ? ` · voice ${c.voice}` : ""}
                    </div>
                    <CardText c={c} />
                    <Attached items={c.attached.filter((x) => !placeAbove(x))} rank={c.rank} where="below" />
                  </li>
                ))}
              </ol>

              <h3>Found but dropped ({a.lost.length})</h3>
              <p className="small muted">
                Tap one for the step that dropped it, its path through every step, and its text.
              </p>
              <LostPassages runId={v.run.run_id} arm={a} />

              <h3>Each step</h3>
              <p className="small muted">A step that runs once per collection has one row per collection.</p>
              <div className="scroll">
                <table data-testid={`stages-${a.arm_id}`} className="wrap-head">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Step</th>
                      <th className="n">Passages handled</th>
                      <th className="n">Passed on</th>
                      <th className="n">Dropped</th>
                      <th>Grades passed on</th>
                      <th>Grades dropped</th>
                    </tr>
                  </thead>
                  <tbody>
                    {a.stages.map((st) => (
                      <tr key={st.stage_id}>
                        <td>{st.stage_seq}</td>
                        <td>{stageName(st.stage)}</td>
                        <td className="n">{st.events}</td>
                        <td className="n">{st.out}</td>
                        <td className="n">{st.dropped + st.merged + st.not_selected}</td>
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
                <a href={`/runs/${run}/latency?attempt=${encodeURIComponent(a.attempt_id)}`}>
                  How long this search took, step by step
                </a>
              </p>
            </section>
          );
        })}
      </div>
    </>
  );
}
