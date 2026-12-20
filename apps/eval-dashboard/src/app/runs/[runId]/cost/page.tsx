import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import type { CostView } from "@/lib/types";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

function usd(v: number): string {
  return `$${v.toFixed(v !== 0 && v < 0.01 ? 5 : 4)}`;
}

function usage(u: Record<string, number>): string {
  return Object.entries(u)
    .map(([k, v]) => `${Math.round(v).toLocaleString()} ${k.replace(/_/g, " ")}`)
    .join(", ");
}

function Rows({ rows, label }: { rows: CostView["by_stage"]; label: string }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>{label}</th>
            <th className="n">Calls</th>
            <th className="n">Estimate</th>
            <th className="n">Spend</th>
            <th>Billing</th>
            <th>Usage</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(rows)
            .sort((a, b) => b[1].estimate - a[1].estimate)
            .map(([k, r]) => (
              <tr key={k}>
                <td>{k}</td>
                <td className="n">{r.calls}</td>
                <td className="n">{usd(r.estimate)}</td>
                <td className="n">{usd(r.spend)}</td>
                <td>{r.billing.join(", ")}</td>
                <td className="small">{usage(r.usage)}</td>
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function CostPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const query = toQuery(await searchParams);
  let v, defs;
  try {
    [v, defs] = await Promise.all([api.view(runId, "cost", query), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  return (
    <ViewShell head={v} active="Cost" query={query}>
      <p className="small">
        Prices pinned at <strong>{v.pricing_date ?? "no pricing date"}</strong>. {v.note}
      </p>
      <h2>By arm</h2>
      <div className="scroll">
        <table data-testid="cost-arms">
          <thead>
            <tr>
              <th>Arm</th>
              <th className="n">Spend</th>
              <th className="n">Estimate</th>
              <th className="n">Per attempt</th>
              <th className="n">Per success</th>
            </tr>
          </thead>
          <tbody>
            {v.arms_data.map((a) => (
              <tr key={a.arm_id}>
                <td>{a.arm_id}</td>
                <td className="n">
                  <Fig f={a.spend} defs={defs} />
                </td>
                <td className="n">
                  <Fig f={a.estimate} defs={defs} />
                </td>
                <td className="n">{a.per_attempt === null ? "—" : usd(a.per_attempt)}</td>
                <td className="n">
                  <Fig f={a.per_success} defs={defs} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>By stage</h2>
      <Rows rows={v.by_stage} label="Stage" />
      <h2>By provider</h2>
      <Rows rows={v.by_provider} label="Provider" />
      <h2>Judge workload</h2>
      <p className="small">
        {v.judge.calls} judge call(s), billed {v.judge.billing.join(", ") || "—"}; {usage(v.judge.usage) || "no usage"}.{" "}
        {v.judge.note}
      </p>
      <details>
        <summary>Per attempt ({v.per_attempt.length})</summary>
        <div className="scroll">
          <table>
            <tbody>
              {v.per_attempt.map((p) => (
                <tr key={p.attempt_id}>
                  <td className="small">
                    <code>{p.attempt_id}</code>
                  </td>
                  <td className="n">{usd(p.estimate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </ViewShell>
  );
}
