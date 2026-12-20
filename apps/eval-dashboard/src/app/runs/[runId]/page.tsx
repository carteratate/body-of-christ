import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { FilterBar } from "@/components/FilterBar";
import { Pareto } from "@/components/Pareto";
import { Suspense } from "react";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import { cohortArms, num } from "@/lib/format";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export default async function OverviewPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const query = toQuery(await searchParams);
  let v, o, defs;
  try {
    [v, o, defs] = await Promise.all([api.view(runId, "overview", query), api.overview(runId), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const ranked = [...v.arms_data].sort((a, b) => (b.Q.value ?? -1) - (a.Q.value ?? -1));
  const run = encodeURIComponent(v.run.run_id);
  const qs = query ? `?${query}` : "";
  const label = Object.fromEntries(v.arms.map((a) => [a.arm_id, a]));
  return (
    <ViewShell head={v} active="Overview" query={query}>
      <Suspense>
        <FilterBar arms={v.arms.map((a) => a.arm_id)} filters={v.filters} cohort={v.cohort} />
      </Suspense>
      <h2>Leaderboard</h2>
      <div className="scroll">
        <table data-testid="leaderboard">
          <thead>
            <tr>
              <th>#</th>
              <th>Arm</th>
              <th className="n">Q</th>
              <th className="n">Median</th>
              <th className="n">P95</th>
              <th className="n">Cost/attempt</th>
              <th className="n">1st-attempt success</th>
              <th className="n">Blocks</th>
              <th>Frontier</th>
            </tr>
          </thead>
          <tbody>
            {ranked.map((a, i) => (
              <tr key={a.arm_id}>
                <td>{i + 1}</td>
                <td>
                  <strong>{a.arm_id}</strong>
                  <div className="small muted">{label[a.arm_id]?.label}</div>
                </td>
                <td className="n">
                  <strong>
                    <Fig f={a.Q} defs={defs} testid={`q-${a.arm_id}`} />
                  </strong>
                </td>
                <td className="n">
                  <Fig f={a.latency_median} defs={defs} />
                </td>
                <td className="n">
                  <Fig f={a.latency_p95} defs={defs} />
                </td>
                <td className="n">
                  <Fig f={a.cost_per_attempt} defs={defs} />
                </td>
                <td className="n">
                  <Fig f={a.first_attempt_success} defs={defs} />
                </td>
                <td className="n">
                  <Fig f={a.blocks} defs={defs} />
                </td>
                <td>
                  {a.filtered_out.length ? (
                    <span className="small muted" data-testid={`filtered-${a.arm_id}`}>
                      set aside: {a.filtered_out.join("; ")}
                    </span>
                  ) : a.frontier ? (
                    <span className="frontier">on frontier</span>
                  ) : a.not_comparable ? (
                    <span className="small muted">{a.not_comparable}</span>
                  ) : (
                    <span className="small muted">dominated by {a.dominated_by.join(", ")}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        {v.frontier_note} Filters apply before the frontier: an arm set aside stays in the table but neither joins the
        frontier nor dominates an arm on it. Arms with promotion blocks are listed in Quality.
      </p>

      <h2>Quality against time and cost</h2>
      <Pareto arms={v.arms_data} />

      <h2>Questions</h2>
      <div className="scroll">
        <table data-testid="cases">
          <thead>
            <tr>
              <th>Question</th>
              {cohortArms(v).map((a) => (
                <th className="n" key={a.arm_id}>
                  {a.arm_id}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {o.cases.map((c) => (
              <tr key={c.case_id}>
                <td style={{ minWidth: "14rem", whiteSpace: "normal" }}>
                  <Link href={`/runs/${run}/cases/${encodeURIComponent(c.case_id)}${qs}`}>
                    {c.question ?? c.case_id}
                  </Link>
                  {!v.paired_cases.includes(c.case_id) && (
                    <div className="small muted">not in the paired comparison</div>
                  )}
                </td>
                {cohortArms(v).map((a) => (
                  <td className="n" key={a.arm_id}>
                    {num(c.scores["original-v1"]?.[a.arm_id], 1)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">Per-question Q under the frozen original-v1 profile.</p>
      {o.exclusions.length > 0 && (
        <details data-testid="exclusions">
          <summary>{o.exclusions.length} exclusion(s) and flag(s)</summary>
          <ul className="small">
            {o.exclusions.map((x, i) => (
              <li key={i}>
                {x.arm_id ?? "all arms"} · {x.case_id}: {x.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </ViewShell>
  );
}
