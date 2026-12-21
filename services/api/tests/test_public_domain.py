"""The guest reading list matches the rights inventory (public_domain.py)."""
import json

from app import public_domain


def test_the_list_equals_the_inventorys_public_domain_documents():
    rows = json.loads(public_domain.INVENTORY_PATH.read_text())
    assert sorted(public_domain.document_ids()) == public_domain.from_inventory(rows), (
        "rights_inventory.json changed: run `python -m app.public_domain --write` in services/api")


def test_only_pd_statuses_are_listed():
    rows = [
        {"document_id": "a", "status": "pd-us-pre-1931"},
        {"document_id": "b", "status": "pd-dedicated"},
        {"document_id": "c", "status": "in-copyright"},
        {"document_id": "d", "status": "unknown"},
        {"document_id": "e", "status": "permission"},
    ]
    assert public_domain.from_inventory(rows) == ["a", "b"]
