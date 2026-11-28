"""Run every query in sql/ against the warehouse and save the results to reports/.

    python scripts/run_analysis.py
    python scripts/run_analysis.py --crop Onion
"""

from __future__ import annotations

import argparse

import pandas as pd

from mandipulse import warehouse
from mandipulse.config import REPORTS_DIR, SQL_DIR, WAREHOUSE_PATH


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--crop", help="only show rows for this crop")
    args = parser.parse_args()

    REPORTS_DIR.mkdir(exist_ok=True)
    con = warehouse.connect(WAREHOUSE_PATH, read_only=True)
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)

    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        df = warehouse.query(con, sql_file.read_text(encoding="utf-8"))
        if args.crop and "commodity" in df.columns:
            df = df[df["commodity"].str.lower() == args.crop.lower()]
        out = REPORTS_DIR / f"{sql_file.stem}.csv"
        df.to_csv(out, index=False)
        print(f"\n=== {sql_file.stem}  ({len(df)} rows -> {out.name}) ===")
        print(df.head(10).to_string(index=False))

    con.close()


if __name__ == "__main__":
    main()
