"""The Bible translation label: WEB-C is the only value, CPDV and douay-rheims are old
aliases for it (docs/production-logs-review.md, item 4)."""
import pytest
from pydantic import ValidationError

from app.models.preferences import GuestDraftPreferences, PreferencesResponse, PreferencesUpdate
from app.models.search import SearchFilters
from app.translations import BIBLE_TRANSLATION, canonical_translation


@pytest.mark.parametrize("value", ["WEB-C", "CPDV", "douay-rheims"])
def test_old_values_map_to_web_c(value):
    assert canonical_translation(value) == "WEB-C"


@pytest.mark.parametrize("value", ["cpdv", "NABRE", "", None, 3])
def test_other_values_are_not_a_translation(value):
    assert canonical_translation(value) is None


@pytest.mark.parametrize("value", ["CPDV", "douay-rheims", "NABRE", ""])
def test_a_search_names_web_c_whatever_it_sends(value):
    # Only a label: the search is not refused for an unknown value, as before.
    assert SearchFilters(collections=["bible"], translation=value).translation == "WEB-C"


@pytest.mark.parametrize("value", [None, 3, {"name": "WEB-C"}])
def test_a_search_with_a_translation_that_is_not_text_is_refused(value):
    with pytest.raises(ValidationError):
        SearchFilters(collections=["bible"], translation=value)


def test_a_search_without_a_translation_names_web_c():
    assert SearchFilters(collections=["bible"]).translation == BIBLE_TRANSLATION


@pytest.mark.parametrize("model", [PreferencesUpdate, GuestDraftPreferences])
def test_a_preference_write_with_an_old_value_is_read_as_web_c(model):
    fields = {"default_collections": ["bible"], "default_quota": 3, "last_standard_quota": 3}
    assert model(preferred_translation="CPDV", **fields).preferred_translation == "WEB-C"


@pytest.mark.parametrize("model", [PreferencesUpdate, GuestDraftPreferences])
def test_a_preference_write_with_an_unknown_value_is_refused(model):
    fields = {"default_collections": ["bible"], "default_quota": 3, "last_standard_quota": 3}
    with pytest.raises(ValidationError):
        model(preferred_translation="NABRE", **fields)


@pytest.mark.parametrize("stored", ["CPDV", "douay-rheims", "WEB-C", None, "something-else"])
def test_stored_preferences_read_as_web_c_whatever_the_row_holds(stored):
    response = PreferencesResponse.from_stored({
        "preferred_translation": stored,
        "default_collections": ["bible"],
        "default_quota": 3,
        "last_standard_quota": 3,
        "theme": "dark",
    })
    assert response.preferred_translation == "WEB-C"
