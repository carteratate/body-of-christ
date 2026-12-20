// Shapes the Python read API answers (services/api/theoeval/readapi.py).

export type Indicators = {
  fixture: boolean;
  replay: boolean;
  synthetic_judgments: boolean;
  sources: string[];
  judge_backends: string[];
  billing: string[];
  mode: string;
  notes: string[];
};

export type RunSummary = {
  run_id: string;
  created_at: string;
  mode: string;
  suite: string;
  git_sha: string;
  corpus_publication: string;
  metric_version: string | null;
  judge_version: string | null;
  collection_order: string[];
  exported_at: string | null;
};

export type Components = Partial<Record<"R" | "Y" | "P" | "C" | "H" | "ndcg3" | "ndcg5" | "base", number | null>>;

export type ArmScore = {
  value: number | null;
  eligible: number;
  missing: number;
  components: Components;
  pool_version: string;
  score_id?: string;
};

export type ArmOverview = {
  arm_id: string;
  label: string;
  code: string;
  hyde: boolean;
  dedicated_rerank: boolean;
  listwise_rerank: boolean;
  pipeline: string | null;
  scores: Record<string, ArmScore>;
  latency_ms: { median: number | null; p95: number | null; n: number };
  spend_usd: number;
  provider_calls: number;
  billing: string[];
  reliability: { attempts: number; completed: number; degraded: number; failed: number; first_attempts: number };
};

export type Overview = {
  run: RunSummary;
  indicators: Indicators;
  profiles: string[];
  arms: ArmOverview[];
  exclusions: { attempt_id: string | null; arm_id: string | null; case_id: string; reason: string }[];
  cases: {
    case_id: string;
    question: string | null;
    arms: string[];
    attempts: number;
    scores: Record<string, Record<string, number | null>>;
  }[];
};

export type Card = {
  passage_id: string;
  document_id: string;
  reference: string | null;
  collection: string;
  document_title: string;
  author: string | null;
  speaker: string | null;
  voice: string | null;
  date: string | null;
  genre: string | null;
  access: string;
  lifecycle: string;
  content_sha256: string;
  grade: number | null;
  judgment_ids: string[];
  text?: string | null;
};

export type Cut = {
  stage: string;
  stage_seq: number;
  stage_id: string;
  decision: string;
  reason: string | null;
  input_rank: number | null;
  cutoff: number | null;
  collection: string | null;
  raw_score: number | null;
  merged_into: string | null;
};

export type GradeHistogram = Record<"0" | "1" | "2" | "3" | "4" | "unjudged", number>;

export type StageRow = {
  stage_seq: number;
  stage: string;
  stage_id: string;
  paths: string[] | null;
  events: number;
  out: number;
  dropped: number;
  merged: number;
  not_selected: number;
  added: number;
  out_grades: GradeHistogram;
  cut_grades: GradeHistogram;
};

export type CaseArm = {
  arm_id: string;
  label: string;
  code: string;
  attempt_id: string;
  repetition: number;
  completion: string;
  source: string;
  excluded: string | null;
  displayed: (Card & { rank: number })[];
  lost: (Card & { cut: Cut })[];
  stages: StageRow[];
  set: { complementarity: number; holistic: number; judgment_ids: string[] } | null;
  scores: Record<string, ArmScore>;
};

export type CaseView = {
  run: RunSummary;
  indicators: Indicators;
  case: { case_id: string; question: string | null; intent?: string; profile?: string; tags?: string[]; difficulty?: string };
  pool: { passage_id: string; grade: number | null; reference: string | null; document_title: string }[];
  arms: CaseArm[];
};

export type TraceEvent = {
  stage_seq: number;
  stage: string;
  stage_id: string;
  parent_stage_ids: string[];
  path: string | null;
  path_label: string | null;
  collection: string | null;
  input_rank: number | null;
  output_rank: number | null;
  raw_score: number | null;
  score_source: string | null;
  eligible: boolean;
  decision: string;
  reason: string | null;
  merged_into: string | null;
  attached_to: string | null;
  relation: string | null;
  source_cap: number | null;
  cutoff: number | null;
};

export type PassageTrace = {
  run: RunSummary;
  indicators: Indicators;
  attempt_id: string;
  arm_id: string;
  passage: Card;
  events: TraceEvent[];
};

export type Explore = {
  exploratory: true;
  profile: { weights: Record<string, number>; signal: string; yield_scale: number; weight_sum: number };
  arms: { arm_id: string; value: number | null; components: Components; eligible: number; missing: number }[];
  cases: { arm_id: string; case_id: string; value: number | null; components: Components; eligible: number; missing: number }[];
  attempts: { attempt_id: string; arm_id: string; case_id: string; q: number | null; components: Components | null; excluded: string | null }[];
};

// One row of /api/runs: a readable run, or a damaged one with only its id and the error.
export type RunListing =
  | (RunSummary & { indicators: Indicators; arms: string[]; error?: undefined })
  | { run_id: string; created_at: string; error: string };

export type Definition = { name: string; formula: string; scope: string; range: string };
