import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { RunsTable } from "@/components/RunsTable";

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
      <RunsTable runs={runs} />
    </>
  );
}
