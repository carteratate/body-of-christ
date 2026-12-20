import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Explain } from "@/components/Explain";
import { Fig } from "@/components/Fig";
import { Grade } from "@/components/Grade";
import { toQuery } from "@/components/RunNav";
import { ViewShell } from "@/components/ViewShell";
import { CITATION_HELP, questionText, reasonText, stageName, DECISION } from "@/lib/plain";
import type { CitationArmData, CitationsView, Definition } from "@/lib/types";

export const dynamic = "force-dynamic";

type Props = {
  params: Promise<{ runId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const BUDGET_INTRO: Record<string, string> = {
  "same budget":
    "These read no more candidates than production does, so a gain here comes from better candidates, not more of " +
    "them. Setup 1 reads only the cited passages (at most 25), fewer than production's search reads, so it counts " +
    "here too.",
  "bigger pool":
    "These add candidates on top of production's, so they cost more. Judge them on what they add for that cost, " +
    "never against the same-budget list.",
};

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

function tokens(t: Partial<Record<string, number>>): string {
  const parts = Object.entries(t)
    .filter(([, v]) => typeof v === "number")
    .map(
      ([k, v]) =>
        `${Math.round(v as number).toLocaleString()} ${k === "input" ? "read" : k === "output" ? "written" : k}`,
    );
  return parts.length ? `, and per search ${parts.join(" and ")} tokens (word pieces)` : "";
}

function num(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(digits);
}

function ArmsTable({
  arms,
  defs,
  testid,
}: {
  arms: CitationArmData[];
  defs: Record<string, Definition>;
  testid: string;
}) {
  return (
    <div className="scroll">
      <table data-testid={testid} className="wrap-head">
        <thead>
          <tr>
            <th>Setup</th>
            <th className="n">Score against production (points out of 100)</th>
            <th className="n">New strong passages per question</th>
            <th className="n">…of them shown</th>
            <th className="n">Cards that came from citations</th>
            <th className="n">Citations named per question</th>
            <th className="n">Cited passages used per question</th>
            <th className="n">Time against production</th>
            <th className="n">Cost against production</th>
            <th className="n">Searches that finished</th>
          </tr>
        </thead>
        <tbody>
          {arms.map((a) => (
            <tr key={a.arm_id}>
              <td>
                <strong>{a.arm_id}</strong>
                <div className="small muted arm-meaning">{a.meaning}</div>
                {a.ruled_out > 0 && (
                  <div className="small verdict-bad">
                    ruled out on the Overview: {plural(a.ruled_out, "problem")} in what it showed (see Quality)
                  </div>
                )}
                {a.missing_records.length > 0 && (
                  <div className="small verdict-bad">
                    {plural(a.missing_records.length, "search", "searches")} recorded nothing about their citations
                  </div>
                )}
              </td>
              <td className="n">
                <Fig f={a.q_delta} defs={defs} />
              </td>
              <td className="n wrap">
                <Fig f={a.new_strong_per_question} defs={defs} />
                <div className="small muted">
                  production never found {a.new_never_seen}; found but cut {a.new_seen_not_shown}
                </div>
                <div className="small muted">
                  graded 4: <Fig f={a.new_exceptional_per_question} defs={defs} />
                </div>
              </td>
              <td className="n">
                <Fig f={a.new_strong_shown_per_question} defs={defs} />
              </td>
              <td className="n">
                <Fig f={a.shown_from_citations} defs={defs} />
              </td>
              <td className="n wrap">
                <Fig f={a.proposed_per_question} defs={defs} />
                <div className="small muted">
                  named none on <Fig f={a.zero_citation_share} defs={defs} /> of questions
                </div>
              </td>
              <td className="n wrap">
                <Fig f={a.admitted_per_question} defs={defs} />
                <div className="small muted">
                  {a.mode === "alone" ? (
                    "no normal search in this setup"
                  ) : (
                    <>
                      the normal search found <Fig f={a.found_by_retrieval_share} defs={defs} /> of them too
                    </>
                  )}
                </div>
              </td>
              <td className="n wrap">
                <Fig f={a.time_vs_production_ms} defs={defs} />
                <div className="small muted">
                  the AI took <Fig f={a.proposer_ms} defs={defs} />
                  {tokens(a.proposer_tokens_per_search)}
                </div>
              </td>
              <td className="n wrap">
                <Fig f={a.cost_vs_production} defs={defs} />
                <div className="small muted">
                  the AI&apos;s request alone: <Fig f={a.added_cost_per_search} defs={defs} />
                </div>
              </td>
              <td className="n">
                <Fig f={a.worked} defs={defs} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CountTable({
  arms,
  names,
  pick,
  label,
  testid,
}: {
  arms: CitationArmData[];
  names: Record<string, string>;
  pick: (a: CitationArmData) => Partial<Record<string, number>>;
  label: string;
  testid: string;
}) {
  const keys = Object.keys(names).filter((k) => arms.some((a) => pick(a)[k]));
  const extra = [...new Set(arms.flatMap((a) => Object.keys(pick(a))))].filter((k) => !(k in names));
  return (
    <div className="scroll">
      <table data-testid={testid}>
        <thead>
          <tr>
            <th>{label}</th>
            {arms.map((a) => (
              <th className="n" key={a.arm_id}>
                {a.arm_id}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...keys, ...extra].map((k) => (
            <tr key={k}>
              <td>{names[k] ?? k}</td>
              {arms.map((a) => (
                <td className="n" key={a.arm_id}>
                  {pick(a)[k] ?? 0}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function CitationsPage({ params, searchParams }: Props) {
  const { runId } = await params;
  const query = toQuery(await searchParams);
  let v: CitationsView, defs: Record<string, Definition>;
  try {
    [v, defs] = await Promise.all([api.view(runId, "citations", query), api.definitions()]);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const byId = Object.fromEntries(v.arms_data.map((a) => [a.arm_id, a]));
  const refMeaning = v.arms.find((a) => a.arm_id === v.reference_arm)?.meaning ?? "";
  const order = (ids: string[]) =>
    ids.map((id) => byId[id]).sort((a, b) => (b.q_delta.value ?? -Infinity) - (a.q_delta.value ?? -Infinity));
  const caseHref = (c: string) => `/runs/${encodeURIComponent(runId)}/cases/${encodeURIComponent(c)}`;
  return (
    <ViewShell head={v} active="Citations" query={query}>
      <Explain label="What do these words mean?" testid="citation-help">
        <ul>
          {CITATION_HELP.map((h) => (
            <li key={h.term}>
              <strong>{h.term}</strong>: {h.text}
            </li>
          ))}
        </ul>
      </Explain>
      {v.empty ? (
        <p className="empty" data-testid="citations-empty">
          {v.empty}
        </p>
      ) : (
        <>
          <p className="small">
            Citation setups have their own names (such as rrf or seats_sub), each explained under it. &quot;New&quot;
            and &quot;against production&quot; compare with setup <strong>{v.reference_arm}</strong> ({refMeaning}) on
            the same questions. Within each list, setups are ordered by score against production. Wide tables scroll
            sideways.
          </p>
          {Object.entries(v.budget_groups)
            .filter(([, ids]) => ids.length)
            .map(([budget, ids]) => (
              <section key={budget}>
                <h2>{budget === "same budget" ? "Same budget as production" : "Bigger pool than production"}</h2>
                <p className="small muted">{BUDGET_INTRO[budget]}</p>
                <ArmsTable arms={order(ids)} defs={defs} testid={`cite-arms-${budget.replace(" ", "-")}`} />
              </section>
            ))}

          <h2>What became of each citation</h2>
          <p className="small muted">
            Every citation the AI named, by what the lookup found. A citation that was not found is not assumed to be
            made up: a real work we do not hold, or one numbered for another edition, is counted apart. One citation can
            bring several passages (a whole chapter, say), so the next table can count more passages than there were
            citations found.
          </p>
          <CountTable
            arms={v.arms_data}
            names={v.outcome_names}
            pick={(a) => a.outcomes}
            label="Lookup result"
            testid="cite-outcomes"
          />
          <h3>Passages the lookup found, before the search used them</h3>
          <CountTable
            arms={v.arms_data}
            names={v.status_names}
            pick={(a) => a.statuses}
            label="What became of the passage"
            testid="cite-statuses"
          />

          <h2>How far the cited passages got</h2>
          <p className="small muted">
            Each step from where the setup&apos;s cited passages join the search. Reached: passages that arrived at the
            step; kept and cut: what it did with them. Strong: graded 3 or 4. &quot;Named passages added&quot; is where
            cited passages the normal search had not brought join (cited passages it had found go through its steps as
            usual), so a later step can reach more than the one before.
          </p>
          {v.arms_data.map((a) => (
            <details key={a.arm_id} data-testid={`cite-survival-${a.arm_id}`}>
              <summary>
                {a.arm_id} <span className="small muted">({a.admitted} passage(s) used)</span>
              </summary>
              {a.survival.length === 0 ? (
                <p className="small muted">No cited passage went into this setup&apos;s search.</p>
              ) : (
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Step</th>
                        <th className="n">Reached</th>
                        <th className="n">Kept</th>
                        <th className="n">Cut</th>
                        <th className="n">Strong reached</th>
                        <th className="n">Strong kept</th>
                      </tr>
                    </thead>
                    <tbody>
                      {a.survival.map((r) => (
                        <tr key={r.stage}>
                          <td>{stageName(r.stage)}</td>
                          <td className="n">{r.entered}</td>
                          <td className="n">{r.kept ?? 0}</td>
                          <td className="n">{r.cut ?? 0}</td>
                          <td className="n">{r.strong_entered ?? 0}</td>
                          <td className="n">{r.strong_kept ?? 0}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </details>
          ))}

          <h2>If it had fallen back to production</h2>
          <p className="small muted">
            No fallback ran. For each limit: out of every question searched, how many found fewer cited passages than
            that in at least one search (in brackets, of the questions that name their passage outright), and the score
            against production had production answered in those searches instead. The score uses only the questions both
            setups answered, so its count can be smaller.
          </p>
          <div className="scroll">
            <table data-testid="cite-fallback">
              <thead>
                <tr>
                  <th>Setup</th>
                  {v.thresholds.map((t) => (
                    <th className="n" key={t}>
                      Fewer than {t}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    {a.fallback.map((f) => (
                      <td className="n wrap" key={f.threshold}>
                        <span className="small">
                          {f.questions_below} of {f.questions}
                          {f.exact > 0 ? ` (${f.exact_below} of ${f.exact})` : ""}
                        </span>
                        <div>
                          <Fig f={f.q_delta_with_fallback} defs={defs} />
                        </div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3>Questions that name their passage</h3>
          <div className="scroll">
            <table data-testid="cite-exact">
              <thead>
                <tr>
                  <th>Setup</th>
                  <th className="n">Searches</th>
                  <th className="n">A strong cited passage came back</th>
                  <th className="n">…and was shown</th>
                </tr>
              </thead>
              <tbody>
                {v.arms_data.map((a) => (
                  <tr key={a.arm_id}>
                    <td>{a.arm_id}</td>
                    <td className="n">{a.exact_reference.searches}</td>
                    <td className="n">{a.exact_reference.strong_cited}</td>
                    <td className="n">{a.exact_reference.strong_shown}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2>By collection and by kind of question</h2>
          <p className="small muted">
            Where the cited passages came from, and how each kind of question fared. The kinds are the benchmark&apos;s
            own categories, one by one; with few questions each, read them as hints. A dash means no question of that
            kind was answered by both this setup and production.
          </p>
          {v.arms_data.map((a) => (
            <details key={a.arm_id}>
              <summary>{a.arm_id}</summary>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Collection</th>
                      <th className="n">Used</th>
                      <th className="n">Strong</th>
                      <th className="n">New strong</th>
                      <th className="n">Shown</th>
                      <th className="n">Not graded yet</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(a.by_collection).map(([c, r]) => (
                      <tr key={c}>
                        <td>{c}</td>
                        <td className="n">{r.admitted ?? 0}</td>
                        <td className="n">{r.strong ?? 0}</td>
                        <td className="n">{r.new_strong ?? 0}</td>
                        <td className="n">{r.shown ?? 0}</td>
                        <td className="n">{r.ungraded ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Kind of question</th>
                      <th className="n">Questions</th>
                      <th className="n">New strong per question</th>
                      <th className="n">…shown</th>
                      <th className="n">Score against production</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(a.by_category).map(([c, r]) => (
                      <tr key={c}>
                        <td>{c}</td>
                        <td className="n">{r.questions}</td>
                        <td className="n">{num(r.new_strong_per_question)}</td>
                        <td className="n">{num(r.new_shown_per_question)}</td>
                        <td className="n">{num(r.q_delta)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="small muted">
                Strong cited passages came from {plural(a.works_strong, "work")}; new strong ones from{" "}
                {plural(a.works_new, "work")}. Production already showed{" "}
                {plural(a.already_shown_by_production, "cited passage")};{" "}
                {plural(a.duplicates, "passage was", "passages were")} named by two citations.
              </p>
            </details>
          ))}

          <h2>Strong cited passages that were not shown</h2>
          <p className="small muted">
            Passages graded 3 or 4 that the AI named and the search then cut, with the step that cut them. Open a
            question to see every setup&apos;s cards.
          </p>
          {v.arms_data.every((a) => a.lost_strong.length === 0) ? (
            <p className="muted">None: every strong cited passage was shown.</p>
          ) : (
            v.arms_data
              .filter((a) => a.lost_strong.length)
              .map((a) => (
                <details key={a.arm_id} data-testid={`cite-lost-${a.arm_id}`}>
                  <summary>
                    {a.arm_id} <span className="small muted">({a.lost_strong.length})</span>
                  </summary>
                  <ul className="small">
                    {a.lost_strong.map((l) => (
                      <li key={`${l.attempt_id}-${l.passage_id}`}>
                        <Grade g={l.grade} /> {l.reference ?? l.document_title ?? l.passage_id}
                        {" — "}
                        <Link href={caseHref(l.case_id)}>{questionText(v, l.case_id)}</Link>
                        {": "}
                        {l.stage
                          ? `${DECISION[l.decision ?? ""] ?? l.decision} at ${stageName(l.stage)}${
                              l.reason ? ` (${reasonText(l.reason)})` : ""
                            }`
                          : "never reached a later step"}
                        {l.new_vs_production ? " · production did not show it either" : ""}
                      </li>
                    ))}
                  </ul>
                </details>
              ))
          )}
        </>
      )}
    </ViewShell>
  );
}
