"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Grade } from "./Grade";
import type { CaseArm, PassageTrace } from "@/lib/types";

// The passages an attempt saw but did not show. Click one (or focus it and press Enter;
// arrow keys move between them, Escape closes) to see the stage that removed it, the
// reason it recorded, and the passage's whole path through the stages.
export function LostPassages({ runId, arm }: { runId: string; arm: CaseArm }) {
  const [open, setOpen] = useState<string | null>(null);
  // Answers are kept with the passage they answer, so the drawer never shows another's trace.
  const [answer, setAnswer] = useState<{ id: string; trace?: PassageTrace; error?: string } | null>(null);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const current = answer?.id === open ? answer : null;
  const trace = current?.trace ?? null;
  const error = current?.error ?? null;

  useEffect(() => {
    if (!open) return;
    const ctrl = new AbortController();
    fetch(
      `/api/runs/${encodeURIComponent(runId)}/attempts/${encodeURIComponent(arm.attempt_id)}/passages/${encodeURIComponent(open)}`,
      { signal: ctrl.signal },
    )
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : r.statusText);
        setAnswer({ id: open, trace: body as PassageTrace });
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setAnswer({ id: open, error: e instanceof Error ? e.message : String(e) });
      });
    return () => ctrl.abort();
  }, [open, runId, arm.attempt_id]);

  const close = useCallback(() => {
    const i = arm.lost.findIndex((l) => l.passage_id === open);
    setOpen(null);
    refs.current[i]?.focus();
  }, [arm.lost, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close]);

  if (!arm.lost.length) return <p className="muted small">Nothing was lost: every candidate was displayed.</p>;
  const selected = arm.lost.find((l) => l.passage_id === open);

  return (
    <div className="lost">
      <ul style={{ listStyle: "none", padding: 0, margin: 0 }} data-testid={`lost-${arm.arm_id}`}>
        {arm.lost.map((l, i) => (
          <li key={l.passage_id}>
            <button
              type="button"
              className="row"
              ref={(el) => {
                refs.current[i] = el;
              }}
              aria-pressed={open === l.passage_id}
              data-testid={`lost-${arm.arm_id}-${i}`}
              onClick={() => setOpen(open === l.passage_id ? null : l.passage_id)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                  e.preventDefault();
                  const j = (i + (e.key === "ArrowDown" ? 1 : arm.lost.length - 1)) % arm.lost.length;
                  refs.current[j]?.focus();
                }
              }}
            >
              <Grade g={l.grade} />
              <span>
                <span className="ref">{l.reference ?? l.document_title}</span>
                <span className="meta">
                  {" "}
                  · {l.author ?? "—"} · {l.collection}
                </span>
                <div className="cutby">
                  cut at <b>{l.cut.stage}</b>
                  {l.cut.decision === "not_selected" ? " (not selected by the model; no reason recorded)" : ""}
                </div>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {open && selected && (
        <aside className="drawer" role="dialog" aria-label="Why this passage was lost" data-testid="loss-drawer">
          <button type="button" className="close" onClick={close} autoFocus>
            Close <span className="kbd">Esc</span>
          </button>
          <h3>
            <Grade g={selected.grade} /> {selected.reference ?? selected.document_title}
          </h3>
          <p className="meta">
            {selected.author ?? "—"} · {selected.document_title} · {selected.collection} · arm {arm.arm_id}
          </p>
          <div className="panel removed" data-testid="loss-stage">
            <div>
              Removed at stage <strong>{selected.cut.stage}</strong> (step {selected.cut.stage_seq}),{" "}
              <strong>{selected.cut.decision.replace("_", " ")}</strong>.
            </div>
            <div>
              Reason:{" "}
              {selected.cut.reason ?? (
                <em>none recorded{selected.cut.decision === "not_selected" ? ": an opaque model omission" : ""}</em>
              )}
            </div>
            <div className="small muted">
              input rank {selected.cut.input_rank ?? "—"} · cutoff {selected.cut.cutoff ?? "—"} · collection{" "}
              {selected.cut.collection ?? "—"}
              {selected.cut.raw_score !== null ? ` · score ${selected.cut.raw_score}` : ""}
              {selected.cut.merged_into ? ` · merged into ${selected.cut.merged_into}` : ""}
            </div>
          </div>
          <h3>Path through the stages</h3>
          {error && <p className="error">{error}</p>}
          {!trace && !error && <p className="muted">Loading…</p>}
          {trace && (
            <table data-testid="loss-trace">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Stage</th>
                  <th>Decision</th>
                  <th className="n">In</th>
                  <th className="n">Out</th>
                  <th className="n">Score</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {trace.events.map((e, i) => (
                  <tr key={i} className={["dropped", "merged", "not_selected"].includes(e.decision) ? "removed" : ""}>
                    <td>{e.stage_seq}</td>
                    <td>
                      {e.stage}
                      {e.path_label ? <span className="muted small"> {e.path_label}</span> : null}
                    </td>
                    <td>{e.decision.replace("_", " ")}</td>
                    <td className="n">{e.input_rank ?? "—"}</td>
                    <td className="n">{e.output_rank ?? "—"}</td>
                    <td className="n">{e.raw_score ?? "—"}</td>
                    <td className="small">{e.reason ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {trace?.passage.text && (
            <details className="text" open>
              <summary>Passage text</summary>
              <p>{trace.passage.text}</p>
            </details>
          )}
        </aside>
      )}
    </div>
  );
}
