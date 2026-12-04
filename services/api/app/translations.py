"""The Bible translation a search or a preference names.

Every Bible document is the World English Bible, Catholic Edition (`WEB-C`), so it is the
only valid value. `CPDV` (the 0006 column default) and `douay-rheims` were labels for
translations the corpus never held; old browsers, saved drafts and stored preferences
still send them, so both are accepted and read as `WEB-C`. The label steers nothing in
retrieval.
"""

BIBLE_TRANSLATION = "WEB-C"
OLD_TRANSLATION_ALIASES = frozenset({"CPDV", "douay-rheims"})


def canonical_translation(value: object) -> str | None:
    """`WEB-C` for `WEB-C` or an old alias; None for anything else."""
    if isinstance(value, str) and (value == BIBLE_TRANSLATION or value in OLD_TRANSLATION_ALIASES):
        return BIBLE_TRANSLATION
    return None
