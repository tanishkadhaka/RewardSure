"""Sample PDFs in, the sample portal checked: every seeded fault and nothing else."""

import json
from decimal import Decimal

from app.ingestion.importer import import_statement
from app.portal_check import check_portal
from data.generate import SAMPLES
from data.portal import PAYMENTS, SEEDED, build
from portal.app import app
from tests.integration.test_portal_check import running


def test_portal_check_finds_exactly_the_seeded_faults(engine, tmp_path):
    for path in sorted(SAMPLES.glob("*.pdf")):
        assert import_statement(engine, path.read_bytes(), path.name).status == "imported"
    with running(app) as url:
        checks = check_portal(engine, url, tmp_path)
    assert len(checks) == 40

    failed = [check for check in checks if check.outcome != "match"]
    seeded = json.loads(SEEDED.read_text())
    assert [(c.card_ref, c.period_start.isoformat(), c.expected, c.shown) for c in failed] == [
        (s["card_ref"], s["period_start"], Decimal(s["expected"]), s["shown"] and Decimal(s["shown"]))
        for s in seeded
    ]
    assert {path.name for path in tmp_path.iterdir()} == {check.screenshot for check in failed}


def test_the_committed_portal_amounts_match_the_generator():
    payments, seeded = build(json.loads((SAMPLES / "manifest.json").read_text()))
    assert json.loads(PAYMENTS.read_text()) == payments
    assert json.loads(SEEDED.read_text()) == seeded
