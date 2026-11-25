#!/usr/bin/env bash
# Review a typlore wiki's cited claims: does each cited line range support its sentence?
# With no command it prints a summary and ends with one PASS or FAIL line.
# Read-only for the documented repo; `set` and `apply` change only WIKI_DIR/reviews.json.
#
# Usage: scripts/review.sh WIKI_DIR [--strict]
#        scripts/review.sh WIKI_DIR pending [--page SLUG] [--limit N] [--around K] [--json]
#        scripts/review.sh WIKI_DIR show ID [ID ...]
#        scripts/review.sh WIKI_DIR set ID supported|partial|unsupported --by NAME [--note TEXT]
#        scripts/review.sh WIKI_DIR apply FILE
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$#" -lt 1 ]; then
  echo "usage: scripts/review.sh WIKI_DIR [pending|show|set|apply] ..."
  echo "FAIL: no wiki directory given"
  exit 1
fi

# shellcheck source=scripts/_uv.sh
. "$root/scripts/_uv.sh"
run_typlore typlore-review "$@"
