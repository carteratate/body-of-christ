import pytest
from enrichment.prompts.base import compose_generation_system
from enrichment.prompts.generation import generation_system
from enrichment.prompts.classification import classification_system, COLLECTION_NOTES
from publication import SOURCE_BUILDS

ALL = sorted(SOURCE_BUILDS)


# --- Pass 1: generation scaffolding ---

def test_compose_injects_guidance():
    s = compose_generation_system("COLLECTION GUIDANCE MARKER")
    assert "COLLECTION GUIDANCE MARKER" in s
    assert "2" in s and "12" in s  # facet count bounds mentioned


@pytest.mark.parametrize("collection", ALL)
def test_every_collection_has_a_generation_prompt(collection):
    s = generation_system(collection)
    assert isinstance(s, str) and len(s) > 200
    assert "ANNOTATION" not in s


# --- Pass 2: classification ---

def test_classification_prompt_lists_full_taxonomy():
    s = classification_system("bible")
    for term in ["explicit", "settled", "inferential",
                 "doctrinal", "scriptural", "typological", "philosophical",
                 "moral", "historical", "devotional", "juridical"]:
        assert term in s


def test_classification_splices_collection_note():
    s = classification_system("canon-law")
    assert COLLECTION_NOTES["canon-law"] in s


@pytest.mark.parametrize("collection", ALL)
def test_every_collection_has_a_classification_note(collection):
    assert collection in COLLECTION_NOTES
    assert len(COLLECTION_NOTES[collection]) > 20


# --- Grounding: textual distance only, not tradition/authority/certainty ---

# --- Pass 3: annotation assembly ---
