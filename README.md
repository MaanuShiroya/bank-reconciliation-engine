# Bank reconciliation engine

A SQL-based engine that reconciles an internal ledger against a bank statement: it matches the records that agree, pairs up the ones that nearly agree, and lists every remaining difference as a break with a type and an age, the way an operations team works through a daily reconciliation.

> **The data is synthetic.** No real bank, customer or account data is used anywhere in this repository. A seeded generator creates 120,000 ledger transactions and a matching statement, and deliberately plants the differences a reconciliation has to cope with. Because the generator knows the right answer for every record, the engine can be scored, which is not possible with real data.

## Results

One run on 120,473 ledger items and 119,861 statement lines (seed 7), reconciled in 4 seconds:

| Outcome | Items | Share of ledger |
| --- | --- | --- |
| Matched automatically | 116,246 | 96.49% |
| Probable match, for a person to confirm | 2,052 | 1.70% |
| Break | 3,020 | (2,175 ledger side, 845 statement side) |

Scored against the answer key:

| Measure | Result |
| --- | --- |
| Automatic matches that were correct | 116,246 of 116,246 (100%) |
| Probable matches that were correct | 2,051 of 2,052 |
| True pairs found (recall) | 118,297 of 118,303 (99.995%) |
| Amount mismatches found | 718 of 718 |
| Double postings found | 473 of 473 |
| Items missing from the statement | 978 of 979 found, 984 reported |
| Items missing from the ledger | 839 of 840 found, 845 reported |

Across ten different seeds ([`benchmark_by_seed.csv`](reports/benchmark_by_seed.csv)) automatic matches were 100% correct every time, and between 0 and 3 of roughly 2,000 probable matches per run were wrong. Recall stayed between 99.988% and 99.996%.

The net difference between the two sides, £-4,306.55, is fully explained by the breaks: the control query checks that the two numbers agree to the penny and that every record on both sides ends up either matched or in the break list.

Breaks by type and age:

| Break type | Items | Gross value | 3-7 days | 8-30 days | Over 30 days |
| --- | --- | --- | --- | --- | --- |
| Missing in statement | 984 | £104,051.41 | 53 | 288 | 643 |
| Missing in ledger | 845 | £57,020.81 | 42 | 217 | 586 |
| Amount mismatch | 718 | £72,000.69 | 35 | 193 | 490 |
| Duplicate in ledger | 473 | £48,183.53 | 28 | 140 | 305 |

## How matching works

Passes run from strictest to loosest. A record matched in one pass is not available to the next, and every pass pairs one to one.

| Pass | Rule | Result | Pairs |
| --- | --- | --- | --- |
| 1 | Account, reference, amount and date all identical | Matched | 100,798 |
| 2 | Reference identical after normalising (case, spaces, punctuation, `REF:` label, leading zeros), same amount, statement dated 0 to 5 days after the ledger | Matched | 15,448 |
| 3 | Reference agrees, amount differs | Amount mismatch break | 718 |
| – | An open ledger item identical to one already matched | Duplicate break | 473 |
| 4 | Statement reference is the first 6 or more characters of the ledger reference, same amount | Probable | 1,228 |
| 5a | Statement has no reference; account, amount and date agree | Probable | 586 |
| 5b | As 5a, statement dated up to 5 days later | Probable | 238 |

The SQL is in [`src/recon/sql/`](src/recon/sql/), one file per stage, and the report queries are in [`06_reports.sql`](src/recon/sql/06_reports.sql).

## Design decisions

- **Amounts are stored as whole pence.** Integers compare exactly, so there are no floating-point rounding differences in a system whose whole job is comparing amounts.
- **Matches without a reference are never automatic.** A £50 cash deposit with no reference can be paired with the wrong £50. Those pairs are marked probable so a person confirms them. This is why automatic matches stay at 100% correct.
- **Duplicates are removed before the loose passes.** Otherwise the second copy of a double posting gets paired with an unrelated statement line of the same amount, which hides two breaks behind one false match. There is a test for exactly this case.
- **The date window only runs forward.** A statement line dated before the ledger entry is not accepted, because a bank does not book a payment before it is made.
- **Every record is accounted for.** The run stops with an error if ledger or statement items are neither matched nor listed as a break.

## Where it goes wrong

- The one wrong probable match in the headline run pairs a £30 cash ledger entry that never reached the statement with an unposted £30 counter deposit on the same account three days later. Nothing in the data separates them.
- Pass 5b lines up items of the same amount in date order (first with first). When an unrelated item of the same amount sits between them, the order shifts and a true pair can be missed: 6 of 829 unreferenced pairs were missed in the headline run and were reported as breaks on both sides. An optimal assignment per account and amount would fix this.
- One-to-many matches (one statement line settling several ledger items) are not handled.
- The synthetic data is cleaner than a real feed. It has no currency conversion, no partial payments and no reversed entries, so the scores here are an upper bound.

## Run it

Python 3.10 or later. SQLite ships with Python, so there is no database to install.

```bash
pip install -r requirements.txt
export PYTHONPATH=src

python -m recon.run --generate        # create data, reconcile, score, write reports/
python -m recon.benchmark             # repeat on ten seeds
pytest                                # 23 tests
```

The SQL uses common table expressions and window functions and was written and tested on SQLite only. The reference normaliser is a small Python function registered with the database ([`engine.py`](src/recon/engine.py)).

## Outputs

Everything in [`reports/`](reports/) is produced by the run above: the break list ([`breaks.csv`](reports/breaks.csv)), breaks by type and age, the daily position, the ten accounts with most breaks, control totals and the accuracy tables.

![Daily auto-match rate](reports/daily_auto_match.png)
