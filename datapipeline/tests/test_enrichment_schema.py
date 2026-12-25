# datapipeline/tests/test_enrichment_schema.py
import pytest
from pydantic import ValidationError
from enrichment.schema import (
    GenFacet, GenerationOutput, ClassificationOutput, AnnotationOutput, identify_facets,
)


def test_generation_output_parses_without_annotation():
    g = GenerationOutput.model_validate(
        {"facets": [{"text": "t", "takeaway": "tk", "question": "q"}]})
    assert g.facets[0].text == "t"
    assert g.facets[0].takeaway == "tk"
    assert not hasattr(g, "annotation")


def test_gen_facet_requires_takeaway():
    with pytest.raises(ValidationError):
        GenerationOutput.model_validate({"facets": [{"text": "t", "question": "q"}]})


def test_generation_tool_schema_facet_property_order():
    # The declared order must be text -> takeaway -> question: the takeaway is meant to be
    # generated conditioned on the text (per the prompt's instructions).
    gs = GenerationOutput.model_json_schema()
    facet_schema = gs["$defs"]["GenFacet"]
    assert list(facet_schema["properties"]) == ["text", "takeaway", "question"]


# --- identify_facets(): stable, deterministic facet ids ---

def test_identify_facets_assigns_sequential_ids_from_position():
    facets = [GenFacet(text=f"t{i}", takeaway=f"tk{i}", question=f"q{i}") for i in range(3)]
    identified = identify_facets(facets)
    assert [f.id for f in identified] == ["f1", "f2", "f3"]
    assert [f.text for f in identified] == ["t0", "t1", "t2"]
    assert [f.takeaway for f in identified] == ["tk0", "tk1", "tk2"]
    assert [f.question for f in identified] == ["q0", "q1", "q2"]


def test_identify_facets_empty_list():
    assert identify_facets([]) == []


def test_classification_rejects_bad_kind():
    with pytest.raises(ValidationError):
        ClassificationOutput.model_validate(
            {"labels": [{"grounding": "explicit", "evidence": "x", "kind": "nope"}]})


def test_classification_rejects_bad_grounding():
    with pytest.raises(ValidationError):
        ClassificationOutput.model_validate(
            {"labels": [{"grounding": "traditional", "evidence": "x", "kind": "doctrinal"}]})


def test_classification_accepts_juridical_kind():
    c = ClassificationOutput.model_validate(
        {"labels": [{"facet_id": "f1", "grounding": "explicit", "evidence": "x", "kind": "juridical"}]})
    assert c.labels[0].kind == "juridical"


def test_label_requires_facet_id():
    with pytest.raises(ValidationError):
        ClassificationOutput.model_validate(
            {"labels": [{"grounding": "explicit", "evidence": "x", "kind": "doctrinal"}]})


def test_tool_schemas_are_dicts_with_properties():
    gs = GenerationOutput.model_json_schema()
    cs = ClassificationOutput.model_json_schema()
    ans = AnnotationOutput.model_json_schema()
    assert gs["type"] == "object" and "facets" in gs["properties"]
    assert "annotation" not in gs["properties"]
    assert cs["type"] == "object" and "labels" in cs["properties"]
    assert ans["type"] == "object" and "annotation" in ans["properties"]
