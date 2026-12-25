import type { ComponentKey } from "./format";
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
  final_selection: boolean;
  model_comparison: boolean;
  threshold_study: boolean;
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
  text_withheld?: string | null;
  excerpt_only?: boolean;
};

// Context shown with a card (stage attach_context). relation names the card: answered_by (an
// objection; the parts are its answer) or answers (a reply; the part is its objection).
export type AttachedCard =
  | (Card & { relation: string | null; stage: string; missing?: undefined })
  | { passage_id: string; relation: string | null; missing: true };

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

// One search as a funnel (services/api/theoeval/funnel.py): counts here, passages per part
// from /attempts/{id}/funnel/{part}.
export type FunnelReason = { stage: string | null; decision: string; reason: string | null; count: number };
export type FunnelPart = {
  key: string;
  stages: string[];
  came_in: number;
  out: number;
  cut: number;
  added: number;
  out_grades: GradeHistogram;
  cut_grades: GradeHistogram;
  reasons: FunnelReason[];
};
export type FunnelPath = FunnelPart & { only_here: number };
export type FunnelCounts = { found: number; paths: FunnelPath[]; parts: FunnelPart[] };
// A part that failed or fell back, and in which collections (null: all of them).
export type FunnelProblem = { part: string; collections: string[] | null };
export type Funnel = {
  all: FunnelCounts;
  collections: (FunnelCounts & { collection: string })[];
  problems: FunnelProblem[];
};
export type FunnelRow = {
  passage_id: string;
  status: string;
  decision: string;
  reason: string | null;
  stage: string | null;
  input_rank: number | null;
  output_rank: number | null;
  cut_rank: number | null;
  cutoff: number | null;
  raw_score: number | null;
  score_source: string | null;
  merged_into: string | null;
  merged_into_reference: string | null;
  grade: number | null;
  reference: string | null;
  document_title: string | null;
  author: string | null;
  collection: string | null;
  found_by: string[];
  shown_as: number | null;
  lost: { part: string; stage: string | null; decision: string; reason: string | null } | null;
  recorded: boolean; // false: the run saved no title or text for it
};
export type FunnelDetail = {
  attempt_id: string;
  arm_id: string;
  collection: string | null;
  part: string;
  stages: string[];
  came_in: number;
  out: number;
  cut: number;
  cutoffs: { stage: string; values: number[] }[];
  reasons: FunnelReason[];
  out_grades: GradeHistogram;
  cut_grades: GradeHistogram;
  calls: {
    stage: string;
    calls: number;
    longest_ms: number | null;
    estimated_usd: number | null;
    models: string[];
  }[];
  passages: FunnelRow[];
};
export type CorpusCounts = { as_of: string; source: string; counts: Record<string, number>; narrowed: boolean };

export type CaseArm = {
  arm_id: string;
  label: string;
  code: string;
  meaning: string;
  attempt_id: string;
  repetition: number;
  completion: string;
  source: string;
  excluded: string | null;
  displayed: (Card & { rank: number; attached: AttachedCard[] })[];
  lost: (Card & { cut: Cut })[];
  stages: StageRow[];
  funnel: Funnel;
  set: { complementarity: number; holistic: number; judgment_ids: string[] } | null;
  scores: Record<string, ArmScore>;
};

export type CaseView = {
  run: RunSummary;
  indicators: Indicators;
  case: {
    case_id: string;
    question: string | null;
    intent?: string;
    profile?: string;
    tags?: string[];
    difficulty?: string | null;
  };
  pool: { passage_id: string; grade: number | null; reference: string | null; document_title: string }[];
  corpus: CorpusCounts;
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
  cases: {
    arm_id: string;
    case_id: string;
    value: number | null;
    components: Components;
    eligible: number;
    missing: number;
  }[];
  attempts: {
    attempt_id: string;
    arm_id: string;
    case_id: string;
    q: number | null;
    components: Components | null;
    excluded: string | null;
  }[];
};

// One row of /api/runs: a readable run, or a damaged one with only its id and the error.
export type RunListing =
  | (RunSummary & { indicators: Indicators; arms: string[]; error?: undefined })
  | { run_id: string; created_at: string; error: string };

// `label` and `plain` say in plain words what the figure is and what it tells you
// (services/api/theoeval/plain.py); `name` and `formula` are the technical definition.
export type Definition = { name: string; formula: string; scope: string; range: string; label: string; plain: string };

// --- Step 2D views (services/api/theoeval/views.py) ------------------------------------

export type Figure = {
  value: number | null;
  key: string;
  numerator: number | string | null;
  denominator: number | null;
  scope: string;
  version: string;
  exclusions: string[];
  contributing: string[];
  n_contributing: number;
  unit: string | null;
  uncertainty: Uncertainty;
};

// G15: how uncertain a figure is. "bootstrap": a seeded 95% interval resampling question
// families; "none": no interval is estimated, and `note` says why.
export type Uncertainty = {
  kind: "bootstrap" | "none";
  interval: [number, number] | null;
  level: number | null;
  note: string;
};

export type TransitionPassage = {
  passage_id: string;
  reference: string | null;
  collection: string | null;
  path_label: string | null;
  input_rank: number | null;
  output_rank: number | null;
  decision: string;
  reason: string | null;
  merged_into: string | null;
  grade: number | null;
  substitute: {
    passage_id: string | null;
    reference: string | null;
    grade: number | null;
    contribution: string | null;
  } | null;
};

export type TransitionView = ViewHead & {
  arm: string;
  stage: string;
  case_id: string | null;
  retrieval: boolean;
  stages: string[];
  note: string;
  questions: {
    case_id: string;
    question: string;
    attempt_id: string;
    repetition: number;
    instances: {
      stage_id: string;
      stage_seq: number;
      collection: string | null;
      figures: Record<string, number | null> | null;
      in_grades: Record<string, number> | null;
      out_grades: Record<string, number> | null;
      approximations: string[];
      passages: TransitionPassage[];
    }[];
  }[];
};

export type ViewHead = {
  run: RunSummary;
  indicators: Indicators;
  exploratory: boolean;
  profile: { name: string; weights: Record<string, number>; signal: string; yield_scale: number };
  baseline: string | null;
  arms: { arm_id: string; label: string; code: string; meaning: string }[];
  paired_cases: string[];
  // Why no quality can be compared in this run, in plain words; null when it can.
  no_comparison: string | null;
  // Question text by id.
  questions: Record<string, string>;
  // Carter's review item 2: which graded passages the scores are measured against.
  pool: { frozen: boolean; label: string | null; note: string };
  cohort: string[];
  cohort_limited: boolean;
};

export type OverviewView = ViewHead & {
  comparable_cases: number;
  filters: { exclude_blocked: boolean; cost_cap: number | null; latency_cap: number | null };
  frontier_note: string;
  arms_data: {
    arm_id: string;
    Q: Figure;
    latency_median: Figure;
    latency_p95: Figure;
    cost_per_attempt: Figure;
    first_attempt_success: Figure;
    blocks: Figure;
    frontier: boolean;
    dominated_by: string[];
    not_comparable: string | null;
    // Carter's review item 2: a rank only against setups scored the same way, otherwise the reason.
    rank: number | null;
    unranked: string | null;
    filtered_out: string[];
  }[];
};

export type Block = { case_id: string; attempt_id: string; kind: string; passage_id: string | null; detail: string };

export type Paired = {
  baseline: string;
  candidate: string;
  n_cases: number;
  n_families: number;
  unpaired: string[];
  mean_diff: number | null;
  interval: [number, number] | null;
  wins: number;
  ties: number;
  losses: number;
  verdict: string;
  figure: Figure;
};

export type QualityView = ViewHead & {
  arms_data: {
    arm_id: string;
    Q: Figure;
    components: Record<string, Figure>;
    grade_histogram: Record<string, Figure>;
    rank_curve: { rank: number; mean_grade: number; n: number }[];
    diagnostics: Record<string, Figure>;
    hit: Record<string, Figure>;
    categories: Record<string, { mean_q: number; n: number }>;
    collections: Record<string, { cards: number; strong: number }>;
    blocks: Block[];
    exact: {
      case_id: string;
      value: number;
      success: boolean;
      rank: number | null;
      citation_correct: boolean | null;
    }[];
    gap: {
      case_id: string;
      abstained: boolean;
      justified: boolean | null;
      misleading: string[];
      weak_burden: number | null;
      approximate: boolean;
    }[];
    requested_works_missing?: { case_id: string; attempt_id: string; works: string[] }[];
    vs_baseline?: Paired;
    regressions?: { case_id: string; question: string | null; baseline: number; arm: number; diff: number }[];
  }[];
};

export type TraceView = ViewHead & {
  arm: string;
  attempts: number;
  stages: {
    stage: string;
    attempts: number;
    retrieval: boolean;
    figures: Record<string, Figure>;
    out_grades: Record<string, number>;
    in_grades: Record<string, number> | null;
  }[];
  lost_strong: {
    case_id: string;
    attempt_id: string;
    stage: string;
    lost: string;
    lost_ref: string | null;
    lost_grade: number;
    kept: string | null;
    kept_ref: string | null;
    kept_grade: number | null;
    contribution: string | null;
    group: string | null;
  }[];
  paths: Record<string, { returned: number; strong: number; unique_strong: number }>;
  overlap: Record<string, Record<string, number>>;
  missing_known_strong: number;
};

export type LatencyView = ViewHead & {
  per_arm: Record<
    string,
    {
      values: number[];
      median: Figure;
      p95: number | null;
      min: number | null;
      max: number | null;
      attempts: { attempt_id: string; case_id: string; ms: number | null; completion: string }[];
    }
  >;
  missing: string[];
  missing_reason: string;
  waterfall?: {
    attempt_id: string;
    arm_id: string;
    case_id: string;
    spans: {
      span_id: string;
      stage: string;
      provider: string;
      start_ms: number;
      end_ms: number;
      queue_ms: number;
      throttle_ms: number;
      retries: number;
      critical: boolean;
    }[];
    critical_path: Figure;
    sum_of_durations_ms: number;
    first_backend_result_ms: number | null;
    attempt_ms: number | null;
  };
};

type CostRow = {
  calls: number;
  estimate: number;
  spend: number;
  usage: Record<string, number>;
  billing: string[];
  /** Calls another setup paid for and this step reused (counted once, in `calls`, where bought). */
  reused: number;
};

export type CostView = ViewHead & {
  by_stage: Record<string, CostRow>;
  by_provider: Record<string, CostRow>;
  arms_data: {
    arm_id: string;
    spend: Figure;
    estimate: Figure;
    /** The part of `estimate` that is retrieval another setup bought and this one reused. */
    shared: Figure;
    per_attempt: number | null;
    per_success: Figure;
  }[];
  per_attempt: { attempt_id: string; arm_id: string | null; estimate: number }[];
  judge: { calls: number; billing: string[]; usage: Record<string, number>; note: string };
  pricing_date: string | null;
  note: string;
};

// #728: theoeval/citation_view.py
export type CitationArmData = {
  arm_id: string;
  configuration: string;
  mode: string;
  downstream: string | null;
  placement: string | null;
  cap: number;
  level: string;
  model: string;
  budget: string;
  meaning: string;
  searches: number;
  missing_records: string[];
  proposed_per_question: Figure;
  zero_citation_share: Figure;
  admitted_per_question: Figure;
  found_by_retrieval_share: Figure;
  new_strong_per_question: Figure;
  new_strong_shown_per_question: Figure;
  new_exceptional_per_question: Figure;
  questions_with_new: number;
  new_never_seen: number;
  new_seen_not_shown: number;
  already_shown_by_production: number;
  admitted: number;
  ungraded: number;
  duplicates: number;
  works_strong: number;
  works_new: number;
  q_delta: Figure;
  // Keys present only when counted (a missing key is 0).
  outcomes: Partial<Record<string, number>>;
  statuses: Partial<Record<string, number>>;
  survival: {
    stage: string;
    entered: number;
    kept?: number;
    cut?: number;
    strong_entered?: number;
    strong_kept?: number;
    strong_cut?: number;
  }[];
  by_collection: Record<string, Partial<Record<string, number>>>;
  by_category: Record<
    string,
    {
      questions: number;
      new_strong_per_question: number | null;
      new_shown_per_question: number | null;
      q_delta: number | null;
    }
  >;
  fallback: {
    threshold: number;
    questions_below: number;
    questions: number;
    exact_below: number;
    exact: number;
    q_delta_with_fallback: Figure;
  }[];
  added_cost_per_search: Figure;
  proposer_ms: Figure;
  time_vs_production_ms: Figure;
  proposer_tokens_per_search: Partial<Record<string, number>>;
  cost_vs_production: Figure;
  shown_from_citations: Figure;
  // Questions that name their passage: searches, and those where a strong cited passage came back / was shown.
  exact_reference: { searches: number; strong_cited: number; strong_shown: number };
  // Problems that rule the setup out (the Overview's blocks), counted.
  ruled_out: number;
  worked: Figure;
  lost_strong: {
    case_id: string;
    passage_id: string;
    attempt_id: string;
    grade: number;
    reference: string | null;
    document_title: string | null;
    stage: string | null;
    decision: string | null;
    reason: string | null;
    new_vs_production: boolean;
  }[];
};

export type CitationsView = ViewHead & {
  view: "citations";
  version: string;
  // Why there is nothing to show, in plain words; null when there is.
  empty: string | null;
  reference_arm: string | null;
  budget_groups: Record<string, string[]>;
  categories: string[];
  thresholds: number[];
  outcome_names: Record<string, string>;
  status_names: Record<string, string>;
  arms_data: CitationArmData[];
};

export type ReliabilityView = ViewHead & {
  arms_data: {
    arm_id: string;
    first_attempts: number;
    first_attempt_success: Figure;
    experienced_success: Figure;
    retries: { attempt_id: string; parent: string; case_id: string; completion: string }[];
    failures: { attempt_id: string; case_id: string; completion: string; reason: string | null }[];
    degraded: { attempt_id: string; case_id: string; degradations: string[]; reason: string | null }[];
    unjudged_cards: number;
    missing_set_judgments: string[];
  }[];
  stability: {
    case_id: string;
    arm_id: string;
    overlap: number | null;
    same_first_strong: boolean | null;
    q_diff: number | null;
  }[];
  judge: {
    statuses: Record<string, number>;
    calibration: { items: number; exact: number; within_one: number; severe: number } | null;
    calibration_note: string | null;
    preferences: number;
    swapped: number;
    // G6: passages graded both alone (raw) and as shown with an attached context (displayed).
    context: {
      judged_both: number;
      disagreements: {
        case_id: string;
        passage_id: string;
        subject_hash: string;
        reference: string | null;
        raw: number;
        displayed: number;
      }[];
      higher: number;
      lower: number;
      note: string;
    };
  };
  judging: Judging;
  quota_pauses: { job_id: string; at: string; detail: string | null; still_pending: boolean }[];
  quota_note: string;
};

// --- Judging (services/api/theoeval/judgeview.py) --------------------------------------

export type PairStats = {
  n: number;
  exact: number | null;
  within_one: number | null;
  severe: number;
  kappa: number | null;
};

export type JudgeJobRow = {
  job_id: string;
  task: string;
  case_id: string;
  variant: string | null;
  repetition: number;
  items: number;
  est_tokens: number;
  state: string;
  group: "done" | "left" | "in_flight" | "exhausted" | "unjudgeable";
  tries: number;
  last_at: string | null;
  detail: string | null;
  pool: string | null;
};

export type PoolVersion = {
  version: number;
  parent_version: number | null;
  created_at: string;
  entries: number;
  added: number;
  added_contexts: number;
  cases: number;
  contexts: number;
  digest: string;
  used_by_run: boolean;
  coverage?: Figure;
  unknown?: Record<string, number>;
};

export type Judging = {
  version: string;
  available: boolean;
  error: string | null;
  queue: {
    jobs: JudgeJobRow[];
    n_jobs: number;
    groups: Record<"done" | "left" | "in_flight" | "exhausted" | "unjudgeable", number>;
    states: Record<string, number>;
    by_task: Record<string, Record<string, number>>;
    figures: { done: Figure; left: Figure; failed_tries: Figure };
    left_tokens: number;
    failed_tries: Record<string, number>;
    limits: {
      subscription: { job_id: string; at: string; detail: string | null; still_pending: boolean }[];
      refused: { job_id: string; at: string; detail: string | null }[];
      trailing_backend_errors: number;
      backend_errors_stopped: boolean;
      session_stop: string | null;
      resets_at: number | null;
    };
    tokens: { used_or_reserved: number; unknown_usage_tries: number; dispatched: number; note: string };
    retry_cap: { value: number; known: boolean; note: string };
    session_error: string | null;
  } | null;
  preflight: {
    error?: string;
    ok?: boolean | null;
    at?: string | null;
    model?: string | null;
    effort?: string | null;
    subscription_type?: string | null;
    cli_version?: string | null;
    extra_usage_off_confirmed?: string | null;
    checks?: { name: string | null; ok: boolean | null; detail: string | null }[];
  } | null;
  pools: {
    pools: { name: string; synthetic: boolean; versions: PoolVersion[] }[];
    errors: string[];
    root: string;
    rubrics: string[];
    note: string;
  };
  calibration: {
    error?: string;
    report?: Record<string, unknown> | null;
    version?: string | null;
    unknown_keys?: string[];
    bad_fields?: string[];
    forecast: string | null;
    note?: string;
  } | null;
};

// The final-selection study (services/api/theoeval/final_selection/analysis.py): what the last
// step of a search did with one saved list of candidates, under several setups.
export type SelectionArm = {
  arm_id: string;
  letter: string;
  label: string;
  plain: string;
  ranking: string;
  dropped: string[];
};
export type SelectionMeasure = {
  label: string;
  plain: string;
  formula: string;
  better: "up" | "down" | null;
  margin: number;
  unit: string;
};
export type SelectionGuide = {
  /** The setup the others are read against. Absent in older runs: production. */
  baseline?: string;
  arms: SelectionArm[];
  reference_arm: { arm_id: string; letter: string; label: string; plain: string };
  measures: Record<string, SelectionMeasure>;
  fates: Record<string, string>;
  judges: string[];
};
export type StageCounts = { available: number; passed: number; shown: number };
export type SelectionFate = { fate: string; held_by: string[] };
export type SelectionPlace = { shown: number } | SelectionFate;
export type SelectionRank = { rank: number; score: number; fit: boolean };
export type SelectionCandidate = {
  passage_id: string;
  grade: number | null;
  note: {
    why?: string | null;
    voice_risk?: boolean | null;
    misleading_attribution?: boolean | null;
    context_sufficient?: boolean | null;
    fit?: string | null;
    reused_from?: string | null;
  };
  collection: string;
  cohere: SelectionRank;
  rankings: Record<string, SelectionRank>;
  work: string;
  same_chapter: string[];
  setups: Record<string, SelectionPlace>;
};
export type MeasureValues = Record<string, number | null>;
export type SelectionSetup = {
  shown: string[];
  natural: string[];
  short_by: number;
  measures: MeasureValues | null;
  natural_measures: MeasureValues | null;
  top10_measures: MeasureValues | null;
  set_hash: string | null;
  guaranteed: string[];
  cut_by: Record<string, number>;
  whole_list: {
    variety: number;
    usefulness: number;
    why: string | null;
    labels: Record<string, { label: string; reason: string | null; insight: string | null }>;
  } | null;
};
export type SelectionMissed = { passage_id: string; grade: number; beats: string[] } & SelectionFate;
export type SelectionPreference = {
  result: string;
  answers: { shown_first: string; chose: string; why: string | null }[];
};
export type SelectionAnswer = {
  model: string;
  effort: string;
  cost_usd: string;
  input_tokens: number;
  output_tokens: number;
  seconds: number;
  try_no: number;
  refused_tries: string[];
};
export type SelectionQuestion = {
  case_id: string;
  question: string;
  profile: string;
  difficulty: string | null;
  category: string | null;
  family: string;
  matched_count: number;
  pool: { size: number; graded: number; by_grade: Record<string, number> };
  complete: boolean;
  candidates: SelectionCandidate[];
  setups: Record<string, SelectionSetup>;
  reference: { shown: string[]; measures: MeasureValues | null; best_points: [number, number] | number[] | null } | null;
  answers: Record<string, SelectionAnswer>;
  cohere_only_product: { shown: string[]; outside_pool: string[] };
  stages: Record<string, Record<string, StageCounts>>;
  missed: Record<string, SelectionMissed[]>;
  preferences: Record<string, SelectionPreference>;
  // An exact-passage question: whether the passage was among the candidates at all.
  special_available?: boolean;
  // Only a question that is not open: one exact passage, or something the library lacks.
  special?: Record<
    string,
    {
      success?: boolean;
      rank?: number | null;
      expected?: string[];
      abstained?: boolean;
      misleading?: string[];
      weak_burden?: number | null;
    }
  >;
};
export type SelectionCase = {
  run: RunSummary;
  indicators: Indicators;
  question: SelectionQuestion;
  cards: Record<string, Card>;
  guide: SelectionGuide;
  cases: { case_id: string; question: string; profile: string; complete: boolean }[];
};
export type PairedDifference = {
  n: number;
  mean: number | null;
  median: number | null;
  interval: number[] | null;
  wins: number;
  ties: number;
  losses: number;
  better: string | null;
  effect: number | null;
  per_question: Record<string, number>;
};
export type SelectionRule = {
  arm: string;
  questions: number;
  acted: number;
  changed: string[];
  reordered: string[];
  passages_stopped: number;
  swapped_in: Record<string, number>;
  swapped_out: Record<string, number>;
  all: Record<string, PairedDifference>;
  when_changed: Record<string, PairedDifference>;
};
export type SelectionReport = SelectionGuide & {
  run_id: string;
  experiment: string;
  /** "natural": each list as its setup's own rules leave it. "matched", or absent in older
   * reports: every list cut to production's number of cards. */
  length?: "natural" | "matched";
  pool: string | null;
  prompts: Record<string, { text: string; sha256: string; words: number }>;
  prompt_diff: string[];
  coverage: {
    questions: number;
    open: number;
    scored: number;
    special: string[];
    passages: number;
    graded: number;
    left_out: { case_id: string; why: string }[];
    no_whole_list_grade: Record<string, string[]>;
  };
  averages: Record<string, Record<string, { mean: number | null; n: number }>>;
  natural: Record<string, Record<string, { mean: number | null; n: number }>>;
  top10: Record<string, Record<string, { mean: number | null; n: number }>>;
  comparisons: {
    first: string;
    second: string;
    asks: string;
    /** Added after the results were read. Absent in reports saved before there were any. */
    exploratory?: boolean;
    measures: Record<string, PairedDifference>;
    strict_interval: number[] | null;
    same_length: number;
    at_natural_length: Record<string, PairedDifference>;
    top10: Record<string, PairedDifference>;
  }[];
  rules: Record<string, SelectionRule>;
  context: SelectionContext;
  methods: SelectionMethods | null;
  interaction: Record<
    string,
    {
      n: number;
      cells: Record<string, number | null>;
      prompt_with_rules: number | null;
      prompt_without_rules: number | null;
      interaction: number | null;
      interval: number[] | null;
    }
  > | null;
  preferences: {
    first: string;
    second: string;
    prefers_first: number;
    prefers_second: number;
    tie: number;
    depends_on_order: number;
    same_list: number;
    not_judged: number;
  }[];
  losses: Record<
    string,
    {
      by_fate: Record<string, Record<string, number>>;
      avoidable: Record<string, number>;
      available: Record<string, number>;
    }
  >;
  stages: Record<string, Record<string, StageCounts>>;
  reference: Record<string, number | null> | null;
  lengths: Record<string, Record<string, number>>;
  online_cost: Record<
    string,
    {
      answers: number;
      cost_per_search: number;
      seconds_median: number;
      seconds_slowest: number;
      input_tokens: number;
      output_tokens: number;
      refused_answers: number;
    }
  >;
  cohere_only: { questions: number; outside_pool: string[]; passages: number };
  questions: {
    case_id: string;
    question: string;
    profile: string;
    difficulty: string | null;
    complete: boolean;
    matched_count: number;
    pool: { size: number; graded: number; by_grade: Record<string, number> };
    scores: Record<string, Record<string, number | null>>;
    missed_exceptional: number | null;
    avoidable: number | null;
    changed: Record<string, boolean>;
  }[];
};
export type SelectionView = {
  run: RunSummary;
  indicators: Indicators;
  report: SelectionReport;
  stability: SelectionStability | null;
  /** Whether the run also holds the follow-up study (setup C5 and what the lists are made of). */
  follow_up: boolean;
  /** Whether the run holds the final study (setups that keep the reader's limit, uncut). */
  final_study: boolean;
  /** Whether the run compares models for the final ranking step. */
  models: boolean;
};

export type PartValues = Record<ComponentKey, number>;
export type WeightRow = {
  case_id: string;
  question: string;
  family: string;
  parts: Record<string, PartValues>;
  preferences: Record<string, string>;
};
export type WeightedDifference = {
  first: string;
  second: string;
  n: number;
  mean: number | null;
  wins: number;
  ties: number;
  losses: number;
  interval: number[] | null;
  strict_interval: number[] | null;
};
export type WeightAgreement = {
  same: number;
  opposite: number;
  score_level: number;
  judge_tie: number;
  depends_on_order: number;
  same_list: number;
  not_judged: number;
};
export type WeightView = {
  weights: PartValues;
  official: boolean;
  questions: number;
  setups: {
    arm_id: string;
    score: number | null;
    official_score: number | null;
    place: number;
    official_place: number;
    points: Record<ComponentKey, number | null>;
    against_production: WeightedDifference | null;
  }[];
  comparisons: (WeightedDifference & { asks: string; exploratory: boolean })[];
  planned: number;
  agreement: Record<string, WeightAgreement>;
  winner_changes: { case_id: string; question: string; official: string[]; now: string[]; level: boolean }[];
};
export type WeightPreset = { label: string; plain: string; weights: PartValues };
export type SelectionWeights = {
  view: WeightView;
  rows: WeightRow[];
  presets: Record<string, WeightPreset>;
  margin: number;
};

export type SwapCard = {
  passage_id: string;
  work: string;
  collection: string;
  grade: number;
  luna_score: number;
  luna_rank: number;
  label: string | null;
  reason: string | null;
  insight: string | null;
  place: number;
  how?: "brought_in" | "held_at_cut";
};
export type Swap = {
  case_id: string;
  question: string;
  introduced: SwapCard[];
  displaced: SwapCard[];
  collections: number[];
  gained: string[];
  change: Record<string, number | null>;
  prefers: string | null;
};
export type SwapTally = {
  cards: number;
  mean_grade: number | null;
  strong: number;
  supporting: number;
  weak: number;
  useful_and_different: number;
  redundant: number;
  grades: Record<string, number>;
  labels: Partial<Record<string, number>>;
};
export type MadeOf = Record<string, number | null>;
export type FollowUp = {
  run_id: string;
  questions: number;
  arms: Record<string, string>;
  guarantee: {
    questions: number;
    changed: number;
    acted: string[];
    swaps: Swap[];
    introduced: SwapTally;
    displaced: SwapTally;
    by_how: Record<"brought_in" | "held_at_cut", SwapTally>;
    by_score: (SwapTally & { from: number; to: number })[];
    breadth_only: number;
    new_collections: number;
    effect: Record<
      string,
      Record<string, { n: number; mean: number | null; interval: number[] | null; wins: number; ties: number; losses: number }>
    >;
  };
  weights: { profiles: Record<string, WeightView> };
  composition: {
    averages: Record<string, MadeOf>;
    types: {
      type: string;
      label: string;
      cases: string[];
      setups: Record<string, MadeOf>;
      change: Record<string, MadeOf & { judge: { setup: number; production: number; neither: number } }>;
    }[];
  };
  fulfilment: {
    case_id: string;
    question: string;
    asks: string;
    how: string;
    found: number;
    seated: number;
    stage: "not_found" | "cut_before_final_step" | "discarded" | "shown";
    shown: Record<string, number>;
    strong_shown: Record<string, number>;
    scores: Record<string, number | null>;
    generous: string[];
  }[];
  score: {
    saturation: {
      full: Record<string, Record<string, number>>;
      lists: Record<
        string,
        Record<
          string,
          {
            questions: number;
            useful_passages: number | null;
            gain: Record<string, { useful_passages: number; precision: number; score: number } | null>;
          }
        >
      >;
    };
    correlation: Record<
      string,
      { across_lists: number | null; across_setups: number | null; in_changes: number | null } | number
    >;
    exceptional: {
      credit: Record<string, number>;
      shown: number;
      after_ten: number;
      share_after_ten: number | null;
      level_despite_more: {
        case_id: string;
        question: string;
        more: string;
        fewer: string;
        extra: number;
        score_change: number;
        exceptional: number[];
        ranking_change: number;
        precision_change: number;
      }[];
    };
    discovery: Record<
      string,
      { cards: number; strong: number | null; useful: number | null; different: number | null; strong_and_different: number | null }
    >;
    disagreements: {
      case_id: string;
      question: string;
      first: string;
      second: string;
      score_change: number;
      variety: number[];
      usefulness: number[];
      judge: string | null;
    }[];
  };
};
type Effect = { mean: number | null; interval: number[] | null };
export type MovedCard = {
  passage_id: string;
  grade: number | null;
  collection: string;
  work: string;
  label: string | null;
  ai_score: number;
};
export type CardTally = {
  cards: number;
  exceptional: number;
  strong: number;
  supporting: number;
  weak: number;
  mean_grade: number | null;
  labels: Partial<Record<string, number>>;
};
export type StudyMove = {
  case_id: string;
  question: string;
  change: Record<string, number | null>;
  judge: string | null;
  gained: MovedCard[];
  lost: MovedCard[];
  collections_lost: string[];
  collections_gained: string[];
  lengths: number[];
};
export type StudyComparison = {
  first: string;
  second: string;
  asks: string;
  measures: Record<string, Omit<PairedDifference, "per_question">>;
  strict_interval: number[] | null;
  changed: number;
  questions: number;
  gained: CardTally;
  lost: CardTally;
  collections_lost: { case_id: string; question: string; change: number | null; judge: string | null; collection: string; cards: MovedCard[] }[];
  collections_gained: number;
  best: StudyMove[];
  worst: StudyMove[];
  judge?: SelectionReport["preferences"][number];
  counts?: Record<string, Effect & { n: number }>;
};
export type StudyArm = {
  arm_id: string;
  letter: string;
  label: string;
  plain: string;
  ranking: string;
  source_cap: boolean;
  guarantee: boolean;
  quota: boolean;
  shippable: boolean;
  here: boolean;
};
export type FinalStudy = {
  run_id: string;
  matched_run: string | null;
  questions: number;
  quota: number[];
  arms: StudyArm[];
  averages: Record<string, Record<string, number | null>>;
  comparisons: StudyComparison[];
  factorials: Record<
    string,
    {
      first: string;
      second: string;
      cells: string[];
      measures: Record<
        string,
        { n: number; cells: Record<string, number | null>; first_alone: Effect; second_alone: Effect; both: Effect; interaction: Effect }
      >;
    }
  >;
  guaranteed: Record<string, CardTally & { questions: number; list: (MovedCard & { case_id: string; question: string })[] }>;
  composition: FollowUp["composition"];
  fulfilment: FollowUp["fulfilment"];
  weights: { profiles: Record<string, WeightView> };
  repeats: { questions: number; answers: number; comparisons: { first: string; second: string; asks: string; means: number[]; switched: number }[] } | null;
  matched: { averages: Record<string, Record<string, number | null>>; comparisons: StudyComparison[] } | null;
  special: { case_id: string; question: string; profile: string; lengths: Record<string, number> }[];
};
export type FinalStudyView = {
  run: RunSummary;
  indicators: Indicators;
  study: FinalStudy;
  references: Record<string, string | null>;
};
export type FollowUpView = {
  run: RunSummary;
  indicators: Indicators;
  study: FollowUp;
  references: Record<string, string | null>;
};

type Moved = { mean: number | null; questions: number };
/** `sometimes`: questions where such a card was there after some answers and gone after others. */
type FirstMoved = Moved & { sometimes: number };
/** The same request answered more than once: how far the answers alone move the results. */
export type SelectionStability = {
  answers: number;
  questions: { case_id: string; question: string; places: number[] }[];
  setups: Record<
    string,
    {
      spread: Record<string, number | null>;
      scored: number;
      overlap: Record<string, number | null>;
      swapped: number | null;
      regraded: number | null;
      moves: Record<string, FirstMoved>;
    }
  >;
  winners: {
    questions: number;
    by_answer: { averages: Record<string, number>; best: string; level_with_best: string[] }[];
    same_question_winner: number;
  };
  comparisons: {
    first: string;
    second: string;
    questions: number;
    by_answer: number[];
    flipped: number;
    spread: number | null;
    noise_in_average: number | null;
    planned: number;
  }[];
};

type Agreement = { same: number; opposite: number; score_level: number };
/** Whether the scores themselves reward the right thing. */
export type SelectionMethods = {
  questions: number;
  yield: { after: Record<string, Moved>; share_full: number | null; full_from: number };
  upgrade: Record<string, Moved>;
  discovery: {
    lists: number;
    distinct_and_useful: number | null;
    with_variety: number | null;
    with_overall: number | null;
    variety_grades: Record<string, number>;
  };
  correlation: Record<string, { across_setups: number | null; across_lists: number | null }>;
  spread: Record<string, number | null>;
  agreement: { head_to_head: Agreement; whole_list: Agreement };
  judge_spread: number;
};

/** Cards readers see with an objection or answer attached, which the judge graded alone. */
export type SelectionContext = {
  setups: Record<string, { cards: number; attached: number; questions: number }>;
  comparisons: { first: string; second: string; range: { lowest: number; highest: number } | null }[];
};

// The model comparison (services/api/theoeval/model_comparison/report.py).
export type ModelRow = {
  key: string;
  title: string;
  provider: string;
  model: string;
  reasoning: string;
  max_output_tokens: number;
  params: Record<string, unknown>;
  /** "measured": asked for this comparison. "saved": answers of an earlier experiment. */
  kind: string;
  saved_from: string | null;
  baseline: boolean;
  facts: {
    source: string;
    context: number;
    max_output: number;
    prices: { up_to: number | null; input: string; cached: string; cache_write: string; output: string }[];
  };
  scores: Record<string, number | null>;
  profiles: Record<string, number | null>;
  change: (Omit<PairedDifference, "per_question"> & { strict_interval: number[] | null }) | null;
  speed: {
    n: number;
    left_out: number;
    over_production_limit: number;
    median: number | null;
    mean: number | null;
    min: number | null;
    max: number | null;
    p90: number | null;
    p95: number | null;
    each: { case_id: string; seconds: number; draw: number }[];
    lost_to_failed_tries: number;
  };
  cost: {
    spent_usd: number;
    per_answer_usd: number | null;
    search_usd: number | null;
    at: Record<string, { step: number; search: number } | null>;
    unknown_bills: number;
    search_vs_baseline: number | null;
    step_vs_baseline: number | null;
  };
  tokens: Record<"prompt" | "cached" | "cache_write" | "output" | "reasoning", number | null>;
  reliability: {
    questions: number;
    tries: number;
    first_try: number;
    after_retry: number;
    failed: number;
    outside: number;
    too_slow: number;
    never_reached: number;
    kinds: Partial<Record<string, number>>;
    problems: { case_id: string; draw: number; try_no: number; kind: string | null; problem: string | null }[];
  };
  answered_as: string[];
  search_seconds: number | null;
  request: { case_id: string; body: unknown; system: string };
  beaten_by: string[] | null;
};
export type ModelComparison = {
  run_id: string;
  experiment: string;
  title: string;
  baseline: string;
  fingerprint: string;
  config: { spec: Record<string, unknown>; prompt: { name: string; sha256: string }; catalog: { version: string; checked: string } };
  questions: { asked: string[]; scored: string[]; left_out: Record<string, string[]>; special: string[] };
  rest_of_search: { usd: number; usd_source: string; seconds: number; seconds_source: string };
  volumes: number[];
  models: ModelRow[];
  comparisons: StudyComparison[];
  composition: {
    averages: Record<string, Record<string, number | null>>;
    types: { type: string; label: string; cases: string[]; change: Record<string, Record<string, unknown>> }[];
  };
  fulfilment: { case_id: string; question: string; asks: string; found: number; seated: number; shown: Record<string, number> }[];
  equal_length: { key: string; mean: number | null; interval: number[] | null; n: number }[];
  repeats: { key: string; questions: number; spread: number | null; same_cards: number }[];
};
export type ModelsView = {
  run: RunSummary;
  indicators: Indicators;
  models: ModelComparison;
  measures: Record<string, SelectionMeasure>;
  questions: { case_id: string; question: string; profile: string; scores: Record<string, Record<string, number | null>> }[];
  references: Record<string, string | null>;
};

// The threshold study (theoeval/threshold_study/study.py).
export type LossKind = "threshold" | "ranking" | "rules" | "duplicate";
export type ThresholdMeasure = { label: string; better: string; unit: string; plain: string };
export type ThresholdSetup = {
  key: string;
  title: string;
  baseline: boolean;
  /** The threshold the run itself used for this setup. */
  cutoff: number;
  /** One value per entry of the grid, for each measure. */
  curves: Record<string, (number | null)[]>;
  against_own: Record<string, { mean: number; interval: number[] | null }>;
  choice: {
    best: number;
    at_best: number;
    now: number;
    at_now: number;
    level: number[];
    level_within: number;
    left_out: { mean: number; interval: number[] | null } | null;
    halves: { gain: number; better: number; picked: number[] } | null;
    perfect: number;
    other_weights: Record<string, number>;
  };
  again: { answer: number; questions: number; points: number[]; best: number }[];
  ability: { supporting?: number; strong?: number; exceptional?: number; different_scores: number };
  meaning: {
    bars: Record<string, number[]>;
    bands: { from: number; to: number; n: number; grade: number | null; supporting: number | null; strong: number | null; exceptional: number | null }[];
    grades: { grade: number; n: number; median: number | null; low: number | null; high: number | null }[];
  };
  admitted: {
    from: number;
    to: number;
    cards: number;
    a_list: number | null;
    grades: Record<string, number>;
    gone: number;
    grade: number | null;
    worth_reading: number | null;
    strong: number | null;
  }[];
  lost: Record<string, { offered: number; shown: number; why: Record<LossKind, number> }>;
  /** Candidates a question scoring at least each threshold, before the site's limits. */
  passing: number[];
  as_long: number | null;
};
export type ThresholdStudy = {
  run_id: string;
  grid: number[];
  site_cutoff: number;
  place_kept_from: number;
  baseline: string;
  measures: Record<string, ThresholdMeasure>;
  losses: Record<LossKind, string>;
  questions: { case_id: string; question: string }[];
  left_out: string[];
  setups: ThresholdSetup[];
  possible: Record<string, number | null>;
  offered: Record<string, number>;
};
export type ThresholdsView = { run: RunSummary; indicators: Indicators; study: ThresholdStudy };
export type ThresholdPassage = {
  passage_id: string;
  grade: number;
  collection: string;
  work: string;
  reference: string | null;
  scores: Record<string, number>;
};
export type ThresholdQuestionSetup = {
  cutoff: number;
  points: number[];
  /** Passages (by place in `passages`) not shown at the run's own threshold, and why. */
  lost: Record<string, string>;
  /** The list from each threshold where it changes, in rising order. */
  steps: { from: number; shown: number[]; guaranteed: number[]; why: Record<string, string> }[];
};
export type ThresholdsCaseView = {
  run: RunSummary;
  indicators: Indicators;
  question: { case_id: string; question: string; passages: ThresholdPassage[]; setups: Record<string, ThresholdQuestionSetup> };
  guide: { grid: number[]; place_kept_from: number; losses: Record<LossKind, string>; titles: Record<string, string> };
};
