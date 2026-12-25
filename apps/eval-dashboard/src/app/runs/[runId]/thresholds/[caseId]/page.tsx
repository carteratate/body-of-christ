import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { ThresholdQuestion } from "@/components/ThresholdQuestion";
import type { ThresholdsCaseView } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function ThresholdQuestionPage({
  params,
  searchParams,
}: {
  params: Promise<{ runId: string; caseId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ runId, caseId }, sp] = await Promise.all([params, searchParams]);
  let v: ThresholdsCaseView;
  try {
    v = await api.thresholdsCase(runId, caseId);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const to = typeof sp.to === "string" && /^0(\.\d+)?$/.test(sp.to) ? Number(sp.to) : null;
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <Link href={`/runs/${encodeURIComponent(v.run.run_id)}/thresholds`}>Thresholds</Link>
      </p>
      <h1>{v.question.question}</h1>
      <p className="intro">
        Pick a model and two thresholds to see which passages come and go. The model&apos;s scores are the saved ones; only the score needed changes.
      </p>
      <ThresholdQuestion view={v} start={to} model={typeof sp.model === "string" ? sp.model : null} />
    </>
  );
}
