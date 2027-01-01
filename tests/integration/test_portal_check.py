"""The portal check, in a real browser against a real (mock) portal."""

from contextlib import contextmanager
from decimal import Decimal
from threading import Thread

import pytest
import uvicorn
from sqlalchemy import text

from app import portal_check
from app.portal_check import PortalUnavailable, check_portal, read_rupees
from portal.app import create_app
from tests.helpers import count, line, load

PNG = b"\x89PNG\r\n\x1a\n"


@contextmanager
def running(site):
    server = uvicorn.Server(uvicorn.Config(site, port=0, log_level="warning"))
    thread = Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            assert thread.is_alive(), "the portal did not start"
            thread.join(0.01)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join()


def january(paid: str, card_ref: str = "CARD-0001") -> dict:
    return {"card_ref": card_ref, "period_start": "2026-01-01", "period_end": "2026-01-31", "paid": paid}


def run(engine, evidence, *payments: dict):
    with running(create_app(list(payments))) as url:
        return check_portal(engine, url, evidence)


def stored(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM portal_checks ORDER BY id")).all()


def test_wrong_amount_fails_and_leaves_evidence(engine, tmp_path):
    load(engine, [line("Travel", "2000.00")])
    [check] = run(engine, tmp_path, january("20.00"))
    assert (check.outcome, check.expected, check.shown) == ("mismatch", Decimal("100.00"), Decimal("20.00"))
    assert check.difference == Decimal("-80.00")
    assert (tmp_path / check.screenshot).read_bytes().startswith(PNG)
    [row] = stored(engine)
    assert (row.outcome, row.expected, row.shown, row.shown_text) == (
        "mismatch", Decimal("100.00"), Decimal("20.00"), "₹20.00",
    )  # fmt: skip
    assert row.screenshot == check.screenshot and row.at


@pytest.mark.parametrize(
    ("shown", "outcome"),
    [
        ("100.00", "match"),
        ("101.00", "match"),
        ("99.00", "match"),
        ("101.01", "mismatch"),
        ("98.99", "mismatch"),
    ],
)
def test_tolerance_boundary(engine, tmp_path, shown, outcome):
    load(engine, [line("Travel", "2000.00")])
    [check] = run(engine, tmp_path, january(shown))
    assert check.outcome == outcome
    assert len(list(tmp_path.iterdir())) == (outcome == "mismatch")


def test_negative_and_large_amounts_are_read_from_the_page(engine, tmp_path):
    load(engine, [line("Travel", "90000.00")], [line("Refund", "90000.00", "TX2", "TX1")])
    february = {**january("-1000.00"), "period_start": "2026-02-01", "period_end": "2026-02-28"}
    checks = run(engine, tmp_path, january("1000.00"), february)
    assert [(check.shown, check.outcome) for check in checks] == [
        (Decimal("1000.00"), "match"),
        (Decimal("-1000.00"), "match"),
    ]


@pytest.mark.parametrize(
    "payments",
    [[january("100.00", "CARD-0002")], [{**january("100.00"), "period_end": "2026-01-30"}]],
    ids=["unknown card", "other period"],
)
def test_missing_from_the_portal_fails_with_evidence(engine, tmp_path, payments):
    load(engine, [line("Travel", "2000.00")])
    [check] = run(engine, tmp_path, *payments)
    assert (check.outcome, check.shown, check.difference) == ("not_shown", None, None)
    assert (tmp_path / check.screenshot).is_file()


def test_period_listed_twice_is_not_guessed(engine, tmp_path):
    load(engine, [line("Travel", "2000.00")])
    [check] = run(engine, tmp_path, january("100.00"), january("20.00"))
    assert (check.outcome, check.shown, check.shown_text) == ("unreadable", None, "₹100.00 | ₹20.00")


def test_broken_portal_stops_the_run_and_is_not_a_finding(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(portal_check, "TIMEOUT_MS", 500)
    load(engine, [line("Travel", "2000.00")])
    site = create_app([january("100.00")])
    site.router.routes = [route for route in site.router.routes if getattr(route, "path", "") != "/cashback"]
    with running(site) as url, pytest.raises(PortalUnavailable, match="CARD-0001"):
        check_portal(engine, url, tmp_path)
    with pytest.raises(PortalUnavailable):
        check_portal(engine, url, tmp_path)  # the portal has now stopped
    assert count(engine, "portal_checks") == 0


def test_no_failure_is_stored_when_the_screenshot_cannot_be_saved(engine, tmp_path):
    load(engine, [line("Travel", "2000.00")])
    blocked = tmp_path / "not-a-folder"
    blocked.write_text("")
    with pytest.raises(Exception, match="not-a-folder|ENOTDIR|EEXIST"):
        run(engine, blocked, january("20.00"))
    assert count(engine, "portal_checks") == 0


@pytest.mark.parametrize("printed", ["", "100.00", "₹100", "₹1,0.00", "$100.00", "₹1.00 | ₹1.00", "₹1.005"])
def test_unreadable_amounts(printed):
    assert read_rupees(printed) is None
