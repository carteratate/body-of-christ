import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Indicators } from "@/components/Indicators";
import { SelectionQuestionView } from "@/components/SelectionQuestion";
import type { SelectionCase } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function SelectionCasePage({
  params,
  searchParams,
}: {
  params: Promise<{ runId: string; caseId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { runId, caseId } = await params;
  const sp = await searchParams;
  let v: SelectionCase;
  try {
    v = await api.selectionCase(runId, caseId);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const run = encodeURIComponent(v.run.run_id);
  const text = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : null);
  const at = v.cases.findIndex((c) => c.case_id === caseId);
  const [before, after] = [v.cases[at - 1], v.cases[at + 1]];
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <Link href={`/runs/${run}/selection`}>{v.run.run_id}, final selection</Link> / this
        question
      </p>
      <h1>{v.question.question}</h1>
      <Indicators ind={v.indicators} />
      {v.run.corpus_publication === "rehearsal" && (
        <p className="empty">Rehearsal: these passages and grades are invented, so the numbers mean nothing.</p>
      )}
      <p className="intro">
        <strong>Did the best passages reach the reader?</strong> The search had already gathered{" "}
        {v.question.pool.size} candidate passages for this question. Below: how good they were, which ones each setup
        showed, and why the others were left out.
      </p>
      <SelectionQuestionView
        key={caseId}
        v={v}
        initial={{ arm: text("setup"), against: text("against"), hide: text("hide") === "1" }}
      />
      <p className="small">
        {before && <Link href={`/runs/${run}/selection/${encodeURIComponent(before.case_id)}`}>← {before.question}</Link>}
        {before && after && " · "}
        {after && <Link href={`/runs/${run}/selection/${encodeURIComponent(after.case_id)}`}>{after.question} →</Link>}
      </p>
      <p className="small">
        <Link href={`/runs/${run}/cases/${encodeURIComponent(caseId)}`}>
          Every step of each setup&apos;s search for this question
        </Link>
      </p>
    </>
  );
}
