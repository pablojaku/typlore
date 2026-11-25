#!/usr/bin/env bash
# The review gate for a typlore wiki: the agent drafts pages into WIKI_DIR/candidates/,
# the owner reads them. Every command ends with PASS or FAIL.
#
# Usage: scripts/candidates.sh WIKI_DIR [list]
#        scripts/candidates.sh WIKI_DIR diff SLUG
#        scripts/candidates.sh WIKI_DIR check [--strict]     full check + preview in candidates/preview
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$#" -lt 1 ]; then
  echo "usage: scripts/candidates.sh WIKI_DIR [list|diff|check] ..."
  echo "FAIL: no wiki directory given"
  exit 1
fi

exec python3 -B "$root/src/typlore_candidates.py" "$@"
