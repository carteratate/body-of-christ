import Link from "next/link";
import type { RunListing } from "@/lib/types";

export function RunsTable({ runs }: { runs: RunListing[] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Run</th>
            <th>Made</th>
            <th>Questions used</th>
            <th>Where it ran</th>
            <th>Setups tried</th>
            <th>Not real</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) =>
            r.error !== undefined ? (
              <tr key={r.run_id} data-testid="damaged-run">
                <td>{r.run_id}</td>
                <td colSpan={5} className="explore-label">
                  Damaged, so it can&apos;t be opened: {r.error}
                </td>
              </tr>
            ) : (
              <tr key={r.run_id}>
                <td>
                  <Link href={`/runs/${encodeURIComponent(r.run_id)}`}>{r.run_id}</Link>
                </td>
                <td>{new Date(r.created_at).toLocaleString()}</td>
                <td>{r.suite}</td>
                <td>{r.mode === "offline" ? "offline, on this machine" : r.mode}</td>
                <td>{r.arms.join(", ")}</td>
                <td data-testid="run-indicators">
                  {[
                    r.indicators.fixture && "practice data",
                    r.indicators.replay && "replayed",
                    r.indicators.synthetic_judgments && "made-up grades",
                    r.indicators.billing.join("/") === "fake" && "no real calls",
                  ]
                    .filter(Boolean)
                    .join(" · ") || "—"}
                </td>
              </tr>
            ),
          )}
        </tbody>
      </table>
    </div>
  );
}
