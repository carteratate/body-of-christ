// G28: the read API's JSON against the dashboard's hand-written types. The samples are built
// by `python -m theoeval.contract_samples --write` from offline runs; a Python test fails when
// their shape drifts from the API, and `tsc` (npm run typecheck) fails here when a type
// expects a field or a type the API does not send. JSON imports widen string literals to
// string, so the check widens the types' literal unions the same way.
import { describe, expect, it } from "vitest";
import type {
  CaseView,
  CostView,
  Definition,
  FunnelDetail,
  LatencyView,
  Overview,
  OverviewView,
  PassageTrace,
  QualityView,
  ReliabilityView,
  CitationsView,
  ModelsView,
  RunListing,
  SelectionCase,
  SelectionView,
  ThresholdsCaseView,
  ThresholdsView,
  TraceView,
  TransitionView,
} from "./types";
import caseSample from "./contract/case.json";
import caseSynthetic from "./contract/case_synthetic.json";
import cost from "./contract/cost.json";
import definitions from "./contract/definitions.json";
import funnelPart from "./contract/funnel_part.json";
import funnelPartSynthetic from "./contract/funnel_part_synthetic.json";
import latency from "./contract/latency.json";
import overview from "./contract/overview.json";
import overviewFiltered from "./contract/overview_filtered.json";
import passage from "./contract/passage.json";
import passageSynthetic from "./contract/passage_synthetic.json";
import quality from "./contract/quality.json";
import reliability from "./contract/reliability.json";
import reliabilitySynthetic from "./contract/reliability_synthetic.json";
import citations from "./contract/citations.json";
import citationsSynthetic from "./contract/citations_synthetic.json";
import runs from "./contract/runs.json";
import models from "./contract/models.json";
import selection from "./contract/selection.json";
import selectionCase from "./contract/selection_case.json";
import step1 from "./contract/step1_overview.json";
import thresholds from "./contract/thresholds.json";
import thresholdsCase from "./contract/thresholds_case.json";
import trace from "./contract/trace.json";
import transition from "./contract/transition.json";
import transitionSynthetic from "./contract/transition_synthetic.json";

type Widen<T> = T extends string
  ? string
  : T extends boolean
    ? boolean
    : T extends number
      ? number
      : T extends readonly (infer U)[]
        ? Widen<U>[]
        : T extends object
          ? { [K in keyof T]: Widen<T[K]> }
          : T;

// Each assignment is the check: a missing field or a wrong type is a compile error.
const checked = {
  runs: runs satisfies Widen<{ runs: RunListing[] }>,
  definitions: definitions satisfies Widen<Record<string, Definition>>,
  overview: overview satisfies Widen<OverviewView>,
  overviewFiltered: overviewFiltered satisfies Widen<OverviewView>,
  quality: quality satisfies Widen<QualityView>,
  trace: trace satisfies Widen<TraceView>,
  transition: transition satisfies Widen<TransitionView>,
  transition_synthetic: transitionSynthetic satisfies Widen<TransitionView>,
  latency: latency satisfies Widen<LatencyView>,
  cost: cost satisfies Widen<CostView>,
  reliability: reliability satisfies Widen<ReliabilityView>,
  reliabilitySynthetic: reliabilitySynthetic satisfies Widen<ReliabilityView>,
  citations: citations satisfies Widen<CitationsView>,
  citationsSynthetic: citationsSynthetic satisfies Widen<CitationsView>,
  case: caseSample satisfies Widen<CaseView>,
  caseSynthetic: caseSynthetic satisfies Widen<CaseView>,
  passage: passage satisfies Widen<PassageTrace>,
  passageSynthetic: passageSynthetic satisfies Widen<PassageTrace>,
  funnelPart: funnelPart satisfies Widen<FunnelDetail>,
  funnelPartSynthetic: funnelPartSynthetic satisfies Widen<FunnelDetail>,
  selection: selection satisfies Widen<SelectionView>,
  models: models satisfies Widen<ModelsView>,
  thresholds: thresholds satisfies Widen<ThresholdsView>,
  thresholdsCase: thresholdsCase satisfies Widen<ThresholdsCaseView>,
  selectionCase: selectionCase satisfies Widen<SelectionCase>,
  step1: step1 satisfies Widen<Overview>,
};

describe("the read API's samples", () => {
  it("are present for every payload the dashboard reads", () => {
    for (const [name, sample] of Object.entries(checked)) {
      expect(sample, name).toBeTruthy();
    }
  });
});
