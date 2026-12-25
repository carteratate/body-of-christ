import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Indicators } from "@/components/Indicators";
import { RunNav } from "@/components/RunNav";
import { ThresholdStudy } from "@/components/ThresholdStudy";
import { VIEW_INTRO } from "@/lib/plain";
import type { ThresholdsView } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function ThresholdsPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  let v: ThresholdsView;
  try {
    v = await api.thresholds(runId);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const { question, read } = VIEW_INTRO.Thresholds;
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <span style={{ overflowWrap: "anywhere" }}>{v.run.run_id}</span>
      </p>
      <h1>Thresholds</h1>
      <p className="intro" data-testid="view-intro">
        <strong>{question}</strong> {read}
      </p>
      <Indicators ind={v.indicators} />
      {v.run.corpus_publication === "rehearsal" && (
        <p className="empty">Rehearsal: these passages, answers and grades are invented, so the numbers mean nothing.</p>
      )}
      <RunNav runId={v.run.run_id} active="Thresholds" query="" selection={v.indicators.final_selection} models={v.indicators.model_comparison} thresholds />
      <ThresholdStudy study={v.study} />
    </>
  );
}
