import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { toQuery } from "@/components/RunNav";
import { COMPLETION, questionText, stageName } from "@/lib/plain";
import { ViewShell } from "@/components/ViewShell";
import { ms } from "@/lib/format";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export default async function LatencyPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const sp = await searchParams;
  const query = toQuery(sp);
  let v, defs;
  try {
    [v, defs] = await Promise.all([api.view(runId, "latency", query), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  const max = Math.max(1, ...Object.values(v.per_arm).flatMap((a) => a.values));
  const pick = (attempt: string) => {
    const q = new URLSearchParams(query);
    q.set("attempt", attempt);
    return `/runs/${run}/latency?${q}`;
  };
  const w = v.waterfall;
  const wmax = w ? Math.max(1, ...w.spans.map((s) => s.end_ms)) : 1;
  return (
    <ViewShell head={v} active="Latency" query={query}>
      <h2>How long searches took</h2>
      {Object.values(v.per_arm).every((a) => a.values.length === 0) && (
        <p className="empty">
          No search in this run has a usable time: its clock was simulated, so its times say nothing about real speed.
        </p>
      )}
      <p className="small muted">
        Typical time: the middle search, half were faster. Slow-case time: 19 searches in 20 took this long or less
        (with few searches, close to the slowest). Each tick in the last column is one search, left is faster.
      </p>
      <div className="scroll">
        <table data-testid="latency">
          <thead>
            <tr>
              <th>Setup</th>
              <th className="n">Typical time</th>
              <th className="n">Slow-case time</th>
              <th className="n">Fastest</th>
              <th className="n">Slowest</th>
              <th style={{ minWidth: "12rem" }}>Each search</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(v.per_arm).map(([arm, a]) => (
              <tr key={arm}>
                <td>{arm}</td>
                <td className="n">
                  <Fig f={a.median} defs={defs} />
                </td>
                <td className="n">{ms(a.p95)}</td>
                <td className="n">{ms(a.min)}</td>
                <td className="n">{ms(a.max)}</td>
                <td>
                  <div className="strip" aria-label={`${a.values.length} searches`}>
                    {a.values.map((x, i) => (
                      <span key={i} style={{ left: `${(x / max) * 98}%` }} title={ms(x)} />
                    ))}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Not measured here: {v.missing.join(" and ")}. {v.missing_reason} In practice or replayed runs the times are
        written by hand or repeated, so they do not show real speed.
      </p>

      <h2>One search, step by step</h2>
      <p className="small muted">
        Pick a search to see each call it made on a timeline. Calls marked ★ are the ones the search waited on: speed
        them up and the search gets faster. Calls that ran alongside them do not add to the wait.
      </p>
      <details open={!w}>
        <summary>Pick a search</summary>
        <div className="scroll">
          <table>
            <tbody>
              {Object.entries(v.per_arm).map(([arm, a]) => (
                <tr key={arm}>
                  <td>{arm}</td>
                  <td className="small">
                    {a.attempts.map((x) => (
                      <span key={x.attempt_id}>
                        <Link href={pick(x.attempt_id)} title={x.attempt_id}>
                          {questionText(v, x.case_id)}
                          {x.completion !== "completed" ? ` (${COMPLETION[x.completion] ?? x.completion})` : ""}
                        </Link>{" "}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {w ? (
        <section className="panel" data-testid="waterfall">
          <p className="small">
            {w.attempt_id} · time spent waiting <Fig f={w.critical_path} defs={defs} /> (
            {w.critical_path.numerator ?? "—"}) · all calls added up {ms(w.sum_of_durations_ms)}, more than the wait
            because some ran at the same time · first passages back after {ms(w.first_backend_result_ms)}
          </p>
          <div className="scroll">
            <table>
              <tbody>
                {w.spans.map((s) => (
                  <tr key={s.span_id}>
                    <td className="small" style={{ whiteSpace: "nowrap" }}>
                      {stageName(s.stage)}
                      {s.critical ? " ★" : ""}
                    </td>
                    <td style={{ width: "100%", minWidth: "10rem" }}>
                      <div className="wf">
                        <span
                          className={s.critical ? "crit" : ""}
                          style={{
                            left: `${(s.start_ms / wmax) * 100}%`,
                            width: `${Math.max(0.5, ((s.end_ms - s.start_ms) / wmax) * 100)}%`,
                          }}
                          title={`${ms(s.start_ms)}–${ms(s.end_ms)}`}
                        />
                      </div>
                    </td>
                    <td className="n small">{ms(s.end_ms - s.start_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            ★ the search waited on this call. Time spent queued or slowed by a provider&apos;s limit is included when it
            was recorded.
          </p>
        </section>
      ) : (
        <p className="muted">Pick a search above to see its timeline.</p>
      )}
    </ViewShell>
  );
}
