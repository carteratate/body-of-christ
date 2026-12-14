# datapipeline: corpus build and publishing rules

Repo-wide invariants are in the root `CLAUDE.md`. **Read `README.md` here before a publish, a
rollback, a store repair or a `reader_access.py --apply`:** every live step needs Carter's
approval in the session and, for a publish, a `PUBLISH_LOCK.json` entry.

- **Two sets of keys.** `publication.SOURCE_ADAPTERS` builds the published collections (the
  keys in `services/api/app/rag/constants.py`); `SOURCE_BUILDS` builds the sources under
  `sources/<key>/`, which keep their old names. The work registry, the 0.1 checks, their known
  defects and the embedding overlap stay keyed by source (`collection_keys.source_of`).
- **A writer that rewrites chunks must keep the reader whole:** call
  `refresh_document_outline` afterwards (a skipped refresh makes the reader slower, never
  stale) and write the document's contents tree with its chunks, or `/toc` falls back to the
  flat chapter list.
- **Derived data is never edited by hand.** `documents.reader_access` comes from
  `rights_inventory.json` (README "Reader access"), held texts from
  `registry/held_texts.json`, genres and forms from `registry/genres.py`.
- **Headings** are marked by adapters through `headings.py` (`MarkedText`, `prepend`), never
  as hand-written offsets. Rule H6 refuses a malformed mark everywhere; H7 and H8 run only
  where `health_patterns.json` opts a collection or document in.
- After a publish that changes vatican.va passages, rerun `python3 -m checks.source_links --write` so
  `services/api/app/source_link_misses.json` stays current.
- The pools here register no jsonb codec, so `json.dumps` on a jsonb parameter is correct
  (the API is the opposite; root §4).

## Tests

```bash
python3 -m pytest tests -n auto --dist loadscope
```

`-n auto` sizes workers by free memory, not CPU count (`tests/conftest.py`). Collection builds
are cached across runs and worktrees (`build_cache.py`, README "Tests");
`THEOCORPUS_NO_BUILD_CACHE=1` turns it off.
