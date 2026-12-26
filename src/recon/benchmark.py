"""Repeat the run on several seeds to check the scores are not a fluke."""
import argparse
import tempfile
from pathlib import Path

import pandas as pd

from recon import generate
from recon.engine import connect, reconcile
from recon.evaluate import evaluate

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    parser.add_argument("--out", type=Path, default=Path("reports/benchmark_by_seed.csv"))
    args = parser.parse_args()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for seed in args.seeds:
            db = Path(tmp) / f"recon_{seed}.db"
            generate.write(db, seed=seed)
            con = connect(db)
            reconcile(con)
            scores = evaluate(con)
            loose = scores["by_rule"][scores["by_rule"]["status"] == "PROBABLE"]
            rows.append(
                {
                    "seed": seed,
                    **scores["overall"],
                    "probable_pairs": int(loose["pairs"].sum()),
                    "probable_wrong": int((loose["pairs"] - loose["correct"]).sum()),
                }
            )
            con.close()
    df = pd.DataFrame(rows)
    df.to_csv(args.out, index=False)
    print(df.to_string(index=False))
