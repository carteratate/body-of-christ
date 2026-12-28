"""1.8d's registry: Lawson's passages redirected into Robertson's sections."""
import registry

ITEM = "1.8d"
DOCUMENT_ID = "cf235300-e37d-5a7a-a421-f50efff38355"
NEW_KEY = "church-fathers/npnf204.xml#vii.ii"


def test_registry_redirects_every_lawson_passage():
    reg = registry.current()
    assert registry.validate(reg) == []
    work = next(w for w in reg.works if w["document_id"] == DOCUMENT_ID)
    assert work["source_key"] == NEW_KEY
    rows = [r for r in reg.passages if r["document_id"] == DOCUMENT_ID]
    lawson = {r["passage_id"] for r in rows if not r["anchor"].startswith("vii.ii.")}
    assert len(lawson) == 52 and all(r["status"] == "redirected"
                                     for r in rows if r["passage_id"] in lawson)
    open_ = {r["old_passage_id"]: r for r in registry.open_redirects(reg)
             if r["document_id"] == DOCUMENT_ID}
    assert set(open_) == lawson
    assert all(r["added_by"] == ITEM and r["new_anchor"].startswith("vii.ii.")
               for r in open_.values())
    # The one live retrieval: Lawson's "(24) There are some other possible objections".
    assert open_["3950df28-240a-5b5b-8c02-069b7ae4dd34"]["new_anchor"] == "vii.ii.xxiv"
    # No removal entry explains Lawson's IDs: the redirects do (spec).
    assert not [e for e in reg.removals if e.get("passage_id") in lawson]
