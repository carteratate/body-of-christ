import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { Grade, Hist } from "@/components/Grade";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const FIGS = [
  ["n_in", "In"],
  ["n_out", "Out"],
  ["strong_survival", "3+ kept"],
  ["grade4_survival", "4 kept"],
  ["low_removed", "0-1 removed"],
  ["efficiency", "Efficiency"],
  ["topk_efficiency", "Top-k bypass"],
  ["cap_cost", "Cap cost"],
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
      <nav className="controls" aria-label="Arm">
        <span className="small">Arm:</span>
        {v.arms.map((a) => (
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
        {v.arm}: {v.arms.find((a) => a.arm_id === v.arm)?.label} · {v.attempts} completed attempt(s). Every figure is a
        macro-average over the questions where it is defined; click one for its denominator. Open a stage for every
        passage it saw, question by question.
      </p>

      <h2>Stage flow</h2>
      <div className="scroll">
        <table data-testid="stage-flow">
          <thead>
            <tr>
              <th>Stage</th>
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
                    title="Every passage this stage saw, question by question"
                  >
                    {s.stage}
                  </Link>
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
        Efficiency: gain kept ÷ best gain reachable from the same input under the same per-collection limits. Top-k
        bypass: keeping the incoming top k instead. Cap cost: what the per-collection limit cost against the global
        best.
      </p>

      <h2>Retrieval paths</h2>
      <div className="scroll">
        <table data-testid="paths">
          <thead>
            <tr>
              <th>Path</th>
              <th className="n">Returned</th>
              <th className="n">Strong</th>
              <th className="n">Only this path</th>
              {paths.map((p) => (
                <th className="n" key={p}>
                  ∩ {p}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paths.map((p) => (
              <tr key={p}>
                <td>{p}</td>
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
        Summed over questions. Known strong evidence this arm never retrieved: {v.missing_known_strong}. Overlap alone
        does not show a path&apos;s causal value; an ablation run does.
      </p>

      <h2>Strong passages lost ({v.lost_strong.length})</h2>
      {v.lost_strong.length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <div className="scroll">
          <table data-testid="lost-strong">
            <thead>
              <tr>
                <th>Question</th>
                <th>Stage</th>
                <th>Lost</th>
                <th>Kept in its place</th>
                <th>Set judge on the kept card</th>
              </tr>
            </thead>
            <tbody>
              {v.lost_strong.map((l, i) => (
                <tr key={i}>
                  <td>
                    <Link href={`/runs/${run}/cases/${encodeURIComponent(l.case_id)}${qs}`}>{l.case_id}</Link>
                  </td>
                  <td>
                    {l.stage}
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
        A loss count alone cannot establish harm: read each beside what was kept and what the set judge said of it.
      </p>
    </ViewShell>
  );
}
