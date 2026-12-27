# datapipeline: corpus build and publishing rules

Repo-wide invariants are in the root `CLAUDE.md`. **Read `README.md` here before a publish, a
rollback, a store repair or a `reader_access.py --apply`.** Every live publish write needs its
`PUBLISH_LOCK.json` entry. Every live step needs Carter's approval in the session, except what
the plan's Decision log entry "Publishing: windows, lock PRs and batches" already approves
(`docs/2026-09-28-corpus-cleanup-plan.md`).

- **Two sets of keys.** `publication.SOURCE_ADAPTERS` builds the published collections (the
  keys in `services/api/app/rag/constants.py`); `SOURCE_BUILDS` builds the sources under
  `sources/<key>/`, which keep their old names. The work registry, the 0.1 checks, their known
  defects and the embedding overlap stay keyed by source (`collection_keys.source_of`).
- **A writer that rewrites chunks must keep the reader whole:** call
  `refresh_document_outline` afterwards and write the document's contents tree with its
  chunks. `/toc` drops a tree whose chapters or anchors no longer exist in reading order, but
  a stale tree whose targets survive still shows its old labels. Row triggers on `chunks` reset the
  outline, so a skipped refresh only makes the reader slower, unless the write bypasses
  triggers (`session_replication_role = replica`, a restore): then the outline goes stale.
- **`registry/works.json` feeds the API and the web.** A change to a collection's works can
  require updating `DOCUMENTS_BY_COLLECTION` (`services/api/tests/test_work_filter.py` checks
  it) and regenerating `apps/web/src/lib/collection-scopes.json`
  (`npx vitest run -u collection-scopes` in `apps/web`).
- **Derived data is never edited by hand.** `documents.reader_access` comes from
  `rights_inventory.json` (README "Reader access"), held texts from
  `registry/held_texts.json`, document facts (genre, form, issuer, dates) from
  `registry/works.json`, whose allowed genres and forms are `registry/genres.py`.
- **Headings** are marked by adapters through `headings.py` (`MarkedText`, `prepend`), never
  as hand-written offsets. Rule H6 refuses a malformed mark everywhere; H7 and H8 run only
  where `health_patterns.json` opts a collection or document in.
- After a publish that changes vatican.va passages, rerun `python3 -m checks.source_links --write` so
  `services/api/app/source_link_misses.json` stays current.
- **After a publish that touches a curated example's documents**, check its passages still
  match `services/api/app/curated_examples.json` (reference, text hash, not retired,
  searchable; `services/api/AGENTS.md`). The API drops one that differs, and a changed
  passage needs Carter's review.
- The pools here register no jsonb codec, so `json.dumps` on a jsonb parameter is correct
  (the API is the opposite; root §4).

## Tests

```bash
python3 -m pytest tests -n auto --dist loadscope
```

`-n auto` sizes workers by free memory, not CPU count (`tests/conftest.py`). Collection builds
are cached across runs and worktrees (`build_cache.py`, README "Tests");
`THEOCORPUS_NO_BUILD_CACHE=1` turns it off.
