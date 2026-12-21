"""G16 and G17 (#686 gap audit): text comes from the run's own texts.jsonl first and is shown
only for live passages (excerpt-only: the whole stored passage); attached context is shown
with the card it was attached to. The relation names what the card is, as the runner's
``stitch.attachment_relation`` does: ``answered_by`` (an objection card, with the article's
answer attached) or ``answers`` (a reply card, with the objection it answers attached)."""

from __future__ import annotations

import json
import socket

import pytest
from fastapi.testclient import TestClient

from theoeval.artifacts import RunDir
from theoeval.export import export_run
from theoeval.hashing import sha256
from theoeval.readapi import RunReader, make_app
from theoeval.records import Passage, StageEvent
from theoeval.sample import run_sample
from theoeval.scoring_run import displayed

DETERMINATION = "I answer that, we pray not to inform God, but to dispose ourselves to receive."
DETERMINATION_2 = "and so prayer is fitting, as a cause ordered by God."
RETIRED = "A withdrawn translation of the same reply."
RUN_ONLY = "Text that only this run carries, for a passage the fixtures never stored."


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the read API must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def _passage(base: Passage, pid: str, text: str, **kw) -> Passage:
    return base.model_copy(update={"passage_id": pid, "content_sha256": sha256(text), "context_sha256": None, **kw})


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The prayer sample, plus, on a111: two determination parts (the second excerpt-only)
    attached to the first card as ``answered_by``; a retired objection attached to the second
    card as ``answers``; run-local texts, one with a wrong hash and one not valid UTF-8."""
    home = tmp_path_factory.mktemp("cardtext-home")
    rd = run_sample("prayer", home=home, run_id="ct")
    events = list(rd.iter(StageEvent))
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    att = "ct:a111:0" if any(e.attempt_id == "ct:a111:0" for e in events) else next(
        e.attempt_id for e in events if ":a111:" in e.attempt_id)
    shown = displayed(events, att)
    first, second = shown[0], shown[1]
    base = passages[first]
    part1 = _passage(base, "ct-answer-1", DETERMINATION, role="I answer that")
    part2 = _passage(base, "ct-answer-2", DETERMINATION_2, role="I answer that", access="excerpt")
    retired = _passage(base, "ct-retired", RETIRED, role="Objection 1", lifecycle="retired")
    for p in (part1, part2, retired):
        rd.append(p)
    proto = next(e for e in events if e.attempt_id == att and e.stage == "display")

    def attach(p: Passage, to: str, relation: str, seq: int) -> StageEvent:
        return proto.model_copy(update={
            "stage": "attach_context", "stage_seq": proto.stage_seq + seq, "stage_id": f"{att}:attach_context",
            "passage_id": p.passage_id, "input_rank": None, "output_rank": None, "decision": "attached",
            "reason": None, "attached_to": to, "relation": relation, "path": None, "path_label": None,
        })

    for i, (p, to, rel) in enumerate(((part1, first, "answered_by"), (part2, first, "answered_by"),
                                      (retired, second, "answers")), start=1):
        rd.append(attach(p, to, rel, i))
    lines = [{"content_sha256": sha256(t), "content": t} for t in (DETERMINATION, DETERMINATION_2, RETIRED)]
    lines.append({"content_sha256": passages[second].content_sha256, "content": "tampered text"})  # wrong hash
    body = "".join(json.dumps(x) + "\n" for x in lines).encode() + b'{"content_sha256": "\xff"}\n'  # bad UTF-8
    (rd.path / "texts.jsonl").write_bytes(body)
    export_run(RunDir(rd.path))
    return home, rd, att, first, second


@pytest.fixture(scope="module")
def card(built):
    home, rd, att, first, second = built
    client = TestClient(make_app(home))
    case = client.get(f"/api/runs/{rd.path.name}/cases/fixture-prayer").json()
    arm = next(a for a in case["arms"] if a["attempt_id"] == att)
    return {c["passage_id"]: c for c in arm["displayed"]}, first, second


def test_attached_context_sits_beside_its_own_card_in_order(card):
    cards, first, second = card
    att = cards[first]["attached"]
    assert [(a["passage_id"], a["relation"]) for a in att] == [("ct-answer-1", "answered_by"),
                                                              ("ct-answer-2", "answered_by")]
    assert att[0]["text"] == DETERMINATION and att[0]["text_withheld"] is None
    assert [a["passage_id"] for a in cards[second]["attached"]] == ["ct-retired"]
    assert all(not c["attached"] for pid, c in cards.items() if pid not in (first, second))


def test_an_excerpt_only_passage_shows_its_whole_stored_text(card):
    cards, first, _ = card
    part = cards[first]["attached"][1]
    assert part["excerpt_only"] is True and part["text"] == DETERMINATION_2


def test_a_passage_that_is_not_live_never_shows_text_even_when_stored(card):
    cards, _, second = card
    (retired,) = cards[second]["attached"]
    assert retired["relation"] == "answers" and retired["text"] is None and retired["text_withheld"].startswith("retired passage")


def test_text_that_does_not_match_its_hash_is_never_shown(card):
    # The run's line for the second card is tampered; the fixture's good line for the same hash
    # still resolves it, so only a hash-matching text is ever shown.
    cards, _, second = card
    assert cards[second]["text"] != "tampered text"


def test_the_runs_own_text_is_read_and_a_missing_text_says_why(built, tmp_path):
    home, rd, att, first, _ = built
    r = RunReader(rd.path)
    try:
        assert r.texts[sha256(DETERMINATION)] == DETERMINATION  # read past the line that is not UTF-8
        p = r.passages([first])[first]
        missing = {**p, "content_sha256": sha256(RUN_ONLY)}
        out = r._card(missing, "fixture-prayer")
        assert out["text"] is None and "no passage text was saved" in out["text_withheld"]
    finally:
        r.close()


def test_a_text_that_matches_no_hash_says_so(built, tmp_path):
    import shutil

    home, rd, att, first, second = built
    copy = tmp_path / "runs" / "ct-copy"
    shutil.copytree(rd.path, copy)
    with (copy / "texts.jsonl").open("a") as f:
        f.write(json.dumps({"content_sha256": "0" * 64, "content": "x"}) + "\n")
    r = RunReader(copy)
    try:
        p = r.passages([first])[first]
        bad = {**p, "content_sha256": "0" * 64}
        assert r._card(bad, "fixture-prayer")["text_withheld"] == "the stored text does not match its hash"
    finally:
        r.close()


def test_the_passage_drawer_follows_the_same_rules(built):
    home, rd, att, first, _ = built
    client = TestClient(make_app(home))
    out = client.get(f"/api/runs/{rd.path.name}/attempts/{att}/passages/ct-retired").json()
    assert out["passage"]["text"] is None and out["passage"]["text_withheld"].startswith("retired")
