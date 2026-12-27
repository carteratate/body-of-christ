"""5.6a (Carter, 9 Dec 2026): what each model reads for a condemned passage, a document by
a writer the Church condemned that a history quotes as a record (Arius's letter in
Socrates), and that a request without one is unchanged (`test_rejected_voice_prompts`
pins those requests' text).
"""
from __future__ import annotations

import json

from app.rag.compare import judge
from app.rag.steps.passage_role import (
    CONDEMNED_INSTRUCTION, REJECTED_INSTRUCTION, condemned_note, instruction_for,
    rejected_note, voice_instructions, voice_note,
)
from app.rag.steps.rerank_docs import cohere_document, llm_card
from app.rag.steps.llm_rerank import listwise
from app.rag.steps import explain
from app.models.documents import ReaderPassage
from tests.test_rejected_voice_prompts import (
    CANON, CONDEMNED as REJECTED, OBJECTION, REPORT, _candidate, _explain_messages,
    _listwise_request, _ranked, _result,
)

ARIUS = dict(
    chunk_id="c4", content="To our very dear lord, the man of God, the faithful and orthodox "
                           "Eusebius, Arius, unjustly persecuted by Alexander the pope.",
    reference="Socrates Scholasticus — The Ecclesiastical History, Book I, Chapter V",
    collection="church-fathers", document_id="d4",
    document_title="The Ecclesiastical History of Socrates Scholasticus",
    author="Socrates Scholasticus",
    unit_label="Letter of Arius to Eusebius of Nicomedia", voice="condemned",
)
NOTE = ("Condemned writer's document (Letter of Arius to Eusebius of Nicomedia): a document "
        "by a writer the Church condemned, quoted as a historical record; never present it "
        "as the teaching of the history, its author or the Church.")


def test_the_note_carries_carters_wording():
    assert condemned_note("condemned", ARIUS["unit_label"]) == NOTE
    assert voice_note("condemned", ARIUS["unit_label"]) == NOTE
    assert condemned_note("rejected", "x") is None and rejected_note("condemned", "x") is None
    assert voice_note(None, "Objection 1") is None
    assert voice_note("rejected", "Objection 1") == rejected_note("rejected", "Objection 1")


def test_instructions_follow_the_voices_present():
    assert voice_instructions([_ranked(OBJECTION), _ranked(CANON)]) is None
    assert voice_instructions([_ranked(REJECTED)]) == REJECTED_INSTRUCTION
    assert voice_instructions([_ranked(ARIUS)]) == CONDEMNED_INSTRUCTION
    assert voice_instructions([_ranked(ARIUS), _ranked(REJECTED)]) == (
        f"{REJECTED_INSTRUCTION}\n\n{CONDEMNED_INSTRUCTION}")
    assert instruction_for("condemned") == CONDEMNED_INSTRUCTION
    assert instruction_for(None) is None


def test_cards_carry_the_note_after_the_header():
    assert cohere_document(_candidate(ARIUS)).startswith(
        f"[{ARIUS['reference']}] [{ARIUS['unit_label']}]\n{NOTE}\nTo our very dear lord")
    assert llm_card(_candidate(ARIUS)).split("\n")[1] == NOTE


def test_listwise_adds_the_instruction_once():
    system, user = _listwise_request([_ranked(OBJECTION), _ranked(ARIUS), _ranked(CANON)])
    assert system.count(CONDEMNED_INSTRUCTION) == 1
    assert REJECTED_INSTRUCTION not in system
    assert system.replace(f"{CONDEMNED_INSTRUCTION}\n\n", "") == listwise._LISTWISE_SYSTEM
    assert user.count("Condemned writer's document") == 1
    assert json.dumps(NOTE, ensure_ascii=False)[1:-1] in user


def test_explanation_has_the_note_and_the_instruction():
    system, user = _explain_messages(ARIUS)
    assert system["content"] == f"{explain._EXPLAIN_SYSTEM}\n\n{CONDEMNED_INSTRUCTION}"
    assert user["content"].startswith(f"Question: q\n\n{NOTE}\nPassage (")


def test_judge_sees_what_production_sees():
    result = _result(OBJECTION, ARIUS)
    assert [b["text"] for b in judge._system_blocks([result])] == [
        judge._JUDGE_SYSTEM, CONDEMNED_INSTRUCTION]
    assert judge._build_prompt("q", [result], REPORT).count("Condemned writer's document") == 1


def test_the_payload_models_accept_the_voice():
    fields = ReaderPassage.model_fields
    assert "condemned" in str(fields["voice"].annotation)
