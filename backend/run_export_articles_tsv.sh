#!/usr/bin/env bash
# Run the articles TSV export in the background, detached from the terminal.
# Usage: ./run_export_articles_tsv.sh [output_dir]   (default: /root/exports)
set -euo pipefail

cd "$(dirname "$0")"
OUT_DIR="${1:-/root/exports}"
mkdir -p "$OUT_DIR"

nohup venv/bin/python -u export_articles_tsv.py "$OUT_DIR" > "$OUT_DIR/nohup_export.out" 2>&1 &
PID=$!

echo "Export started (PID $PID). Output and log files go to: $OUT_DIR"
echo "Follow progress with: tail -f $OUT_DIR/articles_*.log"
