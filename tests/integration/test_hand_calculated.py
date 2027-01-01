"""Compare the SQL rules with the owner's hand-worked answers.

The owner writes tests/unit/hand_calculated.csv; see docs/hand-calculated.md.
Never generate or edit that file.
"""

import csv
from decimal import Decimal
from itertools import groupby
from pathlib import Path

import pytest

from tests.helpers import line, load, results

ANSWERS = Path(__file__).parent.parent / "unit" / "hand_calculated.csv"


def cases():
    if not ANSWERS.exists():
        return [
            pytest.param([], marks=pytest.mark.skip(reason="the owner has not written hand_calculated.csv"))
        ]
    with ANSWERS.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    assert rows, "hand_calculated.csv has no rows"
    return [pytest.param(list(group), id=name) for name, group in groupby(rows, lambda row: row["case"])]


@pytest.mark.parametrize("rows", cases())
def test_hand_calculated(engine, rows):
    months: list[list] = [[] for _ in range(max(int(row["period"]) for row in rows))]
    answers = {}
    for row in rows:
        period = int(row["period"])
        if row["category"] == "expected":
            answers[period] = Decimal(row["amount"])
        else:
            original = row["original_reference"] or None
            day = 20 if original else 10
            months[period - 1].append(line(row["category"], row["amount"], row["reference"], original, day))
    assert answers, "this case has no expected row"
    load(engine, *months)
    sql = {number: row.expected for number, row in enumerate(results(engine), start=1)}
    assert {period: sql[period] for period in answers} == answers
