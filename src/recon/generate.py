"""Generate a synthetic ledger and bank statement with known differences.

Nothing here is real customer data. Every account, reference and amount is
produced by a seeded random generator. Because the generator decides which
records should pair up and which should not, it also writes an answer key
(`truth`), and that is what lets the matching rules be scored.
"""
from __future__ import annotations

import argparse
import random
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

# Share of transactions that get each kind of difference. The rest are clean.
SCENARIO_RATES = {
    "timing": 0.08,             # statement books 1 to 3 days after the ledger
    "ref_format": 0.05,         # same reference, written differently
    "no_ref": 0.04,             # statement line has no reference (counter cash)
    "ref_truncated": 0.01,      # statement cut the reference short
    "amount_break": 0.006,      # same reference, different amount
    "missing_in_statement": 0.008,
    "duplicate_ledger": 0.004,  # posted twice in the ledger
}
STATEMENT_ONLY_RATE = 0.007     # bank charges and items never posted to the ledger

CHANNELS = ["FASTER_PAYMENT", "CARD", "CASH", "DIRECT_DEBIT", "STANDING_ORDER", "CHEQUE"]
ROUND_CASH = [1000, 2000, 3000, 5000, 10000, 20000, 25000, 50000]  # pence


@dataclass
class Txn:
    account_id: str
    value_date: date
    amount_pence: int
    reference: str
    channel: str


def business_days(start: date, n: int) -> list[date]:
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def add_business_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def make_amount(rng: random.Random, channel: str) -> int:
    if channel == "CASH":
        amount = rng.choice(ROUND_CASH)
    else:
        amount = max(100, int(rng.lognormvariate(8.6, 1.1)))  # median about £54
    return amount if rng.random() < 0.45 else -amount


def restyle_reference(rng: random.Random, ref: str) -> str:
    """The same reference as another system might print it."""
    prefix, digits = ref[:2], ref[2:]
    return rng.choice(
        [
            ref.lower(),
            f"{prefix}-{digits}",
            f"REF:{ref}",
            f" {ref} ",
            f"{prefix} {digits[:4]} {digits[4:]}",
            f"{prefix}{digits.lstrip('0')}" if digits.startswith("0") else f"REF {ref}",
        ]
    )


def transpose_digits(rng: random.Random, amount: int) -> int:
    """A keying error: swap two neighbouring digits."""
    digits = list(str(abs(amount)))
    spots = [i for i in range(len(digits) - 1) if digits[i] != digits[i + 1]]
    if not spots:
        return amount + 100
    i = rng.choice(spots)
    digits[i], digits[i + 1] = digits[i + 1], digits[i]
    swapped = int("".join(digits))
    return swapped if amount > 0 else -swapped


def generate(n_txns: int, n_accounts: int, n_days: int, seed: int) -> tuple[list, list, list]:
    rng = random.Random(seed)
    accounts = [f"AC{100000 + i}" for i in range(n_accounts)]
    days = business_days(date(2025, 1, 6), n_days)
    scenarios, weights = list(SCENARIO_RATES), list(SCENARIO_RATES.values())
    scenarios.append("clean")
    weights.append(1 - sum(weights))

    ledger, statement, truth = [], [], []
    lid = sid = 0

    def add_ledger(t: Txn) -> str:
        nonlocal lid
        lid += 1
        key = f"L{lid:07d}"
        ledger.append((key, t.account_id, t.value_date.isoformat(), t.amount_pence, t.reference, t.channel))
        return key

    def add_statement(account, booking_date, amount, reference, narrative) -> str:
        nonlocal sid
        sid += 1
        key = f"S{sid:07d}"
        statement.append((key, account, booking_date.isoformat(), amount, reference, narrative))
        return key

    for n in range(n_txns):
        channel = rng.choice(CHANNELS)
        t = Txn(
            account_id=rng.choice(accounts),
            value_date=rng.choice(days),
            amount_pence=make_amount(rng, channel),
            reference=f"{channel[:2]}{(n * 7919 + 1234567) % 10**8:08d}",  # unique, not sequential
            channel=channel,
        )
        scenario = rng.choices(scenarios, weights)[0]
        if scenario == "no_ref" and channel != "CASH":
            scenario = "clean"
        ledger_id = add_ledger(t)

        if scenario == "missing_in_statement":
            truth.append((ledger_id, None, scenario))
            continue

        booking_date, amount, ref = t.value_date, t.amount_pence, t.reference
        if scenario == "timing":
            booking_date = add_business_days(t.value_date, rng.choice([1, 1, 1, 2]))
        elif scenario == "ref_format":
            ref = restyle_reference(rng, ref)
        elif scenario == "no_ref":
            ref = ""
            if rng.random() < 0.3:  # paid in late in the day, booked next working day
                booking_date = add_business_days(t.value_date, 1)
        elif scenario == "ref_truncated":
            ref = ref[:7]
        elif scenario == "amount_break":
            amount = transpose_digits(rng, amount) if rng.random() < 0.5 else amount - rng.choice([25, 50, 150, 500])

        stmt_id = add_statement(t.account_id, booking_date, amount, ref, t.channel.replace("_", " ").title())
        truth.append((ledger_id, stmt_id, scenario))

        if scenario == "duplicate_ledger":
            truth.append((add_ledger(t), None, "duplicate_ledger_extra"))

    for _ in range(int(n_txns * STATEMENT_ONLY_RATE)):
        kind = rng.choices(["charge", "cash", "other"], [0.5, 0.3, 0.2])[0]
        if kind == "charge":
            amount, narrative = -rng.choice([500, 750, 1200, 1500, 2500]), "Bank charge"
        elif kind == "cash":
            # Counter cash that was never keyed into the ledger. Round amounts
            # with no reference are the hardest items to tell apart.
            amount, narrative = make_amount(rng, "CASH"), "Cash"
        else:
            amount, narrative = make_amount(rng, "CARD"), "Unidentified item"
        stmt_id = add_statement(rng.choice(accounts), rng.choice(days), amount, "", narrative)
        truth.append((None, stmt_id, "missing_in_ledger"))

    rng.shuffle(ledger)
    rng.shuffle(statement)
    return ledger, statement, truth


SCHEMA = """
DROP TABLE IF EXISTS ledger;
DROP TABLE IF EXISTS statement;
DROP TABLE IF EXISTS truth;
CREATE TABLE ledger (
    ledger_id    TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL,
    value_date   TEXT NOT NULL,
    amount_pence INTEGER NOT NULL,
    reference    TEXT NOT NULL,
    channel      TEXT NOT NULL
);
CREATE TABLE statement (
    stmt_id      TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL,
    booking_date TEXT NOT NULL,
    amount_pence INTEGER NOT NULL,
    reference    TEXT NOT NULL,
    narrative    TEXT NOT NULL
);
CREATE TABLE truth (
    ledger_id TEXT,
    stmt_id   TEXT,
    scenario  TEXT NOT NULL
);
"""


def write(db_path: Path, n_txns: int = 120_000, n_accounts: int = 400, n_days: int = 60, seed: int = 7) -> None:
    ledger, statement, truth = generate(n_txns, n_accounts, n_days, seed)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as con:
        con.executescript(SCHEMA)
        con.executemany("INSERT INTO ledger VALUES (?,?,?,?,?,?)", ledger)
        con.executemany("INSERT INTO statement VALUES (?,?,?,?,?,?)", statement)
        con.executemany("INSERT INTO truth VALUES (?,?,?)", truth)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/recon.db"))
    parser.add_argument("--txns", type=int, default=120_000)
    parser.add_argument("--accounts", type=int, default=400)
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    write(args.db, args.txns, args.accounts, args.days, args.seed)
    print(f"wrote {args.db}")
