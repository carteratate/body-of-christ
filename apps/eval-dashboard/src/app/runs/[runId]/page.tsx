import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { FilterBar } from "@/components/FilterBar";
import { Pareto } from "@/components/Pareto";
import { Suspense } from "react";
import { toQuery } from "@/components/RunNav";
import { Explain } from "@/components/Explain";
import { plainExclusion, questionText } from "@/lib/plain";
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
  // Ranked setups first, in rank order; a setup that cannot be compared has no rank and comes after.
  const unranked = v.arms_data.filter((a) => a.rank === null);
  const noneRanked = !v.no_comparison && v.arms_data.length > 0 && unranked.length === v.arms_data.length;
  // When none can be ranked, rows go in setup-name order, so the order is never read as a ranking.
  const ranked = [...v.arms_data].sort((a, b) =>
    noneRanked
      ? a.arm_id.localeCompare(b.arm_id)
      : (a.rank ?? Infinity) - (b.rank ?? Infinity) || (b.Q.value ?? -1) - (a.Q.value ?? -1),
  );
  const reasons = [...new Set(unranked.map((a) => a.unranked).filter(Boolean))];
  const run = encodeURIComponent(v.run.run_id);
  const qs = query ? `?${query}` : "";
  const label = Object.fromEntries(v.arms.map((a) => [a.arm_id, a]));
  // A setup with a problem that rules it out is never shown as a best trade-off, nor as one
  // that beats another.
  // Set aside by a filter counts the same way.
  const ruledOut = new Set(
    v.arms_data.filter((a) => (a.blocks.value ?? 0) > 0 || a.filtered_out.length > 0).map((a) => a.arm_id),
  );
  const beatenBy = (a: (typeof v.arms_data)[number]) => a.dominated_by.filter((d) => !ruledOut.has(d));
  const best = (a: (typeof v.arms_data)[number]) =>
    !ruledOut.has(a.arm_id) && !a.not_comparable && a.rank !== null && (a.frontier || beatenBy(a).length === 0);
  const chartArms = v.arms_data.map((a) => ({ ...a, frontier: best(a) }));
  return (
    <ViewShell head={v} active="Overview" query={query}>
      <Suspense>
        <FilterBar
          arms={v.arms.map((a) => a.arm_id)}
          meanings={Object.fromEntries(v.arms.map((a) => [a.arm_id, a.meaning]))}
          filters={v.filters}
          cohort={v.cohort}
        />
      </Suspense>
      <h2>
        {v.no_comparison
          ? "Setups (not ranked: no overall scores)"
          : noneRanked
            ? "Setups (not ranked: they cannot be compared yet)"
            : "Setups ranked"}
      </h2>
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
            better on one of them. Otherwise it names the setups that are. A ruled-out setup is never a best trade-off
            and never counts as beating another. This is not a claim that the difference is real: the Quality view gives
            the ranges.
          </li>
        </ul>
      </Explain>
      {v.arms_data.length > 0 && v.arms_data.every((a) => (a.blocks.value ?? 0) > 0) && (
        <p className="empty" data-testid="all-ruled-out">
          Every setup showed at least one problem that rules it out (the Quality view lists them), so none could be
          chosen as it is.{noneRanked ? "" : " The ranks still show which scored best."}
        </p>
      )}
      {!v.no_comparison && !noneRanked && unranked.length > 0 && (
        <p className="small" data-testid="unranked-note">
          A setup is ranked only against setups scored the same way: against the same set of passages a judge has
          graded, with the same scoring, and with a grade for every result shown.{" "}
          {unranked.length === 1 ? "One setup is" : `${unranked.length} setups are`} not, so{" "}
          {unranked.length === 1 ? "it has" : "they have"} no rank (shown as –), only the reason, and{" "}
          {unranked.length === 1 ? "comes" : "come"} last.
        </p>
      )}
      {noneRanked && (
        <p className="empty" data-testid="none-ranked">
          This run cannot be ranked yet. A setup is ranked only against setups scored the same way: against the same set
          of passages a judge has graded, with the same scoring, and with a grade for every result shown. Here none can
          be: {reasons.join("; ")}. To get a ranking, finish what is missing: for incomplete grading, grade the
          remaining passages (the list &quot;things left out or flagged&quot; at the bottom names the questions), then
          reload. Rows are in setup-name order; the scores are for reference.
        </p>
      )}
      <p className="small muted">On a narrow screen the table scrolls sideways for time and cost.</p>
      <div className="scroll">
        <table data-testid="leaderboard">
          <thead>
            <tr>
              {v.no_comparison || noneRanked ? null : <th>#</th>}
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
            {ranked.map((a) => (
              <tr key={a.arm_id}>
                {v.no_comparison || noneRanked ? null : <td>{a.rank ?? "–"}</td>}
                <td>
                  <strong>{a.arm_id}</strong>
                  <div className="small muted arm-meaning">{label[a.arm_id]?.meaning}</div>
                  {a.unranked && !v.no_comparison && !noneRanked ? (
                    <div className="small verdict-bad" data-testid={`unranked-${a.arm_id}`}>
                      not ranked: {a.unranked}
                    </div>
                  ) : null}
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
                      set aside by a filter: {a.filtered_out.join("; ")}
                    </span>
                  ) : (a.blocks.value ?? 0) > 0 ? (
                    <span className="small verdict-bad">ruled out: it showed a problem (see Quality)</span>
                  ) : best(a) ? (
                    <span className="frontier">yes</span>
                  ) : a.not_comparable ? (
                    <span className="small muted">{a.not_comparable}</span>
                  ) : (
                    <span className="small muted">no: {beatenBy(a).join(", ")} at least as good on all three</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {v.no_comparison ? null : (
        <p className="small muted">
          {v.frontier_note} The filters apply first: a setup set aside stays in the table but is never a best trade-off
          and never counts as beating another. The Quality view lists each problem.
        </p>
      )}

      <h2>Score against time and cost</h2>
      {noneRanked && (
        <p className="small">No ranking in this run (see above): the chart shows the scores for reference.</p>
      )}
      <p className="small muted">
        Each dot is a setup: higher is better results, further left is faster. Coloured dots with a heavy outline are
        the best trade-offs
        {v.arms_data.length > 0 && v.arms_data.every((a) => (a.blocks.value ?? 0) > 0)
          ? " (here every setup is ruled out; see above)"
          : ""}
        .
      </p>
      <Pareto arms={chartArms} />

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
              {cohortArms(v).map((a) => (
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
                    <div className="small muted">
                      not used to compare setups: not every setup has an overall score for it (a known-answer or
                      no-answer question is scored separately)
                    </div>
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
      <p className="small muted">
        These per-question scores always use the standard weights. A dash means the setup could not be scored on that
        question{o.exclusions.length > 0 ? "; the list below says why" : ""}.
      </p>
      {o.exclusions.length > 0 && (
        <details data-testid="exclusions">
          <summary>
            {o.exclusions.length} thing{o.exclusions.length === 1 ? "" : "s"} left out or flagged, and why
          </summary>
          <ul className="small">
            {o.exclusions.map((x, i) => (
              <li key={i}>
                {x.arm_id ?? "every setup"} · {questionText(v, x.case_id)}: {plainExclusion(x.reason)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </ViewShell>
  );
}
