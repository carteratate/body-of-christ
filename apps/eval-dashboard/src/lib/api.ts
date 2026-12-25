// Server-side reads from the Python read API. The browser never calls it directly: client
// components go through the GET-only proxy at /api/[...path].
import type {
  CitationsView,
  CaseView,
  CostView,
  FinalStudyView,
  FollowUpView,
  Definition,
  ModelsView,
  LatencyView,
  Overview,
  OverviewView,
  PassageTrace,
  QualityView,
  ReliabilityView,
  RunListing,
  SelectionCase,
  SelectionView,
  SelectionWeights,
  ThresholdsCaseView,
  ThresholdsView,
  TraceView,
  TransitionView,
} from "./types";

export const API_URL = process.env.EVAL_API_URL ?? "http://127.0.0.1:8765";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function get<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  } catch {
    throw new ApiError(503, `The read API is not answering at ${API_URL}. Start it with: python -m theoeval serve`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : res.statusText);
  }
  return (await res.json()) as T;
}

const enc = encodeURIComponent;

export const api = {
  runs: () => get<{ runs: RunListing[] }>("/api/runs"),
  definitions: () => get<Record<string, Definition>>("/api/definitions"),
  overview: (run: string) => get<Overview>(`/api/runs/${enc(run)}/overview`),
  case: (run: string, caseId: string) => get<CaseView>(`/api/runs/${enc(run)}/cases/${enc(caseId)}`),
  passage: (run: string, attempt: string, passage: string) =>
    get<PassageTrace>(`/api/runs/${enc(run)}/attempts/${enc(attempt)}/passages/${enc(passage)}`),
  selection: (run: string) => get<SelectionView>(`/api/runs/${enc(run)}/selection`),
  selectionWeights: (run: string) => get<SelectionWeights>(`/api/runs/${enc(run)}/selection/weights`),
  finalStudy: (run: string) => get<FinalStudyView>(`/api/runs/${enc(run)}/selection/final-study`),
  followUp: (run: string) => get<FollowUpView>(`/api/runs/${enc(run)}/selection/follow-up`),
  models: (run: string) => get<ModelsView>(`/api/runs/${enc(run)}/selection/models`),
  thresholds: (run: string) => get<ThresholdsView>(`/api/runs/${enc(run)}/selection/thresholds`),
  thresholdsCase: (run: string, caseId: string) =>
    get<ThresholdsCaseView>(`/api/runs/${enc(run)}/selection/thresholds/${enc(caseId)}`),
  selectionCase: (run: string, caseId: string) =>
    get<SelectionCase>(`/api/runs/${enc(run)}/selection/${enc(caseId)}`),
  view: <T extends ViewName>(run: string, name: T, query: string) =>
    get<ViewOf[T]>(`/api/runs/${enc(run)}/views/${name}${query ? `?${query}` : ""}`),
};

export type ViewOf = {
  overview: OverviewView;
  quality: QualityView;
  trace: TraceView;
  transition: TransitionView;
  latency: LatencyView;
  cost: CostView;
  reliability: ReliabilityView;
  citations: CitationsView;
};
export type ViewName = keyof ViewOf;
