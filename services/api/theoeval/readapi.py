"""A small, read-only API over exported runs, for the local dashboard (#688).

    cd services/api && .venv/bin/python -m theoeval serve     # http://127.0.0.1:8765

It reads only ``$THEOEVAL_HOME/runs/<run_id>/tables/*.parquet`` (``theoeval.export``) with
DuckDB, plus passage text: the run's own ``texts.jsonl`` first, then the committed fixtures'
(each line checked against its hash). Text is shown only for a ``live`` passage; an
excerpt-only passage shows its whole stored passage, never more. Every route is a
GET; nothing is written, nothing calls a model or the network, and a run id must match the
run-id pattern and name a directory under the runs root, so no request reaches another
file. It binds to 127.0.0.1 unless told otherwise.

``/explore`` rescores a run under a profile given in the query string. It recomputes from
the same records with the same code (``scoring_run``) as the frozen scores, writes nothing,
and every answer says ``"exploratory": true``.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
from collections import defaultdict
from dataclasses import asdict
from functools import cached_property
from pathlib import Path
from statistics import median
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from theoeval import corpus_counts, funnel
from theoeval.artifacts import default_home
from theoeval.export import TABLES, columns, connect, sql_path
from theoeval.fixture_build import FIXTURES
from theoeval.hashing import sha256
from theoeval.plain import add_plain, arm_meaning
from theoeval.records import Attempt, Case, Judgment, Manifest, Passage, ProviderSpan, StageEvent
from theoeval.scoring import ORIGINAL, PROFILES, Profile
from theoeval.scoring_run import (
    case_pools,
    displayed,
    passage_grades,
    score_attempts,
    score_run,
    set_grades,
)

logger = logging.getLogger(__name__)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
CUTS = ("dropped", "merged", "not_selected")

DEFINITIONS: dict[str, dict[str, str]] = {
    "Q": {"name": "Composite quality", "formula": "Q = wR·R + wY·Y + wP·P + wC·C + wH·H",
          "scope": "One displayed result; repetitions averaged, then questions weighted equally.",
          "range": "0-100; undefined without a set judgment or with an unjudged displayed card."},
    "R": {"name": "Ranked quality", "formula": "100 × nDCG@10: Σ(2^r − 1)/log2(i+1) over the first ten cards' raw grades, "
          "divided by the best such sum from the case's judged pool (every passage any arm saw).",
          "scope": "Display order as shown; missing slots earn zero.", "range": "0-100; undefined when the pool holds no relevant passage."},
    "Y": {"name": "Valuable yield", "formula": "V = Σ yield value of each card's grade [0,0,0.2,0.6,1]; Y = 100 × (1 − e^(−V/4)). "
          "A card shown with attached material uses its grade as shown (displayed-context), in place of its raw grade.",
          "scope": "A repeated passage earns nothing after its first card.", "range": "0-100"},
    "P": {"name": "Signal", "formula": "Original: 100 × mean signal value [0,0,0.5,1,1]. Position: 100 × Σ w(i)·value / Σ w(i), "
          "w(i) = 1/log2(i+1). A card shown with attached material uses its grade as shown, in place of its raw grade.", "scope": "All displayed cards.", "range": "0-100"},
    "C": {"name": "Complementarity", "formula": "25 × the set judge's complementarity grade (0-4).",
          "scope": "The ordered displayed set.", "range": "0-100"},
    "H": {"name": "Holistic usefulness", "formula": "25 × the set judge's holistic grade (0-4).",
          "scope": "The ordered displayed set.", "range": "0-100"},
    "ndcg3": {"name": "nDCG@3", "formula": "R's formula cut at three cards.", "scope": "Display order.", "range": "0-100"},
    "ndcg5": {"name": "nDCG@5", "formula": "R's formula cut at five cards.", "scope": "Display order.", "range": "0-100"},
    "base": {"name": "First-three points", "formula": "wR·R + wY·Y + wP·P: the part set judgments do not touch.",
             "scope": "As Q.", "range": "0-75 at the default weights"},
    "latency": {"name": "End-to-end time", "formula": "Attempt finished_at − started_at.",
                "scope": "Fixture runs carry the spec's hand-written timings, not measurements.", "range": "ms"},
    "first_backend_result": {"name": "Time to first retrieval result", "formula": "Median, over latency-eligible "
                             "attempts with retrieval spans, of the first retrieval span's end after the first span.",
                             "scope": "Live runs record paid calls only, so it is unknown there.", "range": "ms"},
    "first_strong_displayed": {"name": "Time to first strong card", "formula": "Median attempt time over attempts "
                               "that displayed a grade 3+ card; ranking's end, when every card is sent together.",
                               "scope": "A lower bound: no card lookups, no browser drawing.", "range": "ms"},
    "latency_p95": {"name": "95th-percentile time", "formula": "Nearest-rank 95th percentile of end-to-end times.",
                    "scope": "Latency-eligible attempts of the arm.", "range": "ms"},
    "critical_path": {"name": "Critical path", "formula": "Last span end − first span start, following the chain of "
                      "spans each waited on. Parallel durations are never summed.", "scope": "One attempt.", "range": "ms"},
    "cost_per_attempt": {"name": "Estimated cost per attempt", "formula": "Σ usage × pinned unit price ÷ attempts.",
                         "scope": "Every attempt, failures included; an estimate, not spend.", "range": "USD"},
    "cost_estimate": {"name": "Estimated standalone cost", "formula": "Σ usage × the run's pinned unit prices.",
                      "scope": "Every span of the arm's attempts.", "range": "USD"},
    "cost_shared": {"name": "Reused retrieval in the estimate",
                    "formula": "Σ standalone cost of the arm's shared copies (cache_hit spans).",
                    "scope": "Retrieval bought once and replayed by this arm's attempts; no money spent.",
                    "range": "USD"},
    "cost_per_success": {"name": "Cost per success", "formula": "Estimated cost of all attempts ÷ completed attempts.",
                         "scope": "Failures' cost counts; their results do not.", "range": "USD"},
    "spend": {"name": "Spend", "formula": "Σ cost of paid spans.", "scope": "Actual dollars; fakes and subscription "
              "judging are never production dollars.", "range": "USD"},
    "reliability": {"name": "First-attempt success", "formula": "Completed first attempts ÷ first attempts.",
                    "scope": "Retries and fallbacks are reported, never hidden.", "range": "0-1"},
    "experienced_success": {"name": "Experienced success", "formula": "Questions with a completed attempt ÷ questions.",
                            "scope": "What a user got, retries included.", "range": "0-1"},
    "blocks": {"name": "Promotion blocks", "formula": "Count of attribution, voice, citation, access, rights and scope "
               "failures on display.", "scope": "Blocks promotion whatever Q says.", "range": "count"},
    "grade_histogram": {"name": "Displayed grades", "formula": "Cards shown at each grade; a repeat counts as 0.",
                        "scope": "Paired open questions.", "range": "count"},
    "strong_precision": {"name": "Strong precision", "formula": "Cards graded 3+ ÷ cards shown.",
                         "scope": "Per attempt, then averaged.", "range": "0-1"},
    "weak_burden": {"name": "Weak burden", "formula": "Cards graded 0-1 (or repeated) ÷ cards shown.",
                    "scope": "Per attempt, then averaged.", "range": "0-1"},
    "first_strong_rank": {"name": "First strong rank", "formula": "Position of the first card graded 3+.",
                          "scope": "Attempts that showed one.", "range": "1-"},
    "reciprocal_rank": {"name": "Reciprocal rank", "formula": "1 ÷ first strong rank; 0 when none.",
                        "scope": "Per attempt, then averaged.", "range": "0-1 (1 = the first card; not a share)"},
    "known_recall": {"name": "Known recall", "formula": "Strong passages shown ÷ strong passages in the judged pool.",
                     "scope": "Recall against known judged evidence only.", "range": "0-1"},
    "paired_diff": {"name": "Paired difference", "formula": "Mean of Q(arm) − Q(baseline) over paired questions, with "
                    "a 95% bootstrap interval resampling whole families.", "scope": "Paired open questions.",
                    "range": "points"},
    "transition.efficiency": {"name": "Selection efficiency", "formula": "Gain kept ÷ best gain reachable from the same "
                              "input under the same per-collection limits (gain 2^g − 1).",
                              "scope": "Macro-averaged over questions where defined.", "range": "0-1"},
    "transition.topk_efficiency": {"name": "Keep-incoming-top-k efficiency", "formula": "Gain of the incoming top k "
                                   "by rank ÷ the same legal best.", "scope": "The bypass to compare with.", "range": "0-1"},
    "transition.cap_cost": {"name": "Cap cost", "formula": "1 − legal best ÷ unconstrained best k.",
                            "scope": "What the per-collection limit cost.", "range": "0-1"},
    "transition.strong_survival": {"name": "Strong survival", "formula": "Grade 3+ passages kept ÷ grade 3+ in.",
                                   "scope": "Macro-averaged.", "range": "0-1"},
    "transition.grade4_survival": {"name": "Grade-4 survival", "formula": "Grade 4 kept ÷ grade 4 in.",
                                   "scope": "Macro-averaged.", "range": "0-1"},
    "transition.low_removed": {"name": "Low grades removed", "formula": "Grade 0-1 cut ÷ grade 0-1 in.",
                               "scope": "Macro-averaged.", "range": "0-1"},
}
DEFINITIONS.update({
    "judge_done": {"name": "Judge jobs done", "formula": "Jobs whose last try ended valid, uncertain or abstained "
                   "÷ jobs planned.", "scope": "This run's judge queue (judge_jobs.jsonl, judge_events.jsonl).",
                   "range": "0-1"},
    "judge_left": {"name": "Judge jobs left", "formula": "Jobs never tried, stopped by a subscription limit, or "
                   "dispatched with no outcome yet.", "scope": "Exhausted jobs (out of tries) are counted apart.",
                   "range": "count"},
    "judge_failed_tries": {"name": "Failed tries", "formula": "Tries that ended invalid, in a backend error or "
                           "interrupted: the ones the retry cap counts.", "scope": "A subscription limit is not a "
                           "failed try.", "range": "count"},
    "pool_coverage": {"name": "Pool coverage", "formula": "Pool entries with a valid raw grade ÷ pool entries.",
                      "scope": "Only this run's completed tries under the current passage rubric; an unjudged entry "
                               "is unknown, never 0.", "range": "0-1"},
})
for _k in ("n_in", "n_out", "unjudged_in", "unjudged_out", "grade4_in", "grade4_out", "strong_in", "strong_out"):
    DEFINITIONS[f"transition.{_k}"] = {"name": _k.replace("_", " "), "formula": "Count per question.",
                                       "scope": "Macro-averaged over questions where defined.", "range": "count"}
DEFINITIONS.update({
    "transition.redundant_out": {
        "name": "Repeats kept", "formula": "Kept passages whose text repeats another kept passage; at display also "
        "the cards the set judge labelled repetition.", "scope": "Summed across collections, then averaged over "
        "questions. Not reported for retrieval.", "range": "count"},
    "stage_cost": {"name": "Stage cost", "formula": "Estimated standalone cost of the stage's provider calls ÷ "
                   "attempts with provider calls.", "scope": "Provider-call stages (HyDE's embedding is under "
                   "embed). Unknown when no call is priced.", "range": "usd"},
    "stage_critical_delay": {"name": "Time on the critical path", "formula": "Duration of the stage's calls that "
                             "lie on the attempt's critical path ÷ attempts with provider calls.",
                             "scope": "Parallel calls off the critical path add nothing.", "range": "ms"},
    "bypass_q_delta": {"name": "Score gained by the stage", "formula": "Mean over paired questions of this arm's "
                       "Q minus the matched bypass arm's Q.", "scope": "The bypass differs only in this stage.",
                       "range": "-100 to 100"},
    "bypass_cost_delta": {"name": "Cost of the stage", "formula": "Estimated cost per attempt minus the bypass "
                          "arm's, on the same questions.", "scope": "Unknown when either arm has no priced "
                          "calls.", "range": "usd"},
    "bypass_path_delta": {"name": "Delay of the stage", "formula": "Median critical path minus the bypass arm's, "
                          "on the same questions.", "scope": "Difference of medians, not a paired median.",
                          "range": "ms"},
})
for _k in (1, 3, 5, 10):
    DEFINITIONS[f"hit@{_k}"] = {"name": f"Hit@{_k}", "formula": f"Share of attempts with a card graded 3+ in the first {_k}.",
                                "scope": "Paired open questions.", "range": "0-1"}
# Citation-directed retrieval (#728, evaluation only): theoeval/citation_view.py.
DEFINITIONS.update({
    "cite_proposed": {"name": "Citations proposed", "formula": "Citations the proposer named ÷ searches with a "
                      "citation record.", "scope": "Zero citations is a normal answer.", "range": "count"},
    "cite_zero_share": {"name": "Searches with no citation", "formula": "Searches whose proposer named none ÷ "
                        "searches with a citation record.", "scope": "No fallback runs (Carter, #728).",
                        "range": "0-1"},
    "cite_admitted": {"name": "Cited passages admitted", "formula": "Distinct passages with status admitted (passed "
                      "the resolver, collections, scopes, visibility and cap) ÷ searches.",
                      "scope": "Per search, then averaged.", "range": "count"},
    "cite_found_by_retrieval": {"name": "Also found by retrieval", "formula": "Admitted passages a retrieval path "
                                "found too ÷ admitted passages with found_by_retrieval known.",
                                "scope": "Unknown for configuration 1, which retrieves nothing.", "range": "0-1"},
    "cite_new_strong": {"name": "New strong passages", "formula": "Admitted passages graded 3-4 that production did "
                        "not display for the question (never seen, or seen and cut) ÷ searches.",
                        "scope": "Against the baseline arm on the same question; ungraded passages excluded.",
                        "range": "count"},
    "cite_new_strong_shown": {"name": "New strong passages shown", "formula": "New strong passages this setup "
                              "displayed ÷ searches.", "scope": "As cite_new_strong, displayed only.",
                              "range": "count"},
    "cite_new_exceptional": {"name": "New exceptional passages", "formula": "New strong passages graded 4 ÷ "
                             "searches.", "scope": "As cite_new_strong, grade 4 only.", "range": "count"},
    "cite_q_delta": {"name": "Score against production", "formula": "Mean over questions both answered of this "
                     "arm's Q minus the baseline's Q.", "scope": "No interval here; the Quality view gives it.",
                     "range": "-100 to 100"},
    "cite_fallback_q_delta": {"name": "Score against production, with a fallback", "formula": "As cite_q_delta, "
                              "with the baseline's Q standing in where fewer than N visible passages resolved.",
                              "scope": "Retrospective: no fallback ran.", "range": "-100 to 100"},
    "cite_added_cost": {"name": "Cost added by citations", "formula": "Estimated cost of the citations and "
                        "citation_inject stages' calls ÷ searches with a priced call.",
                        "scope": "The run's fixed prices; unknown with no priced call.", "range": "usd"},
    "cite_proposer_ms": {"name": "Proposer time", "formula": "Median of the proposal's latency_ms.",
                         "scope": "The proposer's own time, as recorded.", "range": "ms"},
    "cite_time_delta": {"name": "Time against production", "formula": "Median attempt time minus the baseline's "
                        "median attempt time.", "scope": "Latency-eligible attempts; difference of medians.",
                        "range": "ms"},
    "cite_cost_delta": {"name": "Cost against production", "formula": "Mean estimated cost per attempt (every span) "
                        "minus the baseline's.", "scope": "The run's fixed prices; unpriced calls count as $0.",
                        "range": "usd"},
    "cite_shown_share": {"name": "Cards from citations", "formula": "Displayed cards that are admitted cited "
                         "passages ÷ displayed cards.", "scope": "Searches with a citation record.", "range": "0-1"},
    "cite_worked": {"name": "Searches that finished", "formula": "Completed attempts ÷ attempts.",
                    "scope": "Latest attempt per question and repetition.", "range": "0-1"},
})

add_plain(DEFINITIONS)  # every definition also says, in plain words, what it tells you


class NotFound(LookupError):
    pass


SELECTION = Path("derived") / "final_selection"  # final_selection/analysis.py writes it
TEXTS_FILE = "texts.jsonl"


def _read_texts(path: Path, out: dict[str, str], bad: set[str]) -> None:
    """Add ``path``'s texts to ``out``. A line whose text does not match its hash is never
    used: its hash goes in ``bad``. A line that cannot be read is skipped."""
    try:
        raw = path.read_bytes().splitlines()
    except OSError:
        return
    for b in raw:
        if not b:
            continue
        try:
            row = json.loads(b.decode("utf-8"))
            h, text = row["content_sha256"], row["content"]
        except (ValueError, KeyError, TypeError):  # bad UTF-8 or JSON is a ValueError: skip the line
            continue
        if not isinstance(h, str) or not isinstance(text, str):
            continue
        if sha256(text) != h:
            bad.add(h)
            continue
        out.setdefault(h, text)


def _fixture_texts() -> tuple[dict[str, str], set[str]]:
    out: dict[str, str] = {}
    bad: set[str] = set()
    for path in sorted(FIXTURES.glob(f"*/{TEXTS_FILE}")):
        _read_texts(path, out, bad)
    return out, bad


def text_for(p: dict[str, Any], texts: dict[str, str], bad: set[str]) -> tuple[str | None, str | None]:
    """(text, why it is withheld). Text is resolved locally by exact hash, shown only for a live
    passage, and for an excerpt-only passage is the whole stored passage (never more)."""
    if p.get("lifecycle") == "not recorded":
        return None, "this run saved no title or text for this passage: it was cut before the step that saves them"
    if p.get("lifecycle") != "live":
        return None, f"{p.get('lifecycle')} passage: its text is never shown"
    h = p.get("content_sha256")
    if h in texts:
        return texts[h], None
    if h in bad:
        return None, "the stored text does not match its hash"
    return None, "no passage text was saved for this passage in this run"


def profile_from(params: dict[str, Any]) -> Profile:
    """An exploratory profile from query parameters, starting from the named base profile."""
    base = PROFILES.get(params.get("base") or ORIGINAL.name)
    if base is None:
        raise ValueError(f"unknown base profile {params.get('base')!r}")
    weights = dict(base.weights)
    for k in weights:
        if params.get(k) not in (None, ""):
            v = float(params[k])
            if not 0 <= v <= 1:
                raise ValueError(f"weight {k} must be between 0 and 1")
            weights[k] = v
    signal = params.get("signal") or base.signal
    yield_scale = float(params["yield_scale"]) if params.get("yield_scale") not in (None, "") else base.yield_scale
    if not math.isfinite(yield_scale) or yield_scale <= 0:
        raise ValueError("yield_scale must be positive")
    return Profile(name="exploratory", weights=weights, signal=signal, yield_scale=yield_scale,
                   yield_values=base.yield_values, signal_values=base.signal_values, k=base.k)


# The frozen pool a run is scored against, per process: rebuilding it scans every run under the
# home, so it is kept until the choice or any judgments or judge-jobs file changes.
# One can take a gigabyte, so only the last few are kept.
_BASIS_CACHE: dict[tuple[Any, ...], tuple[Any, list[Any], dict[str, Any]]] = {}
_BASES_KEPT = 2
_BASIS_LOCK = threading.Lock()  # one is built at a time, for the same reason
# Who made the grades behind each of them, which is all the run list needs. Small, so all are kept.
_GRADERS_CACHE: dict[tuple[Any, ...], list[str]] = {}


def _judging_stamp(runs: Path) -> tuple[tuple[str, float], ...]:
    out = []
    for p in sorted(runs.glob("*/judg*.jsonl")):  # judgments.jsonl and judge_jobs.jsonl
        try:
            out.append((str(p), p.stat().st_mtime))
        except OSError:
            continue
    return tuple(out)


class RunReader:
    """One exported run, queried through DuckDB views over its Parquet tables."""

    def __init__(self, path: Path):
        self.path = path
        self._key: tuple[Any, ...] | None = None
        tables = path / "tables"
        self.con = connect()
        try:
            self.export = json.loads((tables / "export.json").read_text("utf-8"))
            for name, model in TABLES.items():
                path = tables / (name + ".parquet")
                if path.exists():
                    self.con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet({sql_path(path)})")
                else:  # exported before this table existed (cases, 2D): empty, with its columns
                    cols = ", ".join(f"{k} {'VARCHAR' if t == 'JSON' else t}" for k, t in columns(model).items())
                    self.con.execute(f"CREATE TABLE {name} ({cols})")
        except BaseException:
            self.con.close()
            raise

    def close(self) -> None:
        self.con.close()

    # -- rows and records ----------------------------------------------------------

    def rows(self, sql: str, params: list | None = None) -> list[dict[str, Any]]:
        cur = self.con.execute(sql, params or [])
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def records(self, table: str, model: type[BaseModel], where: str = "", params: list | None = None) -> list:
        cols = columns(model)
        out = []
        for row in self.rows(f"SELECT * FROM {table} {where}", params):
            raw = {k: (json.loads(v) if cols[k] == "JSON" and v is not None else v) for k, v in row.items()}
            out.append(model.model_validate(raw, context={"stored": True}))
        return out

    @cached_property
    def manifest(self) -> Manifest:
        return self.records("manifest", Manifest)[0]

    @cached_property
    def attempts(self) -> list[Attempt]:
        order = {a.arm_id: i for i, a in enumerate(self.manifest.arms)}
        rows = self.records("attempts", Attempt, "ORDER BY case_id, repetition, attempt_id")
        return sorted(rows, key=lambda a: (a.case_id, order.get(a.arm_id, len(order)), a.repetition))

    @cached_property
    def events(self) -> list[StageEvent]:
        return self.records("stage_events", StageEvent, "ORDER BY attempt_id, stage_seq, output_rank NULLS LAST")

    @cached_property
    def judgments(self) -> list[Judgment]:
        return self.records("judgments", Judgment)

    @cached_property
    def passage_records(self) -> dict[str, Passage]:
        return {p.passage_id: p for p in self.records("passages", Passage)}

    @cached_property
    def pools(self) -> dict[str, list[str]]:
        return case_pools(self.attempts, self.events, self.passage_records)

    def _basis_key(self, choice: dict[str, Any]) -> tuple[Any, ...]:
        if self._key is not None:  # one key for the reader's life, so a grade is never filed under a later one
            return self._key
        runs = self.path.parent
        try:
            pool_stamp = (runs.parent / "pools" / str(choice.get("pool"))).stat().st_mtime
        except OSError:
            pool_stamp = None  # a deleted pool is a new key, so the views notice at once
        self._key = (str(self.path), json.dumps(choice, sort_keys=True), _judging_stamp(runs), pool_stamp)
        return self._key

    def graders(self, own: list[str]) -> list[str]:
        """Who made the grades the scores use. ``own`` made the run's own."""
        from theoeval.cli_ops import read_frozen_choice

        try:
            choice = read_frozen_choice(self.path)
        except (OSError, ValueError):
            return own
        if choice is None:
            return own
        key = (*self._basis_key(choice), (self.path / "tables" / "export.json").stat().st_mtime)
        if (kept := _GRADERS_CACHE.get(key)) is None:
            frozen, basis, _ = self.scoring_basis
            if not frozen:
                return own
            # The passage grades the saved list counts, and every set grade (scoring reads set grades
            # from all the basis judgments, the run's own included), not the run's other own grades.
            counted = set(getattr(frozen, "counted", ()))
            for old in [k for k in list(_GRADERS_CACHE) if k[0] == key[0]]:
                _GRADERS_CACHE.pop(old, None)
            got = _GRADERS_CACHE[key] = sorted({str(j.backend) for j in basis if j.judgment_id in counted or j.task == "set"})
            return got
        return kept

    @cached_property
    def scoring_basis(self) -> tuple[Any, list[Any], dict[str, Any]]:
        with _BASIS_LOCK:
            return self._scoring_basis()

    def _scoring_basis(self) -> tuple[Any, list[Any], dict[str, Any]]:
        """Carter's review item 2: what every score of this run is measured against.
        (FrozenPool, or None for the run's own grades, or False when nothing may be scored; the
        judgments that grade; what the page says.) The frozen pool is the one ``theoeval score``
        recorded, so the dashboard and ``theoeval compare`` rank on the same graded passages."""
        from theoeval.artifacts import ArtifactError
        from theoeval.cli_ops import FROZEN_CHOICE, PoolChoiceError, frozen_pool_for, read_frozen_choice

        own = list(self.judgments)
        try:
            choice = read_frozen_choice(self.path)
        except (OSError, ValueError) as exc:
            return False, own, {"frozen": True, "label": None,
                                "note": f"The record of which fixed set of graded passages this run was scored "
                                        f"against ({FROZEN_CHOICE}) cannot be read ({exc}), so nothing is scored."}
        if choice is None:
            return None, own, {
                "frozen": False, "label": None,
                "note": "Scores use this run's own grades (when it has any). A ranking holds within this run; comparing its "
                        "scores with another run's may mislead, because each run's grades differ. To compare runs, "
                        "rescore them against one fixed set of graded passages (the theoeval score command)."}
        runs, key = self.path.parent, self._basis_key(choice)
        if (kept := _BASIS_CACHE.get(key)) is None:
            try:
                frozen, judgments, _ = frozen_pool_for(self.path.name, runs.parent, pool=choice["pool"],
                                                       version=choice["version"], rubric=choice["rubric"])
            except (PoolChoiceError, ArtifactError, OSError, ValueError, KeyError) as exc:
                return False, own, {"frozen": True, "label": choice.get("label"),
                                    "note": f"The fixed set of graded passages this run was scored against "
                                            f"('{choice.get('pool')}', version {choice.get('version')}) cannot be "
                                            f"read ({exc}), so nothing is scored."}
            if frozen.label != choice.get("label"):
                basis = (False, own, {"frozen": True, "label": choice.get("label"),
                                      "note": "The grades behind this run's fixed set of graded passages "
                                              f"('{choice['pool']}', version {choice['version']}) have changed since "
                                              "it was scored, so nothing is scored or ranked: run theoeval score "
                                              "on it again."})
            else:
                basis = (frozen, judgments, {
                    "frozen": True, "label": frozen.label,
                    "note": f"Scored against a fixed set of graded passages, '{choice['pool']}' (version "
                            f"{choice['version']}). Any other run scored against this same set can be compared with "
                            "this one fairly (the theoeval compare command does it)."})
            while len(_BASIS_CACHE) >= _BASES_KEPT:
                _BASIS_CACHE.pop(next(iter(_BASIS_CACHE)), None)
            kept = _BASIS_CACHE[key] = basis
        return kept

    @cached_property
    def basis_grades(self) -> tuple[dict[tuple[str, str], tuple[int, list[str]]], dict[str, list[str]]]:
        """(grades, case pools) keyed by this run's passage ids, from the scoring basis: the run's
        own grades, or the frozen pool's, mapped back from subject to passage id."""
        frozen, judgments, _ = self.scoring_basis
        if not frozen:
            return passage_grades(judgments) if frozen is None else {}, self.pools if frozen is None else {}
        pools, grades = frozen.inputs(self.passage_records, self.events)
        by_key: dict[str, list[str]] = defaultdict(list)
        for pid, p in self.passage_records.items():
            by_key[frozen.key(p)].append(pid)
        # An entry only another run found has no passage id here: it keeps its subject key, so it
        # still sets the ideal the diagnostics and gap reports measure against, as it does for Q.
        out_grades = {(c, pid): g for (c, k), g in grades.items() for pid in by_key.get(k, [k])}
        out_pools = {c: sorted({(by_key.get(k) or [k])[0] for k in ks}) for c, ks in pools.items()}
        return out_grades, out_pools

    def exclusions(self, profile: Profile = ORIGINAL) -> list[dict[str, Any]]:
        """Everything left out of a score or scored with a penalty, with its reason (the plan:
        disclose every exclusion): excluded attempts, flagged attempts, and questions left out of
        every arm's average because some arm has no score for them."""
        frozen, judgments, _ = self.scoring_basis
        scored = [] if frozen is False else score_attempts(self.attempts, self.events, judgments, profile,
                                                          self.passage_records, self.cases, frozen=frozen)
        out = [{"attempt_id": s.attempt.attempt_id, "arm_id": s.attempt.arm_id, "case_id": s.attempt.case_id,
                "reason": s.excluded} for s in scored if s.excluded]
        out += [{"attempt_id": s.attempt.attempt_id, "arm_id": s.attempt.arm_id, "case_id": s.attempt.case_id,
                 "reason": f"scored, flagged: {f}"} for s in scored for f in s.flags]
        has_q: dict[str, set[str]] = defaultdict(set)
        for s in scored:
            if s.components is not None and s.q(profile) is not None:
                has_q[s.attempt.case_id].add(s.attempt.arm_id)
        arms = [a.arm_id for a in self.manifest.arms]
        for case_id in dict.fromkeys(s.attempt.case_id for s in scored):
            lacking = [a for a in arms if a not in has_q[case_id]]
            if lacking and len(lacking) < len(arms):
                out.append({"attempt_id": None, "arm_id": None, "case_id": case_id,
                            "reason": f"left out for every setup, because these have no score for it: {', '.join(lacking)}"})
        return out

    @cached_property
    def grades(self) -> dict[tuple[str, str], tuple[int, list[str]]]:
        return passage_grades(self.judgments)

    # -- indicators ------------------------------------------------------------------

    def indicators(self) -> dict[str, Any]:
        """What in this run is not real, said on every view."""
        r = self.rows("""
            SELECT (SELECT list(DISTINCT source) FILTER (WHERE source IS NOT NULL) FROM attempts) AS sources,
                   (SELECT list(DISTINCT backend) FILTER (WHERE backend IS NOT NULL) FROM judgments) AS backends,
                   (SELECT list(DISTINCT billing) FILTER (WHERE billing IS NOT NULL) FROM provider_spans) AS billing
        """)[0]
        sources, backends, billing = (sorted(r[k] or []) for k in ("sources", "backends", "billing"))
        backends = self.graders(backends)
        notes = []
        if "fixture" in sources:
            notes.append("Practice data: the passages found, their scores and the timings are test data (written "
                         "for testing, or returned by stand-ins for the search services), not measured from a "
                         "real search.")
        if "replay" in sources:
            notes.append("Replayed: the searches repeat a recorded run, so the times do not show real speed.")
        if backends == ["synthetic"]:
            notes.append("Made-up grades: no judge read these passages; the grades were generated to test with.")
        elif "synthetic" in backends:
            notes.append("Made-up grades, in part: a judge made some of the grades the scores use, but others (such "
                         "as the grades of a whole set of cards) were generated to test with.")
        if billing == ["fake"]:
            notes.append("No real calls: every call to an AI or search service was simulated, and no money was spent.")
        if (self.path / SELECTION / "models.json").is_file():
            notes = [n for n in notes if not n.startswith("Replayed")] + [
                "Three kinds of number: a model's answers, times and costs come from requests to its provider; the lists were "
                "then chosen offline by production's own rules; a whole search's time and cost are estimates."]
        return {"fixture": "fixture" in sources, "replay": "replay" in sources,
                "synthetic_judgments": "synthetic" in backends, "sources": sources, "judge_backends": backends,
                "billing": billing, "mode": self.manifest.mode, "notes": notes,
                "final_selection": (self.path / SELECTION / "report.json").is_file(),
                "model_comparison": (self.path / SELECTION / "models.json").is_file(),
                "threshold_study": (self.path / SELECTION / "thresholds.json").is_file()}

    def _selection(self, name: str) -> dict[str, Any]:
        path = self.path / SELECTION / f"{name}.json"
        if name == "models" and not path.is_file():
            raise NotFound("this run compares no models; a comparison is made with: python -m theoeval.model_comparison "
                           "(docs/eval/model-comparison.md)")
        if name.startswith("thresholds") and not path.is_file():
            raise NotFound(f"this run has no saved threshold study{'' if name == 'thresholds' else ' for this question'}; make it with: "
                           f"python -m theoeval.threshold_study study --run {self.path.name}")
        if name in ("follow_up", "final_study") and not path.is_file():
            what, flag = ("follow-up study", "follow-up") if name == "follow_up" else ("final study", "final")
            raise NotFound(f"this run has no saved {what}; build the run with --{flag}, then make it with: "
                           f"python -m theoeval.final_selection {name.replace('_', '-')} --run {self.path.name}")
        if not path.is_file():
            raise NotFound("this run has no saved final-selection analysis" + ("" if name == "report" else f" for {name}")
                           + f"; make it with: python -m theoeval.final_selection analyse {self.path.name}")
        return json.loads(path.read_text("utf-8"))

    def selection(self) -> dict[str, Any]:
        """The final-selection study over all its questions (``final_selection/analysis.py``
        works it out and saves it; this only reads it)."""
        return {"run": self.run_summary(), "indicators": self.indicators(), "report": self._selection("report"),
                "stability": self._selection("stability") if (self.path / SELECTION / "stability.json").is_file() else None,
                "follow_up": (self.path / SELECTION / "follow_up.json").is_file(),
                "final_study": (self.path / SELECTION / "final_study.json").is_file(),
                "models": (self.path / SELECTION / "models.json").is_file()}

    def selection_thresholds(self, case_id: str | None = None) -> dict[str, Any]:
        """What ``threshold_study/study.py`` saved: every setup at every cut-off, or one question's passages."""
        study = self._selection("thresholds")
        out = {"run": self.run_summary(), "indicators": self.indicators()}
        if case_id is None:
            return {**out, "study": study}
        if case_id not in {q["case_id"] for q in study["questions"]}:
            raise NotFound(f"the threshold study has no question {case_id}")
        return {**out, "question": self._selection(f"thresholds/{case_id}"),
                "guide": {"grid": study["grid"], "place_kept_from": study["place_kept_from"], "losses": study["losses"],
                          "titles": {s["key"]: s["title"] for s in study["setups"]}}}

    def selection_models(self) -> dict[str, Any]:
        """The model comparison ``model_comparison/report.py`` saved, with the titles of the cards it names."""
        saved = self._selection("models")
        named = {c["passage_id"] for x in saved["comparisons"] for m in (*x["best"], *x["worst"]) for k in ("gained", "lost") for c in m[k]}
        report = self._selection("report")
        return {"run": self.run_summary(), "indicators": self.indicators(), "models": saved, "measures": report["measures"],
                "questions": [{k: q[k] for k in ("case_id", "question", "profile", "scores")} for q in report["questions"]],
                "references": {i: p.reference for i, p in self.passage_records.items() if i in named}}

    def selection_final_study(self) -> dict[str, Any]:
        """What ``final_selection/final_study.py`` saved, with the titles of the cards it names."""
        study = self._selection("final_study")
        named = {c["passage_id"] for x in study["comparisons"] for m in (*x["best"], *x["worst"]) for k in ("gained", "lost") for c in m[k]}
        named |= {c["passage_id"] for x in study["comparisons"] for g in x["collections_lost"] for c in g["cards"]}
        named |= {c["passage_id"] for g in study["guaranteed"].values() for c in g["list"]}
        return {"run": self.run_summary(), "indicators": self.indicators(), "study": study,
                "references": {i: p.reference for i, p in self.passage_records.items() if i in named}}

    def selection_follow_up(self) -> dict[str, Any]:
        """What ``final_selection/follow_up.py`` saved, with the titles of the cards it names."""
        study = self._selection("follow_up")
        named = {c["passage_id"] for s in study["guarantee"]["swaps"] for k in ("introduced", "displaced") for c in s[k]}
        return {"run": self.run_summary(), "indicators": self.indicators(), "study": study,
                "references": {i: p.reference for i, p in self.passage_records.items() if i in named}}

    def selection_weights(self, params: dict[str, Any]) -> dict[str, Any]:
        """The study's scores under other weights, worked out on request and never saved. The
        parts come from the saved analysis, so no grade, score or file changes."""
        from theoeval.final_selection import weights
        from theoeval.final_selection.arms import design_of

        report = self._selection("report")
        chosen = dict(weights.PRESETS["original"]["weights"])
        for k in chosen:
            if params.get(k) not in (None, ""):
                chosen[k] = float(params[k])
        data = weights.rows([self._selection(q["case_id"]) for q in report["questions"] if q["profile"] == "open"])
        arms = [a["arm_id"] for a in report["arms"]]
        return {"view": weights.view(data, arms, chosen, design_of(self.manifest)), "rows": data, "presets": weights.PRESETS, "margin": weights.MARGIN}

    def selection_case(self, case_id: str) -> dict[str, Any]:
        """One question of the study, with every candidate's text. A card's grade is the
        study's own (its judging runs), not the grade this run's score table uses."""
        if case_id not in self.cases:  # also keeps a path out of the file name
            raise NotFound(f"no question {case_id} in this run")
        report, question = self._selection("report"), self._selection(case_id)
        grades = {c["passage_id"]: c["grade"] for c in question["candidates"]}
        rows = self.passages(sorted(grades))
        return {"run": self.run_summary(), "indicators": self.indicators(), "question": question,
                "cards": {i: {**self._card(rows[i], case_id), "grade": g, "judgment_ids": []}
                          for i, g in grades.items() if i in rows},
                "guide": {k: report[k] for k in ("arms", "reference_arm", "measures", "fates", "judges", "baseline") if k in report},
                "cases": [{k: q[k] for k in ("case_id", "question", "profile", "complete")} for q in report["questions"]]}

    def run_summary(self) -> dict[str, Any]:
        m = self.manifest
        return {"run_id": m.run_id, "created_at": m.created_at.isoformat(), "mode": m.mode, "suite": m.suite,
                "git_sha": m.git_sha, "corpus_publication": m.corpus_publication, "metric_version": m.metric_version,
                "judge_version": m.judge_version, "collection_order": list(m.collection_order),
                "exported_at": self.export.get("exported_at")}

    # -- overview --------------------------------------------------------------------

    def overview(self) -> dict[str, Any]:
        scores = self.rows("SELECT * FROM scores")
        timing = {r["arm_id"]: r for r in self.rows("""
            SELECT arm_id,
                   count(*) AS attempts,
                   count(*) FILTER (WHERE completion = 'completed') AS completed,
                   count(*) FILTER (WHERE completion = 'degraded') AS degraded,
                   count(*) FILTER (WHERE completion IN ('failed', 'abandoned')) AS failed,
                   count(*) FILTER (WHERE repetition = 0 AND parent_attempt_id IS NULL) AS first_attempts,
                   list(epoch_ms(finished_at) - epoch_ms(started_at) ORDER BY attempt_id)
                       FILTER (WHERE finished_at IS NOT NULL AND latency_eligible) AS latencies_ms
            FROM attempts GROUP BY arm_id
        """)}
        spend = {r["arm_id"]: r for r in self.rows("""
            SELECT a.arm_id, sum(coalesce(s.cost_usd, 0)) AS spend_usd,
                   count(s.span_id) FILTER (WHERE NOT coalesce(s.cache_hit, false)) AS calls,
                   list(DISTINCT s.billing) FILTER (WHERE s.billing IS NOT NULL) AS billing
            FROM attempts a LEFT JOIN provider_spans s ON s.attempt_id = a.attempt_id GROUP BY a.arm_id
        """)}
        arms = []
        for arm in self.manifest.arms:
            t = timing.get(arm.arm_id, {})
            lat = sorted(t.get("latencies_ms") or [])
            by_profile = {}
            for s in scores:
                if s["arm_id"] == arm.arm_id and s["case_id"] is None:
                    by_profile[s["profile"]] = {
                        "value": s["value"], "eligible": s["eligible"], "missing": s["missing"],
                        "components": json.loads(s["components"] or "{}"), "pool_version": s["pool_version"],
                        "score_id": s["score_id"]}
            sp = spend.get(arm.arm_id, {})
            arms.append({
                "arm_id": arm.arm_id, "label": arm.label, "code": arm.code, "hyde": arm.hyde,
                "dedicated_rerank": arm.dedicated_rerank, "listwise_rerank": arm.listwise_rerank,
                "pipeline": arm.pipeline, "scores": by_profile,
                "latency_ms": {"median": median(lat) if lat else None, "p95": _p95(lat), "n": len(lat)},
                "spend_usd": float(sp.get("spend_usd") or 0), "provider_calls": sp.get("calls", 0),
                "billing": sorted(sp.get("billing") or []),
                "reliability": {k: t.get(k, 0) for k in ("attempts", "completed", "degraded", "failed", "first_attempts")},
            })
        cases = self.rows("""
            SELECT a.case_id, list(DISTINCT a.arm_id) AS arms, count(*) AS attempts
            FROM attempts a GROUP BY a.case_id ORDER BY a.case_id
        """)
        case_scores = defaultdict(dict)
        for s in scores:
            if s["case_id"] is not None:
                case_scores[s["case_id"]].setdefault(s["profile"], {})[s["arm_id"]] = s["value"]
        questions = self._questions()
        return {
            "run": self.run_summary(), "indicators": self.indicators(), "profiles": sorted({s["profile"] for s in scores}),
            "arms": arms, "exclusions": self.exclusions(),
            "cases": [{**c, "question": questions.get(c["case_id"]), "scores": case_scores.get(c["case_id"], {})}
                      for c in cases],
        }

    @cached_property
    def cases(self) -> dict[str, Case]:
        """The run's own Case records; a run exported before they were stored falls back to
        the committed fixture specs."""
        out = {c.case_id: c for c in self.records("cases", Case)}
        if not out:
            for spec in FIXTURES.glob("*/spec.json"):
                c = Case.model_validate(json.loads(spec.read_text("utf-8"))["case"])
                out[c.case_id] = c
        return out

    def _questions(self) -> dict[str, str]:
        return {k: c.question for k, c in self.cases.items()}

    def _case(self, case_id: str) -> dict[str, Any]:
        c = self.cases.get(case_id)
        if c is None:
            return {"case_id": case_id, "question": None}
        return {"case_id": c.case_id, "question": c.question, "intent": c.intent, "profile": c.profile,
                "tags": list(c.tags), "difficulty": c.difficulty, "category": c.category, "family_id": c.family_id}

    # -- question inspector ----------------------------------------------------------

    @cached_property
    def _text_store(self) -> tuple[dict[str, str], set[str]]:
        """The run's own texts.jsonl first, then the committed fixtures'."""
        out: dict[str, str] = {}
        bad: set[str] = set()
        _read_texts(self.path / TEXTS_FILE, out, bad)
        fx, fx_bad = _fixture_texts()
        for h, t in fx.items():
            out.setdefault(h, t)
        return out, (bad | fx_bad) - set(out)

    @property
    def texts(self) -> dict[str, str]:
        return self._text_store[0]

    def passages(self, ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
        rows = self.rows("SELECT * FROM passages" + (" WHERE passage_id IN (SELECT unnest(?))" if ids is not None else ""),
                         [ids] if ids is not None else None)
        return {r["passage_id"]: r for r in rows}

    @staticmethod
    def _bare(passage_id: str, collection: str | None) -> dict[str, Any]:
        """A passage only the events name. A live run saves the passages the merge passed on, so
        one a search found and the merge cut has no record: nothing but its id and collection."""
        return {**dict.fromkeys(Passage.model_fields), "passage_id": passage_id, "collection": collection,
                "lifecycle": "not recorded"}

    def _card(self, p: dict[str, Any], case_id: str, with_text: bool = True) -> dict[str, Any]:
        g = self.basis_grades[0].get((case_id, p["passage_id"]))
        out = {k: p[k] for k in ("passage_id", "document_id", "reference", "collection", "document_title", "author",
                                 "speaker", "voice", "date", "genre", "access", "lifecycle", "content_sha256")}
        out["grade"] = g[0] if g else None
        out["judgment_ids"] = g[1] if g else []
        if with_text:
            texts, bad = self._text_store
            out["text"], out["text_withheld"] = text_for(p, texts, bad)
            out["excerpt_only"] = p["access"] == "excerpt"
        return out

    @cached_property
    def _attached_index(self) -> dict[tuple[str, str], list[StageEvent]]:
        """(attempt, card) -> its ``attached`` events, built once per reader."""
        out: dict[tuple[str, str], list[StageEvent]] = defaultdict(list)
        for e in self.events:
            if e.decision == "attached" and e.attached_to:
                out[(e.attempt_id, e.attached_to)].append(e)
        return out

    def attached(self, attempt_id: str, case_id: str, card_id: str,
                 passages: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        """Context shown with a card, under the same text rules as the card. ``relation`` says
        what the CARD is (``stitch.attachment_relation``): ``answered_by`` (the card is an
        objection; these parts are the article's answer, shown below it) or ``answers`` (the
        card is a reply; this is the objection it answers, shown above it). Parts keep the order
        the trace lists them in."""
        out, seen = [], set()
        for e in self._attached_index.get((attempt_id, card_id), []):
            if e.passage_id in seen:
                continue
            seen.add(e.passage_id)
            p = passages.get(e.passage_id)
            if p is None:
                out.append({"passage_id": e.passage_id, "relation": e.relation, "missing": True})
                continue
            out.append({"relation": e.relation, "stage": e.stage, **self._card(p, case_id)})
        return out

    def case(self, case_id: str, profile: Profile | None = None) -> dict[str, Any]:
        attempts = [a for a in self.attempts if a.case_id == case_id]
        if not attempts:
            raise NotFound(f"no case {case_id} in run {self.manifest.run_id}")
        mine = {a.attempt_id for a in attempts}
        ids = list({e.passage_id for e in self.events if e.attempt_id in mine}
                   | {e.attached_to for e in self.events if e.attempt_id in mine and e.attached_to})
        passages = self.passages(ids)
        sets = set_grades(self.scoring_basis[1])  # the grades the scores use, never an example's beside them
        excluded: dict[str, list[str]] = defaultdict(list)
        for x in self.exclusions():
            if x["attempt_id"]:
                excluded[x["attempt_id"]].append(x["reason"])
        frozen = {(s["arm_id"], s["profile"]): s for s in self.rows(
            "SELECT * FROM scores WHERE case_id = ?", [case_id])}
        arms_by_id = {a.arm_id: a for a in self.manifest.arms}
        out_arms = []
        for a in attempts:
            shown = displayed(self.events, a.attempt_id)
            s = sets.get(a.displayed_set_hash or "")
            lost, answered = self.losses(a.attempt_id, case_id, passages), self._answered(a.attempt_id)
            for x in lost:
                x["cut"]["reason"] = funnel.reason_of(x["cut"]["reason"], answered)
            out_arms.append({
                "arm_id": a.arm_id, "label": arms_by_id[a.arm_id].label, "code": arms_by_id[a.arm_id].code,
                "meaning": arm_meaning(arms_by_id[a.arm_id]),
                "attempt_id": a.attempt_id, "repetition": a.repetition, "completion": a.completion, "source": a.source,
                "excluded": "; ".join(excluded[a.attempt_id]) or None,
                "displayed": [{"rank": i, **self._card(passages[p], case_id),
                               "attached": self.attached(a.attempt_id, case_id, p, passages)}
                              for i, p in enumerate(shown, start=1)],
                "lost": lost,
                "stages": self.stage_flow(a.attempt_id, case_id),
                "funnel": self.funnel(a, passages),
                "set": None if s is None else {"complementarity": s[0], "holistic": s[1], "judgment_ids": s[2]},
                "scores": {prof: {"value": r["value"], "components": json.loads(r["components"] or "{}"),
                                  "pool_version": r["pool_version"], "eligible": r["eligible"], "missing": r["missing"]}
                           for (arm, prof), r in frozen.items() if arm == a.arm_id},
            })
        pool = sorted(({"passage_id": pid, "grade": (self.basis_grades[0].get((case_id, pid)) or (None,))[0],
                        # A pool entry only another run found has no record here, only its subject.
                        "reference": passages.get(pid, {}).get("reference"),
                        "document_title": passages.get(pid, {}).get("document_title")
                        or "found only by another run judged into the same fixed set"}
                       for pid in self.basis_grades[1].get(case_id, [])), key=lambda r: (-(r["grade"] if r["grade"] is not None else -1), r["passage_id"]))
        return {"run": self.run_summary(), "indicators": self.indicators(), "case": self._case(case_id),
                "pool": pool, "corpus": self.corpus(case_id), "arms": out_arms}

    # -- the funnel (theoeval/funnel.py) ----------------------------------------------

    def corpus(self, case_id: str) -> dict[str, Any]:
        """The top of the funnel: how many passages each collection holds, and whether this
        question's own filters narrow that further."""
        c = self.cases.get(case_id)
        return {**corpus_counts.load(), "narrowed": bool(c and c.scopes)}

    @cached_property
    def _events_by_attempt(self) -> dict[str, list[StageEvent]]:
        out: dict[str, list[StageEvent]] = defaultdict(list)
        for e in self.events:
            out[e.attempt_id].append(e)
        return out

    def _collection_of(self, e: StageEvent) -> str:
        p = self.passage_records.get(e.passage_id)
        return p.collection if p else e.collection or "unknown"

    def funnel(self, a: Attempt, passages: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Every part's counts, for the whole search and for each collection it searched."""
        events = self._events_by_attempt.get(a.attempt_id, [])
        grades = {p: g[0] if (g := self.basis_grades[0].get((a.case_id, p))) else None for p in passages}
        mine: dict[str, list[StageEvent]] = {c: [] for c in a.collections or ()}
        for e in events:
            mine.setdefault(self._collection_of(e), []).append(e)
        d = a.degradations
        return {"all": funnel.summary(funnel.build(events, degradations=d), grades),
                "collections": [
                    {"collection": c, **funnel.summary(funnel.build(evs, order=events, degradations=d), grades)}
                    for c, evs in mine.items()],
                "problems": funnel.problems(d)}

    def funnel_part(self, attempt_id: str, part: str, collection: str | None = None) -> dict[str, Any]:
        """One part of one search's funnel, passage by passage: its place in and out, its score,
        why it was cut, which searches found it, and what became of it in the end."""
        a = next((a for a in self.attempts if a.attempt_id == attempt_id), None)
        if a is None:
            raise NotFound(f"no attempt {attempt_id}")
        events = self._events_by_attempt.get(attempt_id, [])
        evs = [e for e in events if self._collection_of(e) == collection] if collection else events
        f = funnel.build(evs, order=events, degradations=a.degradations)
        p = next((p for p in [*f.paths, *f.parts] if p.key == part), None)
        if p is None:
            raise NotFound(f"no step {part} in this search")
        shown = {pid: i for i, pid in enumerate(displayed(events, attempt_id), start=1)}
        fates = funnel.fates(f)
        where = {e.passage_id: self._collection_of(e) for e in evs}
        passages = self.passages(list({r.passage_id for r in p.rows} | {r.merged_into for r in p.rows if r.merged_into}))
        grades = {pid: g[0] if (g := self.basis_grades[0].get((a.case_id, pid))) else None for pid in passages}
        rows = []
        for r in p.rows:
            c = passages.get(r.passage_id, {})
            into = passages.get(r.merged_into or "", {})
            rows.append({**asdict(r), "grade": grades.get(r.passage_id), "reference": c.get("reference"),
                         "document_title": c.get("document_title"), "author": c.get("author"),
                         "collection": c.get("collection") or where.get(r.passage_id), "recorded": bool(c),
                         "merged_into_reference": into.get("reference") or into.get("document_title"),
                         "found_by": f.found_by.get(r.passage_id, []), "shown_as": shown.get(r.passage_id),
                         "lost": self._fate(fates.get(r.passage_id))})
        return {"attempt_id": attempt_id, "arm_id": a.arm_id, "collection": collection, "part": p.key,
                "stages": p.stages, "came_in": p.came_in, "out": len(p.out), "cut": len(p.cut),
                "cutoffs": [{"stage": s, "values": v} for s, v in p.cutoffs.items()],
                "reasons": funnel.reasons(p),
                "out_grades": funnel.histogram(p.out, grades), "cut_grades": funnel.histogram(p.cut, grades),
                "calls": self._calls(attempt_id, p.stages), "passages": rows}

    @staticmethod
    def _fate(fate: tuple[str, funnel.Row] | None) -> dict[str, Any] | None:
        if fate is None:
            return None
        key, r = fate
        return {"part": key, "stage": r.stage, "decision": r.decision, "reason": r.reason}

    def _answered(self, attempt_id: str) -> bool:
        a = next(a for a in self.attempts if a.attempt_id == attempt_id)
        return funnel.ai_answered({e.stage for e in self._events_by_attempt.get(attempt_id, [])}, a.degradations)

    def _calls(self, attempt_id: str, stages: list[str]) -> list[dict[str, Any]]:
        """The provider calls behind a part, for the whole search (a call can serve several
        collections). The sample answer and its vector belong to the sample-answer search."""
        want = set(stages)
        if "retrieve:hyde" in want:
            want |= {"hyde", "hyde_genre"}
        spans = [s for s in self.records("provider_spans", ProviderSpan)
                 if s.attempt_id == attempt_id and s.stage in want]
        out = []
        for stage in dict.fromkeys(s.stage for s in spans):
            mine = [s for s in spans if s.stage == stage]
            timed = [(s.end_ns - s.start_ns) / 1e6 for s in mine if not s.cache_hit]
            priced = [float(s.standalone_cost_usd) for s in mine if s.standalone_cost_usd is not None]
            out.append({"stage": stage, "calls": len(mine), "longest_ms": max(timed) if timed else None,
                        "estimated_usd": sum(priced) if priced else None,
                        "models": sorted({s.model for s in mine if s.model})})
        return out

    def losses(self, attempt_id: str, case_id: str, passages: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        """Each passage the attempt saw but did not display, with the stage that lost it: the first
        cut after which the passage was never kept or added again. A passage one retrieval path
        dropped but another kept, and a later stage cut, is lost at that later stage."""
        rows = self.rows(f"""
            WITH shown AS (
                SELECT passage_id FROM stage_events
                WHERE attempt_id = $1 AND stage = 'display' AND decision IN ('kept', 'added')
            ), alive AS (
                SELECT passage_id, max(stage_seq) AS last_kept FROM stage_events
                WHERE attempt_id = $1 AND decision IN ('kept', 'added') GROUP BY passage_id
            ), cut AS (
                SELECT e.*, row_number() OVER (PARTITION BY e.passage_id ORDER BY e.stage_seq, e.input_rank NULLS LAST) AS n
                FROM stage_events e LEFT JOIN alive USING (passage_id)
                WHERE e.attempt_id = $1 AND e.decision IN {CUTS}
                  AND e.passage_id NOT IN (SELECT passage_id FROM shown)
                  AND e.stage_seq >= coalesce(alive.last_kept, -1)
            )
            SELECT passage_id, stage, stage_seq, stage_id, decision, reason, input_rank, cutoff, collection,
                   raw_score, merged_into, path_label
            FROM cut WHERE n = 1 ORDER BY stage_seq, collection, input_rank
        """, [attempt_id])
        out = []
        for r in rows:
            p = passages.get(r["passage_id"]) or self._bare(r["passage_id"], r["collection"])
            out.append({**self._card(p, case_id, with_text=False), "cut": {
                k: r[k] for k in ("stage", "stage_seq", "stage_id", "decision", "reason", "input_rank", "cutoff",
                                  "collection", "raw_score", "merged_into")}})
        out.sort(key=lambda r: (-(r["grade"] if r["grade"] is not None else -1), r["cut"]["stage_seq"]))
        return out

    def stage_flow(self, attempt_id: str, case_id: str) -> list[dict[str, Any]]:
        """Per stage instance: what came in and went out, with the grades that survived."""
        rows = self.rows("""
            SELECT stage_seq, stage, stage_id, list(DISTINCT path_label) FILTER (WHERE path_label IS NOT NULL) AS paths,
                   count(*) AS events,
                   list(passage_id) FILTER (WHERE decision IN ('kept', 'added')) AS out_ids,
                   list(passage_id) FILTER (WHERE decision IN ('dropped', 'merged', 'not_selected')) AS cut_ids,
                   count(*) FILTER (WHERE decision = 'dropped') AS dropped,
                   count(*) FILTER (WHERE decision = 'merged') AS merged,
                   count(*) FILTER (WHERE decision = 'not_selected') AS not_selected,
                   count(*) FILTER (WHERE decision = 'added') AS added
            FROM stage_events WHERE attempt_id = ? GROUP BY stage_seq, stage, stage_id ORDER BY stage_seq, stage
        """, [attempt_id])

        def hist(ids: list[str]) -> dict[str, int]:
            h = {str(g): 0 for g in range(5)} | {"unjudged": 0}
            for pid in dict.fromkeys(ids):
                g = self.basis_grades[0].get((case_id, pid))
                h["unjudged" if g is None else str(g[0])] += 1
            return h

        for r in rows:
            out_ids, cut_ids = r.pop("out_ids") or [], r.pop("cut_ids") or []
            r["out"] = len(set(out_ids))
            r["out_grades"] = hist(out_ids)
            r["cut_grades"] = hist(cut_ids)
        return rows

    def passage_trace(self, attempt_id: str, passage_id: str) -> dict[str, Any]:
        a = next((a for a in self.attempts if a.attempt_id == attempt_id), None)
        if a is None:
            raise NotFound(f"no attempt {attempt_id}")
        p = self.passages([passage_id]).get(passage_id)
        events = self.rows("""
            SELECT stage_seq, stage, stage_id, parent_stage_ids, path, path_label, collection, input_rank, output_rank,
                   raw_score, score_source, eligible, decision, reason, merged_into, attached_to, relation, source_cap, cutoff
            FROM stage_events WHERE attempt_id = ? AND passage_id = ? ORDER BY stage_seq, path_label
        """, [attempt_id, passage_id])
        if p is None:
            if not events:
                raise NotFound(f"no passage {passage_id}")
            p = self._bare(passage_id, events[0]["collection"])
        answered = self._answered(attempt_id)
        for e in events:
            e["reason"] = funnel.reason_of(e["reason"], answered)
            e["parent_stage_ids"] = json.loads(e["parent_stage_ids"] or "[]")
        return {"run": self.run_summary(), "indicators": self.indicators(), "attempt_id": attempt_id,
                "arm_id": a.arm_id, "passage": self._card(p, a.case_id), "events": events}

    # -- exploratory rescoring -------------------------------------------------------

    def explore(self, profile: Profile) -> dict[str, Any]:
        frozen, judgments, _ = self.scoring_basis
        if frozen is False:
            per_attempt, scores = [], []
        else:
            per_attempt = score_attempts(self.attempts, self.events, judgments, profile, self.passage_records,
                                         self.cases, frozen=frozen)
            scores = score_run(self.manifest, self.attempts, self.events, judgments, profile, self.passage_records,
                               self.cases, frozen=frozen)
        return {
            "exploratory": True,
            "profile": {"weights": profile.weights, "signal": profile.signal, "yield_scale": profile.yield_scale,
                        "weight_sum": round(sum(profile.weights.values()), 6)},
            "arms": [{"arm_id": s.arm_id, "value": s.value, "components": s.components, "eligible": s.eligible,
                      "missing": s.missing} for s in scores if s.case_id is None],
            "cases": [{"arm_id": s.arm_id, "case_id": s.case_id, "value": s.value, "components": s.components,
                       "eligible": s.eligible, "missing": s.missing} for s in scores if s.case_id is not None],
            "attempts": [{"attempt_id": s.attempt.attempt_id, "arm_id": s.attempt.arm_id, "case_id": s.attempt.case_id,
                          "q": s.q(profile), "components": None if s.components is None else asdict(s.components),
                          "excluded": s.excluded} for s in per_attempt],
        }


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    i = max(0, -(-95 * len(values) // 100) - 1)  # nearest rank
    return sorted(values)[i]


def _damaged(e: Exception) -> str:
    """What the run list says about a run it cannot read: the kind of failure only, so
    no exception text (paths, internals) reaches the response; the server logs it."""
    logger.warning("theoeval: cannot read run", exc_info=e)
    return f"cannot be read ({type(e).__name__})"


class RunStore:
    """Every exported run under one home."""

    def __init__(self, home: Path | None = None):
        self.root = (home or default_home()) / "runs"
        self._listing = threading.Lock()  # a page that gave up waiting does not stop its request, so they would pile up

    def _path(self, run_id: str) -> Path:
        if not _RUN_ID.match(run_id):
            raise NotFound(f"bad run id {run_id!r}")
        # The pattern already refuses separators and a leading dot; resolving and
        # checking the parent also keeps a symlinked run from leading out of the home.
        root = os.path.realpath(self.root)
        resolved = os.path.realpath(os.path.join(root, run_id))
        if not resolved.startswith(root + os.sep) or os.path.dirname(resolved) != root:
            raise NotFound(f"bad run id {run_id!r}")
        path = Path(resolved)
        if not (path / "tables" / "export.json").exists():
            raise NotFound(f"no exported run {run_id}")
        return path

    def runs(self) -> list[dict[str, Any]]:
        with self._listing:
            return self._runs()

    def _runs(self) -> list[dict[str, Any]]:
        out = []
        if not self.root.exists():
            return out
        for d in self.root.iterdir():
            if not (d / "tables" / "export.json").exists() or not _RUN_ID.match(d.name):
                continue
            try:
                r = RunReader(d)
            except Exception as e:  # one damaged run must not hide the others
                out.append({"run_id": d.name, "created_at": "", "error": _damaged(e)})
                continue
            try:
                out.append({**r.run_summary(), "indicators": r.indicators(), "arms": [a.arm_id for a in r.manifest.arms]})
            except Exception as e:
                out.append({"run_id": d.name, "created_at": "", "error": _damaged(e)})
            finally:
                r.close()
        return sorted(out, key=lambda r: r["created_at"], reverse=True)

    def reader(self, run_id: str) -> RunReader:
        return RunReader(self._path(run_id))


def make_app(home: Path | None = None) -> FastAPI:
    store = RunStore(home)
    app = FastAPI(title="theoeval read API", docs_url=None, redoc_url=None, openapi_url=None)

    def with_reader(run_id: str, fn):
        try:
            r = store.reader(run_id)
        except NotFound as e:
            raise HTTPException(404, str(e)) from e
        try:
            return fn(r)
        except NotFound as e:
            raise HTTPException(404, str(e)) from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        finally:
            r.close()

    @app.get("/api/runs")
    def runs():
        return {"runs": store.runs()}

    @app.get("/api/definitions")
    def definitions():
        return DEFINITIONS

    @app.get("/api/runs/{run_id}/overview")
    def overview(run_id: str):
        return with_reader(run_id, lambda r: r.overview())

    @app.get("/api/runs/{run_id}/cases/{case_id}")
    def case(run_id: str, case_id: str):
        return with_reader(run_id, lambda r: r.case(case_id))

    @app.get("/api/runs/{run_id}/attempts/{attempt_id}/passages/{passage_id}")
    def passage(run_id: str, attempt_id: str, passage_id: str):
        return with_reader(run_id, lambda r: r.passage_trace(attempt_id, passage_id))

    @app.get("/api/runs/{run_id}/attempts/{attempt_id}/funnel/{part}")
    def funnel_part(run_id: str, attempt_id: str, part: str, collection: str | None = None):
        return with_reader(run_id, lambda r: r.funnel_part(attempt_id, part, collection))

    @app.get("/api/runs/{run_id}/selection")
    def selection(run_id: str):
        return with_reader(run_id, lambda r: r.selection())

    # Before the route below, which would take the last part for a question's name.
    @app.get("/api/runs/{run_id}/selection/weights")
    def selection_weights(run_id: str, request: Request):
        return with_reader(run_id, lambda r: r.selection_weights(dict(request.query_params)))

    @app.get("/api/runs/{run_id}/selection/final-study")
    def selection_final_study(run_id: str):
        return with_reader(run_id, lambda r: r.selection_final_study())

    @app.get("/api/runs/{run_id}/selection/models")
    def selection_models(run_id: str):
        return with_reader(run_id, lambda r: r.selection_models())

    @app.get("/api/runs/{run_id}/selection/thresholds")
    def selection_thresholds(run_id: str):
        return with_reader(run_id, lambda r: r.selection_thresholds())

    @app.get("/api/runs/{run_id}/selection/thresholds/{case_id}")
    def selection_thresholds_case(run_id: str, case_id: str):
        return with_reader(run_id, lambda r: r.selection_thresholds(case_id))

    @app.get("/api/runs/{run_id}/selection/follow-up")
    def selection_follow_up(run_id: str):
        return with_reader(run_id, lambda r: r.selection_follow_up())

    @app.get("/api/runs/{run_id}/selection/{case_id}")
    def selection_case(run_id: str, case_id: str):
        return with_reader(run_id, lambda r: r.selection_case(case_id))

    @app.get("/api/runs/{run_id}/views/{name}")
    def view(run_id: str, name: str, request: Request):
        from theoeval.views import Views

        if name not in ("overview", "quality", "trace", "transition", "latency", "cost", "reliability", "citations"):
            raise HTTPException(404, "no such view")
        q = dict(request.query_params)

        cohort = [a for a in (q.get("arms") or "").split(",") if a] or None
        caps = {}
        for k in ("cost_cap", "latency_cap"):
            if q.get(k) not in (None, ""):
                try:
                    caps[k] = float(q[k])
                except ValueError:
                    raise HTTPException(422, f"{k} must be a number") from None
                if not math.isfinite(caps[k]) or caps[k] < 0:
                    raise HTTPException(422, f"{k} must be a finite number, 0 or more")
        if q.get("blocked") not in (None, "", "exclude"):
            raise HTTPException(422, "blocked takes only the value exclude")
        exclude_blocked = q.get("blocked") == "exclude"

        def go(r: RunReader):
            v = Views(r, profile_from(q), baseline=q.get("baseline") or None, cohort=cohort)
            if name == "overview":
                return v.overview(exclude_blocked=exclude_blocked, **caps)
            if name == "trace":
                return v.trace(q.get("arm") or v.arm_ids[-1])
            if name == "transition":
                if not q.get("stage"):
                    raise ValueError("the transition view needs a stage")
                return v.transition(q.get("arm") or v.arm_ids[-1], q["stage"], q.get("case") or None)
            if name == "latency":
                return v.latency(q.get("attempt") or None)
            return getattr(v, name)()
        return with_reader(run_id, go)

    @app.get("/api/runs/{run_id}/explore")
    def explore(run_id: str, request: Request):
        def go(r: RunReader):
            return r.explore(profile_from(dict(request.query_params)))
        return with_reader(run_id, go)

    return app
