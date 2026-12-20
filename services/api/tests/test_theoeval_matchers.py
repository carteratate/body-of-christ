"""The passage matcher shared by the republish checks and the evaluation (gap G20)."""
from __future__ import annotations

from theoeval.matchers import Match, never_shows, shows, shows_first
from theoeval.records import Passage


def passage(pid, reference, title="Lumen Gentium", **kw):
    base = dict(passage_id=pid, document_id=f"doc-{title}", corpus_version="v1", content_sha256="0" * 64,
                collection="councils", document_title=title, access="full", reference=reference)
    return Passage(**{**base, **kw})


CARDS = [
    passage("p1", "Lumen Gentium, §8", anchor="lumen-gentium/8"),
    passage("p2", "John 3:16–21", title="John", collection="bible", anchor="john/3/16"),
    passage("p3", "Summa Theologiae II-II, q. 83, a. 2, obj. 1", title="Summa Theologiae", collection="summa",
            role="objection", voice="rejected", author="Thomas Aquinas"),
    passage("p4", "Lumen Gentium, §40", anchor="lumen-gentium/40/from-e2"),
]


def test_a_matcher_reads_the_evaluations_passage_records():
    assert shows(Match(work="lumen gentium", anchor="lumen-gentium/8"), CARDS).rank == 1
    assert shows(Match(anchor="lumen-gentium/4"), CARDS).ok is False  # not /40
    assert shows(Match(anchor="lumen-gentium/40"), CARDS).rank == 4   # a later piece of its unit
    assert shows(Match(cites="John 3:16"), CARDS).rank == 2           # the card's range opens with it
    assert not shows(Match(cites="John 3:1"), CARDS).ok               # never a prefix inside a number
    assert shows(Match(role="objection", voice="rejected", author="Aquinas"), CARDS).rank == 3


def test_ranking_assertions_say_where():
    assert shows(Match(collection="summa"), CARDS, within=2).ok is False
    assert shows_first(Match(work="^Lumen"), CARDS).ok and not shows_first(Match(collection="bible"), CARDS).ok
    bad = never_shows(Match(voice="rejected"), CARDS)
    assert not bad.ok and bad.rank == 3 and "card 3" in bad.detail
    assert never_shows(Match(collection="papal"), CARDS).ok


def test_a_fact_the_record_does_not_carry_never_matches():
    # Passage records hold no text: a text condition is for the republish checks' corpus reads.
    assert not shows(Match(text="pilgrim"), CARDS).ok
    assert Match(work="Lumen", cites="Lumen Gentium 8").describe() == "a passage with work /Lumen/, citing Lumen Gentium 8"
