#!/usr/bin/env bash
# Read-only check of a typlore wiki: the site builds, every citation exists at
# its pinned commit, and no page is stale. No prompt; it changes nothing.
# Ends with one PASS or FAIL line.
#
# Usage: scripts/check.sh WIKI_DIR [--strict]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$#" -lt 1 ]; then
  echo "usage: scripts/check.sh WIKI_DIR [--strict]"
  echo "FAIL: no wiki directory given"
  exit 1
fi

# shellcheck source=scripts/_uv.sh
. "$root/scripts/_uv.sh"
run_typlore typlore-check "$@"
