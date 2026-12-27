import pytest
from cache import Cache


@pytest.fixture
def cache(tmp_path):
    c = Cache(str(tmp_path / "cache.db"))
    c.init_schema()
    yield c
    c.close()


# --- Cache.canonical_hash: the dependency-artifact hash used to invalidate
# downstream stages when an upstream artifact (facets, labels) actually changes ---

def test_canonical_hash_ignores_dict_key_order():
    a = [{"id": "f1", "text": "t", "takeaway": "tk", "question": "q"}]
    b = [{"question": "q", "takeaway": "tk", "text": "t", "id": "f1"}]
    assert Cache.canonical_hash(a) == Cache.canonical_hash(b)


def test_canonical_hash_sensitive_to_facet_reordering():
    facets = [{"id": "f1", "text": "a"}, {"id": "f2", "text": "b"}]
    reordered = [{"id": "f2", "text": "b"}, {"id": "f1", "text": "a"}]
    assert Cache.canonical_hash(facets) != Cache.canonical_hash(reordered)


def test_canonical_hash_sensitive_to_facet_id_change():
    a = [{"id": "f1", "text": "a"}]
    b = [{"id": "f2", "text": "a"}]
    assert Cache.canonical_hash(a) != Cache.canonical_hash(b)


def test_canonical_hash_sensitive_to_any_facet_field_change():
    base = {"id": "f1", "text": "a", "takeaway": "tk", "question": "q"}
    for field, changed in [("text", "a2"), ("takeaway", "tk2"), ("question", "q2")]:
        variant = {**base, field: changed}
        assert Cache.canonical_hash([base]) != Cache.canonical_hash([variant])


def test_generation_replace_on_new_prompt(cache):
    cache.put_generation("c1", "h1", [{"text": "a", "question": "q"}], "p1", "claude-opus-4-8")
    cache.put_generation("c1", "h1", [{"text": "b", "question": "q"}], "p2", "claude-opus-4-8")
    got = cache.get_generation("c1", "h1")
    assert got["raw_facets"][0]["text"] == "b"
    assert got["prompt_hash"] == "p2"


def test_annotation_independently_rerunnable_without_touching_generation(cache):
    cache.put_generation("c1", "h1", [{"text": "a", "question": "q"}], "p1", "claude-opus-4-8")
    cache.put_annotation("c1", "h1", "SUMMARY: first", "ap1", "claude-sonnet-4-6")
    cache.put_annotation("c1", "h1", "SUMMARY: second", "ap2", "claude-sonnet-4-6")
    assert cache.get_annotation("c1", "h1")["annotation"] == "SUMMARY: second"
    assert cache.get_generation("c1", "h1")["raw_facets"][0]["text"] == "a"


# --- embeddings: content-addressed (exact input text + model + dimensions) ---

def test_embedding_roundtrip(cache):
    input_hash = Cache.embedding_input_hash("some facet text")
    assert cache.get_embedding(input_hash, "text-embedding-3-large", 3) is None
    cache.put_embedding(input_hash, "text-embedding-3-large", 3, [0.1, 0.2, 0.3])
    got = cache.get_embedding(input_hash, "text-embedding-3-large", 3)
    assert got == pytest.approx([0.1, 0.2, 0.3])


def test_a_vector_of_another_length_is_never_stored(cache):
    """The model's native 3072 values, filed under 1536, would be reused by a publish."""
    with pytest.raises(ValueError, match="3072 values as 1536 dimensions"):
        cache.put_embedding("h", "text-embedding-3-large", 1536, [0.0] * 3072)
    assert cache.get_embedding("h", "text-embedding-3-large", 1536) is None


def test_collection_status(cache):
    assert cache.get_collection_status("bible") is None
    cache.set_collection_status("bible", total_chunks=100, enriched=40, complete=False)
    st = cache.get_collection_status("bible")
    assert st["total_chunks"] == 100 and st["enriched"] == 40 and st["complete"] == 0
    cache.set_collection_status("bible", total_chunks=100, enriched=100, complete=True)
    assert cache.get_collection_status("bible")["complete"] == 1


def test_chunk_status_roundtrip_and_miss(cache):
    assert cache.get_chunk_status("c1", "h1") is None
    cache.set_chunk_status("c1", "h1", "classification_failed",
                           raw_response='{"labels": []}', validation_errors="count mismatch")
    st = cache.get_chunk_status("c1", "h1")
    assert st["status"] == "classification_failed"
    assert st["raw_response"] == '{"labels": []}'
    assert st["validation_errors"] == "count mismatch"


def test_chunk_status_replace(cache):
    cache.set_chunk_status("c1", "h1", "classification_failed", raw_response="a", validation_errors="x")
    cache.set_chunk_status("c1", "h1", "annotation_failed", raw_response="b", validation_errors="y")
    st = cache.get_chunk_status("c1", "h1")
    assert st["status"] == "annotation_failed"
    assert st["raw_response"] == "b"
