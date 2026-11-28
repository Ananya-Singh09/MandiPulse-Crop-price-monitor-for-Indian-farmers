"""MandiPulse command line.

    python -m mandipulse.pipeline fetch              # pull today's prices from data.gov.in
    python -m mandipulse.pipeline import-csv FILE    # backfill history from a downloaded CSV
    python -m mandipulse.pipeline sample             # write synthetic data (no API key needed)
    python -m mandipulse.pipeline build              # bronze -> silver -> gold -> alerts
    python -m mandipulse.pipeline run                # fetch + build (the daily job)
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import anomaly, extract, quality, sample_data, transform, warehouse
from .config import BRONZE_DIR, QUALITY_DIR, WAREHOUSE_PATH, get_api_key, load_settings

log = logging.getLogger("mandipulse")


def cmd_fetch(settings: dict) -> None:
    counts = extract.fetch_all(settings, get_api_key(), BRONZE_DIR)
    total = sum(counts.values())
    log.info("Fetched %d records into %d bronze files", total, len(counts))
    if total == 0:
        log.warning("No records returned. Prices for today may not be published yet - try again later.")


def cmd_import_csv(path: str, state: str | None) -> None:
    out = extract.import_csv(Path(path), BRONZE_DIR, state=state)
    log.info("Imported %s -> %s", path, out)


def cmd_sample(days: int) -> None:
    records = sample_data.generate(days=days)
    out = extract.save_bronze(records, BRONZE_DIR, source="sample", name="synthetic")
    log.info("Wrote %d synthetic records to %s", len(records), out)


def cmd_build(settings: dict) -> None:
    raw = transform.read_bronze(BRONZE_DIR)
    log.info("Bronze: %d raw rows", len(raw))

    silver, rejected = transform.clean_prices(raw, settings["quality"]["max_price_per_quintal"])
    log.info("Silver: %d clean rows, %d rejected", len(silver), len(rejected))

    results = quality.run_checks(len(raw), silver, rejected, settings)
    report = quality.save_report(results, QUALITY_DIR)
    for r in results:
        status = "PASS" if r.passed else ("FAIL" if r.severity == "error" else "WARN")
        log.info("  [%s] %-16s %s", status, r.name, r.detail)
    log.info("Quality report: %s", report)
    quality.raise_on_errors(results)

    gold = transform.build_gold(silver)
    alerts = anomaly.find_alerts(gold, **settings["alerts"])
    log.info("Gold: %d crop x mandi x day rows, %d price alerts", len(gold), len(alerts))

    con = warehouse.connect(WAREHOUSE_PATH)
    try:
        warehouse.write_table(con, "silver_prices", silver)
        warehouse.write_table(con, "rejected_prices", rejected.astype("string"))
        warehouse.write_table(con, "gold_daily_prices", gold)
        warehouse.write_table(con, "price_alerts", alerts)
    finally:
        con.close()
    log.info("Warehouse updated: %s", WAREHOUSE_PATH)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mandipulse", description="Mandi price pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch", help="pull today's prices from data.gov.in")
    p_csv = sub.add_parser("import-csv", help="load a downloaded CSV into bronze")
    p_csv.add_argument("path")
    p_csv.add_argument("--state", help="state the CSV is for, if the file has no State column")
    p_sample = sub.add_parser("sample", help="write synthetic data for testing")
    p_sample.add_argument("--days", type=int, default=180)
    sub.add_parser("build", help="clean, aggregate, detect alerts, load warehouse")
    sub.add_parser("run", help="fetch + build")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    settings = load_settings()

    try:
        if args.command == "fetch":
            cmd_fetch(settings)
        elif args.command == "import-csv":
            cmd_import_csv(args.path, args.state)
        elif args.command == "sample":
            cmd_sample(args.days)
        elif args.command == "build":
            cmd_build(settings)
        elif args.command == "run":
            cmd_fetch(settings)
            cmd_build(settings)
    except (RuntimeError, quality.QualityError) as exc:
        log.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
