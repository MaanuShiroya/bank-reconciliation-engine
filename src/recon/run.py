"""Generate data (optional), reconcile, score and write the reports."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from recon import generate
from recon.engine import connect, reconcile, report_queries
from recon.evaluate import evaluate


def chart_daily(daily: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.plot(pd.to_datetime(daily["value_date"]), daily["auto_match_pct"], color="#1f5fa8", linewidth=2)
    ax.set_title("Share of ledger items matched automatically, by value date", loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel("% auto-matched")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e7eb")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/recon.db"))
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--generate", action="store_true", help="create the synthetic data first")
    parser.add_argument("--txns", type=int, default=120_000)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    if args.generate:
        generate.write(args.db, n_txns=args.txns, seed=args.seed)

    con = connect(args.db)
    started = time.time()
    reconcile(con)
    seconds = round(time.time() - started, 1)

    tables = {name: pd.read_sql(sql, con) for name, sql in report_queries().items()}
    for name, df in tables.items():
        df.to_csv(args.out / f"{name}.csv", index=False)
    pd.read_sql("SELECT * FROM breaks ORDER BY break_type, age_days DESC", con).to_csv(args.out / "breaks.csv", index=False)
    chart_daily(tables["daily_position"], args.out / "daily_auto_match.png")

    control = tables["control_totals"].iloc[0]
    assert control["ledger_items"] == control["ledger_accounted"], "ledger items unaccounted for"
    assert control["statement_items"] == control["statement_accounted"], "statement items unaccounted for"

    scores = evaluate(con)
    for name in ("by_rule", "by_scenario", "breaks"):
        scores[name].to_csv(args.out / f"accuracy_{name}.csv", index=False)
    summary = {"seed": args.seed, "reconcile_seconds": seconds, "control_totals": {k: int(v) for k, v in control.items()}, **scores["overall"]}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(json.dumps(summary, indent=2))
    for name in ("summary_by_rule", "breaks_by_type", "break_ageing"):
        print(f"\n{name}\n{tables[name].to_string(index=False)}")
    for name in ("by_rule", "by_scenario", "breaks"):
        print(f"\naccuracy {name}\n{scores[name].to_string(index=False)}")


if __name__ == "__main__":
    main()
