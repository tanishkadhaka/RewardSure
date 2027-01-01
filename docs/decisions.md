# Decisions

Choices that CLAUDE.md leaves open. The first four were approved by the owner.

1. **Cashback is paid on the same period's statement** (T-PAY-01).
2. **A later-period reversal is a separate "Cashback reversal" line** and is
   subtracted from the amount paid.
3. **The reviewer is recorded as `system`** until milestone 3 adds reviewers.
4. **Milestone 1 imports from the command line**, and Compose runs only the database.
5. **Results are SQL views, not stored amounts.** A statement that arrives late
   changes the answers for its card with no recalculation step.
6. **A repeated upload changes no statement data but is still audited**, because
   every upload must leave a record.
7. **An unknown printed category rejects the statement.** Treating it as an "other
   purchase" could reward a new kind of fee.
8. **Refunds larger than the purchase** earn zero and raise `refund_exceeds_purchase`.
9. **A refund dated before its purchase does not match it** and is raised for review.
10. **A second, different file for the same card and period is rejected.**

## Portal checks (milestone 2)

11. **The portal has its own amounts**, worked out in Python from the sample
    statements and never from the SQL rules, with six faults seeded.
12. **Every imported statement is checked**, not only those with exceptions, so
    false alarms can be measured.
13. **SQL gives the verdict.** Playwright reads the amount and takes the screenshot.
14. **A period that is missing, or whose amount cannot be read, fails the check** as
    `not_shown` or `unreadable`. Neither is treated as zero.
15. **A portal that is down stops the run.** That is not evidence of wrong cashback,
    so nothing is stored for that card. Cards already checked keep their results.
16. **A failed check cannot be stored without its screenshot.** The screenshot is
    saved first, and the table refuses a failure that has none.
17. **Each run adds new rows to `portal_checks`**, with the expected amount as it was
    at that moment. A check is an observation, not a decision, so it writes no audit record.
