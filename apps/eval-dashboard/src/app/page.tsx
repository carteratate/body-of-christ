import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";

export const dynamic = "force-dynamic";

export default async function Home() {
  let runs;
  try {
    runs = (await api.runs()).runs;
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  if (!runs.length) {
    return (
      <div className="panel">
        <h1>No runs yet</h1>
        <p>
          Build the sample: <code>cd services/api && .venv/bin/python -m theoeval sample</code>
        </p>
      </div>
    );
  }
  return (
    <>
      <h1>Runs</h1>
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
          {runs.map((r) => (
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
          ))}
        </tbody>
      </table>
    </>
  );
}
