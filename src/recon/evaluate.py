"""Score the engine against the answer key written by the generator."""
from __future__ import annotations

import sqlite3

import pandas as pd


def _signatures(con: sqlite3.Connection) -> tuple[dict, dict]:
    """Records that are identical in every field are interchangeable.

    Two cash deposits of £50 into the same account on the same day with no
    reference cannot be told apart by anyone, so pairing either one with
    either statement line is correct. Signatures let the scoring allow that.
    """
    led = {r[0]: r[1:] for r in con.execute("SELECT ledger_id, account_id, value_date, amount_pence, reference FROM ledger")}
    stm = {r[0]: r[1:] for r in con.execute("SELECT stmt_id, account_id, booking_date, amount_pence, reference FROM statement")}
    return led, stm


def evaluate(con: sqlite3.Connection) -> dict:
    led_sig, stm_sig = _signatures(con)
    truth = pd.read_sql("SELECT * FROM truth", con)
    matches = pd.read_sql("SELECT * FROM matches", con)
    breaks = pd.read_sql("SELECT break_type, ledger_id, stmt_id FROM breaks", con)

    true_pairs = truth.dropna(subset=["ledger_id", "stmt_id"])
    true_pair_sigs = {(led_sig[a], stm_sig[b]) for a, b in zip(true_pairs["ledger_id"], true_pairs["stmt_id"])}
    matches["correct"] = [(led_sig[a], stm_sig[b]) in true_pair_sigs for a, b in zip(matches["ledger_id"], matches["stmt_id"])]

    by_rule = (
        matches.groupby(["rule", "status"])
        .agg(pairs=("correct", "size"), correct=("correct", "sum"))
        .assign(precision_pct=lambda d: (100 * d["correct"] / d["pairs"]).round(2))
        .reset_index()
    )

    # Recall per scenario: of the pairs the generator created, how many did
    # the engine find, and with which status.
    found = matches.set_index("ledger_id")
    rows = []
    for scenario, group in true_pairs.groupby("scenario"):
        hit = group["ledger_id"].map(lambda k: k in found.index and found.at[k, "correct"])
        rows.append({"scenario": scenario, "true_pairs": len(group), "found": int(hit.sum()), "recall_pct": round(100 * hit.mean(), 2)})
    by_scenario = pd.DataFrame(rows)

    # Break detection: compare each break type with the items the generator
    # planted. Duplicates are scored by signature because either copy of a
    # double posting can be the one reported.
    def score(break_type: str, planted: set, key: str, sig: dict | None = None) -> dict:
        reported = set(breaks.loc[breaks["break_type"] == break_type, key].dropna())
        if sig:
            planted_s, reported_s = {sig[k] for k in planted}, {sig[k] for k in reported}
            tp = sum(1 for k in reported if sig[k] in planted_s)
            found_n = len(planted_s & reported_s)
            planted_n = len(planted_s)
        else:
            tp = len(reported & planted)
            found_n, planted_n = tp, len(planted)
        return {
            "break_type": break_type,
            "planted": planted_n,
            "reported": len(reported),
            "precision_pct": round(100 * tp / len(reported), 2) if reported else None,
            "recall_pct": round(100 * found_n / planted_n, 2) if planted_n else None,
        }

    t = truth
    break_scores = pd.DataFrame(
        [
            score("AMOUNT_MISMATCH", set(t.loc[t.scenario == "amount_break", "ledger_id"]), "ledger_id"),
            score("MISSING_IN_STATEMENT", set(t.loc[t.scenario == "missing_in_statement", "ledger_id"]), "ledger_id"),
            score("MISSING_IN_LEDGER", set(t.loc[t.scenario == "missing_in_ledger", "stmt_id"]), "stmt_id"),
            score("DUPLICATE_IN_LEDGER", set(t.loc[t.scenario == "duplicate_ledger_extra", "ledger_id"]), "ledger_id", led_sig),
        ]
    )

    good = matches[matches["status"].isin(["MATCHED", "PROBABLE"])]
    should_match = true_pairs[true_pairs["scenario"] != "amount_break"]
    overall = {
        "true_matching_pairs": len(should_match),
        "pairs_proposed": len(good),
        "pairs_correct": int(good["correct"].sum()),
        "pair_precision_pct": round(100 * good["correct"].mean(), 3),
        "pair_recall_pct": round(100 * good["correct"].sum() / len(should_match), 3),
        "auto_matched_pct_of_ledger": round(100 * (matches["status"] == "MATCHED").sum() / len(led_sig), 2),
        "auto_match_precision_pct": round(100 * matches.loc[matches["status"] == "MATCHED", "correct"].mean(), 3),
    }
    return {"overall": overall, "by_rule": by_rule, "by_scenario": by_scenario, "breaks": break_scores}
