import Link from "next/link";
import type { RunListing } from "@/lib/types";

export function RunsTable({ runs }: { runs: RunListing[] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Run</th>
            <th>Created</th>
            <th>Suite</th>
            <th>Mode</th>
            <th>Arms</th>
            <th>What it is</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) =>
            r.error !== undefined ? (
              <tr key={r.run_id} data-testid="damaged-run">
                <td>{r.run_id}</td>
                <td colSpan={5} className="explore-label">
                  {r.error}
                </td>
              </tr>
            ) : (
              <tr key={r.run_id}>
                <td>
                  <Link href={`/runs/${encodeURIComponent(r.run_id)}`}>{r.run_id}</Link>
                </td>
                <td>{new Date(r.created_at).toLocaleString()}</td>
                <td>{r.suite}</td>
                <td>{r.mode}</td>
                <td>{r.arms.join(", ")}</td>
                <td data-testid="run-indicators">
                  {[
                    r.indicators.fixture && "fixture",
                    r.indicators.replay && "replay",
                    r.indicators.synthetic_judgments && "synthetic judgments",
                    r.indicators.billing.join("/") === "fake" && "fake providers",
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </td>
              </tr>
            ),
          )}
        </tbody>
      </table>
    </div>
  );
}
