import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import { num } from "@/lib/format";
import type { QualityView } from "@/lib/types";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const COMPONENTS = ["R", "Y", "P", "C", "H", "ndcg3", "ndcg5"] as const;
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
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Mean grade at each display position, per arm">
        {[0, 1, 2, 3, 4].map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R} y1={sy(g)} y2={sy(g)} stroke="var(--line)" />
            <text x={L - 6} y={sy(g) + 4} textAnchor="end">
              {g}
            </text>
          </g>
        ))}
        <text x={(W + L - R) / 2} y={H - 6} textAnchor="middle">
          display position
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
      <h2>Components</h2>
      <div className="scroll">
        <table data-testid="components">
          <thead>
            <tr>
              <th>Arm</th>
              <th className="n">Q</th>
              {COMPONENTS.map((k) => (
                <th className="n" key={k}>
                  {k.replace("ndcg", "@")}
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

      <h2>Against the baseline ({v.baseline})</h2>
      <div className="scroll">
        <table data-testid="paired">
          <thead>
            <tr>
              <th>Arm</th>
              <th className="n">Mean diff</th>
              <th>95% interval</th>
              <th className="n">W / T / L</th>
              <th className="n">Questions (families)</th>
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
                      : "—"}
                  </td>
                  <td className="n">
                    {a.vs_baseline.wins} / {a.vs_baseline.ties} / {a.vs_baseline.losses}
                  </td>
                  <td className="n">
                    {a.vs_baseline.n_cases} ({a.vs_baseline.n_families})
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
                    {a.vs_baseline.verdict}
                  </td>
                </tr>
              ) : null,
            )}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Paired bootstrap over whole question families, 5,000 draws, seeded. A tie is within half a point. With few
        questions, most differences are inconclusive.
      </p>

      <h2>Diagnostics</h2>
      <div className="scroll">
        <table data-testid="diagnostics">
          <thead>
            <tr>
              <th>Arm</th>
              {DIAG.map((k) => (
                <th className="n" key={k}>
                  {k.replace(/_/g, " ")}
                </th>
              ))}
              {["1", "3", "5", "10"].map((k) => (
                <th className="n" key={k}>
                  hit@{k}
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

      <h2>Displayed grades</h2>
      <div className="scroll">
        <table data-testid="histogram">
          <thead>
            <tr>
              <th>Arm</th>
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
      <h3>Mean grade by position</h3>
      <RankCurves arms={v.arms_data} />

      <h2>Categories and collections</h2>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Arm</th>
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
      <p className="small muted">Mean Q per category (questions).</p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Arm</th>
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
      <p className="small muted">Cards shown per collection, and how many were graded 3+.</p>

      <h2>Regressions against {v.baseline}</h2>
      {v.arms_data
        .filter((a) => a.regressions && a.regressions.some((r) => r.diff < -0.5))
        .map((a) => (
          <details key={a.arm_id}>
            <summary>
              {a.arm_id}: {a.regressions!.filter((r) => r.diff < -0.5).length} question(s) worse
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

      <h2>Exact lookups and gaps</h2>
      <div className="scroll">
        <table data-testid="exact-gap">
          <thead>
            <tr>
              <th>Arm</th>
              <th>Exact lookup (exact-v1)</th>
              <th>Gap questions</th>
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
                          {e.case_id}: {num(e.value, 1)} · {e.success ? `found at ${e.rank}` : "not found"}
                          {e.citation_correct === false ? " · misattributed" : ""}
                        </div>
                      ))
                    : "—"}
                </td>
                <td>
                  {a.gap.length
                    ? a.gap.map((g) => (
                        <div key={g.case_id} className="small">
                          {g.case_id}: {g.abstained ? "nothing useful shown" : "showed useful cards"}
                          {g.justified === true ? " (justified)" : g.justified === false ? " (evidence existed)" : ""}
                          {g.misleading.length ? ` · ${g.misleading.length} misleading` : ""}
                          {g.approximate ? " · approximate: some cards unjudged" : ""}
                        </div>
                      ))
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>Promotion blocks</h2>
      {v.arms_data.every((a) => !a.blocks.length) ? (
        <p className="muted">None.</p>
      ) : (
        <div className="scroll">
          <table data-testid="blocks">
            <thead>
              <tr>
                <th>Arm</th>
                <th>Question</th>
                <th>Kind</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {v.arms_data.flatMap((a) =>
                a.blocks.map((b, i) => (
                  <tr key={`${a.arm_id}-${i}`}>
                    <td>{a.arm_id}</td>
                    <td>
                      <Link href={`/runs/${run}/cases/${encodeURIComponent(b.case_id)}${qs}`}>{b.case_id}</Link>
                    </td>
                    <td>{b.kind}</td>
                    <td className="small">{b.detail}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      )}
      <p className="small muted">A block stops promotion whatever Q says.</p>
    </ViewShell>
  );
}
