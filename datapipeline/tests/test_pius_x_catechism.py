"""The Catechism of Pius X (`ingest/pius_x_catechism.py`). The last test reads the frozen texts and
skips without them."""
import re

import pytest

import health
from ingest import pius_x_catechism as P
from ocr.fixes import TEXTS_DIR

QA = ("Q. Are you a Christian?", "A. Yes, by the grace of God.")


def _volume(*paras):
    return {"metadata": {"text_source": "ocr", "scan_id": "a-scan"},
            "passages": [{"id": "0001", "pages": ["5"], "leaves": [6], "text": "\n\n".join(paras)}]}


@pytest.mark.parametrize("paras, problem", [
    (["THE ANGELS", *QA], "heading 'THE ANGELS' where"),
    ([QA[0], *QA, "LATER"], "nothing under"),
    ([*QA, QA[1]], "not one answer"),
    ([QA[0], "By the grace of God."], "not one answer"),
    (QA, "no heading 'LATER'"),
])
def test_a_lost_heading_question_or_answer_is_refused(monkeypatch, paras, problem):
    monkeypatch.setattr(P, "CHAPTERS", (("First", ("FIRST",)), ("Later", ("LATER",))))
    with pytest.raises(ValueError, match=problem):
        P.chapters([_volume("FIRST", *paras)])


@pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w in P.VOLUMES),
                    reason="frozen OCR texts not present")
def test_the_catechism():
    doc = P.build_document()
    text = "\n\n".join(p.content for p in doc.passages)
    assert text.startswith("Q. Are you a Christian?")
    assert text.count("\n\nQ. ") + 1 == text.count("\n\nA. ") == P.QUESTIONS
    assert len({p.anchor for p in doc.passages}) == len({p.reference for p in doc.passages}) == len(doc.passages)
    assert {p.metadata["scan_id"] for p in doc.passages} == set(P.VOLUMES.values())
    # Nothing of Raineri's instructions, printed between the catechism's pages.
    assert "In our last instruction" not in text
    # No heading left in an answer.
    assert not re.search(r"[A-Z]{4,} [A-Z]{4,}|\b(?:OF|THE) [A-Z]{2,}", text)
    # A line the scan set in the other column.
    assert "who, for worldly motives, impel their sons to embrace the ecclesiastical state" in text
    assert health.check_documents("catechism", [doc], report=False) == []
