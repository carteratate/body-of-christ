import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Fig } from "@/components/Fig";
import { toQuery } from "@/components/RunNav";
import { providerName, stageName } from "@/lib/plain";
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

// How a call was paid for (ProviderSpan.billing).
const BILLING: Record<string, string> = {
  fake: "simulated, $0",
  paid: "paid",
  subscription: "subscription, $0 extra",
};

function Rows({ rows, label }: { rows: CostView["by_stage"]; label: string }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>{label}</th>
            <th className="n">Calls</th>
            <th className="n">Estimated cost</th>
            <th className="n">Money spent</th>
            <th className="n">Reused</th>
            <th>Paid how</th>
            <th>What was used</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(rows)
            .sort((a, b) => b[1].estimate - a[1].estimate)
            .map(([k, r]) => (
              <tr key={k}>
                <td>{label === "Step" ? stageName(k) : providerName(k)}</td>
                <td className="n">{r.calls}</td>
                <td className="n">{usd(r.estimate)}</td>
                <td className="n">{usd(r.spend)}</td>
                <td className="n">{r.reused || "—"}</td>
                <td>{r.billing.map((b) => BILLING[b] ?? b).join(", ")}</td>
                <td className="small">{usage(r.usage) || "not recorded"}</td>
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
        {v.pricing_date ? (
          <>
            Prices fixed as of <strong>{v.pricing_date}</strong>.{" "}
          </>
        ) : (
          "No price list was recorded for this run, so estimates may be $0. "
        )}
        {v.note}
      </p>
      <h2>By setup</h2>
      <div className="scroll">
        <table data-testid="cost-arms">
          <thead>
            <tr>
              <th>Setup</th>
              <th className="n">Money spent</th>
              <th className="n">Estimated cost</th>
              <th className="n">Of it, reused retrieval</th>
              <th className="n">Per search</th>
              <th className="n">Per search that finished</th>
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
                <td className="n">
                  <Fig f={a.shared} defs={defs} />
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
      <p className="small">
        <strong>Of it, reused retrieval</strong>: searches that share the same retrieval buy it once and reuse it. Each
        setup&apos;s estimate still includes the retrieval it reused, as if it had run alone; the money for it was spent
        only once.
      </p>
      <h2>By step of the search</h2>
      <p className="small">
        <strong>Calls</strong> counts each call once, where it was bought. <strong>Reused</strong> counts how many more
        times other searches used that same call&apos;s result without paying again.
      </p>
      <Rows rows={v.by_stage} label="Step" />
      <h2>By service called</h2>
      <Rows rows={v.by_provider} label="Provider" />
      <h2>Grading</h2>
      <p className="small">
        {v.judge.calls
          ? `${v.judge.calls} call(s) to the judge, billed as: ${v.judge.billing.map((b) => BILLING[b] ?? b).join(", ") || "not recorded"}; ${usage(v.judge.usage) ? `used ${usage(v.judge.usage)}` : "usage not recorded"}.`
          : "No judge calls are recorded in this run (a separate judging run records its own calls)."}{" "}
        {v.judge.note}
      </p>
      <details>
        <summary>Each search&apos;s estimated cost ({v.per_attempt.length})</summary>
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
