#!/usr/bin/env bash
# Write a project summary for a README from a typlore wiki. The wiki is checked first;
# the summary is written only if the check passes. Ends with one PASS or FAIL line.
#
# Usage: scripts/readme.sh WIKI_DIR [--citations] [--out FILE] [--strict] [--typst BIN]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$#" -lt 1 ]; then
  echo "usage: scripts/readme.sh WIKI_DIR [--citations] [--out FILE] [--strict] [--typst BIN]"
  echo "FAIL: no wiki directory given"
  exit 1
fi

# shellcheck source=scripts/_uv.sh
. "$root/scripts/_uv.sh"
run_typlore typlore-readme "$@"
