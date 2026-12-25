from model import Document, Passage
from scripts.pass1_pilot_diff_report import (
    _content_words, jaccard, distribution, FacetRecord, CollectionStats,
    _generate_with_instrumentation, build_report, run,
)
from tests.enrichment_stubs import StubGenClient, valid_facet_dict


# --- pure helpers ---

def test_content_words_strips_stopwords_and_short_words():
    words = _content_words("The Word was with God and was God")
    assert "the" not in words and "was" not in words and "and" not in words
    assert "word" in words and "god" in words


def test_jaccard_identical_sets():
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0


def test_jaccard_disjoint_sets():
    assert jaccard({"a"}, {"b"}) == 0.0


def test_jaccard_both_empty():
    assert jaccard(set(), set()) == 0.0


def test_distribution_empty():
    assert distribution([]) == {"n": 0}


def test_distribution_basic():
    d = distribution([1, 2, 3, 4, 5])
    assert d["n"] == 5
    assert d["min"] == 1 and d["max"] == 5
    assert d["median"] == 3


# --- _generate_with_instrumentation ---

def _bad_facet(tag="0"):
    # Takeaway is a verbatim copy of the working text -> fails anti_copy, one of
    # the two takeaway checks that survived the Pass 1 prompt loosening.
    return {"text": "short working text", "takeaway": "short working text",
            "question": f"q{tag}"}


class _BadThenGoodClient(StubGenClient):
    async def generate(self, system, context, temperature=None, retry_errors=None,
                       thinking=False, effort=None):
        self.gen_calls += 1
        from enrichment.schema import GenerationOutput
        from enrichment.client import Usage
        if retry_errors is None:
            return GenerationOutput.model_validate(
                {"facets": [_bad_facet("0"), valid_facet_dict("1")]}), Usage(10, 5)
        return GenerationOutput.model_validate(
            {"facets": [valid_facet_dict("0"), valid_facet_dict("1")]}), Usage(10, 5)


class _AlwaysBadClient(StubGenClient):
    async def generate(self, system, context, temperature=None, retry_errors=None,
                       thinking=False, effort=None):
        self.gen_calls += 1
        from enrichment.schema import GenerationOutput
        from enrichment.client import Usage
        return GenerationOutput.model_validate(
            {"facets": [_bad_facet("0"), valid_facet_dict("1")]}), Usage(10, 5)


async def test_instrumentation_no_retry_when_all_good():
    client = StubGenClient()
    final, first_failures, retried, retry_ok, count = await _generate_with_instrumentation(
        client, "sys", "ctx")
    assert final is not None
    assert first_failures == {}
    assert retried is False
    assert retry_ok is None
    assert count == 2
    assert client.gen_calls == 1


async def test_instrumentation_retries_and_succeeds():
    client = _BadThenGoodClient()
    final, first_failures, retried, retry_ok, count = await _generate_with_instrumentation(
        client, "sys", "ctx")
    assert final is not None
    assert 0 in first_failures
    assert retried is True
    assert retry_ok is True
    assert count == 2
    assert client.gen_calls == 2


async def test_instrumentation_retries_and_still_fails():
    client = _AlwaysBadClient()
    final, first_failures, retried, retry_ok, count = await _generate_with_instrumentation(
        client, "sys", "ctx")
    assert final is None
    assert 0 in first_failures
    assert retried is True
    assert retry_ok is False
    assert client.gen_calls == 2


# --- build_report ---

def test_build_report_includes_collection_and_metrics():
    stats = CollectionStats(facets_checked=10, chunks_needing_retry=2, chunks_retry_succeeded=1,
                            chunks_hard_failed=1)
    stats.check_failure_counts["word_count"] = 3
    records = [FacetRecord(collection="bible", anchor="a1", text="working text here",
                          takeaway="This passage establishes David's point clearly and firmly.",
                          question="What does this teach?")]
    report = build_report({"bible": stats}, records)
    assert "bible" in report
    assert "word_count" in report
    assert "anti-copy" in report.lower() or "anti_copy" in report.lower()
    assert "David's point" in report  # random-sample dump includes the takeaway


def test_build_report_handles_no_facet_records():
    report = build_report({"bible": CollectionStats()}, [])
    assert "bible" in report


# --- end-to-end with a stub client ---

async def test_run_end_to_end_against_single_mocked_chunk(tmp_path, monkeypatch):
    p = Passage(content="In the beginning God created the heavens and the earth.",
               reference="Gen 1:1", anchor="genesis/1/1", chapter_key="genesis/1",
               chapter_label="Genesis 1", position=0)
    doc = Document(id="d1", collection="bible", title="Genesis", author="Moses", passages=[p])

    monkeypatch.setattr("stages.parse.parse", lambda collection: [doc])
    monkeypatch.setattr(
        "enrichment.client.EnrichmentClient",
        lambda api_key, model, concurrency: StubGenClient(),
    )

    csv_path = tmp_path / "chunks.csv"
    csv_path.write_text("collection,anchor\nbible,genesis/1/1\n")
    out_path = tmp_path / "report.txt"

    written_to = await run(str(csv_path), str(out_path))
    assert written_to == str(out_path)
    content = out_path.read_text()
    assert "PASS 1 TAKEAWAY PILOT DIFF REPORT" in content
    assert "bible" in content
