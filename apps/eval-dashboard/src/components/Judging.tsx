import { Fig } from "./Fig";
import type { Definition, Judging as JudgingData, PairStats } from "@/lib/types";
import { num } from "@/lib/format";
import { conditionName } from "@/lib/plain";

const GROUP_LABEL = {
  done: "done",
  left: "left to do",
  in_flight: "sent, no answer yet",
  exhausted: "out of tries",
  unjudgeable: "can't be graded",
} as const;
// What a grading job asks the judge (JudgeJob.task).
const TASK: Record<string, string> = {
  passage: "grade passages",
  set: "grade a set of cards",
  preference: "compare two sets",
};
const GROUPS = Object.keys(GROUP_LABEL) as (keyof typeof GROUP_LABEL)[];

// A grade's status in plain words (Judgment.status).
const STATUS: Record<string, string> = {
  valid: "usable",
  invalid: "answer could not be read",
  uncertain: "judge unsure",
  abstained: "judge declined",
  unjudgeable: "could not be graded",
};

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
              <th>Test</th>
              <th className="n">Pairs</th>
              <th className="n">Same grade</th>
              <th className="n">Within one grade</th>
              <th className="n">Two or more apart</th>
              <th className="n">Agreement beyond chance</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([k, p]) => (
              <tr key={k}>
                <td>{conditionName(k)}</td>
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
      <h3>Grading to do</h3>
      <p className="small muted">
        The judge works through a list of jobs: grading a batch of passages, grading the set of cards a setup showed, or
        comparing two sets. This shows how much is done and what stopped or slowed it.
      </p>
      <p>
        <strong>
          {Math.round((q.figures.done.value ?? 0) * q.n_jobs)} of {q.n_jobs} job(s) done
        </strong>{" "}
        (<Fig f={q.figures.done} defs={defs} testid="judge-done" />) ·{" "}
        <Fig f={q.figures.left} defs={defs} testid="judge-left" /> left (at most about {q.left_tokens.toLocaleString()}{" "}
        tokens of usage) · <Fig f={q.figures.failed_tries} defs={defs} /> failed tr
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
              <th>Kind of job</th>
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
                <td>{TASK[task] ?? task}</td>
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

      <h4>What stopped or slowed it</h4>
      <ul className="small" data-testid="judge-limits">
        {q.limits.session_stop && (
          <li>
            The last grading session stopped: <strong>{q.limits.session_stop.replace(/_/g, " ")}</strong>
            {resets ? `; the subscription's usage resets ${when(resets)}` : ""}.
          </li>
        )}
        {q.limits.subscription.length > 0 ? (
          q.limits.subscription.map((l, i) => (
            <li key={i}>
              Paused at the subscription&apos;s usage limit at {when(l.at)} on one grading job:{" "}
              {l.detail ?? "no detail"}. {l.still_pending ? "The job is still waiting" : "The job was graded later"}; a
              pause does not count as a failed try.
            </li>
          ))
        ) : (
          <li>Grading never paused for the subscription&apos;s usage limit.</li>
        )}
        {q.limits.refused.map((l, i) => (
          <li key={`r${i}`} className="verdict-bad">
            Refused at {when(l.at)} on one grading job: grading would have been billed or left its sandbox (
            {l.detail ?? "no detail"}). Grading stays stopped until the safety check is run again.
          </li>
        ))}
        <li>
          {q.limits.backend_errors_stopped
            ? "The last session stopped after several errors in a row from the judge service."
            : `Errors in a row from the judge service at the end of the log: ${q.limits.trailing_backend_errors}.`}
        </li>
        <li>{q.retry_cap.note}.</li>
        <li>
          {q.tokens.dispatched} job(s) sent to the judge, {q.tokens.used_or_reserved.toLocaleString()} tokens of usage
          spent or set aside; {q.tokens.note}.
        </li>
        {q.session_error && <li className="verdict-bad">{q.session_error}</li>}
      </ul>

      <details>
        <summary>Every job ({q.n_jobs})</summary>
        <div className="scroll">
          <table data-testid="judge-jobs">
            <thead>
              <tr>
                <th>Job</th>
                <th>Kind</th>
                <th>State</th>
                <th className="n">Tries</th>
                <th className="n">Things to grade</th>
                <th className="n">Usage estimate (tokens)</th>
                <th>Last update</th>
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
                    {TASK[j.task] ?? j.task}
                    {j.variant ? ` · ${j.variant}` : ""}
                    {j.repetition ? ` · repeat ${j.repetition}` : ""}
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
  if (p.error) return <p className="small verdict-bad">Safety check before grading: {p.error}</p>;
  return (
    <details className="small" data-testid="judge-preflight">
      <summary>
        Safety check before grading {p.ok ? "passed" : <span className="verdict-bad">did not pass</span>} {when(p.at)} ·
        judge model {p.model}
        {p.effort ? ` (${p.effort})` : ""} · subscription plan {p.subscription_type ?? "—"} · paid extra usage confirmed
        off {p.extra_usage_off_confirmed ?? "—"}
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
      <h3>Saved grade lists</h3>
      <p className="small muted">
        A grade list holds, for each question, every passage any setup showed, with the judge&apos;s grades. It is saved
        in numbered versions, so later runs are scored against exactly the same grades and stay comparable.
        &quot;Context passages&quot; are passages shown with a card (such as the answer to an objection), graded but not
        scored on their own. The fingerprint is a short code that changes if the list&apos;s contents change.
      </p>
      {pools.pools.length === 0 ? (
        <p className="muted small">No grade list has been saved yet.</p>
      ) : (
        pools.pools.map((p) => (
          <div key={p.name}>
            <h4>
              {p.name}
              {p.synthetic && <span className="explore-label small"> MADE-UP GRADES, FOR TESTING</span>}
            </h4>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Saved</th>
                    <th className="n">Passages</th>
                    <th className="n">New in this version</th>
                    <th className="n">Questions</th>
                    <th className="n">Context passages</th>
                    <th className="n">Graded</th>
                    <th>Not graded, because</th>
                    <th>Fingerprint</th>
                  </tr>
                </thead>
                <tbody>
                  {p.versions.map((v) => (
                    <tr key={v.version}>
                      <td>
                        v{v.version}
                        {v.parent_version ? <span className="small muted"> from v{v.parent_version}</span> : null}
                        {v.used_by_run ? <div className="small frontier">this run uses it</div> : null}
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
                              .map(([k, n]) => `${n} ${k.replace(/_/g, " ").replace("unjudged", "not graded")}`)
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
      <h3>Is the judge consistent?</h3>
      <p className="small muted">
        Some items are graded twice, or with the cards in a different order, to see whether the judge gives the same
        answer. &quot;Agreement beyond chance&quot; (weighted kappa) is 1 for perfect agreement and 0 for no better than
        chance.
      </p>
      {c.error ? (
        <p className="small verdict-bad">{c.error}</p>
      ) : c.report ? (
        <>
          <p className="small">
            Method version {c.version ?? <span className="muted">(not recorded)</span>}
            {c.unknown_keys && c.unknown_keys.length
              ? ` · fields this view does not know: ${c.unknown_keys.join(", ")}`
              : ""}
            {c.bad_fields && c.bad_fields.length ? ` · fields of the wrong type: ${c.bad_fields.join(", ")}` : ""}.{" "}
            {c.note}
          </p>
          {validity.length > 0 && (
            <>
              <h4>Usable answers per test</h4>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Test</th>
                      {statuses.map((s) => (
                        <th className="n" key={s}>
                          {STATUS[s] ?? s}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {validity.map(([k, v]) => (
                      <tr key={k}>
                        <td>{conditionName(k)}</td>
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
          <PairTable title="Passages graded twice" data={r.passage_repeat} testid="cal-passage-repeat" />
          <PairTable title="Passages graded in a batch, then one at a time" data={r.passage_vs_single} />
          <PairTable title="Sets graded twice" data={r.set_repeat} />
          <PairTable title="Sets graded in the order shown, then reversed" data={r.set_order} />
          <p className="small">
            Head-to-head comparisons shown both ways round: the judge changed its pick in{" "}
            {String(r.side_reversals ?? "—")} of {String(r.side_pairs ?? "—")} pairs (
            {pct(typeof r.reversal_rate === "number" ? r.reversal_rate : null)}); in {String(r.tie_mismatches ?? "—")}{" "}
            more it called a tie only one way round
            {counts.length ? ` · choices: ${counts.map(([k, n]) => `${String(n)} ${k}`).join(", ")}` : ""}.
          </p>
        </>
      ) : (
        <p className="muted small">No consistency check has been run for this run.</p>
      )}
      {c.forecast && (
        <details>
          <summary>Forecast of grading time and usage</summary>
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
        !j.error && (
          <p className="muted small">
            This run has no grading job list of its own: it was not graded by a judging run of its own (its grades came
            with it, or it is scored against a saved grade list), so there is no grading work to track here.
          </p>
        )
      )}
      {j.preflight && <Preflight p={j.preflight} />}
      <Pools pools={j.pools} defs={defs} />
      {j.calibration && <Calibration c={j.calibration} />}
    </div>
  );
}
