import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { Pareto } from "@/components/Pareto";
import { toQuery } from "@/components/RunNav";
import { Explain } from "@/components/Explain";
import { ViewShell } from "@/components/ViewShell";
import { num } from "@/lib/format";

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
      <h2>Setups ranked</h2>
      <Explain label="What do the columns mean?" testid="leaderboard-help">
        <ul>
          <li>
            <strong>Overall score</strong>: {defs.Q?.plain}
          </li>
          <li>
            <strong>Typical time</strong> and <strong>slow-case time</strong>: {defs.latency?.plain}{" "}
            {defs.latency_p95?.plain}
          </li>
          <li>
            <strong>Cost per search</strong>: {defs.cost_per_attempt?.plain}
          </li>
          <li>
            <strong>Worked first time</strong>: {defs.reliability?.plain}
          </li>
          <li>
            <strong>Problems</strong>: {defs.blocks?.plain}
          </li>
          <li>
            <strong>Best trade-off?</strong> Yes when no other setup is at least as good on score, time and cost and
            better on one of them. Otherwise it names the setups that are. This is not a claim that the difference is
            real: the Quality view gives the ranges.
          </li>
        </ul>
      </Explain>
      <div className="scroll">
        <table data-testid="leaderboard">
          <thead>
            <tr>
              <th>#</th>
              <th>Setup</th>
              <th className="n">Overall score</th>
              <th className="n">Typical time</th>
              <th className="n">Slow-case time</th>
              <th className="n">Cost per search</th>
              <th className="n">Worked first time</th>
              <th className="n">Problems</th>
              <th>Best trade-off?</th>
            </tr>
          </thead>
          <tbody>
            {ranked.map((a, i) => (
              <tr key={a.arm_id}>
                <td>{i + 1}</td>
                <td>
                  <strong>{a.arm_id}</strong>
                  <div className="small muted">{label[a.arm_id]?.meaning}</div>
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
                  {a.frontier ? (
                    <span className="frontier">yes</span>
                  ) : a.not_comparable ? (
                    <span className="small muted">{a.not_comparable}</span>
                  ) : (
                    <span className="small muted">no: {a.dominated_by.join(", ")} at least as good on all three</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{v.frontier_note} The Quality view lists each problem.</p>

      <h2>Score against time and cost</h2>
      <p className="small muted">
        Each dot is a setup: higher is better results, further left is faster. Filled dots are the best trade-offs.
      </p>
      <Pareto arms={v.arms_data} />

      <h2>Questions</h2>
      <p className="small muted">
        Each question&apos;s overall score for each setup, out of 100. Open a question to see the cards each setup
        showed and the passages it lost on the way.
      </p>
      <div className="scroll">
        <table data-testid="cases">
          <thead>
            <tr>
              <th>Question</th>
              {v.arms.map((a) => (
                <th className="n" key={a.arm_id} title={a.meaning}>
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
                    <div className="small muted">not used to compare setups (some setup has no score for it)</div>
                  )}
                </td>
                {v.arms.map((a) => (
                  <td className="n" key={a.arm_id}>
                    {num(c.scores["original-v1"]?.[a.arm_id], 1)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        These per-question scores always use the standard weights. A dash means the setup could not be scored on that
        question; the list below says why.
      </p>
      {o.exclusions.length > 0 && (
        <details data-testid="exclusions">
          <summary>
            {o.exclusions.length} thing{o.exclusions.length === 1 ? "" : "s"} left out or flagged, and why
          </summary>
          <ul className="small">
            {o.exclusions.map((x, i) => (
              <li key={i}>
                {x.arm_id ?? "every setup"} · {x.case_id}: {x.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </ViewShell>
  );
}
