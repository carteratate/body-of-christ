import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { toQuery } from "@/components/RunNav";
import { Explain } from "@/components/Explain";
import { BLOCK_KIND, plainReason, questionText } from "@/lib/plain";
import { ViewShell } from "@/components/ViewShell";
import { num } from "@/lib/format";
import type { QualityView } from "@/lib/types";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const COMPONENTS = ["R", "Y", "P", "C", "H", "ndcg3", "ndcg5"] as const;
// The judge's paired verdict, in plain words (theoeval/bootstrap.py verdicts).
const VERDICT: Record<string, string> = {
  "candidate better": "better",
  "baseline better": "worse",
  tie: "about the same",
  inconclusive: "can't tell yet",
  "no data": "no shared questions",
};
function plainVerdict(v: string): string {
  const m = /^(provisional \([^)]*\)): (.*)$/.exec(v);
  return m ? `${m[1]}: ${VERDICT[m[2]] ?? m[2]}` : (VERDICT[v] ?? v);
}
const DIAG = ["strong_precision", "weak_burden", "first_strong_rank", "reciprocal_rank", "known_recall"] as const;

function RankCurves({ arms }: { arms: QualityView["arms_data"] }) {
  const W = 520,
    H = 200,
    L = 34,
    B = 28,
    T = 10,
    R = 60;
  const maxRank = Math.max(1, ...arms.flatMap((a) => a.rank_curve.map((p) => p.rank)));
  const sx = (r: number) => L + ((r - 1) / Math.max(1, maxRank - 1)) * (W - L - R);
  const sy = (g: number) => T + (1 - g / 4) * (H - T - B);
  return (
    <div className="svgwrap">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Average grade at each card position, for each setup">
        {[0, 1, 2, 3, 4].map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R} y1={sy(g)} y2={sy(g)} stroke="var(--line)" />
            <text x={L - 6} y={sy(g) + 4} textAnchor="end">
              {g}
            </text>
          </g>
        ))}
        <text x={(W + L - R) / 2} y={H - 6} textAnchor="middle">
          card position
        </text>
        {arms.map((a, i) => {
          const pts = a.rank_curve.map((p) => `${sx(p.rank)},${sy(p.mean_grade)}`).join(" ");
          const last = a.rank_curve[a.rank_curve.length - 1];
          const color = `hsl(${(i * 47) % 360} 55% 50%)`;
          return (
            <g key={a.arm_id}>
              <polyline points={pts} fill="none" stroke={color} strokeWidth={1.5} />
              {last && (
                <text x={sx(last.rank) + 4} y={sy(last.mean_grade) + 4 + (i % 3) * 3} fill={color}>
                  {a.arm_id}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default async function QualityPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const query = toQuery(await searchParams);
  let v, defs;
  try {
    [v, defs] = await Promise.all([api.view(runId, "quality", query), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  const qs = query ? `?${query}` : "";
  const allCats = [...new Set(v.arms_data.flatMap((a) => Object.keys(a.categories)))].sort();
  const allCols = [...new Set(v.arms_data.flatMap((a) => Object.keys(a.collections)))].sort();
  return (
    <ViewShell head={v} active="Quality" query={query}>
      {v.no_comparison ? null : (
        <>
          <h2>The score and its parts</h2>
          <p className="small muted">
            Each part is out of 100. The overall score weighs them as set above. Tap a number for what it measures.
          </p>
          <Explain label="What do the parts mean?" testid="parts-help">
            <ul>
              {["Q", ...COMPONENTS].map((k) => (
                <li key={k}>
                  <strong>{defs[k]?.label ?? k}</strong>: {defs[k]?.plain}
                </li>
              ))}
            </ul>
          </Explain>
          <div className="scroll">
            <table data-testid="components">
              <thead>
                <tr>
                  <th>Setup</th>
                  <th className="n">{defs.Q?.label ?? "Overall score"}</th>
                  {COMPONENTS.map((k) => (
                    <th className="n" key={k}>
                      {defs[k]?.label ?? k}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    <td className="n">
                      <strong>
                        <Fig f={a.Q} defs={defs} />
                      </strong>
                    </td>
                    {COMPONENTS.map((k) => (
                      <td className="n" key={k}>
                        <Fig f={a.components[k]} defs={defs} digits={1} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2>Compared with setup {v.baseline}</h2>
          <p className="small muted">
            How much higher or lower each setup scores than {v.baseline} on the same questions, and whether that gap is
            bigger than chance.
          </p>
          <Explain label="How to read this" testid="paired-help">
            <ul>
              <li>
                <strong>Average gap</strong>: the setup&apos;s score minus {v.baseline}&apos;s, averaged over the same
                questions. Positive is better.
              </li>
              <li>
                <strong>Likely range</strong>: where the true gap probably lies (95% confidence), worked out by
                re-drawing the questions at random 5,000 times. Related questions are drawn together, so a cluster of
                similar questions cannot count several times. If the range includes 0, the gap may be chance.
              </li>
              <li>
                <strong>Better / same / worse</strong>: on how many questions it scored more than half a point higher,
                within half a point, or lower.
              </li>
              <li>
                <strong>Verdict</strong>: &quot;better&quot; or &quot;worse&quot; only when the whole range is beyond
                half a point; &quot;about the same&quot; when it lies within half a point; otherwise &quot;can&apos;t
                tell yet&quot;. With few questions, most gaps are &quot;can&apos;t tell yet&quot;.
              </li>
            </ul>
          </Explain>
          <div className="scroll">
            <table data-testid="paired">
              <thead>
                <tr>
                  <th>Setup</th>
                  <th className="n">Average gap</th>
                  <th>Likely range</th>
                  <th className="n">Better / same / worse</th>
                  <th className="n">Questions</th>
                  <th>Verdict</th>
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) =>
                  a.vs_baseline ? (
                    <tr key={a.arm_id}>
                      <td>{a.arm_id}</td>
                      <td className="n">
                        <Fig f={a.vs_baseline.figure} defs={defs} />
                      </td>
                      <td>
                        {a.vs_baseline.interval
                          ? `${num(a.vs_baseline.interval[0], 2)} to ${num(a.vs_baseline.interval[1], 2)}`
                          : "needs questions from 2+ groups"}
                      </td>
                      <td className="n">
                        {a.vs_baseline.wins} / {a.vs_baseline.ties} / {a.vs_baseline.losses}
                      </td>
                      <td className="n">
                        {a.vs_baseline.n_cases}, in {a.vs_baseline.n_families} related group
                        {a.vs_baseline.n_families === 1 ? "" : "s"}
                      </td>
                      <td
                        className={
                          a.vs_baseline.verdict === "candidate better"
                            ? "verdict-good"
                            : a.vs_baseline.verdict === "baseline better"
                              ? "verdict-bad"
                              : a.vs_baseline.verdict === "tie"
                                ? "verdict-tie"
                                : "muted"
                        }
                      >
                        {plainVerdict(a.vs_baseline.verdict)}
                      </td>
                    </tr>
                  ) : null,
                )}
              </tbody>
            </table>
          </div>

          <h2>Where the scores come from</h2>
          <p className="small muted">
            Simpler measures of the same cards, to see why a score is high or low. Tap a number for what it means.
          </p>
          <div className="scroll">
            <table data-testid="diagnostics" className="wrap-head">
              <thead>
                <tr>
                  <th>Setup</th>
                  {DIAG.map((k) => (
                    <th className="n" key={k}>
                      {defs[k]?.label ?? k}
                    </th>
                  ))}
                  {["1", "3", "5", "10"].map((k) => (
                    <th className="n" key={k}>
                      {defs[`hit@${k}`]?.label ?? `hit@${k}`}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    {DIAG.map((k) => (
                      <td className="n" key={k}>
                        <Fig f={a.diagnostics[k]} defs={defs} />
                      </td>
                    ))}
                    {["1", "3", "5", "10"].map((k) => (
                      <td className="n" key={k}>
                        <Fig f={a.hit[k]} defs={defs} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2>Cards shown, by grade</h2>
          <p className="small muted">
            How many of the cards each setup showed got each grade (4 exceptional, 3 strong, 2 supporting, 1 tangential,
            0 irrelevant). A repeated card counts as 0.
          </p>
          <div className="scroll">
            <table data-testid="histogram">
              <thead>
                <tr>
                  <th>Setup</th>
                  {["4", "3", "2", "1", "0"].map((g) => (
                    <th className="n" key={g}>
                      grade {g}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    {["4", "3", "2", "1", "0"].map((g) => (
                      <td className="n" key={g}>
                        <Fig f={a.grade_histogram[g]} defs={defs} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>Average grade at each position</h3>
          <p className="small muted">
            Card 1 on the left. A line that starts high and falls puts its best cards first, which is what a reader
            wants. A line stops where that setup showed fewer cards.
          </p>
          <RankCurves arms={v.arms_data} />

          <h2>By kind of question, and by collection</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Setup</th>
                  {allCats.map((c) => (
                    <th className="n" key={c}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    {allCats.map((c) => (
                      <td className="n" key={c}>
                        {a.categories[c] ? `${num(a.categories[c].mean_q, 1)} (${a.categories[c].n})` : "—"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            Average overall score for each kind of question; the number of questions in brackets.
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Setup</th>
                  {allCols.map((c) => (
                    <th className="n" key={c}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    {allCols.map((c) => (
                      <td className="n" key={c}>
                        {a.collections[c] ? `${a.collections[c].cards} (${a.collections[c].strong} strong)` : "—"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">Cards shown from each collection, and how many were strong (graded 3 or 4).</p>

          <h2>Questions where a setup does worse than {v.baseline}</h2>
          <p className="small muted">Questions where the setup scored more than half a point below {v.baseline}.</p>
          {!v.arms_data.some((a) => a.regressions && a.regressions.some((r) => r.diff < -0.5)) && (
            <p className="muted">No setup scored more than half a point below {v.baseline} on any question.</p>
          )}
          {v.arms_data
            .filter((a) => a.regressions && a.regressions.some((r) => r.diff < -0.5))
            .map((a) => (
              <details key={a.arm_id}>
                <summary>
                  {a.arm_id}: worse on {a.regressions!.filter((r) => r.diff < -0.5).length} question(s)
                </summary>
                <ul className="small">
                  {a
                    .regressions!.filter((r) => r.diff < -0.5)
                    .map((r) => (
                      <li key={r.case_id}>
                        <Link href={`/runs/${run}/cases/${encodeURIComponent(r.case_id)}${qs}`}>
                          {r.question ?? r.case_id}
                        </Link>
                        : {num(r.arm, 1)} vs {num(r.baseline, 1)} ({num(r.diff, 1)})
                      </li>
                    ))}
                </ul>
              </details>
            ))}

          <h2>Questions with a known answer, and questions with none</h2>
          <p className="small muted">
            A known-answer question asks for one passage (for example a named canon): did the setup find it, and where?
            A no-answer question has no good passage in the corpus: the right result is to show nothing misleading.
          </p>
          {v.arms_data.every((a) => !a.exact.length && !a.gap.length) ? (
            <p className="muted">This run has no known-answer or no-answer questions.</p>
          ) : null}
          <div className="scroll" hidden={v.arms_data.every((a) => !a.exact.length && !a.gap.length)}>
            <table data-testid="exact-gap">
              <thead>
                <tr>
                  <th>Setup</th>
                  <th>Known-answer questions</th>
                  <th>No-answer questions</th>
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    <td>
                      {a.exact.length
                        ? a.exact.map((e) => (
                            <div key={e.case_id} className="small">
                              {questionText(v, e.case_id)}: score {num(e.value, 1)}/100 ·{" "}
                              {e.success ? `found at card ${e.rank}` : "not found"}
                              {e.citation_correct === false ? " · credited to the wrong source" : ""}
                            </div>
                          ))
                        : "—"}
                    </td>
                    <td>
                      {a.gap.length
                        ? a.gap.map((g) => (
                            <div key={g.case_id} className="small">
                              {questionText(v, g.case_id)}:{" "}
                              {g.abstained ? "nothing useful shown" : "showed useful cards"}
                              {g.justified === true
                                ? " (right: there was nothing to find)"
                                : g.justified === false
                                  ? " (wrong: good evidence existed)"
                                  : ""}
                              {g.misleading.length ? ` · ${g.misleading.length} misleading` : ""}
                              {g.approximate ? " · approximate: some cards not graded" : ""}
                            </div>
                          ))
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2>Problems that rule a setup out</h2>
          <p className="small muted">{defs.blocks?.plain}</p>
          {v.arms_data.every((a) => !a.blocks.length) ? (
            <p className="muted">No setup showed any of these problems.</p>
          ) : (
            <div className="scroll">
              <table data-testid="blocks">
                <thead>
                  <tr>
                    <th>Setup</th>
                    <th>Question</th>
                    <th>Problem</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {v.arms_data.flatMap((a) =>
                    a.blocks.map((b, i) => (
                      <tr key={`${a.arm_id}-${i}`}>
                        <td>{a.arm_id}</td>
                        <td>
                          <Link href={`/runs/${run}/cases/${encodeURIComponent(b.case_id)}${qs}`}>
                            {questionText(v, b.case_id)}
                          </Link>
                        </td>
                        <td>{BLOCK_KIND[b.kind] ?? b.kind}</td>
                        <td className="small">{plainReason(b.detail)}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </ViewShell>
  );
}
