import sqlite3

import pytest

from recon import generate
from recon.engine import connect, norm_ref, reconcile, report_queries
from recon.evaluate import evaluate


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("FA00012345", "FA12345"),
        ("fa00012345", "FA12345"),
        ("FA-00012345", "FA12345"),
        ("REF:FA00012345", "FA12345"),
        ("REF FA00012345", "FA12345"),
        (" FA 0001 2345 ", "FA12345"),
        ("FA12345", "FA12345"),
        ("", ""),
        (None, ""),
        ("FA00000000", "FA0"),
    ],
)
def test_norm_ref(raw, expected):
    assert norm_ref(raw) == expected


def make_db(ledger, statement) -> sqlite3.Connection:
    con = connect(":memory:")
    con.executescript(generate.SCHEMA)
    con.executemany("INSERT INTO ledger VALUES (?,?,?,?,?,'CARD')", ledger)
    con.executemany("INSERT INTO statement VALUES (?,?,?,?,?,'x')", statement)
    reconcile(con)
    return con


def matches(con):
    return {r[0]: r[1:] for r in con.execute("SELECT ledger_id, stmt_id, rule, status FROM matches")}


def breaks(con):
    return {(r[0], r[1] or r[2]) for r in con.execute("SELECT break_type, ledger_id, stmt_id FROM breaks")}


def test_exact_match():
    con = make_db([("L1", "A", "2025-01-06", 1000, "CA1")], [("S1", "A", "2025-01-06", 1000, "CA1")])
    assert matches(con) == {"L1": ("S1", "P1_EXACT", "MATCHED")}
    assert breaks(con) == set()


def test_reference_format_and_late_booking():
    con = make_db([("L1", "A", "2025-01-10", 1000, "CA00077")], [("S1", "A", "2025-01-13", 1000, "ref: ca-77")])
    assert matches(con)["L1"] == ("S1", "P2_REF_NORMALISED", "MATCHED")


def test_booking_before_ledger_date_or_too_late_is_not_matched():
    con = make_db(
        [("L1", "A", "2025-01-10", 1000, "CA1"), ("L2", "A", "2025-01-10", 2000, "CA2")],
        [("S1", "A", "2025-01-09", 1000, "CA1"), ("S2", "A", "2025-01-17", 2000, "CA2")],
    )
    assert matches(con) == {}
    assert breaks(con) == {
        ("MISSING_IN_STATEMENT", "L1"), ("MISSING_IN_STATEMENT", "L2"),
        ("MISSING_IN_LEDGER", "S1"), ("MISSING_IN_LEDGER", "S2"),
    }


def test_amount_mismatch_is_paired_but_reported_as_break():
    con = make_db([("L1", "A", "2025-01-06", 1234, "CA1")], [("S1", "A", "2025-01-06", 1324, "CA1")])
    assert matches(con)["L1"] == ("S1", "P3_REF_AMOUNT_DIFFERS", "AMOUNT_MISMATCH")
    row = con.execute("SELECT break_type, difference_pence FROM breaks").fetchone()
    assert row == ("AMOUNT_MISMATCH", -90)


def test_double_posting_is_a_duplicate_not_a_missing_item():
    con = make_db(
        [("L1", "A", "2025-01-06", 5000, "CA1"), ("L2", "A", "2025-01-06", 5000, "CA1")],
        [("S1", "A", "2025-01-06", 5000, "CA1")],
    )
    assert len(matches(con)) == 1
    assert {b[0] for b in breaks(con)} == {"DUPLICATE_IN_LEDGER"}


def test_duplicate_is_not_given_to_an_unreferenced_statement_line():
    # Without the duplicate step, L2 would be paired with the unrelated cash line S2.
    con = make_db(
        [("L1", "A", "2025-01-06", 5000, "CA1"), ("L2", "A", "2025-01-06", 5000, "CA1")],
        [("S1", "A", "2025-01-06", 5000, "CA1"), ("S2", "A", "2025-01-06", 5000, "")],
    )
    assert "L2" not in matches(con) or matches(con)["L2"][0] != "S2"
    assert ("MISSING_IN_LEDGER", "S2") in breaks(con)


def test_truncated_reference_is_probable():
    con = make_db([("L1", "A", "2025-01-06", 5000, "CA12345678")], [("S1", "A", "2025-01-06", 5000, "CA12345")])
    assert matches(con)["L1"] == ("S1", "P4_PARTIAL_REF", "PROBABLE")


def test_no_reference_matches_on_amount_and_date_as_probable():
    con = make_db(
        [("L1", "A", "2025-01-06", 5000, "CA1"), ("L2", "A", "2025-01-07", 5000, "CA2")],
        [("S1", "A", "2025-01-06", 5000, ""), ("S2", "A", "2025-01-08", 5000, "")],
    )
    m = matches(con)
    assert m["L1"] == ("S1", "P5A_AMOUNT_SAME_DAY", "PROBABLE")
    assert m["L2"] == ("S2", "P5B_AMOUNT_DATE_WINDOW", "PROBABLE")


def test_different_account_never_matches():
    con = make_db([("L1", "A", "2025-01-06", 1000, "CA1")], [("S1", "B", "2025-01-06", 1000, "CA1")])
    assert matches(con) == {}


def test_each_record_is_used_at_most_once():
    con = make_db(
        [("L1", "A", "2025-01-06", 1000, ""), ("L2", "A", "2025-01-06", 1000, ""), ("L3", "A", "2025-01-06", 1000, "")],
        [("S1", "A", "2025-01-06", 1000, ""), ("S2", "A", "2025-01-06", 1000, "")],
    )
    m = matches(con)
    assert len(m) == 2
    assert len({v[0] for v in m.values()}) == 2
    assert len(breaks(con)) == 1


@pytest.fixture(scope="module")
def generated():
    con = connect(":memory:")
    ledger, statement, truth = generate.generate(n_txns=8000, n_accounts=40, n_days=20, seed=3)
    con.executescript(generate.SCHEMA)
    con.executemany("INSERT INTO ledger VALUES (?,?,?,?,?,?)", ledger)
    con.executemany("INSERT INTO statement VALUES (?,?,?,?,?,?)", statement)
    con.executemany("INSERT INTO truth VALUES (?,?,?)", truth)
    reconcile(con)
    return con


def test_control_totals_balance(generated):
    cols = [d[0] for d in generated.execute(report_queries()["control_totals"]).description]
    row = dict(zip(cols, generated.execute(report_queries()["control_totals"]).fetchone()))
    assert row["ledger_items"] == row["ledger_accounted"]
    assert row["statement_items"] == row["statement_accounted"]
    assert row["net_difference_pence"] == row["explained_by_breaks_pence"]


def test_generator_is_repeatable():
    assert generate.generate(500, 10, 5, seed=1) == generate.generate(500, 10, 5, seed=1)
    assert generate.generate(500, 10, 5, seed=1) != generate.generate(500, 10, 5, seed=2)


def test_accuracy_does_not_regress(generated):
    overall = evaluate(generated)["overall"]
    assert overall["auto_match_precision_pct"] == 100.0
    assert overall["pair_precision_pct"] >= 99.5
    assert overall["pair_recall_pct"] >= 99.5
