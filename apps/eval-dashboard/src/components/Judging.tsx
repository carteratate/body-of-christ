import { Fig } from "./Fig";
import type { Definition, Judging as JudgingData, PairStats } from "@/lib/types";
import { num } from "@/lib/format";

const GROUP_LABEL = {
  done: "done",
  left: "left",
  in_flight: "dispatched, no outcome",
  exhausted: "out of tries",
  unjudgeable: "unjudgeable",
} as const;
const GROUPS = Object.keys(GROUP_LABEL) as (keyof typeof GROUP_LABEL)[];

function pct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${num(v * 100, 0)}%`;
}

function isPairStats(v: unknown): v is PairStats {
  return typeof v === "object" && v !== null && "n" in v && "severe" in v;
}

function asRecord(v: unknown): Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
}

// One agreement table: a row per condition (b1, b5, ... or complementarity, holistic).
function PairTable({ title, data, testid }: { title: string; data: unknown; testid?: string }) {
  const rows = Object.entries(asRecord(data)).filter(([, v]) => isPairStats(v)) as [string, PairStats][];
  if (!rows.length) return null;
  return (
    <>
      <h4>{title}</h4>
      <div className="scroll">
        <table data-testid={testid}>
          <thead>
            <tr>
              <th>Condition</th>
              <th className="n">Pairs</th>
              <th className="n">Exact</th>
              <th className="n">Within one</th>
              <th className="n">Severe</th>
              <th className="n">Weighted κ</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([k, p]) => (
              <tr key={k}>
                <td>{k}</td>
                <td className="n">{p.n}</td>
                <td className="n">{pct(p.exact)}</td>
                <td className="n">{pct(p.within_one)}</td>
                <td className="n">{p.severe}</td>
                <td className="n">{p.kappa === null ? "—" : num(p.kappa, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function when(iso: unknown): string {
  if (typeof iso !== "string" || !iso) return "—";
  return iso.replace("T", " ").replace(/:\d\d(\.\d+)?(\+00:00|Z)$/, " UTC");
}

function Queue({ q, defs }: { q: NonNullable<JudgingData["queue"]>; defs: Record<string, Definition> }) {
  const d = typeof q.limits.resets_at === "number" ? new Date(q.limits.resets_at * 1000) : null;
  const resets = d && !Number.isNaN(d.getTime()) ? d.toISOString() : null;
  return (
    <section className="panel" data-testid="judge-queue">
      <h3>Judge queue</h3>
      <p>
        <strong>
          <Fig f={q.figures.done} defs={defs} testid="judge-done" />
        </strong>{" "}
        of {q.n_jobs} job(s) done · <Fig f={q.figures.left} defs={defs} testid="judge-left" /> left (about{" "}
        {q.left_tokens.toLocaleString()} worst-case tokens) · <Fig f={q.figures.failed_tries} defs={defs} /> failed tr
        {q.figures.failed_tries.value === 1 ? "y" : "ies"}
        {Object.keys(q.failed_tries).length
          ? ` (${Object.entries(q.failed_tries)
              .map(([k, n]) => `${n} ${k}`)
              .join(", ")})`
          : ""}
      </p>
      <div className="scroll">
        <table data-testid="judge-groups">
          <thead>
            <tr>
              <th>Task</th>
              {GROUPS.map((g) => (
                <th className="n" key={g}>
                  {GROUP_LABEL[g]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(q.by_task).map(([task, c]) => (
              <tr key={task}>
                <td>{task}</td>
                {GROUPS.map((g) => (
                  <td className="n" key={g}>
                    {c[g] ?? 0}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h4>Limits</h4>
      <ul className="small" data-testid="judge-limits">
        {q.limits.session_stop && (
          <li>
            Last session stopped: <strong>{q.limits.session_stop.replace(/_/g, " ")}</strong>
            {resets ? `; capacity resets ${when(resets)}` : ""}.
          </li>
        )}
        {q.limits.subscription.length > 0 ? (
          q.limits.subscription.map((l, i) => (
            <li key={i}>
              Subscription limit at {when(l.at)} on <code>{l.job_id}</code>: {l.detail ?? "no detail"}.{" "}
              {l.still_pending ? "The job is still pending" : "The job was judged later"}; a limit is not a failed try.
            </li>
          ))
        ) : (
          <li>No subscription limit recorded.</li>
        )}
        {q.limits.refused.map((l, i) => (
          <li key={`r${i}`} className="verdict-bad">
            Billing or isolation breach at {when(l.at)} on <code>{l.job_id}</code>: {l.detail ?? "no detail"}. The run
            refuses any preflight made before it.
          </li>
        ))}
        <li>
          {q.limits.backend_errors_stopped
            ? "The last session stopped after backend errors in a row."
            : `Backend errors at the end of the event log: ${q.limits.trailing_backend_errors} (the queue counts them per session; the files keep no session boundary).`}
        </li>
        <li>{q.retry_cap.note}.</li>
        <li>
          {q.tokens.dispatched} dispatch(es), {q.tokens.used_or_reserved.toLocaleString()} tokens used or reserved;{" "}
          {q.tokens.note}.
        </li>
        {q.session_error && <li className="verdict-bad">{q.session_error}</li>}
      </ul>

      <details>
        <summary>Jobs ({q.n_jobs})</summary>
        <div className="scroll">
          <table data-testid="judge-jobs">
            <thead>
              <tr>
                <th>Job</th>
                <th>Task</th>
                <th>State</th>
                <th className="n">Tries</th>
                <th className="n">Items</th>
                <th className="n">Est. tokens</th>
                <th>Last event</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {q.jobs.map((j) => (
                <tr key={j.job_id}>
                  <td className="small">
                    <code>{j.job_id}</code>
                  </td>
                  <td>
                    {j.task}
                    {j.variant ? ` · ${j.variant}` : ""}
                    {j.repetition ? ` · rep ${j.repetition}` : ""}
                  </td>
                  <td>
                    {j.state}
                    <div className="small muted">{GROUP_LABEL[j.group]}</div>
                  </td>
                  <td className="n">{j.tries}</td>
                  <td className="n">{j.items}</td>
                  <td className="n">{j.est_tokens.toLocaleString()}</td>
                  <td className="small">{when(j.last_at)}</td>
                  <td className="small" style={{ minWidth: "12rem", whiteSpace: "normal" }}>
                    {j.detail ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {q.n_jobs > q.jobs.length && <p className="small muted">First {q.jobs.length} shown.</p>}
      </details>
    </section>
  );
}

function Preflight({ p }: { p: NonNullable<JudgingData["preflight"]> }) {
  if (p.error) return <p className="small verdict-bad">Preflight: {p.error}</p>;
  return (
    <details className="small" data-testid="judge-preflight">
      <summary>
        Preflight {p.ok ? "passed" : <span className="verdict-bad">did not pass</span>} {when(p.at)} · {p.model}
        {p.effort ? ` (${p.effort})` : ""} · plan {p.subscription_type ?? "—"} · extra usage off confirmed{" "}
        {p.extra_usage_off_confirmed ?? "—"}
      </summary>
      <ul>
        {(p.checks ?? []).map((c, i) => (
          <li key={i}>
            <span aria-hidden="true">{c.ok ? "✓" : "✗"}</span>
            <span className="sr-only">{c.ok ? "passed: " : "failed: "}</span> {c.name}: {c.detail}
          </li>
        ))}
      </ul>
    </details>
  );
}

function Pools({ pools, defs }: { pools: JudgingData["pools"]; defs: Record<string, Definition> }) {
  return (
    <section className="panel" data-testid="judge-pools">
      <h3>Pools</h3>
      {pools.pools.length === 0 ? (
        <p className="muted small">No pool under {pools.root}.</p>
      ) : (
        pools.pools.map((p) => (
          <div key={p.name}>
            <h4>
              {p.name}
              {p.synthetic && <span className="explore-label small"> SYNTHETIC POOL</span>}
            </h4>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Created</th>
                    <th className="n">Entries</th>
                    <th className="n">Added</th>
                    <th className="n">Questions</th>
                    <th className="n">Contexts</th>
                    <th className="n">Coverage</th>
                    <th>Unknown</th>
                    <th>Digest</th>
                  </tr>
                </thead>
                <tbody>
                  {p.versions.map((v) => (
                    <tr key={v.version}>
                      <td>
                        v{v.version}
                        {v.parent_version ? <span className="small muted"> from v{v.parent_version}</span> : null}
                        {v.used_by_run ? <div className="small frontier">this run judges it</div> : null}
                      </td>
                      <td className="small">{when(v.created_at)}</td>
                      <td className="n">{v.entries}</td>
                      <td className="n">
                        +{v.added}
                        {v.added_contexts ? <div className="small muted">+{v.added_contexts} context(s)</div> : null}
                      </td>
                      <td className="n">{v.cases}</td>
                      <td className="n">{v.contexts}</td>
                      <td className="n">{v.coverage ? <Fig f={v.coverage} defs={defs} /> : "—"}</td>
                      <td className="small">
                        {v.unknown && Object.keys(v.unknown).length
                          ? Object.entries(v.unknown)
                              .map(([k, n]) => `${n} ${k.replace(/_/g, " ")}`)
                              .join(", ")
                          : "—"}
                      </td>
                      <td className="small">
                        <code>{v.digest}</code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))
      )}
      {pools.errors.length > 0 && (
        <ul className="small verdict-bad">
          {pools.errors.map((e, i) => (
            <li key={i}>{e}</li>
          ))}
        </ul>
      )}
      <p className="small muted">{pools.note}</p>
    </section>
  );
}

function Calibration({ c }: { c: NonNullable<JudgingData["calibration"]> }) {
  const r = asRecord(c.report);
  const validity = Object.entries(asRecord(r.validity));
  const statuses = [...new Set(validity.flatMap(([, v]) => Object.keys(asRecord(v))))].sort();
  const counts = Object.entries(asRecord(r.preference_counts));
  return (
    <section className="panel" data-testid="judge-calibration">
      <h3>Calibration</h3>
      {c.error ? (
        <p className="small verdict-bad">{c.error}</p>
      ) : c.report ? (
        <>
          <p className="small">
            Report {c.version ?? <span className="verdict-bad">with no version</span>}
            {c.unknown_keys && c.unknown_keys.length
              ? ` · fields this view does not know: ${c.unknown_keys.join(", ")}`
              : ""}
            {c.bad_fields && c.bad_fields.length ? ` · fields of the wrong type: ${c.bad_fields.join(", ")}` : ""}.{" "}
            {c.note}
          </p>
          {validity.length > 0 && (
            <>
              <h4>Validity</h4>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Condition</th>
                      {statuses.map((s) => (
                        <th className="n" key={s}>
                          {s}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {validity.map(([k, v]) => (
                      <tr key={k}>
                        <td>{k}</td>
                        {statuses.map((s) => (
                          <td className="n" key={s}>
                            {String(asRecord(v)[s] ?? 0)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          <PairTable title="Passage grades, repeated draws" data={r.passage_repeat} testid="cal-passage-repeat" />
          <PairTable title="Passage grades in a batch against alone" data={r.passage_vs_single} />
          <PairTable title="Set grades, repeated draws" data={r.set_repeat} />
          <PairTable title="Set grades, display order against reversed" data={r.set_order} />
          <p className="small">
            Preference side reversals: {String(r.side_reversals ?? "—")} of {String(r.side_pairs ?? "—")} pairs (
            {pct(typeof r.reversal_rate === "number" ? r.reversal_rate : null)}); {String(r.tie_mismatches ?? "—")} more
            called a tie in one orientation only
            {counts.length ? ` · choices: ${counts.map(([k, n]) => `${String(n)} ${k}`).join(", ")}` : ""}.
          </p>
        </>
      ) : (
        <p className="muted small">No agreement report in this run (derived/calibration_agreement.json).</p>
      )}
      {c.forecast && (
        <details>
          <summary>Forecast (forecast.md)</summary>
          <pre className="small" style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {c.forecast}
          </pre>
        </details>
      )}
    </section>
  );
}

// The Reliability view's judging section: everything comes from the run's own files and
// $THEOEVAL_HOME/pools, read by the read API; nothing here starts a judge.
export function Judging({ j, defs }: { j: JudgingData; defs: Record<string, Definition> }) {
  return (
    <div data-testid="judging">
      {j.error && <p className="small verdict-bad">{j.error}</p>}
      {j.queue ? (
        <Queue q={j.queue} defs={defs} />
      ) : (
        !j.error && <p className="muted small">This run has no judge queue (judge_jobs.jsonl).</p>
      )}
      {j.preflight && <Preflight p={j.preflight} />}
      <Pools pools={j.pools} defs={defs} />
      {j.calibration && <Calibration c={j.calibration} />}
    </div>
  );
}
