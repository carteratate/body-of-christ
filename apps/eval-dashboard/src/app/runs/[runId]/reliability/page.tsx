import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { Judging } from "@/components/Judging";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import { cohortArms, num } from "@/lib/format";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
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
      detail: f.reason ?? "",
      id: f.attempt_id,
    })),
    ...a.retries.map((r) => ({
      arm: a.arm_id,
      kind: "retry",
      case_id: r.case_id,
      detail: `retry of ${r.parent}: ${r.completion}`,
      id: r.attempt_id,
    })),
    ...a.degraded.map((d) => ({
      arm: a.arm_id,
      kind: "degraded",
      case_id: d.case_id,
      detail: `${d.degradations.join(", ")}${d.reason ? `: ${d.reason}` : ""}`,
      id: d.attempt_id,
    })),
  ]);
  const byCase = new Map<string, typeof v.stability>();
  for (const s of v.stability) byCase.set(s.case_id, [...(byCase.get(s.case_id) ?? []), s]);
  return (
    <ViewShell head={v} active="Reliability" query={query}>
      <h2>Attempts</h2>
      <div className="scroll">
        <table data-testid="reliability">
          <thead>
            <tr>
              <th>Arm</th>
              <th className="n">First attempts</th>
              <th className="n">First-attempt success</th>
              <th className="n">Experienced success</th>
              <th className="n">Retries</th>
              <th className="n">Failures</th>
              <th className="n">Degraded</th>
              <th className="n">Unjudged cards</th>
              <th className="n">No set judgment</th>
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
              <strong>{e.arm}</strong> {e.kind} on{" "}
              <Link href={`/runs/${run}/cases/${encodeURIComponent(e.case_id)}${qs}`}>{e.case_id}</Link>: {e.detail}
            </li>
          ))}
        </ul>
      )}

      <h2>Stability against {v.baseline}</h2>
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
                  <Link href={`/runs/${run}/cases/${encodeURIComponent(c)}${qs}`}>{c}</Link>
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
      <p className="small muted">
        Each cell: shared displayed passages (Jaccard) · whether the first strong card is the same passage · Q
        difference from the baseline.
      </p>

      <h2>Judging</h2>
      <p className="small">
        Judgments by status:{" "}
        {Object.entries(v.judge.statuses)
          .map(([k, n]) => `${n} ${k}`)
          .join(", ")}
        .{" "}
        {v.judge.calibration
          ? `Repeated items: ${v.judge.calibration.items}; exact agreement ${num(v.judge.calibration.exact * 100, 0)}%, within one ${num(v.judge.calibration.within_one * 100, 0)}%, ${v.judge.calibration.severe} severe disagreement(s).`
          : v.judge.calibration_note}{" "}
        Preference judgments: {v.judge.preferences} ({v.judge.swapped} with sides swapped). {v.quota_note}
      </p>
      <Judging j={v.judging} defs={defs} />
    </ViewShell>
  );
}
