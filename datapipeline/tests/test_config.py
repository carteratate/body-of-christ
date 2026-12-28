from config import Settings


def test_passage_size_is_3500():
    s = Settings(
        DATABASE_URL="postgres://x",
        OPENAI_API_KEY="sk-x",
        QDRANT_URL="https://q",
        QDRANT_API_KEY="qk",
    )
    assert s.MAX_PASSAGE_CHARS == 3500
