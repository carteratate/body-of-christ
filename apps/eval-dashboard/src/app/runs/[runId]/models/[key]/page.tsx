import Link from "next/link";
import { api } from "@/lib/api";
import { ErrorBox } from "@/components/ErrorBox";
import { Explain } from "@/components/Explain";
import { Grade } from "@/components/Grade";
import { Indicators } from "@/components/Indicators";
import { num } from "@/lib/format";
import { PROBLEM, usdSmall } from "@/lib/models";
import { range, signed } from "@/lib/selection";
import type { ModelsView, MovedCard, StudyMove } from "@/lib/types";

export const dynamic = "force-dynamic";

const BINS = 8;

// How long each answer took, as bars: how many fell in each stretch of time.
function Times({ seconds }: { seconds: number[] }) {
  const top = Math.max(...seconds);
  const step = top / BINS || 1;
  const edge = (i: number) => (i * step).toFixed(step < 1 ? 1 : 0);
  const counts = Array.from({ length: BINS }, (_, i) => seconds.filter((s) => Math.min(BINS - 1, Math.floor(s / step)) === i).length);
  const most = Math.max(...counts);
  return (
    <div className="svgwrap">
      <svg viewBox="0 0 480 150" role="img" aria-label={`How long the ${seconds.length} answers took: ${counts.map((n, i) => `${n} between ${(i * step).toFixed(1)} and ${((i + 1) * step).toFixed(1)} seconds`).join(", ")}`}>
        {counts.map((n, i) => (
          <g key={i}>
            <rect x={10 + i * 58} y={120 - (95 * n) / most} width={52} height={(95 * n) / most} fill="var(--g3)" />
            {n > 0 && (
              <text x={36 + i * 58} y={114 - (95 * n) / most} textAnchor="middle">
                {n}
              </text>
            )}
            <text x={36 + i * 58} y={138} textAnchor="middle">
              {edge(i)}–{edge(i + 1)} s
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

export default async function ModelPage({ params }: { params: Promise<{ runId: string; key: string }> }) {
  const { runId, key: raw } = await params;
  const key = decodeURIComponent(raw);
  let v: ModelsView;
  try {
    v = await api.models(runId);
  } catch (e) {
    return <ErrorBox error={e} />;
  }
  const c = v.models;
  const m = c.models.find((x) => x.key === key);
  if (!m) return <ErrorBox error={new Error(`This run has no model called ${key}.`)} />;
  const base = c.models.find((x) => x.baseline)!;
  const run = encodeURIComponent(v.run.run_id);
  const cmp = c.comparisons.find((x) => x.second === key);
  const text = (id: string) => v.questions.find((q) => q.case_id === id)?.question ?? id;
  const open = (id: string) => `/runs/${run}/selection/${encodeURIComponent(id)}?${new URLSearchParams({ setup: key, against: c.baseline })}`;
  const cards = (xs: MovedCard[], by: string) =>
    xs.length ? (
      <ul className="small">
        {xs.map((x) => (
          <li key={x.passage_id}>
            <Grade g={x.grade} /> {v.references[x.passage_id] ?? x.work} <span className="muted">({by} scored it {x.ai_score.toFixed(2)})</span>
          </li>
        ))}
      </ul>
    ) : (
      <p className="small muted">Nothing.</p>
    );
  const moves = (list: StudyMove[], none: string) =>
    list.length ? (
      list.map((q) => (
        <section key={q.case_id} className="panel" style={{ marginBottom: 12 }}>
          <h3>
            <Link href={open(q.case_id)}>{q.question}</Link> ({signed(q.change.Q)})
          </h3>
          <div className="grid">
            <div>
              <strong className="small">Shown only by this model</strong>
              {cards(q.gained, "this model")}
            </div>
            <div>
              <strong className="small">Shown only by {base.title}</strong>
              {cards(q.lost, base.title)}
            </div>
          </div>
        </section>
      ))
    ) : (
      <p className="empty">{none}</p>
    );
  const fact = (label: string, value: React.ReactNode) => (
    <>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </>
  );
  const tokens = (n: number | null) => (n === null ? "not reported" : Math.round(n).toLocaleString("en-US"));
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <Link href={`/runs/${run}/models`}>{v.run.run_id}, models</Link> / this model
      </p>
      <h1>{m.title}</h1>
      <Indicators ind={v.indicators} />
      {v.run.corpus_publication === "rehearsal" && (
        <p className="empty">Rehearsal: these passages, answers and grades are invented, so the numbers mean nothing.</p>
      )}
      <p className="intro">
        {m.baseline
          ? "This is the model the others are compared with."
          : `Its lists score ${num(m.scores.Q)} out of 100, ${signed(m.change?.mean)} against ${base.title} (likely range ${range(m.change?.interval ?? null)}).`}
        {m.kind === "saved" && ` Its answers were saved by ${m.saved_from}, so no time or cost is given.`}
      </p>

      <h2>How it was asked</h2>
      <dl className="facts" data-testid="settings">
        {fact("Model", m.model)}
        {fact("Answered as", m.answered_as.join(", ") || "not reported")}
        {fact("Provider", m.provider)}
        {fact("Reasoning setting", m.reasoning)}
        {fact("Longest answer allowed", `${m.max_output_tokens.toLocaleString("en-US")} tokens, reasoning included`)}
        {Object.keys(m.params).length > 0 && fact("Other settings", JSON.stringify(m.params))}
        {fact(
          "Price per million tokens",
          m.facts.prices.map((p) => `$${p.input} read, $${p.output} written${p.up_to ? ` (questions up to ${p.up_to.toLocaleString("en-US")} tokens)` : ""}`).join("; "),
        )}
        {fact("Price source", <a href={m.facts.source}>{m.facts.source}</a>)}
        {fact("Tokens read, average", tokens(m.tokens.prompt))}
        {fact("Tokens written, average", `${tokens(m.tokens.output)} (reasoning: ${tokens(m.tokens.reasoning)})`)}
      </dl>
      <div>
      <Explain label="The exact instructions it was given" testid="instructions">
        <p>Every model gets these same words, the same candidates in the same order, and the same required form for its answer.</p>
        <pre className="prompt">{m.request.system}</pre>
      </Explain>
      </div>
      <Explain label="The request as its provider receives it" testid="request">
        <p>For the question &ldquo;{text(m.request.case_id)}&rdquo;. Long texts are replaced by their length.</p>
        <pre className="prompt">{JSON.stringify(m.request.body, null, 2)}</pre>
      </Explain>

      {m.speed.each.length > 0 && (
        <>
          <h2>How long it took</h2>
          <Times seconds={m.speed.each.map((e) => e.seconds)} />
          <p className="small muted">
            {m.speed.n} answers, half of them within {num(m.speed.median)} s. This step only, from sending the request to holding the whole answer.
          </p>
        </>
      )}

      <h2 id="problems">What went wrong</h2>
      {m.reliability.problems.length ? (
        <ul data-testid="problems">
          {m.reliability.problems.map((p) => (
            <li key={`${p.case_id}-${p.draw}-${p.try_no}`}>
              &ldquo;{text(p.case_id)}&rdquo; try {p.try_no}: {PROBLEM[p.kind ?? ""] ?? p.kind}. <span className="small muted">{p.problem}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{m.kind === "saved" ? "Not counted here." : `Nothing: all ${m.reliability.questions} answers were usable at the first try.`}</p>
      )}

      {cmp && (
        <>
          <h2>Where it did better than {base.title}</h2>
          {moves(cmp.best, "On no question by more than half a point.")}
          <h2>Where it did worse</h2>
          {moves(cmp.worst, "On no question by more than half a point.")}
        </>
      )}

      <h2>Every question</h2>
      <div className="scroll">
        <table className="wrap-head" data-testid="questions">
          <thead>
            <tr>
              <th>Question</th>
              <th className="n">Overall score</th>
              {!m.baseline && <th className="n">{base.title}</th>}
              <th className="n">Answer took</th>
              {!m.baseline && <th className="n">Difference</th>}
            </tr>
          </thead>
          <tbody>
            {v.questions.map((q) => {
              const [a, b] = [q.scores[key]?.Q, q.scores[c.baseline]?.Q];
              const t = m.speed.each.find((e) => e.case_id === q.case_id && e.draw === 0);
              return (
                <tr key={q.case_id}>
                  <td className="arm-meaning">
                    <Link href={open(q.case_id)}>{q.question}</Link>
                  </td>
                  <td className="n">{q.profile === "open" ? num(a) : "not averaged"}</td>
                  {!m.baseline && <td className="n">{q.profile === "open" ? num(b) : "—"}</td>}
                  <td className="n">{t ? `${t.seconds.toFixed(1)} s` : "—"}</td>
                  {!m.baseline && <td className="n">{typeof a === "number" && typeof b === "number" && q.profile === "open" ? signed(a - b) : ""}</td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {m.cost.per_answer_usd !== null && (
        <p className="small muted">
          One answer costs {usdSmall(m.cost.per_answer_usd)} on average. Testing it here cost {usdSmall(m.cost.spent_usd)}.
        </p>
      )}
    </>
  );
}
