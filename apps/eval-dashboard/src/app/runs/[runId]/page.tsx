import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Indicators } from "@/components/Indicators";
import { Def } from "@/components/Def";
import { ScoreExplorer } from "@/components/ScoreExplorer";
import { Scatter } from "@/components/Scatter";
import { ms, num, usd } from "@/lib/format";
import type { Overview } from "@/lib/types";

export const dynamic = "force-dynamic";

const PROFILE = "original-v1";

export default async function RunOverview({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  let o: Overview, defs;
  try {
    [o, defs] = await Promise.all([api.overview(runId), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const ranked = [...o.arms].sort((a, b) => (b.scores[PROFILE]?.value ?? -1) - (a.scores[PROFILE]?.value ?? -1));
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / {o.run.run_id}
      </p>
      <h1>Overview</h1>
      <Indicators ind={o.indicators} />
      <p className="small muted">
        Suite {o.run.suite} · corpus {o.run.corpus_publication} · git {o.run.git_sha.slice(0, 10)} · metric{" "}
        {o.run.metric_version ?? "—"} · judge {o.run.judge_version ?? "—"}
      </p>

      <h2>Leaderboard ({PROFILE})</h2>
      <table data-testid="leaderboard">
        <thead>
          <tr>
            <th>#</th>
            <th>Arm</th>
            <th className="n">
              <Def k="Q" defs={defs} />
            </th>
            {(["R", "Y", "P", "C", "H"] as const).map((k) => (
              <th className="n" key={k}>
                <Def k={k} defs={defs} />
              </th>
            ))}
            <th className="n">
              <Def k="latency" defs={defs} label="Median" />
            </th>
            <th className="n">P95</th>
            <th className="n">Spend</th>
            <th className="n">Completed</th>
            <th className="n">Cases</th>
          </tr>
        </thead>
        <tbody>
          {ranked.map((a, i) => {
            const s = a.scores[PROFILE];
            return (
              <tr key={a.arm_id}>
                <td>{i + 1}</td>
                <td>
                  <strong>{a.arm_id}</strong> <span className="muted small">{a.code}</span>
                  <div className="small muted">{a.label}</div>
                </td>
                <td className="n">
                  <strong>{num(s?.value, 2)}</strong>
                </td>
                {(["R", "Y", "P", "C", "H"] as const).map((k) => (
                  <td className="n" key={k}>
                    {num(s?.components[k])}
                  </td>
                ))}
                <td className="n">{ms(a.latency_ms.median)}</td>
                <td className="n">{ms(a.latency_ms.p95)}</td>
                <td className="n" title={`billing: ${a.billing.join(", ")}`}>
                  {usd(a.spend_usd)} <span className="muted small">{a.billing.join("/")}</span>
                </td>
                <td className="n">
                  {a.reliability.completed}/{a.reliability.attempts}
                </td>
                <td className="n">
                  {s ? `${s.eligible}` : "—"}
                  {s && s.missing > 0 ? <span className="muted"> (+{s.missing} excluded)</span> : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="small muted">
        Pool {o.arms[0]?.scores[PROFILE]?.pool_version ?? "—"}. Arms are averaged over the {o.arms[0]?.scores[PROFILE]?.eligible ?? 0}{" "}
        question(s) every arm scored, each weighted equally.{" "}
        {o.cases.length < 2
          ? "With one question no uncertainty interval is possible."
          : "No uncertainty intervals yet: differences here are not significance claims."}
      </p>
      {o.exclusions.length > 0 && (
        <details data-testid="exclusions">
          <summary>
            {o.exclusions.length} attempt(s) excluded from a score (profile {PROFILE})
          </summary>
          <ul className="small">
            {o.exclusions.map((x, i) => (
              <li key={i}>
                {x.arm_id ?? "all arms"} · {x.case_id}: {x.reason}
              </li>
            ))}
          </ul>
        </details>
      )}

      <ScoreExplorer
        runId={o.run.run_id}
        frozen={o.arms.map((a) => ({
          arm_id: a.arm_id,
          label: a.label,
          original: a.scores["original-v1"]?.value ?? null,
          position: a.scores["position-v1"]?.value ?? null,
        }))}
      />

      <h2>Quality against end-to-end time</h2>
      <Scatter arms={o.arms} profile={PROFILE} />

      <h2>Questions</h2>
      <table data-testid="cases">
        <thead>
          <tr>
            <th>Question</th>
            {o.arms.map((a) => (
              <th className="n" key={a.arm_id}>
                Q {a.arm_id}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {o.cases.map((c) => (
            <tr key={c.case_id}>
              <td>
                <Link href={`/runs/${encodeURIComponent(o.run.run_id)}/cases/${encodeURIComponent(c.case_id)}`}>
                  {c.question ?? c.case_id}
                </Link>
              </td>
              {o.arms.map((a) => (
                <td className="n" key={a.arm_id}>
                  {num(c.scores[PROFILE]?.[a.arm_id], 2)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
