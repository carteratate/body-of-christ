"""Experiment 018 offline: the embedded text, the buyer's ledger, the hunter's tools and the session checks."""

from __future__ import annotations

import asyncio
import json
from datetime import date
from decimal import Decimal

import httpx
import numpy as np
import pytest

from theoeval.artifacts import ArtifactError
from theoeval.judge.backend import CallResult
from theoeval.never_find import bible, embedders, hunt, library, readers, results, server, sweep, trace
from theoeval.never_find.desk import TOOLS, Desk, Library
from theoeval.never_find.prompts import HUNT
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy

KEYS = {"cohere": "c", "voyage": "v"}


async def no_wait(_: float) -> None:
    return None


def row(i: str, doc: str, position: int, content: str, access: str = "full", collection: str = "papal") -> dict:
    return {"id": i, "document_id": doc, "collection": collection, "title": f"Work {doc}", "author": "Someone", "reference": f"Work {doc}, {position}", "chapter_key": doc,
            "chapter_label": "One", "unit_label": "", "position": position, "genre": None, "issuer": None, "reader_access": access, "content": content}


def test_the_embedded_text_has_its_neighbours_only_within_the_chapter():
    rows = [{"title": "T", "chapter_label": c, "chapter_key": c, "content": x} for c, x in (("a", "one"), ("a", "{{v:2}} two"), ("b", "three"))]
    assert library.embedded_text(rows, 1, "A", 200) == "A — T, a one two"
    assert library.embedded_text(rows, 0, None, 0) == "T, a one"
    wanted = library.fingerprint(library.embedded_text(rows, 0, "A", 300))
    assert library.match(rows, 0, "A", wanted) == "A — T, a one {{v:2}} two".replace("{{v:2}} ", "")
    assert library.match(rows, 0, "A", "something else") is None


def test_batches_keep_every_text_once_and_in_order():
    texts = ["aaaa", "bb", "cccccccc", "d"]
    assert [x for _, b in library.batches(texts, 2, 6) for x in b] == texts
    assert [(s, len(b)) for s, b in library.batches(texts, 2, 6)] == [(0, 2), (2, 1), (3, 1)]


def reply(request: httpx.Request) -> httpx.Response:
    sent = json.loads(request.content)
    if "voyage" in str(request.url):
        rows = [{"index": n, "embedding": [float(n + 1)] * 1024} for n in range(len(sent["input"]))]
        return httpx.Response(200, json={"data": rows[::-1], "usage": {"total_tokens": 10}})
    return httpx.Response(200, json={"embeddings": {"float": [[1.0] * 1536 for _ in sent["texts"]]}, "meta": {"billed_units": {"input_tokens": 5}}})


def buyer_with(tmp_path, handler, cap="1"):
    store = embedders.store(tmp_path)
    return embedders.Buyer(store, SpendPolicy("paid", Decimal(cap), "test"), httpx.MockTransport(handler), KEYS, no_wait)


def test_a_library_is_bought_once_and_put_back_in_order(tmp_path):
    folder = library.folder(tmp_path)
    folder.mkdir(parents=True)
    rows = [{"id": str(n), "collection": "bible" if n % 2 else "summa", "text": f"text {n}"} for n in range(7)]
    (folder / "passages.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    asked = []

    def handler(request):
        asked.append(request)
        return reply(request)

    async def go():
        b = buyer_with(tmp_path, handler)
        await embedders.buy(embedders.VOYAGE, b, home=tmp_path, say=lambda _: None)
        await embedders.buy(embedders.VOYAGE, b, home=tmp_path, say=lambda _: None)

    asyncio.run(go())
    ids, got = embedders.gather(embedders.VOYAGE, tmp_path)
    assert len(asked) == 2 and ids == [r["id"] for r in rows]
    assert got[:, 0].tolist() == [1, 1, 2, 2, 3, 3, 4]  # each collection's own order, whatever order the provider answers in
    assert embedders.store(tmp_path).spent() == Decimal("0.0000024")
    with pytest.raises(ArtifactError, match="no vector yet"):
        embedders.gather(embedders.COHERE, tmp_path)


def test_a_busy_provider_is_asked_again_and_a_refusal_is_not(tmp_path):
    answers = [429, 200]

    def busy(request):
        return reply(request) if answers.pop(0) == 200 else httpx.Response(429, text="slow down")

    got = asyncio.run(buyer_with(tmp_path, busy).embed(embedders.COHERE, ["a"], "search_query", "x"))
    assert got.shape == (1, 1536) and not answers
    with pytest.raises(ArtifactError, match="HTTP 400"):
        asyncio.run(buyer_with(tmp_path, lambda r: httpx.Response(400, text="no")).embed(embedders.COHERE, ["a"], "search_query", "x"))


def test_nothing_is_sent_past_the_cap(tmp_path):
    with pytest.raises(BudgetExhausted):
        asyncio.run(buyer_with(tmp_path, lambda r: pytest.fail("sent"), "0.000001").embed(embedders.COHERE, ["a" * 1000], "search_query", "x"))
    with pytest.raises(PolicyRefused):
        embedders.policy_for(embedders.store(tmp_path), "test", Decimal("15"))


def test_the_bible_rule_needs_fewer_and_not_by_luck():
    ours = [[1, 60]] * 10
    got = bible.compare({"openai": ours, "cohere": [[60, 60]] * 10, "voyage": [[1, 60]] * 9 + [[70, None]]})
    assert got["found"]["openai"][50] == 10
    assert got["against ours"]["cohere"]["clearly worse"] and not got["against ours"]["voyage"]["clearly worse"]


def test_a_place_is_counted_in_the_whole_collection():
    vectors = np.eye(3, dtype=np.float32)
    wanted = [{"expected": [{"passages": [{"id": "b"}, {"id": "gone"}]}, {"passages": [{"id": "gone"}]}]}]
    assert bible.places(["a", "b", "c"], vectors, np.asarray([[1, 0.5, 0]]), wanted) == [[2, None]]


@pytest.fixture
def desk(tmp_path):
    rows = [row("a", "x", 1, "Pray “without ceasing” always."), row("b", "x", 2, "The second passage."), row("c", "y", 1, "A closed page about prayer.", "excerpt"),
            row("d", "y", 2, "Its neighbour.", "excerpt")]
    v = np.eye(4, dtype=np.float32)

    async def vectors_of(_: str):
        return {"m": np.asarray([0.9, 0.1, 0.5, 0.0]), "n": np.asarray([0.1, 0.9, 0.5, 0.0])}

    return Desk(Library(rows, {"m": v, "n": v}), ["b"], vectors_of, tmp_path)


def use(desk, tool, **a):
    return asyncio.run(desk.call(tool, a))


def test_search_blends_the_models_and_marks_what_the_reader_saw(desk):
    said, bad = use(desk, "search_meaning", query="prayer")
    assert not bad and [line[:2] for line in said.splitlines() if " | " in line] == ["P0", "P1", "P2", "P3"]
    assert "[already on the list]" in said.split("\n\n")[1] and "[already" not in said.split("\n\n")[0]
    assert use(desk, "search_meaning", query="prayer", collections=["bible"]) == ("Nothing there.", False)


def test_exact_words_ignore_quote_marks_and_capitals(desk):
    said, _ = use(desk, "search_words", phrases=['pray "without ceasing"'])
    assert said.startswith("P0 |") and "P1" not in said
    assert use(desk, "search_words", phrases=["without ceasing", "second"])[0] == "Nothing found."


def test_an_excerpt_only_work_is_found_and_read_but_never_paged_through(desk):
    assert "P2" in use(desk, "search_words", phrases=["closed page"])[0]
    said, _ = use(desk, "read", ids=["P2"], after=3)
    assert "A closed page" in said and "neighbour" not in said.split("A work that can only")[0]
    assert use(desk, "read", ids=["P3"])[1]  # its neighbour, which no search found: IDs run in order, so guessing would page through
    work = said.split("|")[2].strip()
    assert use(desk, "list_contents", work=work)[1]
    assert "The second passage" in use(desk, "read", ids=["P0"], after=3)[0]


def test_finds_are_saved_as_they_come_and_a_shown_passage_is_refused(desk, tmp_path):
    assert use(desk, "submit", finds=[{"id": "P1", "adds": "x", "how": "y"}])[1]
    assert not (tmp_path / "finds.json").exists()
    assert not use(desk, "submit", finds=[{"id": "p0", "adds": "x", "how": "y"}])[1]
    assert json.loads((tmp_path / "finds.json").read_text())[0]["id"] == "a"
    assert use(desk, "submit", finds=[{"id": "P9", "adds": "", "how": ""}])[1]
    assert len((tmp_path / "calls.jsonl").read_text().splitlines()) == 3


def test_the_server_speaks_the_protocol(desk):
    async def ready():
        return desk

    async def one(message):
        task = asyncio.ensure_future(ready())
        said = await server.answer(task, message)
        await task
        return said

    def ask(method, **params):
        return asyncio.run(one({"id": 1, "method": method, "params": params}))

    assert ask("initialize", protocolVersion="z")["result"]["protocolVersion"] == "z"
    assert len(ask("tools/list")["result"]["tools"]) == len(TOOLS)
    assert ask("tools/call", name="read", arguments={"ids": ["nope"]})["result"]["isError"]
    assert "error" in ask("something/else")
    assert asyncio.run(one({"method": "notifications/initialized"})) is None


def test_only_an_isolated_subscription_session_may_hunt():
    good = {"tools": list(hunt.ALLOWED), "mcp_servers": [{"name": "library", "status": "connected"}], "apiKeySource": "none", "model": hunt.DEFAULT_MODEL}
    assert hunt.breach(good) is None
    for wrong in ({"tools": [*hunt.ALLOWED, "Bash"]}, {"mcp_servers": []}, {"apiKeySource": "ANTHROPIC_API_KEY"}, {"model": "claude-sonnet-5-6"}):
        assert hunt.breach(good | wrong)
    hunt.confirm_no_extra_usage(date(2026, 12, 27), date(2026, 12, 28))
    with pytest.raises(PolicyRefused):
        hunt.confirm_no_extra_usage(date(2026, 12, 1), date(2026, 12, 28))


def test_a_message_split_over_events_is_counted_once():
    event = {"type": "assistant", "message": {"id": "m", "usage": {"input_tokens": 5, "output_tokens": 2}}}
    assert sum(hunt.used([event, event, {"type": "user"}]).values()) == 7


def test_the_prompt_has_exactly_its_two_blanks():
    assert HUNT.count("{question}") == HUNT.count("{shown}") == 1 and HUNT.count("{") == 2


def test_each_passage_is_traced_to_the_last_step_it_reached():
    run = {"key": "k", "candidates": {"bible": list("abcdefg")}, "cohere": [{"collection": "bible", "documents": 6}], "card_orders": [list("bcde") + ["named"], ["d", "e"]],
           "calls": [{"text": json.dumps({"results": [{"position": n, "score": s} for n, s in enumerate((0.1, 0.5, 0.6, 0.9, 0.2))]})}], "shown": [{"chunk_id": "e"}]}
    got = trace.where(run, ["z", "g", "a", "b", "named", "c", "d", "e"])
    assert list(got.values()) == [trace.NEVER, trace.UNREAD, trace.NOT_PASSED, trace.RATED_LOW, trace.RATED_LOW, trace.OFF_SHORTLIST, trace.LEFT_OUT, trace.SHOWN]
    assert set(got.values()) == set(trace.STEPS)
    assert trace.where(run, ["z"], ["z"]) == {"z": trace.UNREAD}  # found by one search, then cut when they were merged


def test_the_merge_counts_each_kind_of_search_once_at_its_best_place():
    lists = [("query", ["a", "b"]), ("hyde", ["c", "a"]), ("hyde", ["b", "c"])]
    # a: 1/21 + 1/22, b: 1/22 + 1/21, c: 1/21 once, though two made-up answers found it
    assert sweep.merge(lists, 20) == ["a", "b", "c"] and sweep.merge(lists, 20, 1) == ["a"]


def test_every_passage_is_dealt_to_one_call_of_the_sites_size():
    ids = [str(n) for n in range(205)]
    calls = sweep.deal("k", ids)
    assert sorted(i for c in calls for i in c) == sorted(ids) and [len(c) for c in calls] == [69, 68, 68]


def test_the_searches_are_the_question_the_angles_and_each_collections_made_up_answers():
    texts, plan = sweep.searches({"question": "q", "collections": ["bible", "papal"]}, {"bible": ["m", "n"], "papal": ["o"]}, ["x"])
    assert texts == ["q", "x", "m", "n", "o"]
    assert plan["bible"] == [("query", 0), ("angle", 1), ("hyde", 2), ("hyde", 3)] and plan["papal"][-1] == ("hyde", 4)


def test_openai_has_a_limit_of_its_own(tmp_path):
    with pytest.raises(PolicyRefused):
        sweep.openai_policy(tmp_path, "test", Decimal("5.01"))
    sweep.openai_store(tmp_path).log(id="x", state="reserved", usd="4.5")
    with pytest.raises(BudgetExhausted):
        sweep.openai_policy(tmp_path, "test").reserve(Decimal("0.6"))


def test_answers_written_at_the_same_time_keep_to_their_own_question(tmp_path, monkeypatch):
    from app.rag.steps import hyde_s25

    async def run(question, cols, tracker, **_):
        for n in range(3):
            await asyncio.sleep(0)
            await hyde_s25.embed_run(f"{question}/{cols[0]}/{n}", tracker)
        return {}

    monkeypatch.setattr(sweep, "run_of", lambda key, home=None: {"question": key, "collections": ["bible", "papal"]})
    monkeypatch.setattr(hyde_s25, "run", run)
    monkeypatch.setattr(hyde_s25, "embed_run", sweep._note)
    policy = SpendPolicy("paid", Decimal("1"), "test")

    async def go():
        return await asyncio.gather(*(sweep.write(k, policy, tmp_path) for k in ("a", "b", "c")))

    for key, got in zip("abc", asyncio.run(go()), strict=True):
        assert got == {c: [f"{key}/{c}/{n}" for n in range(3)] for c in ("bible", "papal")}


def test_the_sample_is_drawn_only_from_what_nobody_would_look_at():
    rated = {"k": {"top": 0.1, "find": 0.2, "high": 0.95, "old": 0.3, **{f"u{n}": 0.5 for n in range(9)}}}
    wanted, drawn = results.choose(rated, {"k": {"top"}}, {"k": {"find"}}, {"k": ["old"]}, size=4)
    assert drawn["unseen"] == 9 and len(drawn["drawn"]) == 4 and all(i.startswith("u") for _, i in drawn["drawn"])
    assert {"top", "find", "high"} < set(wanted["k"]) and len(wanted["k"]) == 7
    seen = results.hidden(drawn, {"k": {i: 4 if n == 0 else 2 for n, (_, i) in enumerate(drawn["drawn"])}})
    assert seen["exceptional, about"] == 9 / 4


def test_a_model_earns_a_test_only_with_more_great_passages_than_luck_gives():
    per = {str(k): {"openai": {"a"}, "cohere": {"a", "b"}, "voyage": {"c"}} for k in range(6)}
    got = results.compare(per, {k: {"a": 4, "b": 4, "c": 3} for k in per})
    assert got["cohere"]["not in ours"] == 6 and got["cohere"]["earns a test"]
    assert got["voyage"]["held"] == 0 and not got["voyage"]["earns a test"]


def test_the_readers_see_labels_only_and_every_candidate_is_scored(tmp_path):
    shown = {f"s{n}": 4 if n < 4 else 3 for n in range(8)}
    jobs = readers.sittings("k", shown, [f"m{n}" for n in range(30)])
    assert len(jobs) == 2 and sorted(i for j in jobs for i, k in j["kind"].items() if k == "missed") == sorted(f"m{n}" for n in range(30))
    hidden = {i for i, k in jobs[0]["kind"].items() if k == "shown"}
    assert len(hidden) == 2 and not hidden & set(jobs[0]["base"]) and len(jobs[0]["base"]) == 6
    prompts = []

    class Fake:
        def call(self, prompt):
            prompts.append(prompt)
            names = [f"C{n}" for n in range(1, prompt.count("\n[C") + 1 - prompt.split("QUESTION:")[0].count("\n[C"))]
            said = {"candidates": {c: {"overlap": "new", "same_as": None, "worth": 2, "why": "x"} for c in names}, "order": names}
            return CallResult("ok", text=f"```json\n{json.dumps(said)}\n```", usage={"input_tokens": 10}, usage_known=True)

    assert readers.read_all(jobs, {"k": "why?"}, lambda i: f"text of {i}", 1000, tmp_path, Fake(), say=lambda _: None)
    assert len(prompts) == 4 and prompts[0] != prompts[1] and not any(w in p for p in prompts for w in ("missed", "Luna", "hunt"))
    got = readers.agreed(jobs, tmp_path)
    assert len(got) == 32 and all(g["worth"] == [2, 2] for g in got)
    with pytest.raises(ValueError):
        readers.parse('{"candidates": {}, "order": []}', ["a"])
