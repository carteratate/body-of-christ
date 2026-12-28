# services/api/app/rag/pipelines/registry.py
"""Named pipeline configurations.

Naming:
`<hyde|nohyde|hyde6>[_nolex]_<rerank>[_rrf<k>][_seats<min>[t<total>]][_ftsminmatch][_named][_arranged]`.
The axes configured here — which retrieval paths run and how keyword search matches,
which rerankers (and, for Luna, which model and reasoning effort), how the paths are
fused, and how many candidates reach the terminal listwise call — let the eval harness (`scripts/run_eval_suite.py`) A/B
any two by name.

Enrichment is deliberately NOT an axis: whether a candidate has an annotation is a
property of the data, checked per candidate, so a single query spanning enriched and
unenriched collections works without a separate pipeline.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass

from app.rag.steps.arrange import ArrangeConfig
from app.rag.steps.budget import TerminalSeats
from app.rag.steps.citation_retrieval import CitationConfig
from app.rag.steps.named_passages import NamingConfig
from app.rag.steps.retrieve_fts import FTS_MODES, FtsMode
from app.rag.steps.rerank import FastlaneRerankConfig, RerankConfig


@dataclass(frozen=True)
class RetrievalConfig:
    """Which retrieval paths contribute candidate lists to RRF.

    `fts` exists to answer one question — how much does the lexical path contribute?
    It is an ablation control, not a production option.
    """

    hyde: bool = True
    fts: bool = True
    # Pin the per-strategy retrieval limit instead of deriving it from the active
    # path count. Only for controlled ablations: `retrieval_k` scales k up when a
    # path is removed (3 paths -> k=50, 2 paths -> k=60), so a no-FTS pipeline would
    # also search each remaining dense path 20% deeper — changing two variables and
    # measuring neither. Pinning k to the control's value isolates the FTS effect.
    retrieval_k_override: int | None = None
    # Rank-bias constant for the RRF merge. None uses `settings.rrf_k`. Per-pipeline
    # so two arms can differ in k alone: k decides the rank at which agreement
    # between paths stops beating one path's precision, and that trade-off was
    # picked by reasoning, never measured. Carried on the config (rather than read
    # from settings inside the step) so `dataclasses.asdict` puts it in the
    # methodology fingerprint automatically and the two arms stay segmentable.
    rrf_k: int | None = None
    # Evaluation-arm overrides for the Luna HyDE calls. None means the production
    # default (`settings.hyde_luna_model` / `settings.hyde_genre_luna_model`). They
    # apply only when the corresponding provider setting is "luna".
    hyde_luna_model: str | None = None
    hyde_genre_luna_model: str | None = None
    # Which independent HyDE draw an arm uses in shared evaluation. HyDE is
    # sampled, so two arms that differ only here measure HyDE's own run-to-run
    # noise: the floor a HyDE-model change has to clear. No effect on live search,
    # where every run samples fresh.
    hyde_sample: int = 0
    # How the question is matched against `search_vector` (issue #233; modes in
    # `retrieve_fts`). "and" is today's plainto_tsquery, which finds nothing for
    # most questions; "min_match" keeps passages holding at least half the terms.
    fts_mode: FtsMode = "and"
    # Quantized vector search (Qdrant `quantization` search params). None uses
    # `settings.qdrant_oversampling` / `settings.qdrant_rescore`. Per-pipeline like
    # `rrf_k`, so an evaluation arm can compare oversampling factors or turn rescoring
    # off; they change nothing against a collection without quantization.
    qdrant_oversampling: float | None = None
    qdrant_rescore: bool | None = None
    # The direct-vector path: the question's own embedding searched in Qdrant. Like
    # `fts`, an ablation control for the path-subset arms (#695 experiment 3), not a
    # production option. Off, the question is not embedded at all.
    query: bool = True

    def __post_init__(self) -> None:
        if not (self.query or self.hyde or self.fts):
            raise ValueError("a retrieval needs at least one path (query, hyde or fts)")
        # `settings.rrf_k` is validated by pydantic and no request field reaches
        # rrf_k, so a hand-edited literal here is the only way a bad value gets in
        # — and it fails silently: `_rrf_merge` takes a per-family `max` against
        # 0.0, so a negative k clamps every score to zero and leaves the ordering
        # arbitrary rather than raising. Guarded because the person pinning k is
        # running an ablation, and would read that as a result.
        if self.rrf_k is not None and self.rrf_k <= 0:
            raise ValueError(f"rrf_k must be positive, got {self.rrf_k}")
        if self.qdrant_oversampling is not None and not (
                math.isfinite(self.qdrant_oversampling) and self.qdrant_oversampling >= 1.0):
            raise ValueError(
                f"qdrant_oversampling must be finite and at least 1.0, got {self.qdrant_oversampling}")
        if self.fts_mode not in FTS_MODES:
            raise ValueError(f"unknown fts_mode {self.fts_mode!r}")


@dataclass(frozen=True)
class PipelineConfig:
    name: str
    retrieval: RetrievalConfig
    rerank: RerankConfig
    # Evaluation only (#728): citation-directed retrieval. None in every PIPELINES entry.
    citation: CitationConfig | None = None
    # Two-call ranking (Experiment 011), for a search where the site picks the amount: the
    # listwise call only rates, and a second call picks and orders the list. A search that
    # sends a quota ignores it and ranks as the same pipeline without it.
    two_calls: ArrangeConfig | None = None
    # Passages a model names join what the first of the two calls rates (Experiment 017).
    naming: NamingConfig | None = None

    def __post_init__(self) -> None:
        if self.two_calls is not None and self.rerank.llm_provider != "luna":
            raise ValueError(f"{self.name}: two-call ranking needs the Luna listwise call")
        if self.naming is not None and self.two_calls is None:
            raise ValueError(f"{self.name}: named passages need two-call ranking")


def _p(name: str, *, hyde: bool = True, fts: bool = True,
       cohere: bool = False, llm: str | None = None,
       k: int | None = None, rrf_k: int | None = None,
       hyde_model: str | None = None, genre_model: str | None = None,
       hyde_sample: int = 0, fts_mode: FtsMode = "and",
       llm_model: str | None = None, effort: str | None = None,
       seats: TerminalSeats | None = None,
       oversampling: float | None = None,
       rescore: bool | None = None,
       two_calls: ArrangeConfig | None = None,
       naming: NamingConfig | None = None) -> PipelineConfig:
    return PipelineConfig(
        name=name,
        retrieval=RetrievalConfig(
            hyde=hyde, fts=fts, retrieval_k_override=k, rrf_k=rrf_k,
            hyde_luna_model=hyde_model, hyde_genre_luna_model=genre_model,
            hyde_sample=hyde_sample, fts_mode=fts_mode,
            qdrant_oversampling=oversampling, qdrant_rescore=rescore,
        ),
        rerank=RerankConfig(
            use_cohere=cohere, llm_provider=llm,
            llm_model=llm_model, llm_reasoning_effort=effort,
            terminal_seats=seats,
        ),
        two_calls=two_calls,
        naming=naming,
    )


# Every pipeline runs Cohere, alone or followed by one listwise LLM call. The
# single-stage LLM arms (`hyde_haiku`, `nohyde_haiku`, `hyde_luna`, and the RRF-k
# ablation `hyde_luna_rrf60` built on them) were removed in October 2026 with the
# pointwise reranker; `rrf_k` stays an axis any Cohere arm can pin.
PIPELINES: dict[str, PipelineConfig] = {
    # Cohere alone, terminal.
    "hyde_cohere":         _p("hyde_cohere", cohere=True),
    "nohyde_cohere":       _p("nohyde_cohere", hyde=False, cohere=True),
    # Cohere per collection -> one global listwise LLM call.
    "hyde_cohere_haiku":   _p("hyde_cohere_haiku", cohere=True, llm="haiku"),
    "hyde_cohere_luna":    _p("hyde_cohere_luna", cohere=True, llm="luna"),
    "nohyde_cohere_haiku": _p("nohyde_cohere_haiku", hyde=False, cohere=True, llm="haiku"),
    # Lexical ablation: dense-only retrieval, to measure what FTS contributes.
    # k pinned to what hyde_cohere_haiku (its control) derives, so the only
    # difference between the two is the presence of the FTS path.
    "hyde_nolex_cohere_haiku": _p(
        "hyde_nolex_cohere_haiku", fts=False, cohere=True, llm="haiku", k=50,
    ),
    # Luna-model arms, each against `hyde_cohere_luna`. Production and its HyDE-
    # sample twin deliberately read the deployment's settings — they ARE production.
    # Every other arm pins each Luna model and effort it runs, so its meaning does
    # not move if a deployment default changes.
    # HyDE noise floor: production, but its own HyDE draw.
    "hyde_cohere_luna_hydesample": _p(
        "hyde_cohere_luna_hydesample", cohere=True, llm="luna", hyde_sample=1,
    ),
    # HyDE passages on 6; genre pick and reranker held at what production ran until
    # its reranker moved to gpt-6-luna.
    "hyde6_cohere_luna": _p(
        "hyde6_cohere_luna", cohere=True, llm="luna", hyde_model="gpt-6-luna",
        genre_model="gpt-5.6-luna", llm_model="gpt-5.6-luna", effort="medium",
    ),
    # Everything on 6: passages, genre pick, and the reranker at medium / at low.
    "hyde6_cohere_luna6": _p(
        "hyde6_cohere_luna6", cohere=True, llm="luna", hyde_model="gpt-6-luna",
        genre_model="gpt-6-luna", llm_model="gpt-6-luna", effort="medium",
    ),
    "hyde6_cohere_luna6_low": _p(
        "hyde6_cohere_luna6_low", cohere=True, llm="luna", hyde_model="gpt-6-luna",
        genre_model="gpt-6-luna", llm_model="gpt-6-luna", effort="low",
    ),
    # Issue #235: production's quota+3 keep and 40-seat cap leave about 4-6 Cohere
    # candidates per collection for the listwise ranker on a 6-10 collection search.
    # seats10t80 is the chosen candidate: 80 seats split across the collections,
    # 10 to 25 each (1-3 collections: 25, 6: 13, 8-10: 10). In the depth study it
    # seated 89% of the deep run's final picks and a fixed 10 per collection 87%,
    # against production's 65%. The study seated at most 16
    # per collection, so the 17-25 seats given to 1-3 collection searches are
    # unmeasured (and cheap: such pools stayed near 25 under the 0.30 keep floor).
    "hyde_cohere_luna_seats10t80": _p(
        "hyde_cohere_luna_seats10t80", cohere=True, llm="luna",
        seats=TerminalSeats(minimum=10, total=80, maximum=25),
    ),
    # seats10t80 with its own HyDE draw: production's noise floor until #233.
    # hyde_cohere_luna_hydesample is the pre-#235 equivalent.
    "hyde_cohere_luna_seats10t80_hydesample": _p(
        "hyde_cohere_luna_seats10t80_hydesample", cohere=True, llm="luna",
        seats=TerminalSeats(minimum=10, total=80, maximum=25), hyde_sample=1,
    ),
    # Issue #233, production until Dec 2026, and still what production runs for a search
    # that sends a quota: seats10t80 with keyword search matching at least
    # half a question's terms instead of all of them. Made production without a judged
    # run (Carter, 13 Nov 2026); the coverage measurement is on the issue.
    "hyde_cohere_luna_seats10t80_ftsminmatch": _p(
        "hyde_cohere_luna_seats10t80_ftsminmatch", cohere=True, llm="luna",
        seats=TerminalSeats(minimum=10, total=80, maximum=25), fts_mode="min_match",
    ),
    # Experiment 011, production until Experiment 017: Luna rates every candidate without reasoning, then
    # Terra picks and orders the list (`steps/arrange.py`).
    "hyde_cohere_luna_seats10t80_ftsminmatch_arranged": _p(
        "hyde_cohere_luna_seats10t80_ftsminmatch_arranged", cohere=True, llm="luna",
        seats=TerminalSeats(minimum=10, total=80, maximum=25), fts_mode="min_match",
        two_calls=ArrangeConfig(),
    ),
    # Experiment 017, production since: the same, and Terra also names passages it knows,
    # which are rated beside what search found (`steps/named_passages.py`).
    "hyde_cohere_luna_seats10t80_ftsminmatch_named_arranged": _p(
        "hyde_cohere_luna_seats10t80_ftsminmatch_named_arranged", cohere=True, llm="luna",
        seats=TerminalSeats(minimum=10, total=80, maximum=25), fts_mode="min_match",
        two_calls=ArrangeConfig(), naming=NamingConfig(),
    ),
    # The quota-sending pipeline with its own HyDE draw: the noise floor any change to it
    # must clear. The two seats10t80 arms above are the pre-#233 pair.
    "hyde_cohere_luna_seats10t80_ftsminmatch_hydesample": _p(
        "hyde_cohere_luna_seats10t80_ftsminmatch_hydesample", cohere=True, llm="luna",
        seats=TerminalSeats(minimum=10, total=80, maximum=25), fts_mode="min_match",
        hyde_sample=1,
    ),
}


# --- Fastlane (#690): evaluation only, never offered to a search --------------------
#
# Eight arms, one bit each for HyDE, the dedicated reranker (Cohere) and the listwise
# LLM call: "000" is fusion alone, "111" every stage. Everything else is production's
# (keyword search on and matching half the terms, RRF k and Qdrant settings from the
# deployment, Luna at its default model and effort). They live here and not in
# PIPELINES, so no route, saved search or `run_eval_suite.py --pipelines` reaches them
# by name; the evaluation platform asks for them through `fastlane_arm`.
#
# Routes the production rule cannot express use `FastlaneRerankConfig`: "x00" ends at
# fusion and "x01" seats each collection's first `FASTLANE_LLM_SEATS` in RRF order for
# the listwise call. "x10" is Cohere alone (terminal, as `hyde_cohere`) and "x11" is
# production's Cohere -> listwise with its seats. A HyDE-off arm derives its retrieval
# depth from its path count, as `nohyde_cohere` does.
FASTLANE_LLM_SEATS = TerminalSeats(minimum=10, total=80, maximum=25)

# Production, pinned: the control every Fastlane comparison is read against. These arms
# always send a quota, for which production ignores its second ranking call, so the control
# is production without it. A test holds the two equal, so moving production fails until
# this is re-pinned on purpose, and holds "111" equal to it.
FASTLANE_CONTROL = PIPELINES["hyde_cohere_luna_seats10t80_ftsminmatch"]


def _fastlane(bits: str) -> PipelineConfig:
    hyde, cohere, listwise = (b == "1" for b in bits)
    retrieval = RetrievalConfig(hyde=hyde, fts=True, fts_mode="min_match")
    rerank = (RerankConfig if cohere else FastlaneRerankConfig)(
        use_cohere=cohere, llm_provider="luna" if listwise else None,
        terminal_seats=FASTLANE_LLM_SEATS if listwise else None,
    )
    return PipelineConfig(name=f"fastlane_{bits}", retrieval=retrieval, rerank=rerank)


FASTLANE_ARMS: dict[str, PipelineConfig] = {
    bits: _fastlane(bits)
    for bits in (f"{n:03b}" for n in range(8))
}


def _path_arm(bits: str) -> PipelineConfig:
    """Production's control with only the paths ``bits`` names (direct vector, HyDE,
    keyword), every other setting kept. k stays pinned at the control's three-path depth,
    so removing a path does not also deepen the others (`retrieval_k_override`)."""
    from app.config import settings
    from app.rag.steps.budget import retrieval_k

    query, hyde, fts = (b == "1" for b in bits)
    retrieval = dataclasses.replace(
        FASTLANE_CONTROL.retrieval, query=query, hyde=hyde, fts=fts,
        retrieval_k_override=retrieval_k(settings.cohere_max_pool, 3),
    )
    return dataclasses.replace(FASTLANE_CONTROL, name=f"paths_{bits}", retrieval=retrieval)


# The seven non-empty subsets of (direct vector, HyDE, keyword), named by those bits,
# e.g. "101" is direct vector and keyword without HyDE. "111" is the control with k
# pinned at the depth the control already uses. Kept out of PIPELINES like the Fastlane
# arms; resolve one with `path_arm`.
PATH_ARMS: dict[str, PipelineConfig] = {
    bits: _path_arm(bits) for bits in (f"{n:03b}" for n in range(1, 8))
}


def path_arm(bits: str) -> PipelineConfig:
    try:
        return PATH_ARMS[bits]
    except KeyError:
        raise ValueError(f"unknown path arm {bits!r}; expected one of {sorted(PATH_ARMS)}") from None


def fastlane_arm(bits: str) -> PipelineConfig:
    """A Fastlane arm by its bits (HyDE, Cohere, listwise), e.g. "101"; "control" for
    the pinned production arm."""
    if bits == "control":
        return FASTLANE_CONTROL
    try:
        return FASTLANE_ARMS[bits]
    except KeyError:
        raise ValueError(f"unknown Fastlane arm {bits!r}; expected one of "
                         f"{sorted(FASTLANE_ARMS)} or 'control'") from None


# --- citation-directed retrieval (#728), evaluation only ----------------------------------
#
# Every arm starts from production's control, so the only difference is the citations.
# Names: `cite_alone_<downstream>_c<cap>`, `cite_rrf_c<cap>`,
# `cite_cohere_<expand|sub>_c<cap>` and `cite_seats_<expand|sub>_c<cap>`, then the
# catalogue level and the proposer model, e.g. `cite_seats_sub_c8_A2_luna`. Kept out of
# PIPELINES like the Fastlane and path arms; resolve one with `citation_arm`.

CITATION_DEFAULT_CAP = {"alone": 25, "rrf": 8, "cohere_pool": 8, "listwise_seats": 8}
_CITE_MODES = {"alone": "alone", "rrf": "rrf", "cohere": "cohere_pool", "seats": "listwise_seats"}
_CITE_PLACEMENTS = {"expand": "expand", "sub": "substitute"}


# Configuration 1's four downstream choices, as the Fastlane arms that rerank that way.
_ALONE_ARMS = {"none": "000", "llm": "001", "cohere": "010", "both": "111"}


def citation_arm_name(citation: CitationConfig) -> str:
    short = {v: k for k, v in _CITE_MODES.items()}[citation.mode]
    parts = ["cite", short]
    if citation.downstream is not None:
        parts.append(citation.downstream)
    if citation.placement is not None:
        parts.append({v: k for k, v in _CITE_PLACEMENTS.items()}[citation.placement])
    parts += [f"c{citation.cap}", citation.level, citation.proposer_model]
    return "_".join(parts)


def citation_pipeline(citation: CitationConfig) -> PipelineConfig:
    rerank = (FASTLANE_ARMS[_ALONE_ARMS[citation.downstream]] if citation.downstream is not None
              else FASTLANE_CONTROL).rerank
    return dataclasses.replace(FASTLANE_CONTROL, name=citation_arm_name(citation), rerank=rerank,
                               citation=citation)


def citation_arm(name: str) -> PipelineConfig:
    """A citation arm by name (`cite_...`). The cap, level and model may be left off:
    `cite_rrf` is `cite_rrf_c8_A2_luna`."""
    parts = name.split("_")
    if len(parts) < 2 or parts[0] != "cite" or parts[1] not in _CITE_MODES:
        raise ValueError(f"not a citation arm: {name!r}")
    mode = _CITE_MODES[parts[1]]
    rest = parts[2:]
    downstream = placement = None
    if mode == "alone":
        if not rest:
            raise ValueError(f"{name!r}: configuration 1 needs a downstream choice (none, cohere, llm, both)")
        downstream, rest = rest[0], rest[1:]
    elif mode != "rrf":
        if not rest or rest[0] not in _CITE_PLACEMENTS:
            raise ValueError(f"{name!r}: needs a placement, expand or sub")
        placement, rest = _CITE_PLACEMENTS[rest[0]], rest[1:]
    cap = CITATION_DEFAULT_CAP[mode]
    if rest and rest[0].startswith("c") and rest[0][1:].isdigit():
        cap, rest = int(rest[0][1:]), rest[1:]
    level = "A2"
    if rest and rest[0] in ("A0", "A1", "A2"):
        level, rest = rest[0], rest[1:]
    model = "luna"
    if rest:
        model, rest = rest[0], rest[1:]
    if rest:
        raise ValueError(f"{name!r}: unexpected {'_'.join(rest)!r}")
    return citation_pipeline(CitationConfig(
        mode=mode, downstream=downstream, placement=placement, cap=cap,  # type: ignore[arg-type]
        level=level, proposer_model=model))  # type: ignore[arg-type]


# Every configuration at its default cap, level and model: 1 (four ways), 2a, 2b, 2c.
CITATION_ARMS: dict[str, PipelineConfig] = {
    p.name: p for p in (
        citation_arm(n) for n in (
            "cite_alone_none", "cite_alone_cohere", "cite_alone_llm", "cite_alone_both",
            "cite_rrf", "cite_cohere_expand", "cite_cohere_sub", "cite_seats_expand", "cite_seats_sub",
        )
    )
}
