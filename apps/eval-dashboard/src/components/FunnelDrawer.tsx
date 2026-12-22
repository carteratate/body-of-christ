"use client";

import { useEffect, useState } from "react";
import { CardText } from "./CardText";
import { Grade, Hist } from "./Grade";
import { PassagePath } from "./PassagePath";
import { addedText, collectionTitle, flowText, groupReasons, limitText, partHelp, partName, problemText, why } from "@/lib/funnel";
import { ms } from "@/lib/format";
import { stageName } from "@/lib/plain";
import type { CaseArm, CorpusCounts, FunnelDetail, FunnelRow, PassageTrace } from "@/lib/types";

export type Picked = { part: string; collection: string | null };

async function read<T>(url: string, signal: AbortSignal): Promise<T> {
  const r = await fetch(url, { signal });
  const body = await r.json();
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : r.statusText);
  return body as T;
}

const SCORE: Record<string, string> = {
  qdrant_similarity: "closeness",
  rrf: "merge score",
  rrf_fallback: "merge score (Cohere did not answer)",
};

// The steps that read every collection's passages as one list, so their places run across all.
const TOGETHER = ["named", "ai", "limits", "shown"];

function places(r: FunnelRow, part: string): string {
  const retrieval = part.startsWith("path:");
  const of = TOGETHER.includes(part) ? " of all collections together" : "";
  if (r.status === "cut") return r.cut_rank === null ? "" : `was number ${r.cut_rank}${of}`;
  if (r.output_rank === null) return "";
  if (retrieval || r.input_rank === null) return `number ${r.output_rank}${of}`;
  const d = r.input_rank - r.output_rank;
  return `${r.input_rank} → ${r.output_rank}${d > 0 ? ` (up ${d})` : d < 0 ? ` (down ${-d})` : ""}${of}`;
}

// One passage: its place, score and searches; opened, its text and whole path.
function Passage({ url, r, part, everywhere }: { url: string; r: FunnelRow; part: string; everywhere: boolean }) {
  const [open, setOpen] = useState(false);
  const [trace, setTrace] = useState<PassageTrace | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open || trace) return;
    const ctrl = new AbortController();
    read<PassageTrace>(`${url}/passages/${encodeURIComponent(r.passage_id)}`, ctrl.signal)
      .then(setTrace)
      .catch((e) => !ctrl.signal.aborted && setError(e instanceof Error ? e.message : String(e)));
    return () => ctrl.abort();
  }, [open, trace, url, r.passage_id]);
  const facts = [
    places(r, part),
    r.raw_score === null
      ? ""
      : `${SCORE[r.score_source ?? ""] ?? "score"} ${Number(r.raw_score.toPrecision(3))}`,
    r.found_by.length ? `found by ${r.found_by.map((k) => partName(k)).join(", ")}` : "",
  ].filter(Boolean);
  return (
    <li className={r.status === "cut" ? "removed" : ""}>
      <button type="button" className="fpass" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Grade g={r.grade} />
        <span>
          <span className="ref">{r.reference ?? r.document_title ?? (r.recorded ? r.passage_id : "Title not saved")}</span>
          <span className="meta">
            {" "}
            {[r.author, everywhere && r.collection ? collectionTitle(r.collection) : null].filter(Boolean).join(" · ")}
          </span>
          <span className="meta fline">{facts.join(" · ")}</span>
          {r.status === "cut" && (
            <span className="cutby fline">
              <b>
                {why(r)}
                {r.merged_into_reference ? `: ${r.merged_into_reference}` : ""}
              </b>
              {r.cutoff !== null ? ` (places kept: ${r.cutoff})` : ""}
            </span>
          )}
          {r.status === "added" && <span className="meta fline">{addedText(r)}</span>}
          {r.status !== "cut" && part !== "shown" && (
            <span className="meta fline">
              {r.shown_as !== null
                ? `In the end: shown as card ${r.shown_as}`
                : r.lost
                  ? `In the end: cut at ${partName(r.lost.part)} (${why(r.lost)})`
                  : ""}
            </span>
          )}
        </span>
      </button>
      {open && (
        <div className="fopen">
          {error && <p className="error">{error}</p>}
          {!trace && !error && <p className="muted small">Loading…</p>}
          {trace && (
            <>
              <CardText c={trace.passage} label="Passage text" open />
              <h4>What each step did with it</h4>
              <div className="scroll">
                <PassagePath events={trace.events} />
              </div>
            </>
          )}
        </div>
      )}
    </li>
  );
}

function CorpusFacts({
  picked,
  corpus,
  total,
  practice,
}: {
  picked: Picked;
  corpus: CorpusCounts;
  total: number | null;
  practice: boolean;
}) {
  const n = picked.collection ? corpus.counts[picked.collection] : total;
  return (
    <>
      <p>
        {n === null || n === undefined ? (
          "This collection's size has not been counted."
        ) : (
          <>
            <strong>{n.toLocaleString("en-US")}</strong> passages{" "}
            {practice ? "are in the live corpus here." : "could have been found here."}
          </>
        )}
      </p>
      <p className="muted">
        Counted in the live corpus on {corpus.as_of}: every passage search is allowed to return, with retired and hidden ones
        left out. It is a dated count, not part of this run&apos;s record.{" "}
        {practice
          ? "This is a practice run, which searched a small made-up set of passages, not the live corpus."
          : "It can differ from what this run searched if passages were published in between."}
        {corpus.narrowed ? " This question also has its own filters, which narrow the collection further." : ""}
      </p>
    </>
  );
}

export function FunnelDrawer({
  runId,
  arm,
  picked,
  corpus,
  total,
  onClose,
}: {
  runId: string;
  arm: CaseArm;
  picked: Picked;
  corpus: CorpusCounts;
  total: number | null;
  onClose: () => void;
}) {
  const [d, setD] = useState<FunnelDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const url = `/api/runs/${encodeURIComponent(runId)}/attempts/${encodeURIComponent(arm.attempt_id)}`;
  const { part, collection } = picked;
  useEffect(() => {
    if (part === "corpus") return;
    const ctrl = new AbortController();
    const q = collection ? `?collection=${encodeURIComponent(collection)}` : "";
    read<FunnelDetail>(`${url}/funnel/${encodeURIComponent(part)}${q}`, ctrl.signal)
      .then(setD)
      .catch((e) => !ctrl.signal.aborted && setError(e instanceof Error ? e.message : String(e)));
    return () => ctrl.abort();
  }, [url, part, collection]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const cut = d?.passages.filter((r) => r.status === "cut") ?? [];
  const kept = d?.passages.filter((r) => r.status !== "cut") ?? [];
  const retrieval = part.startsWith("path:");
  const alone = retrieval ? kept.filter((r) => r.found_by.length === 1).length : 0;
  const added = d?.passages.filter((r) => r.status === "added").length ?? 0;
  const trouble = problemText(arm.funnel.problems, part, collection);
  const list = (rows: FunnelRow[]) => (
    <ul className="fpassages">
      {rows.map((r) => (
        <Passage key={r.passage_id} url={url} r={r} part={part} everywhere={collection === null} />
      ))}
    </ul>
  );
  return (
    <aside className="drawer" role="dialog" aria-label={`${partName(part)}: details`} data-testid="funnel-drawer">
      <button type="button" className="close" onClick={onClose} autoFocus>
        Close <span className="kbd">Esc</span>
      </button>
      <h3>{partName(part)}</h3>
      <p className="meta">
        {collection ? collectionTitle(collection) : "All collections"} · setup {arm.arm_id}
      </p>
      {part === "corpus" && <CorpusFacts picked={picked} corpus={corpus} total={total} practice={arm.source === "fixture"} />}
      {part !== "corpus" && <p>{partHelp(part, arm.funnel.all.parts.map((p) => p.key))}</p>}
      {trouble && <p className="fwarn">{trouble}</p>}
      {error && <p className="error">{error}</p>}
      {part !== "corpus" && !d && !error && <p className="muted">Loading…</p>}
      {d && (
        <>
          <div className="panel" data-testid="funnel-facts">
            <strong>
              {retrieval
                ? `Found ${d.out} passage${d.out === 1 ? "" : "s"}; ${alone} that no other search found`
                : flowText({ ...d, added })}
            </strong>
            {d.reasons.length > 0 && (
              <ul>
                {groupReasons(d.reasons).map((r, i) => (
                  <li key={i}>
                    {r.count} cut: {r.text}
                    {r.stage ? <span className="muted small"> ({stageName(r.stage)})</span> : null}
                  </li>
                ))}
              </ul>
            )}
            {!retrieval && d.cut === 0 && <div className="small muted">Nothing was cut here.</div>}
            {d.cutoffs.map((c) => {
              const text = limitText(c.stage, c.values);
              return text && (
                <div className="small" key={c.stage}>
                  {text}
                </div>
              );
            })}
            {d.calls.map((c) => (
              <div className="small" key={c.stage}>
                {stageName(c.stage)}: {c.calls} call{c.calls === 1 ? "" : "s"}
                {c.longest_ms !== null ? `, longest ${ms(c.longest_ms)}` : ""}
                {c.estimated_usd !== null ? `, about $${c.estimated_usd.toFixed(5)}` : ""}
                {c.models.length ? ` · ${c.models.join(", ")}` : ""}
                <span className="muted"> (whole search)</span>
              </div>
            ))}
            <div className="small">
              Grades that went on: <Hist h={d.out_grades} />
            </div>
          </div>
          {cut.length > 0 && (
            <>
              <h3>Cut here ({cut.length})</h3>
              {list(cut)}
            </>
          )}
          {kept.length > 0 && (
            <>
              <h3>
                {retrieval ? "Found" : part === "shown" ? "Shown" : "Went on"} ({kept.length})
              </h3>
              {list(kept)}
            </>
          )}
          {!cut.length && !kept.length && <p className="muted">No passage of this collection reached this step.</p>}
        </>
      )}
    </aside>
  );
}
