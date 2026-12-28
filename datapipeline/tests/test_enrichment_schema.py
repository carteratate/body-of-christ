# datapipeline/tests/test_enrichment_schema.py
from enrichment.schema import (
    GenFacet, GenerationOutput, identify_facets,
)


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
