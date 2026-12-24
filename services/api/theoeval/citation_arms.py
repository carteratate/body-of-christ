"""What a citation arm's name says (#728), read without importing the runner.

eval2b's registry names the arms `cite_alone_<downstream>_c<cap>`, `cite_rrf_c<cap>`,
`cite_cohere_<expand|sub>_c<cap>` and `cite_seats_<expand|sub>_c<cap>`, then the catalogue
level and the proposer model (`app/rag/pipelines/registry.py`, `citation_arm_name`). The cap,
level and model may be left off; the defaults are the registry's.

**Budget.** Screening ranks same-budget and bigger-pool setups apart, never in one list
(`docs/eval/citation-screening.md`, gate 3). Configuration 1 and 2a never read more candidates
than production, and `sub` replaces candidates one for one: same budget. `expand` adds
candidates on top: bigger pool.
"""

from __future__ import annotations

from dataclasses import dataclass

_MODES = {"alone": "alone", "rrf": "rrf", "cohere": "cohere_pool", "seats": "listwise_seats"}
_PLACEMENTS = {"expand": "expand", "sub": "substitute"}
DEFAULT_CAP = {"alone": 25, "rrf": 8, "cohere_pool": 8, "listwise_seats": 8}
DOWNSTREAMS = ("none", "cohere", "llm", "both")
LEVELS = ("A0", "A1", "A2")

SAME_BUDGET = "same budget"
BIGGER_POOL = "bigger pool"


@dataclass(frozen=True)
class CitationArm:
    mode: str  # alone | rrf | cohere_pool | listwise_seats
    downstream: str | None  # configuration 1 only
    placement: str | None  # 2b and 2c only: expand | substitute
    cap: int
    level: str
    model: str

    @property
    def configuration(self) -> str:
        return {"alone": "1", "rrf": "2a", "cohere_pool": "2b", "listwise_seats": "2c"}[self.mode]

    @property
    def budget(self) -> str:
        return BIGGER_POOL if self.placement == "expand" else SAME_BUDGET

    def meaning(self) -> str:
        """The arm in plain words, for every view that names it."""
        where = {
            "alone": "the cited passages are the only candidates (nothing else is searched), "
                     + {"none": "kept in the order cited",
                        "cohere": "reordered by Cohere",
                        "llm": "picked by the AI final pick",
                        "both": "reordered by Cohere, then picked by the AI final pick"}[self.downstream or "both"],
            "rrf": "the cited passages join the merge of the normal search's lists",
            "cohere_pool": "the cited passages go straight into Cohere's reorder"
                           + (", replacing the same number of other candidates" if self.placement == "substitute"
                              else ", added on top of the usual candidates"),
            "listwise_seats": "the cited passages get places kept for them in the AI final pick even when Cohere "
                              "would have cut them"
                              + (", replacing the lowest-scored places" if self.placement == "substitute"
                                 else ", added on top"),
        }[self.mode]
        help_ = {"A0": "from its own memory", "A1": "with a list of our works",
                 "A2": "with a list of our works and their contents"}[self.level]
        return (f"setup {self.configuration}: the {self.model} AI model names passages {help_}; {where}; at most "
                f"{self.cap} "
                f"cited passages ({self.budget})")


def parse(name: str | None) -> CitationArm | None:
    """The citation arm a pipeline name describes, or None when it is not one."""
    parts = (name or "").split("_")
    if len(parts) < 2 or parts[0] != "cite" or parts[1] not in _MODES:
        return None
    mode = _MODES[parts[1]]
    rest = parts[2:]
    downstream = placement = None
    if mode == "alone":
        if not rest or rest[0] not in DOWNSTREAMS:
            return None
        downstream, rest = rest[0], rest[1:]
    elif mode in ("cohere_pool", "listwise_seats"):
        if not rest or rest[0] not in _PLACEMENTS:
            return None
        placement, rest = _PLACEMENTS[rest[0]], rest[1:]
    cap = DEFAULT_CAP[mode]
    if rest and rest[0].startswith("c") and rest[0][1:].isdigit():
        cap, rest = int(rest[0][1:]), rest[1:]
    level = "A2"
    if rest and rest[0] in LEVELS:
        level, rest = rest[0], rest[1:]
    if len(rest) > 1:
        return None  # the registry refuses anything after the model (one token, no underscore)
    model = rest[0] if rest else "luna"
    return CitationArm(mode=mode, downstream=downstream, placement=placement, cap=cap, level=level, model=model)
