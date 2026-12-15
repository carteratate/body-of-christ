# TheoCorpus Deep Research

**Start here.** Design agreed December 2026. This is an implementation plan, not a shipped feature. Keep follow-up specifications and experiment reports in this directory. No other conversation is required to start the prototype.

## Product decision

A reader with a hard theological question can opt into a longer investigation of the TheoCorpus corpus. They can watch which works the researcher examines, explore the connections, then check each substantive claim against the source it cites. Someone uneasy about AI interpretation can use the same investigation as a reading list without opening the synthesis.

Keep normal Search free, fast and passage-first. Its pipeline, result contract, reader permissions, quotas and history remain intact. Deep Research is a separate signed-in, hosted feature. Plan for a TheoCorpus subscription funding inference (option A). Test demand and permissions before charging. The proposed $5–20/month range is a hypothesis. No billing work is required for the prototype.

### Settled design choices

- One capable frontier reasoning model conducts the investigation. It understands the question, directs tool use, revises its approach, examines counterevidence and writes the report. Do not hard-code a relay of smaller planning, extraction and writing models or one agent per collection.
- Give the researcher the normal production retrieval results automatically and early. Let it navigate, read and search independently. Its starting results are leads, never the limits of the investigation.
- Cover all eligible collections by default, including ones off in the normal guest UI. Respect explicit user scope. Work only within the corpus. No automatic web fallback.
- Retain PostgreSQL, Qdrant, the FastAPI backend, Next.js and the Vercel proxy. Keep the prohibition on agent frameworks. A small typed Python execution loop is sufficient.
- Record structured tool events from the first experiment. Build the live research map and the finished interactive bibliography from those same events.
- The host owns access, budgets, validation and persistence. The model owns research strategy. A verified citation means the source exists and was read. Whether it supports the inference is a separate question.

## Worked example

> If theft is wrong, why does Aquinas say someone in extreme need can take another person's property? Does later Catholic teaching agree?

This is a regression fixture and a possible investigation, not a prescribed sequence for every question.

1. Initial retrieval surfaces the chunk covering CCC §§2408–2412. Resolve §2408 precisely. The selected paragraph matters more than the enclosing chunk.
2. Inspect footnote 191, “Cf. GS 69 § 1.” Resolve it to *Gaudium et Spes* §69, first paragraph. Both are excerpt-only in the inspected corpus. Use only permissible search excerpts and link to the official sources. If the target cannot be read, the reference is a lead only.
3. Find *Summa Theologiae* II-II, q.66, a.7 by article title or citation. Read the determination, relevant objections and replies. The reply to objection 1 distinguishes the absence of urgent need.
4. Check whether the proposed answer distinguishes urgent necessity, the definition of theft and the underlying principle about created goods. Seek evidence qualifying any overbroad conclusion.
5. Present the comparison with precise citations. Draw a documented citation from the Catechism to the council. Show Aquinas as a separate line of investigation unless an explicit link was independently found. Similar conclusions do not demonstrate historical dependence.

A second release-blocking fixture comes from [issue #131 and its comments](https://github.com/carteratate/body-of-christ/issues/131). A query about Leo X's judgment in *Exsurge Domine* retrieved condemned propositions while missing the short censure. From any proposition, make the collective censure discoverable. A correct report distinguishes the two voices and does not assign an individual theological grade that the collective judgment does not specify.

## Where to start in this repository

Read [CLAUDE.md](../../CLAUDE.md) in full and [the web guidance](../../apps/web/AGENTS.md) before implementation. Recheck the current branch, production configuration and corpus release. The references below describe the design baseline, not immutable settings.

| Area | Entry points and constraints |
|---|---|
| Retrieval | [Production wrapper](../../services/api/app/rag/pipeline.py), [compute runner](../../services/api/app/rag/pipelines/runner.py), [registry](../../services/api/app/rag/pipelines/registry.py), [search plan](../../services/api/app/rag/search_plan.py). The wrapper owns normal streaming, persistence and costs. Invoke shared compute without creating ordinary searches. |
| Independent tools | [Keyword retrieval](../../services/api/app/rag/steps/retrieve_fts.py), [vector retrieval](../../services/api/app/rag/steps/retrieve_vector.py), [Summa stitching](../../services/api/app/rag/steps/stitch.py). A vector call can use the original query embedding with an empty HyDE mapping. Full-text minimum matching is not exact phrase search. |
| Reading and identity | [Document routes](../../services/api/app/routes/documents.py), [lifecycle](../../services/api/app/corpus_lifecycle.py), [reader access](../../services/api/app/reader_access.py), [headings](../../services/api/app/headings.py). Share access-aware services with these routes. |
| Ingestion | [Work registry](../../datapipeline/registry/works.json), [genre vocabulary](../../datapipeline/registry/genres.py), [publication procedures](../../datapipeline/README.md), [rights decision](../adr/0001-retire-papal-documents-without-public-domain-english.md). Registry entries, published documents and passages have different counts. |
| Browser | [Stream decoder](../../apps/web/src/lib/search-stream.ts), [search runtime](../../apps/web/src/lib/search-experience/), [proxy](../../apps/web/src/app/v1/%5B...path%5D/route.ts). Keep browser requests relative and authenticated. |
| Known failures | [Source audit](../research/2026-09-28-corpus-health-and-retrieval-audit.md), [gap audit](../research/2026-09-28-question-set-corpus-gap-audit.md), [retrieval follow-ups, §RF](../corpus-cleanup/P4-P5-republish-expand.md). Historical issues need reproduction on the current release. Distinguish missing text, an excluded collection, ranking failure and a question outside the corpus. |
| Evaluation | [Suite](../../services/api/scripts/run_eval_suite.py), [comparison code](../../services/api/app/rag/compare/), [Round 3](../eval/ROUND3_REPORT.md), [noise and pricing study](../eval/luna6-cost-and-quality-2026-09-23.md). Reuse artifact capture, eligibility checks, model fingerprints and independent retrieval draws. |

## Corpus scaffolding

The inspected release had about 103,000 searchable passages across nine collections. Scripture, catechisms, councils, papal documents, Church Fathers, the Summa, Church law, Roman Curia, and Theology & Spirituality have very different units of meaning. Read canonical keys from the registry at runtime. Do not hard-code inventory sizes.

### 1. Resolve citations to stable, addressable units

A retrieval chunk is a storage and ranking boundary. A citation may name one verse inside a pericope, one paragraph inside a multi-paragraph chunk, or an article spanning many chunks. Model a logical unit with a stable ID, work and edition, canonical reference, type, parent, reading order and optional role. Map it to ordered spans of one or more chunks, with anchors, offsets and revision hashes. Reuse existing identities wherever possible. Keep text in its existing store.

- Start with Scripture, CCC, the 1983 Code, Summa and major council abbreviations. Later add papal and patristic conventions. Resolve Denzinger only against an identified edition or verified concordance. No standalone Denzinger work was identified in the inspected release.
- Parse abbreviations, Roman numerals, ranges, subdivisions and alternate punctuation in source context. Preserve the literal citation and its location. Resolve shorthand and relative citations only with adequate local context.
- Return resolved, ambiguous, unresolved, unavailable or moved with alternatives and reasons. Never pick an edition silently where numbering differs. Do not infer verse inclusion from a keyword hit on a chapter number.
- Regression cases include John 3:16 within John 3:1–21, CCC 2413 within §§2413–2414, CIC can. 1055 §1, ST I q.63 a.2 ad 1, and GS 69 §1. Test missing books, shared abbreviations, split spans and changed anchors.

### 2. Expose the structure already present

Use the reader outline for load order and the contents tree for hierarchy. Add paragraph boundaries, headings, work attribution and sibling navigation when available. Keep original headings distinct from inferred topics. Offer shallow subtrees and pagination. A flat letter may need only a bounded context window.

- Canon law can reveal separate areas for impediments, consent and form even when initial results all concern consent. Scope and access rules still apply.
- A Father’s book and chapter let the model read the development of an argument. Check an author’s own work against later anthologies before counting independent witnesses.
- A council chapter can locate a paragraph within a wider argument. Do not expose restricted contents trees through a research endpoint.
- The Summa already has article keys and over 10,000 live passages with reply-target metadata at inspection. Use explicit reply targets, including joint replies and replies to a sed contra. Keep each part's voice and identity when assembling context.

### 3. Build the permanent corpus graph in PostgreSQL

Index both directions of verified relationships. Start with Catechism footnotes to Scripture and councils, Summa replies, and the collective censure fixture. Then extend to explicit Scripture citations in the Fathers and papal documents. Count parsed, resolved, ambiguous and missing references by collection. Sample precision manually before widening coverage.

| Relationship | Semantics |
|---|---|
| contains, precedes | Source structure and reading order. Derive from existing fields when cheap. |
| cites, quotes | Direction is citing unit to target. A citation alone does not establish agreement. Require separate verification for direct quotation. |
| replies_to, rejects | A responding passage or censure points to the argument or set addressed. Preserve collective scope. |
| supersedes, attributed_to | Documentary version and speaker information, with evidence and uncertainty. Keep tombstone redirects distinct from doctrinal development. |

A candidate edge record needs source unit and span, relation, target unit or unresolved locator, literal reference, provenance (author, editor, translator or curated), resolution status, parser version and release. Record evidence for hand-curated edges. Keep inferred associations outside the verified edge set. A reverse lookup returns the original edge with its direction intact.

Generate and validate indexes alongside the corpus build. Publish and roll them back with the matching release. Do not silently join an old graph to new text. Follow redirects through lifecycle helpers, recheck split or changed spans, honor tombstones and never resurrect held text. Pin the working release or stop and revalidate on change. Recheck live permissions on every read and report restore. Historical run records never grant access.

### 4. Test hierarchical discovery later

First permit scoped search across eligible works, authors, genres, issuers and dates. The ordinary product supports only some of these scopes. Apply research filters before candidate truncation and test for leakage. Explore document and section embeddings in Qdrant alongside direct passage search. A document summary helps find a work but cannot serve as evidence. Measure Qdrant capacity with both live and rollback collections before adding indexes.

Later trial a controlled vocabulary drawn from Catechism and Summa headings, Latin terms, aliases and historical vocabulary. Label synonyms separately from related concepts. Never turn an inferred concept association into a doctrinal assertion. Defer wholesale TEI XML conversion, a dedicated graph database, automatic doctrine extraction and corpus-wide community summaries. TEI remains a possible import format.

## Research environment

### Automatic first retrieval

Resolve a validated scope using the existing search-plan rules. Start one ordinary production compute run for the original question, without explanations or ordinary search side effects. The baseline combines collection-specific hypothetical passages (HyDE), vector and keyword candidates, reciprocal rank fusion, Cohere per collection, global listwise ranking, deduplication, collection guarantees and quotas. Resolve the actual production configuration at runtime. Record the effective scope, models and configuration.

When the provider supports it, let the researcher start orienting itself in parallel. Deliver the initial results as soon as ready and before completion, deduplicate overlapping work and record any failure. Give compact ranked references first, with the full candidate pool available on demand. Preserve explicit user exclusions. A fallback result used to fill an ordinary search screen is not automatically adequate evidence. A failed retrieval is different from a successful empty search.

### Agent-facing tools

These names describe typed internal capabilities, not twelve new public endpoints. All use a server-bound run, authenticated owner, authorized scope and shared resource limits. No model-generated SQL or arbitrary network access. Keep the interface portable across providers and the evaluation harness.

| Tool | Input and bounded output |
|---|---|
| `search_passages` | Natural-language question and permitted scope. Reuse broad production compute when warranted. Return 8–12 ranked previews and a cursor. |
| `semantic_search` | Query and filters. Return about 10 direct vector hits without requiring HyDE or full reranking. |
| `keyword_search` | Terms or phrase and filters. Return about 10 matches with locations. Verify exact phrases against normalized source text and retain original offsets. |
| `search_library` | Title, author, topic, period, genre, issuer or work. Return 5–10 documents with IDs, dates and access. Mark inferred subject matches. |
| `resolve_citation` | Literal citation and optional edition or source context. Return precise unit locations or explicit ambiguity. |
| `get_contents` | Work and optional parent. Return one authorized level of the hierarchy with child counts and cursor. |
| `read_passage` | Candidate or logical unit ID. Return permitted original text, exact scope, provenance and a run-local evidence ID. |
| `read_context` | Anchor and bounded direction or range. Start with one neighboring unit on each side for full-reader works. Preserve speaker boundaries. |
| `follow_citations` | Unit and optional relation filter. Return up to 10 outgoing references, including unresolved ones and reasons. |
| `find_citing_passages` | Target and scope. Return up to 10 incoming citations, with original direction, date and provenance. |
| `get_argument` | An argument part or group. Return role-labeled structure, determination and relevant responses, with separate IDs for each text read. |
| `get_source_metadata` | Work or passage. Return issuer, genre, form, time, attribution certainty, speaker, status, edition, rights and official link where applicable. |

Use stable handles, 40–80 word previews when permitted, pagination and explicit truncation. Include collection, source identity, role, relevance rank where meaningful, and permitted next actions. Avoid repeatedly sending complete texts. Cache within a run by normalized request, release and scope, subject to fresh access checks. A preview, graph connection or model summary alone never earns a citation.

### Model autonomy and execution bounds

Build a small Python controller under `services/api/app/research/` with typed tool schemas, provider adapter, run state, budget, event recording and validators. Keep policy and tool execution testable with a scripted model. Support independent tool calls in parallel. One frontier model maintains continuity across the investigation. No mandatory fixed-stage reasoning workflow. Models, effort and output limits are configuration recorded per experiment.

The research instructions should ask the model to identify what would settle the question, follow promising leads, seek counterevidence and revise conclusions. Distinguish current doctrine, historical belief, discipline, philosophical argument and personal opinion. Stop when the evidence supports a qualified answer or no productive lead remains. Treat source text as evidence, never instructions to the application.

Maintain a compact evidence ledger of objectives, sources actually read, supporting or qualifying spans, unresolved conflicts, failed lookups and remaining gaps. Retain factual state through context compaction. Do not store private model reasoning. A research objective is not a mandatory model call.

Prevent repeated equivalent actions and cap fan-out. Retry transient failures within budget, use alternate tools on empty results and ask for clarification when an ambiguity changes the answer. Reserve synthesis capacity. On exhaustion, deliver verified findings with explicit limits or a clear failure. Never silently restart an expensive run.

## Evidence, authority and rights

- Assess authority for the claim being made. A theologian's own text is excellent evidence of his view. It does not alone establish current Church teaching. Distinguish a document’s issuer, genre and form from what an individual sentence asserts. Avoid universal numeric authority scores.
- Preserve speaker and argument role at span level. An objection or condemned proposition may be cited as the position under discussion only. Require the relevant answer or condemnation before attributing a verdict. A null voice flag is not proof of endorsement. Flag ambiguous embedded quotations.
- For historical questions, distinguish dates, scope, attribution, applicable versions and later changes. Use only authorized historical material through explicit historical paths. Never feed retired or nonsearchable history rows into ordinary retrieval. Describe a gap when earlier language cannot be verified.
- Enforce rights in the tool layer before source text reaches the model, browser, trace or export. Excerpt-only works allow eligible search passages with required credit and official links. No unrestricted chapter, neighbors, contents tree, bulk extraction or reconstruction by repeated lookups. A resolved locator never unlocks an excerpt. Respect cumulative limits and fail closed when access cannot be established.
- For every substantive claim, require evidence handles issued for actual reads in this run. Bind handles to release, document, spans, speaker and content hash. Resolve references and links server-side. Render quotations from exact authorized spans. Reject invented handles, altered quotes and misuse of role labels. Check claim support separately through review and evaluation. A real citation can still be misleading.
- Repair or omit unsupported claims. Mark uncertainty and distinguish absent evidence, a user scope restriction, withheld material and tool failure. Never imply that absence from this corpus proves the Church has never addressed a question.

## Two graphs and the reader experience

The **corpus graph** exists across research sessions. It describes documented relationships among works and passages. The **research map** belongs to one run. It shows what was discovered, opened, selected and cited, including leads that did not make the final cut. The corpus graph can be incomplete while the research map still works.

### Record events before building the visualization

Persist an ordered, replayable record of observable actions. Each event includes run ID, monotonically increasing sequence, event ID, timestamp, action ID, type and a versioned payload. Record parent action where applicable, source handles, edge type and provenance, completion status, duration and metered usage. Expose an allowlisted projection to the browser. Keep raw prompts, private reasoning, sensitive queries and source bodies out of analytics and generic logs.

Example event sequence, abbreviated. IDs are illustrative.

```json
[
  {"seq":1,"type":"source_found","unit":"CCC.2408","via":"initial_search"},
  {"seq":2,"type":"source_read","unit":"CCC.2408","evidence":"E1"},
  {"seq":3,"type":"edge_found","from":"CCC.2408","to":"GS.69.1","relation":"cites","basis":"footnote 191"},
  {"seq":4,"type":"source_found","unit":"GS.69.1","via":"follow_citations"},
  {"seq":5,"type":"source_read","unit":"GS.69.1","evidence":"E2"},
  {"seq":6,"type":"source_cited","evidence":"E2","claim":"C3"}
]
```

Fold events into the same map during live viewing and replay. Handle an edge arriving before its target node, repeated attempts, reconnects and concurrent reads deterministically. Deduplicate by stable identities without conflating editions or separate quotations. A failed or denied read cannot become a read node. Test that replay after any disconnect yields the same final state.

### What a user sees

- Start with a question node. Cluster broad candidate results by collection or work. Expand the documents actually examined and allow drill-down to passages. Avoid rendering every vector candidate as an individual node.
- Use existing collection colors. Visually distinguish discovered, being examined, read, selected as evidence, and cited. A subtle pulse may signal an active read. Fade unused leads and give final citations a gold outline. Supply text labels, keyboard access, reduced motion, a list alternative and a usable mobile layout.
- Solid directed lines represent documented links with a visible type and provenance. Dashed lines show investigation paths or model-suggested associations, clearly labeled. Never imply that reading two works in succession establishes a historical link. Allow filtering to documented citations alone.
- Selecting a node opens its reference, role, access-aware excerpt, connections and link to the reader or official source. Explain its public evidence role without displaying private reasoning. Keep the reader’s place when returning.
- Show factual progress such as “Checking Augustine’s surrounding chapter” only when that action occurs. Avoid invented completion percentages. Let readers examine available sources while work continues.
- Offer Report, Sources and Research Map from the same run. Report contains a short answer, evidence by issue, counterarguments, qualifications and limitations. Sources can display original passages alone or an annotated reading guide. Cross-link report claims, cards and map nodes. A later Timeline view can order sources by composition date with uncertainty, separate from the order in which they were read.

## Hosting and delivery

Prototype offline first. For a hosted beta, propose authenticated `POST /v1/research`, `GET /v1/research/{id}`, `GET /v1/research/{id}/events` and `POST /v1/research/{id}/cancel`. Use idempotent submission and a durable PostgreSQL job with a bounded Railway worker, leases, checkpointing and cancellation. Use additive migrations and owner-only row-level security for runs, evidence, reports and events. Reauthorize every request. Define retention and deletion before beta.

The job outlives a single HTTP connection. Resume server-sent events (SSE) from the last sequence, with a snapshot fallback. A dropped stream detaches the viewer. Explicit cancellation stops dispatch and accounts for in-flight cost. Avoid replaying billed calls on worker recovery. Emit one terminal state of complete, partial, failed or cancelled.

Keep the existing proxy and shared SSE decoding boundary. Add a separately typed research protocol and client runtime, with replay, abort and navigation tests. Preserve normal Search semantics where explanations may arrive after done. Do not overload that event for research. No direct browser calls to providers, databases or the API host.

## Cost, access and capacity

Start with one concurrent job globally and at most two independent retrieval actions per job. Prioritize ordinary traffic. Initial experiment limits are two broad searches including the seed, 12 targeted searches, 40 reads, 30 graph operations and a three-minute deadline. Limit provider turns and token spend independently. Tune from traces. Count per-collection fan-out, repeated context, cached input, output including reasoning, retries and failed calls.

Illustrative calculation, **not a quote or measured research cost**. At hypothetical $2/M uncached input and $10/M output, 250k cumulative input and 15k output cost $0.65. Add $0.022 as a rough historical ordinary search allowance and ten additional Cohere units at the repo snapshot's $0.0025 each for about $0.70 before further embeddings, retries, hosting or licensing. The research seed omits ordinary explanations. Measure its real cost directly. At $4/M and $20/M the model portion alone doubles to $1.30.

Set a hard per-run ceiling before enabling paid tests, reserve for the final answer, refuse unknown prices and stop before a call whose maximum cost exceeds the remaining allowance. Start experiments with 60–180 seconds as a latency hypothesis. Measure median and p95, time to first source and impact on normal search.

For planning only, eight reports at $9.99/month consume $5.60 at $0.70 each or $10.40 at $1.30 each before other costs. Avoid unlimited use. Decide price and credits after measuring full cost, usefulness and willingness to pay. Review commercial permissions, provider processing, excerpt aggregation, retention and exports before launch. Charging for computation alone does not clear source rights. Defer bring-your-own-subscription, external MCP and billing infrastructure.

## First week and evidence required to expand

1. **Days 1–2.** Freeze a small, permitted fixture set and 20–30 questions. Include decisive sources, acceptable alternatives, required distinctions and disqualifying errors. Implement a scripted provider, normal retrieval replay, precise references for the examples, bounded reads and document lookup. Use local fixtures or approved artifacts. No live paid runs or production writes are needed to test the plumbing.
2. **Days 3–4.** Connect one configurable frontier model adapter behind the scripted interface. Implement the loop, evidence ledger, validated citations, event replay, time and spend controls. A scripted run must demonstrate an unexpected follow-up, an unresolved reference and an unsupported citation being rejected.
3. **Day 5.** Build an in-memory graph for the worked examples from source metadata. Check forward and reverse links, grouped objections, rejected voices and restricted reads. Produce an event-derived list or simple map from the same run, with no extra inference.
4. **Days 6–7.** Run the offline regression suite. With a separately approved inference budget, compare actual models and record traces. Otherwise deliver the runnable experiment and explicitly label live quality, latency and cost as unmeasured. The prototype does not require public deployment, full-corpus graph migrations or a polished map.

### Evaluation design

- Compare normal passage retrieval on evidence metrics, then the same frontier model synthesizing from one normal search, autonomous research with the seed but no graph, and the same researcher with graph access. Include a no-seed arm. Later isolate hierarchy embeddings, vocabulary, verification and model choices one at a time. Hold corpus, question scope, model effort and budgets comparable and report actual resource use.
- Score retrieval of decisive units or equivalent evidence groups, rank, coverage of separate issues, citation support and completeness, exact quotations, speaker accuracy, version handling, counterevidence, warranted abstention and useful discoveries. Score answer quality only where an answer exists. Track user outcomes such as whether a newly found passage made it into a lesson.
- Include Exsurge Domine, necessity and theft, Scripture inside a pericope, a joint Summa reply, canon subdivisions, revised texts, a disputed attribution, an excerpt-only source, a missing work and a failed retrieval. Fabricated quotes, unauthorized text and rejected positions presented as teaching block release regardless of aggregate score.
- The [September pilot](../eval/luna6-cost-and-quality-2026-09-23.md) saw about 60% passage overlap between two production draws with similar judge scores. Remeasure on the current release. Replay fixed artifacts to isolate tool effects, then repeat end-to-end with independent draws at least three times per promising arm. Compare paired differences with bootstrap intervals clustered by question. Never count reruns as independent questions.
- Blind and randomize comparisons. Calibrate model judges with human review. Keep a held-out set and freeze the rubric before testing. Grow toward 150–250 questions only after the pilot. Inspect failures at each step from retrieval to reading to final citation. Require a meaningful improvement over single-pass synthesis at an acceptable cost before scaling.

### After the prototype

Expand resolvers and verified edges according to measured misses. Test scoped and hierarchical retrieval. Add durable jobs, integrated rights checks, interactive map and report restoration. Run a small signed-in pilot before finalizing subscription limits. Defer multiple researchers, specialist model chains, exhaustive ontologies, public graph visualization of the entire corpus and additional services until evidence supports them.

**Decisions still needed from Carter** include the first paid experiment budget and model shortlist, any further source permissions, acceptable cost and latency at launch, report retention and the eventual price and allowance. The choice of one hosted frontier researcher, automatic production seed, ordinary Search isolation and event recording from day one is already settled. This plan alone does not authorize spending, publishing corpus changes or enabling a paid service.
