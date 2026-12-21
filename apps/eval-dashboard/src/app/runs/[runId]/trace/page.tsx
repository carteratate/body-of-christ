import Link from "next/link";
import { cohortArms } from "@/lib/format";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { Grade, Hist } from "@/components/Grade";
import { toQuery } from "@/components/RunNav";
import { Explain } from "@/components/Explain";
import { pathName, questionText, STAGE, stageName } from "@/lib/plain";
import { ViewShell } from "@/components/ViewShell";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const FIGS = [
  ["n_in", "Passages in"],
  ["n_out", "Passages out"],
  ["strong_survival", "Strong kept"],
  ["grade4_survival", "Exceptional kept"],
  ["low_removed", "Weak removed"],
  ["efficiency", "How well it chose"],
  ["topk_efficiency", "Just keeping the top"],
  ["cap_cost", "Cost of the limit"],
] as const;

export default async function TracePage({ params, searchParams }: Props) {
  const { runId } = await params;
  const sp = await searchParams;
  const query = toQuery(sp);
  let v, defs;
  try {
    [v, defs] = await Promise.all([api.view(runId, "trace", query), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  const qs = query ? `?${query}` : "";
  const armQuery = (arm: string) => {
    const q = new URLSearchParams(query);
    q.set("arm", arm);
    return q.toString();
  };
  const stageQuery = (stage: string) => {
    const q = new URLSearchParams(query);
    q.set("arm", v.arm);
    q.set("stage", stage);
    return q.toString();
  };
  const paths = Object.keys(v.paths).sort();
  return (
    <ViewShell head={v} active="Trace" query={query}>
      <nav className="controls" aria-label="Setup">
        <span className="small">Setup:</span>
        {cohortArms(v).map((a) => (
          <Link
            key={a.arm_id}
            href={`/runs/${run}/trace?${armQuery(a.arm_id)}`}
            aria-current={a.arm_id === v.arm ? "page" : undefined}
            className={a.arm_id === v.arm ? "frontier" : ""}
          >
            {a.arm_id}
          </Link>
        ))}
      </nav>
      <p className="small muted">
        Setup {v.arm}: {v.arms.find((a) => a.arm_id === v.arm)?.meaning} · {v.attempts} finished search(es). Each figure
        is an average over the questions (when a step ran more than once within one, its counts are added up and its
        rates averaged); tap one to see what it covers. Tap a step&apos;s name for every passage it saw, question by
        question. The small grey name under each step is its name in the code.
      </p>

      <h2>What each step did</h2>
      <p className="small muted">
        Steps in the order the search runs them. The first rows find passages; the rest narrow the list down to the
        cards shown.
      </p>
      <Explain label="What do the steps and columns mean?" testid="steps-help">
        <ul>
          {v.stages.map((s) => (
            <li key={s.stage}>
              <strong>{stageName(s.stage)}</strong>: {STAGE[s.stage]?.help ?? "a step of the search."}
            </li>
          ))}
        </ul>
        <ul>
          {FIGS.map(([k, l]) => (
            <li key={k}>
              <strong>{l}</strong>: {defs[`transition.${k}`]?.plain}
            </li>
          ))}
          <li>
            <strong>Grades out</strong>: the grades of the passages the step passed on, 4 down to 0; ? is not graded.
          </li>
        </ul>
      </Explain>
      <div className="scroll">
        <table data-testid="stage-flow">
          <thead>
            <tr>
              <th>Step</th>
              {FIGS.map(([, l]) => (
                <th className="n" key={l}>
                  {l}
                </th>
              ))}
              <th>Grades in</th>
              <th>Grades out</th>
            </tr>
          </thead>
          <tbody>
            {v.stages.map((s) => (
              <tr key={s.stage}>
                <td>
                  <Link
                    href={`/runs/${run}/trace/transition?${stageQuery(s.stage)}`}
                    data-testid={`drill-${s.stage}`}
                    title="Every passage this step saw, question by question"
                  >
                    {stageName(s.stage)}
                  </Link>
                  <div className="small muted">{s.stage}</div>
                </td>
                {FIGS.map(([k]) => (
                  <td className="n" key={k}>
                    {s.retrieval && !["n_out"].includes(k) ? "—" : <Fig f={s.figures[k]} defs={defs} />}
                  </td>
                ))}
                <td>{s.in_grades ? <Hist h={s.in_grades} /> : <span className="muted">—</span>}</td>
                <td>
                  <Hist h={s.out_grades} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        &quot;How well it chose&quot; near 100% means the step kept the best it could. If &quot;Just keeping the
        top&quot; is as high, the step adds little over keeping the list in the order it arrived. &quot;Cost of the
        limit&quot; near 0% means the limit on passages per collection cost nothing. A dash: the figure does not apply
        to a step that finds passages, or no passage of that kind came in (none graded 4, or none weak).
      </p>

      <h2>Which searches found what</h2>
      <p className="small muted">
        For each way of finding passages: how many it returned, how many were strong (graded 3 or 4), how many strong
        ones no other search found, and how many passages it shared with each other search.
      </p>
      <div className="scroll">
        <table data-testid="paths">
          <thead>
            <tr>
              <th>Search</th>
              <th className="n">Returned</th>
              <th className="n">Strong</th>
              <th className="n">Strong, found only here</th>
              {paths.map((p) => (
                <th className="n" key={p}>
                  shared with {pathName(p)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paths.map((p) => (
              <tr key={p}>
                <td>{pathName(p)}</td>
                <td className="n">{v.paths[p].returned}</td>
                <td className="n">{v.paths[p].strong}</td>
                <td className="n">{v.paths[p].unique_strong}</td>
                {paths.map((o) => (
                  <td className="n" key={o}>
                    {v.overlap[p]?.[o] ?? 0}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Added up over the questions. Strong passages some other setup found but this one never did:{" "}
        {v.missing_known_strong}. Sharing passages does not show whether a search is needed; only a run with that search
        switched off can show that.
      </p>

      <h2>Strong passages a step threw away ({v.lost_strong.length})</h2>
      <p className="small muted">
        Each passage graded 3 or 4 that a step dropped, beside the weakest passage the step kept instead.
      </p>
      {v.lost_strong.length === 0 ? (
        <p className="muted">No step dropped a strong passage.</p>
      ) : (
        <div className="scroll">
          <table data-testid="lost-strong">
            <thead>
              <tr>
                <th>Question</th>
                <th>Step</th>
                <th>Dropped</th>
                <th>Kept instead</th>
                <th>Judge&apos;s note on the kept card</th>
              </tr>
            </thead>
            <tbody>
              {v.lost_strong.map((l, i) => (
                <tr key={i}>
                  <td>
                    <Link href={`/runs/${run}/cases/${encodeURIComponent(l.case_id)}${qs}`}>
                      {questionText(v, l.case_id)}
                    </Link>
                  </td>
                  <td>
                    {stageName(l.stage)}
                    {l.group ? <span className="small muted"> · {l.group}</span> : null}
                  </td>
                  <td>
                    <Grade g={l.lost_grade} /> <span className="small">{l.lost_ref ?? l.lost}</span>
                  </td>
                  <td>
                    {l.kept ? (
                      <>
                        <Grade g={l.kept_grade} /> <span className="small">{l.kept_ref ?? l.kept}</span>
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="small">{l.contribution ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="small muted">
        A drop is not always harm: read it beside what was kept instead and the judge&apos;s note on that card
        (&quot;distinct&quot; adds something new; &quot;elaboration&quot; expands on an earlier card;
        &quot;repetition&quot; repeats one; a dash means no note).
      </p>
    </ViewShell>
  );
}
