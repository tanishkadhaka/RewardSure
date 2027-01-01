"""Random refund histories: the SQL rules must agree with a separate Python calculation."""

import random

from data.expected import expected_cashback
from tests.helpers import line, load, results


def test_random_histories(engine):
    rng = random.Random(7)
    months = []
    purchases = []
    for month in range(1, 7):
        lines = []
        for number in range(8):
            category = rng.choice(["Travel", "Dining"])
            bought = line(category, f"{rng.randint(1, 1200000) / 100:.2f}", f"P{month}-{number}")
            lines.append(bought)
            purchases.append(bought)
        for number, bought in enumerate(rng.sample(purchases, 5)):
            purchases.remove(bought)
            amount = (bought.amount * rng.randint(1, 100) / 100).quantize(bought.amount)
            if amount:
                lines.append(line("Refund", str(amount), f"R{month}-{number}", bought.reference, day=20))
        months.append(lines)
    load(engine, *months)
    python = expected_cashback(months)
    assert [(row.earned, row.reversal) for row in results(engine)] == python
    assert any(reversal for _, reversal in python)
