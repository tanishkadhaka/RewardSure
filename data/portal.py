"""Write the amounts the mock portal shows, and which of them are wrong.

    python -m data.portal

The right amounts come from the separate Python calculation in `data.expected`,
never from the SQL rules being tested. `portal_seeded.json` records the faults;
the portal and the checker never read it.
"""

import json
from decimal import Decimal
from pathlib import Path

from app.ingestion.parser import parse
from data.expected import expected_cashback
from data.generate import SAMPLES

PAYMENTS = Path(__file__).parent.parent / "portal" / "payments.json"
SEEDED = Path(__file__).parent / "portal_seeded.json"

# (card, month) -> what the portal shows, given what was earned and reversed.
# None hides the row.
FAULTS = {
    ("CARD-0001", "2026-01"): ("underpaid", lambda earned, reversal: earned - reversal - 25),
    ("CARD-0003", "2026-02"): ("missing reversal", lambda earned, reversal: earned),
    ("CARD-0007", "2026-01"): ("missed cap", lambda earned, reversal: Decimal("1500.00")),
    ("CARD-0012", "2026-01"): ("paid twice", lambda earned, reversal: (earned - reversal) * 2),
    ("CARD-0015", "2026-02"): (
        "just over the tolerance",
        lambda earned, reversal: earned - reversal + Decimal("1.01"),
    ),
    ("CARD-0019", "2026-02"): ("not shown", None),
}
# Different, but within the tolerance, so flagging either would be a false alarm.
ALLOWED = {
    ("CARD-0002", "2026-01"): Decimal("1.00"),
    ("CARD-0014", "2026-02"): Decimal("-1.00"),
}


def build(manifest: list[dict]) -> tuple[list[dict], list[dict]]:
    payments, seeded = [], []
    for card in manifest:
        statements = [parse((SAMPLES / name).read_bytes()) for name in card["files"]]
        due = expected_cashback([statement.lines for statement in statements])
        for statement, (earned, reversal) in zip(statements, due, strict=True):
            right = earned - reversal
            key = (statement.card_ref, f"{statement.period_start:%Y-%m}")
            shown = right + ALLOWED.get(key, 0)
            if key in FAULTS:
                fault, change = FAULTS[key]
                shown = change(earned, reversal) if change else None
                assert shown is None or abs(shown - right) > 1, "a fault must be larger than the tolerance"
                seeded.append(
                    {
                        "card_ref": statement.card_ref,
                        "period_start": statement.period_start.isoformat(),
                        "fault": fault,
                        "expected": str(right),
                        "shown": None if shown is None else str(shown),
                    }
                )
            if shown is not None:
                payments.append(
                    {
                        "card_ref": statement.card_ref,
                        "period_start": statement.period_start.isoformat(),
                        "period_end": statement.period_end.isoformat(),
                        "paid": str(shown),
                    }
                )
    return payments, seeded


if __name__ == "__main__":
    payments, seeded = build(json.loads((SAMPLES / "manifest.json").read_text()))
    PAYMENTS.write_text(json.dumps(payments, indent=2) + "\n")
    SEEDED.write_text(json.dumps(seeded, indent=2) + "\n")
    print(f"Wrote {len(payments)} portal amounts; {len(seeded)} faults seeded")
