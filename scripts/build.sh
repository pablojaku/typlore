#!/usr/bin/env bash
# Build a typlore wiki into WIKI_DIR/dist, but only if every check passes.
# Prints its plan, asks Proceed? [Y/n] (skip with -y), and ends PASS or FAIL (exit 0 or 1).
#
# Usage: scripts/build.sh WIKI_DIR [-y] [--strict]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/_uv.sh
. "$root/scripts/_uv.sh"

usage() {
  echo "usage: scripts/build.sh WIKI_DIR [-y] [--strict]"
  echo "FAIL: $1"
  exit 1
}

wiki=""
yes=0
strict=()
for arg in "$@"; do
  case "$arg" in
    -y | --yes) yes=1 ;;
    --strict) strict=(--strict) ;;
    -*) usage "unknown option $arg" ;;
    *) if [ -z "$wiki" ]; then wiki="$arg"; else usage "one wiki directory only"; fi ;;
  esac
done
[ -n "$wiki" ] || usage "no wiki directory given"
if [ ! -f "$wiki/typlore.toml" ]; then
  echo "FAIL: no typlore.toml in $wiki"
  exit 1
fi
wiki="$(cd "$wiki" && pwd)"
out="$wiki/dist"

cat <<EOF
typlore build: $wiki
Plan:
  1. Check the wiki: it builds, every citation exists at its pinned commit,
     no page is stale. Read-only for the documented repo.
  2. Write the site to $out (replaces the previous build there).
What changes:     only $out
If a step fails:  nothing is written; the output names the failing check.
EOF

if [ "$yes" -ne 1 ]; then
  if ! (: </dev/tty) 2>/dev/null; then
    echo "FAIL: no terminal to ask on (an agent's shell?); rerun with -y to build without asking"
    exit 1
  fi
  printf 'Proceed? [Y/n] '
  reply=""
  read -r reply </dev/tty || reply="n"
  case "$reply" in
    "" | y | Y | yes) ;;
    *) echo "FAIL: cancelled; nothing changed"; exit 1 ;;
  esac
fi

echo "[1/2] Check the wiki"
set +e
run_typlore typlore-check "$wiki" --out "$out" ${strict[@]+"${strict[@]}"} |
  sed 's/^/    /'
status="${PIPESTATUS[0]}"
set -e
if [ "$status" -ne 0 ]; then
  echo "FAIL: the check failed (see above); $out was not changed"
  exit 1
fi

echo "[2/2] Write the site"
if [ ! -f "$out/index.html" ]; then
  echo "FAIL: $out/index.html is missing after the build"
  exit 1
fi
echo "  ok: open $out/index.html"
echo "PASS"
