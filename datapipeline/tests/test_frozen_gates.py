"""The frozen OCR texts that must have passed their gate (1.2f)."""
from __future__ import annotations

import pytest

from ingest import (catena_scans, councils_deferrari, councils_schroeder, john_of_the_cross,
                    npnf110, palladius_lausiac, roman_catechism, salvian_government, stromata_chadwick, teresa_scans)
from ocr.fixes import read_text

WORKS = [
    # Chrysostom on Lazarus and Gregory's Moralia are "pending": a typo in a passage Carter
    # had checked was corrected on 28 Dec 2026, by his decision.
    roman_catechism.WORK, salvian_government.WORK, palladius_lausiac.WORK,
    catena_scans.LUKE.work,     # Carter's check of the 20-passage sample, all matching (14 Dec 2026)
    npnf110.WORK,               # Carter's check, 8 Dec 2026: 20 of 20
    npnf110.GAPS_WORK,          # Carter's check, 8 Dec 2026: 5 of 5
    *(t.work for t in john_of_the_cross.TREATISES),
    teresa_scans.WORKS[0].work, teresa_scans.WORKS[1].work,
    *(ocr for _, ocr, _ in teresa_scans.WORKS[2].volumes),
    *councils_schroeder.WORKS.values(),
    *(w for w, _ in councils_deferrari.WORKS.values()),
    "giles-matthew-paris-lyons-1", "chrystal-ephesus", "hefele-nicaea-2",
    stromata_chadwick.WORK,
]


@pytest.mark.parametrize("work", WORKS)
def test_the_frozen_text_passed_its_gate(work):
    assert read_text(work)["gate"] == "pass"
