#!/bin/bash
# Rebuild every reference result, figure, data book, PSS/E input file and the report.
# Usage: ./make_all.sh [python]   (default: python3 with numpy, pandapower, matplotlib, openpyxl, reportlab)
set -euo pipefail
PY=$(cd "$(dirname "${1:-python3}")" 2>/dev/null && pwd)/$(basename "${1:-python3}"); [ -x "$PY" ] || PY=${1:-python3}
cd "$(dirname "$0")/scripts"
for s in contingency.py validate.py dynamics.py write_dyr.py write_raw.py figures.py databook.py \
         compare.py build_review.py build_report.py; do
  [ -f "$s" ] || continue
  echo "== $s"
  "$PY" "$s" > /dev/null
done
echo "done"
