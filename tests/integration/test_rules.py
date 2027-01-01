"""The SQL rules. Expected amounts are worked out from CLAUDE.md in the comments."""

from decimal import Decimal

import pytest

from tests.helpers import exceptions, line, load, results


def money(*values: str) -> list[Decimal]:
    return [Decimal(value) for value in values]


def test_rates(engine):
    # 5% of 2,000 + 1% of 300
    load(engine, [line("Travel", "2000.00"), line("Dining", "300.00", "TX2")])
    assert results(engine)[0].expected == Decimal("103.00")


def test_fees_interest_and_payments_earn_nothing(engine):
    load(
        engine,
        [line("Fee", "500.00"), line("Interest", "500.00", "TX2"), line("Payment", "500.00", "TX3")],
    )
    assert results(engine)[0].expected == 0
    assert exceptions(engine) == []


def test_ties_round_half_up_on_each_purchase(engine):
    # 1% of 0.50 is 0.005, which rounds to 0.01 each time. Half even would give 0.00,
    # and rounding only the total would give 0.02.
    load(engine, [line("Dining", "0.50", f"TX{n}") for n in range(3)])
    assert results(engine)[0].expected == Decimal("0.03")


@pytest.mark.parametrize(
    ("travel", "expected"), [("19999.80", "999.99"), ("20000.00", "1000.00"), ("20000.20", "1000.00")]
)
def test_cap(engine, travel, expected):
    load(engine, [line("Travel", travel)])
    assert results(engine)[0].expected == Decimal(expected)


def test_same_period_refund_is_applied_before_the_cap(engine):
    # 30,000 - 5,000 still earns 1,250, so the cap holds at 1,000
    load(engine, [line("Travel", "30000.00"), line("Refund", "5000.00", "TX2", "TX1")])
    assert results(engine)[0].expected == Decimal("1000.00")


def test_same_period_refund_reduces_the_purchase(engine):
    load(engine, [line("Travel", "3000.00"), line("Refund", "1000.00", "TX2", "TX1")])
    assert results(engine)[0].expected == Decimal("100.00")


def test_later_refund_worked_example_reverses_nothing(engine):
    load(engine, [line("Travel", "30000.00")], [line("Refund", "10000.00", "TX2", "TX1")])
    assert [row.earned for row in results(engine)] == money("1000.00", "0.00")
    assert [row.reversal for row in results(engine)] == money("0.00", "0.00")


def test_later_refund_reversal_is_outside_the_later_cap(engine):
    # January: 24,000 earns 1,200, capped at 1,000. After the refund 14,000 earns 700.
    # February earns the full cap, then loses the 300.
    load(
        engine,
        [line("Travel", "24000.00")],
        [line("Travel", "30000.00", "TX2"), line("Refund", "10000.00", "TX3", "TX1")],
    )
    january, february = results(engine)
    assert january.expected == Decimal("1000.00")
    assert [february.earned, february.reversal, february.expected] == money("1000.00", "300.00", "700.00")


def test_refunds_in_two_later_periods_reverse_only_their_own_share(engine):
    load(
        engine,
        [line("Travel", "30000.00")],
        [line("Refund", "12000.00", "TX2", "TX1")],  # 18,000 earns 900: reverse 100
        [line("Refund", "8000.00", "TX3", "TX1")],  # 10,000 earns 500: reverse 400
    )
    assert [row.reversal for row in results(engine)] == money("0.00", "100.00", "400.00")


def test_a_printed_reversal_counts_against_cashback_paid(engine):
    load(
        engine,
        [line("Travel", "2000.00"), line("Cashback", "100.00", "TX2")],
        [line("Refund", "2000.00", "TX3", "TX1"), line("Cashback reversal", "100.00", "TX4")],
    )
    assert [row.paid for row in results(engine)] == money("100.00", "-100.00")
    assert exceptions(engine) == []


@pytest.mark.parametrize(
    ("paid", "flagged"), [("99.00", False), ("98.99", True), ("101.00", False), ("101.01", True)]
)
def test_tolerance_boundary(engine, paid, flagged):
    load(engine, [line("Travel", "2000.00"), line("Cashback", paid, "TX2")])
    assert [row.type for row in exceptions(engine)] == (["cashback_mismatch"] if flagged else [])


def test_refund_with_no_matching_purchase_is_an_exception(engine):
    load(engine, [line("Refund", "50.00", "TX2", "TX-UNKNOWN")])
    [found] = exceptions(engine)
    assert (found.type, found.reference) == ("unmatched_refund", "TX2")


def test_refund_before_its_purchase_does_not_match(engine):
    load(engine, [line("Refund", "50.00", "TX2", "TX1")], [line("Dining", "50.00")])
    assert [row.type for row in exceptions(engine)] == ["unmatched_refund"]


def test_refunds_above_the_purchase_are_an_exception_and_earn_zero(engine):
    load(engine, [line("Travel", "100.00"), line("Refund", "150.00", "TX2", "TX1")])
    assert results(engine)[0].expected == 0
    [found] = exceptions(engine)
    assert (found.type, found.reference) == ("refund_exceeds_purchase", "TX1")
