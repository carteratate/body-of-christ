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
          A run tries several ways of running the search on the same questions and grades the results. None has been
          made on this machine. To make a practice run for testing:
        </p>
        <p>
          Build the sample: <code>cd services/api && .venv/bin/python -m theoeval sample</code>
        </p>
      </div>
    );
  }
  return (
    <>
      <h1>Search evaluation runs</h1>
      <p className="intro">
        <strong>Each run tries several ways of running TheoCorpus&apos;s search (setups) on the same questions</strong>,
        then grades what each one showed, times it and costs it. Open a run to see which setup did best. Runs marked as
        practice data or made-up grades are for testing the dashboard, not results.
      </p>
      <RunsTable runs={runs} />
      <p className="small muted">
        A setup&apos;s code lists its three switches in order, 1 for on and 0 for off: sample-answer search, Cohere
        reorder, AI final pick. The letter in front only tells one run&apos;s setups from another&apos;s;
        &quot;control&quot; is today&apos;s production search.
      </p>
    </>
  );
}
