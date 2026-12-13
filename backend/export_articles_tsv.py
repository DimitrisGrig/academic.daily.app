"""
Export the `articles` table to a TSV file, excluding the embeddings column(s).

Streams rows with a server-side cursor so memory stays flat, and logs progress
to a log file. Tabs and newlines inside values are replaced with spaces so every
row is exactly one line in the TSV.

Usage (background, survives closing the terminal):
    ./run_export_articles_tsv.sh [output_dir]
"""
import csv
import logging
import os
import sys
import time
from datetime import datetime

from sqlalchemy import text

from database import engine

TABLE = "articles"
EXCLUDED_TYPES = {"vector"}  # pgvector columns, e.g. embeddings_biobert
BATCH_SIZE = 5000
LOG_EVERY = 25000

output_dir = sys.argv[1] if len(sys.argv) > 1 else "/root/exports"
os.makedirs(output_dir, exist_ok=True)
stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
output_path = os.path.join(output_dir, f"{TABLE}_{stamp}.tsv")
log_path = os.path.join(output_dir, f"{TABLE}_{stamp}.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(log_path), logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("export")


def clean(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return value


def main():
    start = time.time()
    log.info("Starting export of '%s' -> %s", TABLE, output_path)

    with engine.connect() as conn:
        cols = conn.execute(
            text(
                "SELECT column_name, udt_name FROM information_schema.columns "
                "WHERE table_name = :t ORDER BY ordinal_position"
            ),
            {"t": TABLE},
        ).fetchall()
        columns = [c for c, udt in cols if udt not in EXCLUDED_TYPES]
        skipped = [c for c, udt in cols if udt in EXCLUDED_TYPES]
        log.info("Exporting %d columns, skipping: %s", len(columns), ", ".join(skipped) or "none")

        total = conn.execute(text(f"SELECT count(*) FROM {TABLE}")).scalar()
        log.info("Total rows to export: %d", total)

        select_cols = ", ".join(f'"{c}"' for c in columns)
        result = conn.execution_options(stream_results=True, max_row_buffer=BATCH_SIZE).execute(
            text(f"SELECT {select_cols} FROM {TABLE} ORDER BY id")
        )

        written = 0
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\")
            writer.writerow(columns)
            while True:
                rows = result.fetchmany(BATCH_SIZE)
                if not rows:
                    break
                writer.writerows([clean(v) for v in row] for row in rows)
                prev = written
                written += len(rows)
                if written // LOG_EVERY != prev // LOG_EVERY or written == total:
                    elapsed = time.time() - start
                    rate = written / elapsed if elapsed else 0
                    eta = (total - written) / rate if rate else 0
                    pct = 100 * written / total if total else 100
                    log.info(
                        "Progress: %d/%d rows (%.1f%%) | %.0f rows/s | elapsed %.0fs | ETA %.0fs",
                        written, total, pct, rate, elapsed, eta,
                    )

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    log.info("Done. %d rows written to %s (%.1f MB) in %.0fs", written, output_path, size_mb, time.time() - start)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Export failed")
        sys.exit(1)
