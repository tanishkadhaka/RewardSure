"""A mock rewards website for a fictional card. It only shows its own numbers.

    uvicorn portal.app:app --port 8001

It shares no code or data with RewardSure's rules, so a check against it is a
real comparison. `python -m data.portal` writes the amounts it shows.
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

HERE = Path(__file__).parent
PAYMENTS = HERE / "payments.json"
templates = Jinja2Templates(HERE / "templates")


def period_label(start: str, end: str) -> str:
    return " to ".join(f"{date.fromisoformat(day):%d %b %Y}" for day in (start, end))


def rupees(amount: str) -> str:
    value = Decimal(amount)
    return f"{'-' if value < 0 else ''}₹{abs(value):,.2f}"


def create_app(payments: list[dict]) -> FastAPI:
    site = FastAPI(title="Pebblewick Rewards")
    cards: dict[str, list[dict]] = {}
    for item in payments:
        row = {"period": period_label(item["period_start"], item["period_end"]), "paid": rupees(item["paid"])}
        cards.setdefault(item["card_ref"], []).append(row)

    @site.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return templates.TemplateResponse(request, "home.html")

    @site.get("/cashback", response_class=HTMLResponse)
    def cashback(request: Request, card: str):
        return templates.TemplateResponse(
            request,
            "cashback.html",
            {"card": card, "rows": cards.get(card)},
            status_code=200 if card in cards else 404,
        )

    return site


app = create_app(json.loads(PAYMENTS.read_text()))
