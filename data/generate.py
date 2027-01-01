"""Write the synthetic sample statements. The same seed gives the same files.

    python -m data.generate

Each scenario is one fictional card with a January and a February statement.
`manifest.json` records what was seeded, so tests can check what is found.
"""

import argparse
import json
import random
from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.ingestion.statement import CREDIT_KINDS, Line, Statement, Totals, kind_of
from data.expected import expected_cashback
from data.layouts import LAYOUTS

SEED = 20260101
SAMPLES = Path(__file__).parent / "samples"
MONTHS = (date(2026, 1, 1), date(2026, 2, 1))
MERCHANTS = {
    "Travel": ["Skylark Air", "Bluebird Rail", "Harbour Stay"],
    "Groceries": ["Green Basket", "Corner Pantry"],
    "Dining": ["Copper Spoon", "Noodle Yard"],
    "Fuel": ["Roadside Fuel"],
    "Shopping": ["Maple Store", "Thread House"],
    "Utilities": ["City Power"],
}


@dataclass
class Card:
    """The two months of one card while they are being built."""

    rng: random.Random
    months: tuple[list[Line], list[Line]]

    def add(
        self,
        month: int,
        category: str,
        amount: str | Decimal,
        description: str,
        day: int | None = None,
        original: str | None = None,
    ) -> Line:
        kind = kind_of(category)
        line = Line(
            posted_on=MONTHS[month].replace(day=day or self.rng.randint(1, 20)),
            reference=f"TX{self.rng.randrange(10**9):09d}",
            original_reference=original,
            description=description,
            category=category,
            kind=kind,
            amount=Decimal(amount),
        )
        self.months[month].append(line)
        return line

    def purchase(self, month: int, category: str, low: int, high: int) -> Line:
        amount = Decimal(self.rng.randint(low * 100, high * 100)) / 100
        return self.add(month, category, amount, self.rng.choice(MERCHANTS[category]))

    def refund(self, month: int, purchase: Line, amount: Decimal) -> Line:
        return self.add(
            month, "Refund", amount, f"Refund {purchase.description}", day=25, original=purchase.reference
        )


# A scenario adds activity to the card, then returns a function that changes the
# correct amounts into the ones the bank printed, or None
# when the bank is right.
Paid = list[list[Decimal]]  # [cashback credits..., -reversal] for each month
Tamper = Callable[[Card, Paid], None]


def correct(card: Card) -> None:
    pass


def correct_same_period_refund(card: Card) -> None:
    purchase = card.purchase(0, "Travel", 4000, 6000)
    card.refund(0, purchase, purchase.amount / 2 // 1)


def correct_later_refund(card: Card) -> None:
    purchase = card.purchase(0, "Travel", 4000, 6000)
    card.refund(1, purchase, purchase.amount)


def correct_capped_later_refund(card: Card) -> None:
    """Still above the cap after the refund, so nothing is reversed."""
    purchase = card.add(0, "Travel", "30000.00", "Skylark Air")
    card.refund(1, purchase, Decimal("10000.00"))


def unmatched_refund(card: Card) -> None:
    card.add(1, "Refund", "750.00", "Refund Maple Store", day=25, original="TX999999999")


def wrong_rate(card: Card) -> Tamper:
    """One travel purchase is paid at 1% instead of 5%."""
    purchase = card.purchase(0, "Travel", 2000, 4000)

    def tamper(_: Card, paid: Paid) -> None:
        paid[0][0] -= (purchase.amount * Decimal("0.04")).quantize(Decimal("0.01"))

    return tamper


def missed_cap(card: Card) -> Tamper:
    """₹30,000 of travel is paid as if there were no cap."""
    card.add(0, "Travel", "30000.00", "Harbour Stay")

    def tamper(_: Card, paid: Paid) -> None:
        paid[0][0] = Decimal("1500.00")

    return tamper


def missing_reversal(card: Card) -> Tamper:
    """A later refund is not followed by a cashback reversal."""
    correct_later_refund(card)

    def tamper(_: Card, paid: Paid) -> None:
        paid[1] = paid[1][:1]

    return tamper


def rewarded_fee(card: Card) -> Tamper:
    """A fee earns 1%, which it should not."""
    card.add(0, "Fee", "1500.00", "Annual fee")

    def tamper(_: Card, paid: Paid) -> None:
        paid[0][0] += Decimal("15.00")  # 1% of the fee

    return tamper


def duplicate_credit(card: Card) -> Tamper:
    def tamper(_: Card, paid: Paid) -> None:
        paid[0].append(paid[0][0])

    return tamper


SCENARIOS: list[Callable[[Card], Tamper | None]] = [
    correct,
    correct_same_period_refund,
    correct_later_refund,
    correct_capped_later_refund,
    unmatched_refund,
    wrong_rate,
    missed_cap,
    missing_reversal,
    rewarded_fee,
    duplicate_credit,
]


def _build(card_ref: str, scenario: Callable, rng: random.Random) -> tuple[list[Statement], list[dict]]:
    """One card's two statements and the exceptions they should raise."""
    card = Card(rng, ([], []))
    for month in (0, 1):
        # Small enough that ordinary spending never reaches the cap.
        card.purchase(month, "Travel", 1000, 3000)
        for category in rng.sample(["Groceries", "Dining", "Fuel", "Shopping", "Utilities"], 4):
            card.purchase(month, category, 100, 2500)
    card.add(0, "Fee", "199.00", "Late payment fee")
    card.add(1, "Interest", "86.40", "Interest charge")
    card.add(1, "Payment", "2000.00", "Card bill payment")
    tamper = scenario(card)

    # The true amounts. An unmatched refund has no purchase, so it changes nothing.
    true = expected_cashback(card.months)
    paid: Paid = [[earned] + ([-reversal] if reversal else []) for earned, reversal in true]
    if tamper:
        tamper(card, paid)

    statements, seeded = [], []
    balance = Decimal(rng.randint(100000, 900000)) / 100
    for month, start in enumerate(MONTHS):
        earned, reversal = true[month]
        difference = sum(paid[month]) - (earned - reversal)
        if difference:
            assert abs(difference) > 1, "a seeded error must be larger than the tolerance"
            seeded.append(
                {
                    "type": "cashback_mismatch",
                    "period_start": start.isoformat(),
                    "expected": str(earned - reversal),
                    "paid": str(sum(paid[month])),
                }
            )
        end = start.replace(day=monthrange(start.year, start.month)[1])
        for amount in paid[month]:
            if amount > 0:
                card.add(month, "Cashback", amount, "Cashback credit", day=end.day)
            elif amount < 0:
                card.add(month, "Cashback reversal", -amount, "Cashback reversed", day=end.day)
        statement = make_statement(card_ref, start, end, card.months[month], balance)
        balance = statement.totals.closing_balance
        statements.append(statement)
    if scenario is unmatched_refund:
        seeded.append({"type": "unmatched_refund", "period_start": MONTHS[1].isoformat()})
    return statements, seeded


def make_statement(card_ref: str, start: date, end: date, lines: list[Line], opening: Decimal) -> Statement:
    sums = dict.fromkeys(
        ["travel", "purchase", "refund", "fee", "interest", "payment", "cashback", "cashback_reversal"],
        Decimal("0.00"),
    )
    closing = opening
    for line in lines:
        sums["travel" if line.category == "Travel" else line.kind] += line.amount
        closing += -line.amount if line.kind in CREDIT_KINDS else line.amount
    totals = Totals(
        opening_balance=opening,
        travel_purchases=sums["travel"],
        other_purchases=sums["purchase"],
        refunds=sums["refund"],
        fees=sums["fee"],
        interest=sums["interest"],
        payments=sums["payment"],
        cashback=sums["cashback"],
        cashback_reversals=sums["cashback_reversal"],
        closing_balance=closing,
    )
    return Statement(card_ref, start, end, tuple(sorted(lines, key=lambda line: line.posted_on)), totals)


def generate(folder: Path, seed: int = SEED) -> list[dict]:
    """Write every scenario in every layout and return the manifest."""
    rng = random.Random(seed)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = []
    number = 0
    for layout, render in LAYOUTS.items():
        for scenario in SCENARIOS:
            number += 1
            card_ref = f"CARD-{number:04d}"
            statements, seeded = _build(card_ref, scenario, rng)
            files = []
            for statement in statements:
                name = f"{layout}-{card_ref}-{statement.period_start:%Y-%m}.pdf"
                (folder / name).write_bytes(render(statement))
                files.append(name)
            manifest.append(
                {
                    "card_ref": card_ref,
                    "layout": layout,
                    "scenario": scenario.__name__,
                    "files": files,
                    "exceptions": seeded,
                }
            )
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m data.generate")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=SAMPLES)
    options = parser.parse_args()
    written = generate(options.out, options.seed)
    print(f"Wrote {sum(len(card['files']) for card in written)} statements to {options.out}")
