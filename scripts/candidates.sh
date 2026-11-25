#!/usr/bin/env bash
# The review gate for a typlore wiki: the agent drafts pages into WIKI_DIR/candidates/,
# the owner reads them and promotes them into pages/. Every command ends with PASS or FAIL.
#
# Usage: scripts/candidates.sh WIKI_DIR [list]
#        scripts/candidates.sh WIKI_DIR diff SLUG
#        scripts/candidates.sh WIKI_DIR check [--strict]     full check + preview in candidates/preview
#        scripts/candidates.sh WIKI_DIR promote [SLUG ...]   asks the owner at a terminal
#        scripts/candidates.sh WIKI_DIR drop SLUG [SLUG ...] asks the owner at a terminal
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ "$#" -lt 1 ]; then
  echo "usage: scripts/candidates.sh WIKI_DIR [list|diff|check|promote|drop] ..."
  echo "FAIL: no wiki directory given"
  exit 1
fi

# shellcheck source=scripts/_uv.sh
. "$root/scripts/_uv.sh"
run_typlore typlore-candidates "$@"
