import logging
from typing import Annotated, Any, Literal, Mapping, Optional

from pydantic import AfterValidator, BaseModel, model_validator

from app.rag.constants import VALID_COLLECTIONS
from app.translations import BIBLE_TRANSLATION, canonical_translation

logger = logging.getLogger(__name__)

# A new account searches every collection until it chooses otherwise (Carter, 17 Dec
# 2026), in the order the web lists them (apps/web/src/lib/collections.ts).
DEFAULT_COLLECTIONS = ["bible", "catechism", "summa", "papal", "councils", "church-fathers",
                       "theologians", "church-law", "roman-curia"]

StandardQuota = Literal[3, 4, 5]
PreferenceQuota = Literal[3, 4, 5, 10]
Theme = Literal["dark", "light"]
# How search result cards are drawn (0047): "tint" on the collection colour, "plain"
# like a saved passage.
ResultCardStyle = Literal["tint", "plain"]
DEFAULT_RESULT_CARD_STYLE: ResultCardStyle = "tint"


def _known_translation(value: str) -> str:
    translation = canonical_translation(value)
    if translation is None:
        raise ValueError(f"Unknown translation: {value!r}")
    return translation


def _known_collections(values: list[str]) -> list[str]:
    invalid = [value for value in values if value not in VALID_COLLECTIONS]
    if invalid:
        raise ValueError(f"Unknown collections: {invalid}")
    unique = list(dict.fromkeys(values))
    if not unique:
        raise ValueError("At least one collection is required")
    return unique


Translation = Annotated[str, AfterValidator(_known_translation)]
Collections = Annotated[list[str], AfterValidator(_known_collections)]


class PreferenceValues(BaseModel):
    preferred_translation: Translation
    default_collections: Collections
    # Kept for pages loaded before the amount selector went (Dec 2026) and for the stored
    # columns; nothing reads them to run a search.
    default_quota: PreferenceQuota = 3
    last_standard_quota: StandardQuota = 3
    theme: Theme = "dark"

    @model_validator(mode="after")
    def validate_focused_quota(self) -> "PreferenceValues":
        if self.default_quota == 10 and len(self.default_collections) != 1:
            raise ValueError("Focused quota 10 requires exactly one collection")
        return self


class PreferencesResponse(PreferenceValues):
    # An account setting, not a guest draft's. None from a guest claim that created
    # the account's settings: the client keeps its own choice.
    result_card_style: Optional[ResultCardStyle] = None

    @classmethod
    def from_stored(cls, row: Mapping[str, Any]) -> "PreferencesResponse":
        """Preferences as stored, tolerating collection keys this API does not know
        (5.1b.1): they are dropped, the defaults stand in if none remain, and a focused
        quota left without exactly one collection returns to the standard quota. A
        stored key the API stops accepting is then a changed default, not a 500. Only
        reads are tolerant; a PUT still refuses an unknown key."""
        stored = list(row["default_collections"] or [])
        collections = [c for c in dict.fromkeys(stored) if c in VALID_COLLECTIONS]
        unknown = [c for c in stored if c not in VALID_COLLECTIONS]
        if unknown:
            logger.warning(
                "preferences: dropped unknown stored collection keys",
                extra={"unknown_collection_keys": [str(c) for c in unknown]},
            )
        collections = collections or list(DEFAULT_COLLECTIONS)
        quota = row["default_quota"]
        if quota == 10 and len(collections) != 1:
            quota = row["last_standard_quota"]
        return cls(
            # An old label is the default Bible, never the Douay-Rheims.
            preferred_translation=(canonical_translation(row.get("preferred_translation"))
                                   or BIBLE_TRANSLATION),
            default_collections=collections,
            default_quota=quota,
            last_standard_quota=row["last_standard_quota"],
            theme=row["theme"],
            result_card_style=row.get("result_card_style"),
        )


class PreferencesUpdate(BaseModel):
    preferred_translation: Optional[Translation] = None
    default_collections: Optional[Collections] = None
    default_quota: Optional[PreferenceQuota] = None
    last_standard_quota: Optional[StandardQuota] = None
    theme: Optional[Theme] = None
    result_card_style: Optional[ResultCardStyle] = None
