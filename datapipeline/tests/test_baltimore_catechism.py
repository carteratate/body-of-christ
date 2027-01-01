"""The Baltimore Catechism No. 3 (`ingest/baltimore_catechism.py`). The last test reads the frozen
text and skips without it."""
import re

import pytest

import health
from ingest import baltimore_catechism as B
from ocr.fixes import TEXTS_DIR


def _text(*paras):
    return {"metadata": {"text_source": "ocr", "scan_id": B.SCAN},
            "passages": [{"id": "0001", "pages": ["5"], "leaves": [6], "text": "\n\n".join(paras)}]}


def _questions(first, last, length=400):
    return [q for n in range(first, last + 1)
            for q in (f"Q. {n}. What is the question numbered {n}?", "A. " + "word " * (length // 5) + "end.")]


def test_a_passage_holds_whole_questions_with_their_answers():
    doc = B.build_document(_text("LESSON FIRST. ON THE END OF MAN.", *_questions(1, 6), *_questions(7, 7, 200)))
    assert [p.unit_label for p in doc.passages] == ["QQ. 1–3", "QQ. 4–7"]   # a short last one joins
    assert all(p.content.startswith("Q. ") and p.content.endswith("end.") for p in doc.passages)
    assert doc.passages[0].chapter_label == "Lesson 1, On the End of Man"
    assert doc.passages[1].anchor == "q/4"


@pytest.mark.parametrize("paras, problem", [
    (_questions(1, 1) + _questions(3, 3), "question 3 where 2 belongs"),
    (["Q. 1. Who made us?", "Q. 2. Who is God?", "A. God."], "nothing under"),
    (["Q. 1. Who made us?", "God made us."], "has no answer"),
])
def test_a_question_out_of_order_or_without_an_answer_is_refused(paras, problem):
    with pytest.raises(ValueError, match=problem):
        B.build_document(_text("LESSON FIRST. ON THE END OF MAN.", *paras))


@pytest.mark.skipif(not (TEXTS_DIR / f"{B.WORK}.json").exists(), reason="frozen OCR text not present")
def test_the_catechism():
    doc = B.build_document()
    text = "\n\n".join(p.content for p in doc.passages)
    asked = [int(n) for n in re.findall(r"(?m)^Q\. (\d+)\. ", text)]
    assert asked == list(range(1, B.QUESTIONS + 1))
    assert sum(k.startswith("baltimore-catechism-3/lesson-")
               for k in dict.fromkeys(p.chapter_key for p in doc.passages)) == B.LESSONS
    assert len({p.anchor for p in doc.passages}) == len({p.reference for p in doc.passages}) == len(doc.passages)
    assert {"Lesson 2, On God and His Perfections",
            "Lesson 8, On Our Lord’s Passion, Death, Resurrection and Ascension"} <= {
        p.chapter_label for p in doc.passages}
    assert health.check_documents("catechism", [doc], report=False) == []
    # The 1921 rules, which the later reprint behind the typed copy changed.
    assert "is the abstaining from midnight from everything which is taken as food or drink" in text
    assert "have completed their twenty-first year and have not yet begun their sixtieth" in text
    assert "forbidden to eat flesh-meat, but are allowed the usual number of meals." in text
    assert "does not break the fast" not in text and "under 59 years" not in text
