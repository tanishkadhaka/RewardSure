"""Look up each statement on the rewards portal and compare the cashback shown.

Playwright only reads the page and takes the screenshot. The verdict comes from
SQL, and a failed check is never stored without its screenshot.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from itertools import groupby
from pathlib import Path

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import Page, expect, sync_playwright
from sqlalchemy import Engine, insert, text

from app.db.models import PortalCheck

VERDICT = text((Path(__file__).parent / "rules" / "portal_verdict.sql").read_text())
RUPEES = re.compile(r"(-?)₹((?:\d{1,3}(?:,\d{2,3})*|\d+)\.\d{2})")
TIMEOUT_MS = 10_000


class PortalUnavailable(Exception):
    """The portal could not be read, which says nothing about the cashback."""


@dataclass(frozen=True)
class Check:
    card_ref: str
    period_start: date
    expected: Decimal
    shown: Decimal | None
    shown_text: str | None
    difference: Decimal | None
    outcome: str  # "match", "mismatch", "not_shown" or "unreadable"
    screenshot: str | None


def read_rupees(printed: str) -> Decimal | None:
    """None when the text is not exactly one amount. Never a guess."""
    match = RUPEES.fullmatch(printed)
    return Decimal(match[1] + match[2].replace(",", "")) if match else None


def check_portal(engine: Engine, url: str, evidence: Path) -> list[Check]:
    """Check every imported statement. Each run adds new rows to portal_checks."""
    with engine.connect() as conn:
        statements = conn.execute(
            text(
                "SELECT id, card_ref, period_start, period_end FROM statements ORDER BY card_ref, period_start"
            )
        ).all()
    checks = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 800, "height": 500}, device_scale_factor=2)
        page.set_default_timeout(TIMEOUT_MS)
        for card_ref, periods in groupby(statements, key=lambda row: row.card_ref):
            try:
                _open_card(page, url, card_ref)
            except (BrowserError, AssertionError) as error:
                reason = str(error).splitlines()[0]
                raise PortalUnavailable(f"Could not read {card_ref} at {url}: {reason}") from error
            checks += [_check_period(engine, page, statement, evidence) for statement in periods]
    return checks


def _open_card(page: Page, url: str, card_ref: str) -> None:
    """Look the card up as a cardholder would, and wait for the portal's answer."""
    page.goto(url)
    page.get_by_label("Card reference").fill(card_ref)
    page.get_by_role("button", name="Show cashback").click()
    found = page.get_by_role("heading", name=f"Cashback for {card_ref}", exact=True)
    unknown = page.get_by_role("heading", name="No card found", exact=True)
    expect(found.or_(unknown)).to_be_visible(timeout=TIMEOUT_MS)


def _read_period(page: Page, start: date, end: date) -> str | None:
    label = f"{start:%d %b %Y} to {end:%d %b %Y}"
    heading = page.get_by_role("rowheader", name=label, exact=True)
    cells = page.get_by_role("row").filter(has=heading).get_by_role("cell").all_inner_texts()
    # A period listed twice gives two amounts, which read_rupees refuses.
    return " | ".join(cells) if cells else None


def _check_period(engine: Engine, page: Page, statement, evidence: Path) -> Check:
    shown_text = _read_period(page, statement.period_start, statement.period_end)
    shown = read_rupees(shown_text) if shown_text else None
    at = datetime.now(UTC)
    with engine.begin() as conn:
        verdict = conn.execute(
            VERDICT, {"statement_id": statement.id, "shown": shown, "shown_text": shown_text}
        ).one()
        screenshot = None
        if verdict.outcome != "match":
            name = f"{statement.card_ref}-{statement.period_start:%Y-%m}-{at:%Y%m%dT%H%M%S%fZ}.png"
            page.screenshot(path=evidence / name, full_page=True)
            screenshot = name
        values = {"shown_text": shown_text, "screenshot": screenshot, **verdict._mapping}
        conn.execute(
            insert(PortalCheck).values(statement_id=statement.id, at=at, portal_url=page.url, **values)
        )
    return Check(card_ref=statement.card_ref, period_start=statement.period_start, **values)
