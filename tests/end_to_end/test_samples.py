"""PDFs in, correct exceptions out. Each layout is reported on its own."""

import json
from decimal import Decimal

import pytest

from app.ingestion.importer import import_statement
from data.generate import SAMPLES, generate
from tests.helpers import exceptions

MANIFEST = json.loads((SAMPLES / "manifest.json").read_text())


@pytest.mark.parametrize("layout", ["a", "b"])
def test_samples_raise_exactly_the_seeded_exceptions(engine, layout):
    cards = [card for card in MANIFEST if card["layout"] == layout]
    for card in cards:
        for name in card["files"]:
            outcome = import_statement(engine, (SAMPLES / name).read_bytes(), name)
            assert outcome.status == "imported", outcome.detail

    found = [
        (row.card_ref, row.period_start.isoformat(), row.type, row.expected, row.paid)
        for row in exceptions(engine)
    ]
    seeded = [
        (
            card["card_ref"],
            item["period_start"],
            item["type"],
            Decimal(item["expected"]) if "expected" in item else None,
            Decimal(item["paid"]) if "paid" in item else None,
        )
        for card in cards
        for item in card["exceptions"]
    ]
    assert len(seeded) == 6
    assert found == sorted(seeded, key=lambda item: item[:3])


def test_the_committed_samples_match_the_generator(tmp_path):
    generate(tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == {
        p.name: p.read_bytes() for p in SAMPLES.iterdir()
    }
