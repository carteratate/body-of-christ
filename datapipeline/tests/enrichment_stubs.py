"""Stub model clients, for tests that enrich or embed without calling a model."""
from __future__ import annotations

from types import SimpleNamespace

from enrichment.client import Usage
from enrichment.schema import AnnotationOutput, ClassificationOutput, GenerationOutput


def labels(kinds, grounding="explicit"):
    return [{"facet_id": f"f{i + 1}", "grounding": grounding, "evidence": f"e{i}", "kind": k}
            for i, k in enumerate(kinds)]


def valid_facet_dict(tag):
    """A GenFacet dict that passes validate_generation()'s hard checks: one sentence, and
    a `text` clearly distinct from the takeaway so the anti-copy check doesn't trip."""
    return {
        "text": f"This is the raw working treatment for facet {tag}, written out in "
                f"full theological detail for the purposes of this test.",
        "takeaway": (
            f"This passage establishes David's kingship through a theological claim "
            f"labeled {tag} that remains distinct from any other reading, grounded "
            f"firmly in the surrounding narrative context and consistent with sound "
            f"doctrine throughout."
        ),
        "question": f"q{tag}",
    }


class StubGenClient:
    def __init__(self, facets=2):
        self.gen_calls, self.facets = 0, facets

    async def generate(self, system, context, temperature=None, retry_errors=None,
                       thinking=False, effort=None):
        self.gen_calls += 1
        return GenerationOutput.model_validate(
            {"facets": [valid_facet_dict(str(i)) for i in range(self.facets)]}
        ), Usage(10, 5)

    async def close(self):
        pass


class StubClassifyClient:
    def __init__(self):
        self.cls_calls = 0
        self.ann_calls = 0

    async def classify(self, system, context, facets, temperature=None, retry_errors=None):
        self.cls_calls += 1
        return ClassificationOutput.model_validate(
            {"labels": labels(["doctrinal", "typological"], grounding="settled")}
        ), Usage(8, 3)

    async def assemble_annotation(self, system, context, facets_with_labels, temperature=None, retry_errors=None):
        self.ann_calls += 1
        segments = "\n".join(
            f"[{f['kind'].upper()}{'/' + f['kind_secondary'].upper() if f.get('kind_secondary') else ''} "
            f"| {f['grounding']}]: text for facet {i}"
            for i, f in enumerate(facets_with_labels)
        )
        return AnnotationOutput.model_validate(
            {"annotation": f"SUMMARY: overview.\n\n{segments}"}
        ), Usage(6, 4)

    async def close(self):
        pass


def recording_openai():
    """An OpenAI client that embeds text `n` of a batch as `[n]`, and the list of the
    arguments each embeddings call was given."""
    asked = []

    async def create(**kwargs):
        asked.append(kwargs)
        return SimpleNamespace(data=[SimpleNamespace(index=n, embedding=[float(n)])
                                     for n in range(len(kwargs["input"]))], usage=None)

    async def close():
        pass

    return SimpleNamespace(embeddings=SimpleNamespace(create=create), close=close), asked
