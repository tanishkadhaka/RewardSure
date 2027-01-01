"""Work out the promised cashback in Python, separately from the SQL rules.

The generator uses this to print correct amounts. RewardSure never reports these
figures; the tests compare them with the SQL results.
"""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from app.ingestion.statement import Line

CAP = Decimal("1000.00")


def _capped(purchases: Sequence[Line], refunds: Sequence[Line]) -> Decimal:
    total = Decimal("0.00")
    for purchase in purchases:
        refunded = sum(r.amount for r in refunds if r.original_reference == purchase.reference)
        rate = Decimal("0.05") if purchase.category == "Travel" else Decimal("0.01")
        remaining = max(purchase.amount - refunded, Decimal(0))
        total += (remaining * rate).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return min(total, CAP)


def expected_cashback(periods: Sequence[Sequence[Line]]) -> list[tuple[Decimal, Decimal]]:
    """(earned, reversal) for each period of one card, given its lines in date order."""
    results = []
    purchases = [[line for line in lines if line.kind == "purchase"] for lines in periods]
    known: list[Line] = []
    for index, lines in enumerate(periods):
        before = list(known)
        known += [line for line in lines if line.kind == "refund"]
        reversal = sum(
            (_capped(old, before) - _capped(old, known) for old in purchases[:index]), Decimal("0.00")
        )
        results.append((_capped(purchases[index], known), reversal))
    return results
