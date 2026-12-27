// What every screen says in plain words (Carter, 20 Dec: "I have no idea what this is").
// The figure labels and one-line meanings come from the read API's definitions
// (services/api/theoeval/plain.py); this file holds the dashboard's own prose: what each view
// is for, the setup switches, the grades and the scoring controls.
import type { Tab } from "@/components/RunNav";
import { type ComponentKey, DEFAULT_WEIGHTS } from "./format";

// The tab names as shown. The route names stay as they are.
export const TAB_LABEL: Record<Tab, string> = {
  Overview: "Overview",
  Quality: "Quality",
  Trace: "Search steps",
  Latency: "Speed",
  Cost: "Cost",
  Reliability: "Reliability",
  Citations: "Citations",
  Selection: "Final selection",
  Models: "Models",
  Thresholds: "Thresholds",
};

// Each view opens with the question it answers and how to read it.
export const VIEW_INTRO: Record<Tab, { question: string; read: string }> = {
  Overview: {
    question: "Which way of running the search gives the best results for its time and cost?",
    read:
      "Each row is one setup: one combination of search features. The table ranks them by overall score " +
      "(out of 100) when they can be compared and shows how long and how much each search took. Tap any number to see how it was worked out.",
  },
  Quality: {
    question: "How good are each setup's results, and is the difference from the comparison setup real?",
    read:
      "The overall score splits into five parts (ranking, useful passages, precision, variety, usefulness as a " +
      "whole). The Average gap says how far each setup is from the comparison setup, and the Likely range how " +
      "sure that is: when the range crosses 0, or comes within half a point of it, the difference may be chance.",
  },
  Trace: {
    question: "At which step of the search are good passages found, kept or lost?",
    read:
      "A search runs in steps: several ways of finding passages, then steps that merge, reorder and cut the list " +
      "down to the cards shown. Each row is one step, averaged over the questions. Open a step to see every " +
      "passage it handled.",
  },
  Latency: {
    question: "How long does each setup make the reader wait?",
    read:
      "Typical time is the middle search (half were faster); slow-case time is what 1 search in 20 exceeds. " +
      "Pick a search to see which steps it waited on.",
  },
  Cost: {
    question: "What would each setup cost to run, and what was actually spent?",
    read:
      "Estimates multiply what each call used by the run's fixed prices. Money spent counts only calls that were " +
      "paid for; fake calls and subscription judging are $0.",
  },
  Reliability: {
    question: "Does each setup finish, and how steady are its results?",
    read:
      "Worked first time and worked in the end show failures and retries. The grading section shows how much of " +
      "the judge's work is done. Steadiness compares each setup's cards with the comparison setup's, question by " +
      "question.",
  },
  Citations: {
    question: "When an AI names the passages it thinks answer the question, what does that add to the search?",
    read:
      'Each citation setup lets an AI name passages (such as "Summa I, q. 2, a. 3"), looks them up, and uses ' +
      "them in the search in its own way. The tables count what the AI named, what was found, which strong " +
      "passages production did not show, how far they got, and what it cost. Setups that keep production's " +
      "number of candidates and setups that add more are listed apart and never ranked together.",
  },
  Selection: {
    question: "When the search already has good passages in hand, does its last step show the reader the right ones?",
    read:
      "Every setup here gets exactly the same candidates for a question, and the same number of places to fill. " +
      "Only the last step differs: how the candidates are ranked, and which rules then pick from the ranking. So " +
      "any difference comes from that step alone.",
  },
  Thresholds: {
    question: "How high should a passage have to score before a reader sees it?",
    read:
      "Each model gives every candidate passage a score from 0 to 1. The threshold is the score a passage needs to be shown. " +
      "Here the models' saved answers are replayed at every threshold; the scores and the site's other rules stay as they were.",
  },
  Models: {
    question: "Which AI model should do the last ranking step, given what each one costs and how long it takes?",
    read:
      "Every model got the same questions, the same candidate passages in the same order and the same instructions. " +
      "Production's own rules then picked the cards. So a difference comes from the model and its reasoning setting alone.",
  },
};

// The words the citation view needs (#728).
export const CITATION_HELP: { term: string; text: string }[] = [
  {
    term: "New strong passage",
    text:
      "A cited passage graded 3 or 4 that production did not show for the same question. Either production never " +
      "found it, or it found it and a later step cut it.",
  },
  {
    term: "Setups 1, 2a, 2b and 2c",
    text:
      "1: the cited passages are the only candidates. 2a: they join the merge of the normal search's lists. 2b: " +
      "they go straight into Cohere's reorder. 2c: they get places kept for them in the AI final pick, even when " +
      "Cohere would have cut them.",
  },
  {
    term: "Same budget and bigger pool",
    text:
      "A same-budget setup reads no more candidates than production, so any gain comes from better candidates. " +
      "A bigger-pool setup adds candidates on top, so it costs more, and is judged on what it adds for that cost.",
  },
  {
    term: "Help given to the AI",
    text:
      "From its own memory only, with a list of the works we hold, or with that list plus the contents of " +
      "structured works.",
  },
  {
    term: "Fallback",
    text:
      "Nothing is run again for a fallback. The fallback table works out afterwards what would have happened if the search had used " +
      "production instead whenever fewer than 1, 3, 5 or 8 cited passages were found. Questions that name their " +
      'passage outright (such as "What does John 3:16 say?") are counted apart.',
  },
];

// The three switches a setup turns on or off (services/api/theoeval/plain.py SWITCHES).
export const SWITCH_HELP: [string, string][] = [
  [
    "sample-answer search",
    "(HyDE) an AI writes a short sample answer, and the search also looks for passages like it.",
  ],
  ["Cohere reorder", "Cohere's reranker reorders the passages found before the final choice."],
  ["AI final pick", "(listwise) an AI model reads the shortlist and picks the cards to show, in order."],
];

export const SETUP_HELP =
  "A setup is one way of running the search. Its name, like a101, lists its three switches in order, 1 for on " +
  "and 0 for off: a101 has the sample-answer search on, the Cohere reorder off and the AI final pick on. " +
  '"control" (called production on the Citations page) is today\'s production search, kept unchanged as a ' +
  "yardstick. In the Fastlane check run the names start with f instead (f101). Citation setups " +
  "have their own names instead, explained under each.";

export const GRADE_HELP =
  "A judge grades each passage for the question, from 4 down to 0: 4 exceptional (decisive or central), " +
  "3 strong (direct, worthwhile progress), 2 supporting (useful background), 1 tangential, 0 irrelevant. " +
  '"Strong" means 3 or 4; "?" means not graded yet.';

// The five parts of the overall score, by their letter in the URL (?R=0.3 ...). Same wording
// as services/api/theoeval/plain.py; a test keeps the names equal.
export const PART: Record<ComponentKey, { name: string; help: string }> = {
  R: { name: "Ranking", help: "are the best passages near the top?" },
  Y: { name: "Useful passages", help: "how much strong material it shows; each adds less than the one before." },
  P: { name: "Precision", help: "how much of what it shows is worth reading; weak or repeated cards pull it down." },
  C: {
    name: "Variety",
    help: "do the passages add different things rather than repeat each other (the judge's grade of the set).",
  },
  H: {
    name: "Usefulness as a whole",
    help: "the judge's grade of the whole set as a starting point for the question.",
  },
};

// How each part is worked out, and what giving it more weight favours.
export const PART_MATH: Record<ComponentKey, { formula: string; rewards: string }> = {
  R: {
    formula: "100 × nDCG@10: grades of the first ten cards, earlier places counting more, against the best possible order.",
    rewards: "putting exceptional passages first. Cards after the tenth earn nothing here.",
  },
  Y: {
    formula: "100 × (1 − e^(−V/4)), where V adds 1 for an exceptional card, 0.6 for a strong one, 0.2 for a supporting one.",
    rewards: "showing more good passages, though each adds less than the last. Long lists nearly all score high.",
  },
  P: {
    formula: "100 × the average of 1 for a strong or exceptional card, 0.5 for a supporting one, 0 for a weaker one.",
    rewards: "leaving out weak cards. A strong and an exceptional card count the same.",
  },
  C: {
    formula: "25 × the judge's grade, 0 to 4, for how well the cards add to each other.",
    rewards: "lists whose cards say different things. Most lists get a 3, so this part separates few.",
  },
  H: {
    formula: "25 × the judge's grade, 0 to 4, for the whole list as a starting point.",
    rewards: "lists the judge found good overall, gaps included. Most lists get a 3 here too.",
  },
};

export const PRESETS: Record<string, { label: string; weights: Record<ComponentKey, number> }> = {
  original: { label: "Original", weights: DEFAULT_WEIGHTS },
  balanced: { label: "Balanced", weights: { R: 0.25, Y: 0.2, P: 0.15, C: 0.2, H: 0.2 } },
  reader: { label: "Reader-focused", weights: { R: 0.2, Y: 0.15, P: 0.15, C: 0.25, H: 0.25 } },
};

// The scoring controls (ProfileBar).
export const WEIGHTS_HELP =
  "The overall score adds five parts, each out of 100, by these weights. Change a weight to see how the ranking " +
  "would change if you cared more about that part. Nothing is saved: the change lives in this page's address " +
  "only, and Reset puts the standard weights back.";

export const PRECISION_VARIANT_HELP =
  'How precision counts the cards: "every card the same" (standard) or "top cards count more".';

export const COMPARE_WITH_HELP =
  "The setup every other one is measured against in the Quality tab's Average gap and Likely range columns. " +
  "Standard: the last setup in the run's list, which is not always the one with production's switches (each " +
  "setup's description says which one is).";

export const SAME_QUESTIONS_HELP =
  "Setups are compared only on questions every setup answered and that could be scored, so a setup is never " +
  "helped or hurt by a question another one skipped.";

export const EXPLORING_NOTE =
  "You changed the weights: these rankings are a what-if, not the run's official result. Nothing is saved; " +
  "Reset puts the standard weights back.";

export const STANDARD_NOTE = "Standard weights: this is the run's official result.";

// The search's steps, as the trace names them (app/rag/pipelines/runner.py and rag/steps/).
export const STAGE: Record<string, { name: string; help: string }> = {
  "retrieve:query": {
    name: "Meaning search",
    help: "finds passages whose meaning is close to the question (vector search).",
  },
  "retrieve:fts": { name: "Word search", help: "finds passages that contain the question's words (keyword search)." },
  "retrieve:hyde": {
    name: "Sample-answer search",
    help: "an AI writes a short sample answer, and this finds passages like it (HyDE).",
  },
  eligibility: { name: "Unpublished passages removed", help: "drops passages that are not in the searchable corpus." },
  fuse: { name: "Lists merged", help: "combines the search lists into one ranking (reciprocal rank fusion)." },
  collection_trim: {
    name: "Shortlist for Cohere",
    help: "per collection, only the top passages are sent to Cohere, to keep its cost down.",
  },
  cohere: { name: "Cohere reorder", help: "Cohere's reranker scores the shortlist and reorders it." },
  seat_trim: {
    name: "Top few per collection, for the AI pick",
    help: 'keeps the best few passages of each collection after reordering, for the AI final pick to read (a setup without the AI pick uses "Limit per collection" instead).',
  },
  listwise: { name: "AI final pick", help: "an AI model reads the shortlist and picks the cards to show, in order." },
  citations: {
    name: "AI-named passages",
    help: "an AI names the passages it thinks answer the question, and a lookup finds them in the corpus.",
  },
  citation_inject: {
    name: "Named passages added",
    help: "the passages the AI named join the search here (the step depends on the setup).",
  },
  dedup: {
    name: "Duplicates removed",
    help: "drops a passage that nearly repeats a neighbouring passage of the same document.",
  },
  source_cap: { name: "Limit per source", help: "keeps at most a few passages from one chapter or work." },
  collection_guarantee: {
    name: "One per collection",
    help: "adds the best passage of a chosen collection that would otherwise show none.",
  },
  quota_cap: { name: "Limit per collection", help: "keeps at most the chosen number of cards per collection." },
  display_budget: {
    name: "Places filled",
    help: "in the final-selection study, every setup shows as many cards as production did for the question.",
  },
  display: { name: "Cards shown", help: "what the reader saw, in order." },
  // Spans that serve several steps, as the cost and speed views name them.
  embed: { name: "Turning text into vectors", help: "the question is turned into numbers for meaning search." },
  hyde: { name: "Writing the sample answer", help: "an AI writes the sample answer used by sample-answer search." },
  judge: { name: "Grading", help: "the judge grading passages and sets." },
};

export function stageName(stage: string): string {
  return STAGE[stage]?.name ?? stage;
}

// Why a step dropped a passage, for the reason codes the runner records.
export const REASON: Record<string, string> = {
  below_include_floor: "the AI did not choose it",
  below_score_floor: "its score was below the minimum",
  below_keep_floor: "its score was below the minimum",
  beyond_seats: "past the top few of its collection",
  global_cap: "past the overall limit",
  quota_cap: "past the limit per collection",
  cohere_max_pool: "not in Cohere's shortlist",
  cohere_unit_budget: "not in Cohere's shortlist", // runs before Rerank 5
  not_in_corpus: "not in the published corpus",
  not_searchable: "hidden from search",
  not_guaranteed: "not needed to fill a collection",
  citation_substituted: "replaced by a passage the AI named",
  display_budget: "ranked below the last place",
  fusion_cutoff: "cut when the lists were merged",
};

export function reasonText(reason: string | null): string | null {
  return reason === null ? null : (REASON[reason] ?? reason);
}

// What a step did with a passage (StageEvent.decision).
export const DECISION: Record<string, string> = {
  kept: "kept",
  added: "added",
  dropped: "dropped",
  merged: "folded into a near-duplicate",
  not_selected: "not chosen",
  attached: "shown with another card",
};

// The decisions that take a passage out of the list.
export const CUT_DECISIONS = ["dropped", "merged", "not_selected"];

// How a search ended (Attempt.completion).
export const COMPLETION: Record<string, string> = {
  running: "still running",
  completed: "finished",
  degraded: "finished with a fallback",
  failed: "failed",
  abandoned: "given up",
};

// A retrieval list's label (StageEvent.path_label: query, fts, hyde, hyde_1 ...).
export function pathName(label: string): string {
  const m = /^hyde_(\d+)$/.exec(label);
  if (m) return `Sample-answer search ${Number(m[1]) + 1}`;
  return { query: "Meaning search", fts: "Word search", hyde: "Sample-answer search" }[label] ?? label;
}

// A provider as the cost view names it; a fake one says so.
export function providerName(p: string): string {
  const fake = p.startsWith("fake-");
  const base = fake ? p.slice(5) : p;
  const name =
    {
      fts: "Word search",
      qdrant: "Vector database",
      embed: "Turning text into vectors",
      hyde: "Writing the sample answer",
      listwise: "AI final pick",
      cohere: "Cohere",
    }[base] ?? base;
  return fake ? `${name} (simulated)` : name;
}

// A recorded reason with the runner's words for its steps replaced by the dashboard's.
// Only whole phrases the runner and samples are known to write; anything else is shown as
// recorded, never half-rewritten.
const REASON_PHRASES: [string, string][] = [
  ["listwise timed out", "the AI final pick timed out"],
  ["one HyDE draw failed", "one sample-answer search failed"],
  ["judge: misleading attribution", "the judge says a card names the wrong author or speaker"],
];

export function plainReason(r: string): string {
  return REASON_PHRASES.reduce((s, [from, to]) => s.split(from).join(to), r);
}

// The kinds of problem that rule a setup out (theoeval/metrics.py Block.kind).
export const BLOCK_KIND: Record<string, string> = {
  attribution: "wrong author or speaker",
  citation: "asked-for passage not shown",
  access: "showed a passage that should be hidden",
  rights: "showed a passage not cleared to show",
  scope: "outside the chosen collections",
  voice: "wrong voice (who is speaking)",
};

// Why a search fell back (Attempt.degradations).
export const DEGRADATION: Record<string, string> = {
  hyde_partial: "part of the sample-answer search failed",
  rrf_fallback: "Cohere did not answer, so the merged list was used as it was",
  listwise_fallback: "the AI final pick did not answer, so the earlier order was used",
};

export function degradationText(d: string): string {
  return DEGRADATION[d] ?? d.replace(/_/g, " ");
}

// The scorer's reasons for leaving something out, reworded (theoeval/scoring_run.py, views.py).
export function plainExclusion(x: string): string {
  return x
    .replace(
      /exact_lookup case: not scored by Q \(it has its own profile\)/,
      "a known-answer question: scored separately, not in the overall score",
    )
    .replace(
      /gap case: not scored by Q \(it has its own profile\)/,
      "a no-answer question: scored separately, not in the overall score",
    )
    .replace(
      /no set judgment: C, H and Q undefined/g,
      "the set of cards was not graded as a whole, so there is no overall score",
    )
    .replace(/no set judgment/g, "the set of cards was not graded as a whole")
    .replace(
      /displayed passage\(s\) not in pool ([^:]+):.*$/,
      "card(s) shown are not in the saved grade list $1, which needs a new version",
    )
    .replace(/displayed card\(s\) unjudged/g, "card(s) shown were not graded")
    .replace(
      /^attempt (\w+)/,
      (_, c: string) =>
        `a search that ${{ running: "was still running", completed: "finished", degraded: "finished with a fallback", failed: "failed", abandoned: "was given up" }[c] ?? c} is left out`,
    )
    .replace(/not quality-eligible/g, "not counted for quality");
}

// A judge-consistency test's name (theoeval/calibration conditions).
export function conditionName(k: string): string {
  const m = /^b(\d+)$/.exec(k);
  if (m) return `batches of ${m[1]}`;
  return { complementarity: "Variety", holistic: "Usefulness as a whole" }[k] ?? k.replace(/_/g, " ");
}

// A question's text from a view's head, falling back to its id.
export function questionText(head: { questions?: Record<string, string> }, caseId: string): string {
  return head.questions?.[caseId] ?? caseId;
}

// Carter's review item 2: what the line about graded passages means (ViewShell).
export const POOL_HELP =
  'Every score is measured against passages a judge has graded for each question. A fixed ("frozen") set is ' +
  "one saved version of those grades: it does not change when more grading happens later, so two setups or two " +
  "runs scored against the same set are measured with the same ruler. A run scored only against its own grades " +
  "can rank its own setups, but its numbers may not line up with another run's. The theoeval score and " +
  "theoeval compare commands are the command-line tools that rescore a run against a fixed set and compare " +
  "setups and runs.";
