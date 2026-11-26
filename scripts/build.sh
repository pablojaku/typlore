#!/usr/bin/env bash
# Build a typlore wiki into WIKI_DIR/dist, but only if every check passes.
# Prints its plan, asks Proceed? [Y/n] (skip with -y), and ends PASS or FAIL (exit 0 or 1).
#
# Usage: scripts/build.sh WIKI_DIR [-y] [--strict]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$#" -lt 1 ]; then
  echo "usage: scripts/build.sh WIKI_DIR [-y] [--strict]"
  echo "FAIL: no wiki directory given"
  exit 1
fi

# shellcheck source=scripts/_uv.sh
. "$root/scripts/_uv.sh"
run_typlore typlore-build "$@"
