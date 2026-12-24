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
