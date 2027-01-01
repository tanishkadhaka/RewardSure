# Hand-worked answers

`tests/unit/hand_calculated.csv` is written by the owner. Nothing in this
repository may generate or edit it. Until it exists, its test is skipped.

The proposed columns are:

```
case,period,category,reference,original_reference,amount
```

- **case**: a short name. Keep all rows of one case together. Each case is one card.
- **period**: 1 for the first month, 2 for the next, and so on.
- **category**: as printed on a statement (`Travel`, `Groceries`, `Dining`, `Fuel`,
  `Shopping`, `Utilities`, `Health`, `Entertainment`, `Refund`, `Fee`, `Interest`,
  `Payment`), or `expected` for an answer.
- **reference**: a different one for every line. Leave it blank for `expected`.
- **original_reference**: only for a `Refund`, the reference of its purchase.
- **amount**: positive, with no commas. For `expected`, the cashback due for that
  period after any reversal, which can be negative.

The example in CLAUDE.md would be written like this:

```
worked example,1,Travel,T1,,30000.00
worked example,1,expected,,,1000.00
worked example,2,Refund,R1,T1,10000.00
worked example,2,expected,,,0.00
```
