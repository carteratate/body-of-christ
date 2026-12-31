"""The Bible translation codes: WEB-C is the default, DRA the reader's own choice, and
CPDV and douay-rheims old labels for WEB-C (docs/production-logs-review.md, item 4)."""
import pytest
from pydantic import ValidationError

from app.models.preferences import PreferencesResponse, PreferencesUpdate, PreferenceValues
from app.models.search import SearchFilters
from app.translations import canonical_translation


@pytest.mark.parametrize("value", ["WEB-C", "CPDV", "douay-rheims"])
def test_old_values_map_to_web_c(value):
    assert canonical_translation(value) == "WEB-C"


def test_the_douay_rheims_is_kept_wherever_it_is_chosen():
    fields = {"default_collections": ["bible"], "default_quota": 3, "last_standard_quota": 3}
    assert canonical_translation("DRA") == "DRA"
    assert SearchFilters(collections=["bible"], translation="DRA").translation == "DRA"
    assert PreferencesUpdate(preferred_translation="DRA").preferred_translation == "DRA"
    assert PreferenceValues(preferred_translation="DRA", **fields).preferred_translation == "DRA"
    stored = {"preferred_translation": "DRA", "theme": "dark", **fields}
    assert PreferencesResponse.from_stored(stored).preferred_translation == "DRA"


@pytest.mark.parametrize("value", ["CPDV", "douay-rheims", "NABRE", ""])
def test_a_search_names_web_c_whatever_it_sends(value):
    # The search is not refused for an unknown value, as before.
    assert SearchFilters(collections=["bible"], translation=value).translation == "WEB-C"


@pytest.mark.parametrize("model", [PreferencesUpdate, PreferenceValues])
def test_a_preference_write_with_an_old_value_is_read_as_web_c(model):
    fields = {"default_collections": ["bible"], "default_quota": 3, "last_standard_quota": 3}
    assert model(preferred_translation="CPDV", **fields).preferred_translation == "WEB-C"


@pytest.mark.parametrize("model", [PreferencesUpdate, PreferenceValues])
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
