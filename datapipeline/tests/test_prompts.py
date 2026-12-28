import pytest
from enrichment.prompts.generation import _GUIDANCE, generation_system
from enrichment.prompts.classification import classification_system, COLLECTION_NOTES
from publication import SOURCE_BUILDS

ALL = sorted(SOURCE_BUILDS)


# --- Pass 1: generation scaffolding ---

@pytest.mark.parametrize("collection", ALL)
def test_every_collection_has_a_generation_prompt(collection):
    assert _GUIDANCE[collection] in generation_system(collection)


# --- Pass 2: classification ---

def test_classification_prompt_lists_full_taxonomy():
    s = classification_system("bible")
    for term in ["explicit", "settled", "inferential",
                 "doctrinal", "scriptural", "typological", "philosophical",
                 "moral", "historical", "devotional", "juridical"]:
        assert term in s


@pytest.mark.parametrize("collection", ALL)
def test_every_collection_has_a_classification_note(collection):
    assert COLLECTION_NOTES[collection] in classification_system(collection)
