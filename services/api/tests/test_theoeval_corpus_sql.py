"""The corpus identity's SQL, on a throwaway local PostgreSQL with the real migrations."""
from __future__ import annotations

import pytest

from tests.pg_cluster import local_cluster
from tests.test_corpus_facts_migration import EARLIER, PRODUCTION_SCHEMA
from theoeval.corpus_identity import DIGEST, LIVE_PUBLISH

DOC, ONE, TWO = (f"00000000-0000-0000-0000-00000000000{n}" for n in (1, 2, 3))


@pytest.fixture(scope="module")
def db():
    with local_cluster("tc-identity-") as cluster:
        cluster.sql(PRODUCTION_SCHEMA)
        cluster.migrate(*EARLIER, "0042_corpus_facts_retirement_staging.sql")
        yield cluster


@pytest.fixture()
def corpus(db):
    db.sql(f"""TRUNCATE corpus_publishes CASCADE; TRUNCATE documents CASCADE;
        INSERT INTO documents (id, collection, title, author) VALUES ('{DOC}', 'summa', 'Work', 'Thomas');
        INSERT INTO chunks (id, document_id, content, position, reference) VALUES
          ('{ONE}', '{DOC}', 'one', 1, 'a'), ('{TWO}', '{DOC}', 'two', 2, 'b');""")
    return db


def digest(db) -> list[str]:
    return db.sql(DIGEST)[0]


@pytest.mark.parametrize("change", [
    f"UPDATE chunks SET content = 'other' WHERE id = '{ONE}'",
    f"UPDATE chunks SET anchor = reference, reference = NULL WHERE id = '{ONE}'",
    f"UPDATE chunks SET voice = 'rejected' WHERE id = '{ONE}'",
    f"UPDATE documents SET author = 'Someone else' WHERE id = '{DOC}'",
    f"UPDATE documents SET title = 'Another work' WHERE id = '{DOC}'",
    f"UPDATE chunks SET searchable = false WHERE id = '{ONE}'",
])
def test_any_change_the_search_can_see_changes_the_digest(corpus, change):
    before = digest(corpus)
    assert before[0] == "2" and digest(corpus) == before
    corpus.sql(change)
    assert digest(corpus) != before


def test_a_hidden_passage_is_not_part_of_it(corpus):
    corpus.sql(f"UPDATE chunks SET searchable = false WHERE id = '{ONE}'")
    before = digest(corpus)
    corpus.sql(f"UPDATE chunks SET content = 'other' WHERE id = '{ONE}'")
    assert digest(corpus) == before


def publish(db, pid, collection, day, model="'m'", dims="3", **extra) -> None:
    columns = "".join(f", {k}" for k in extra)
    values = "".join(f", {v}" for v in extra.values())
    db.sql(f"""INSERT INTO corpus_publishes (id, collections, qdrant_collection, embed_model, embed_dimensions,
        applied_at{columns}) VALUES ('{pid}', '{{summa}}', '{collection}', {model}, {dims}, {day}{values})""")


def test_the_live_publish_is_the_last_one_applied_and_standing(corpus):
    publish(corpus, "batch-1", "c1", "'2026-01-01'")
    publish(corpus, "batch-2", "c2", "'2026-01-02'")
    publish(corpus, "batch-3", "c3", "'2026-01-03'", rolled_back_at="'2026-01-04'")
    publish(corpus, "batch-4", "c4", "NULL")
    assert corpus.sql(LIVE_PUBLISH) == [["batch-2", "c2", "m", "3"]]
    # A publish that only retires passages keeps the collection and records no embedding.
    publish(corpus, "batch-5", "c2", "'2026-01-05'", model="NULL", dims="NULL")
    assert corpus.sql(LIVE_PUBLISH) == [["batch-5", "c2", "m", "3"]]
