from config import Settings


def test_overlap_defaults_and_per_collection():
    s = Settings(
        DATABASE_URL="postgres://x",
        OPENAI_API_KEY="sk-x",
        QDRANT_URL="https://q",
        QDRANT_API_KEY="qk",
    )
    assert s.MAX_PASSAGE_CHARS == 3500
    # per-collection overlap falls back to the default tuple when unset
    assert s.overlap_for("bible") == s.PER_COLLECTION_OVERLAP["bible"]
    assert s.overlap_for("unknown-collection") == s.DEFAULT_OVERLAP
    assert isinstance(s.overlap_for("summa"), tuple) and len(s.overlap_for("summa")) == 2
