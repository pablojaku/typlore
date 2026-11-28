# shellcheck shell=bash
# Sourced by check.sh, build.sh, review.sh and candidates.sh: runs one typlore command in
# typlore's own uv project (pyproject.toml and uv.lock beside scripts/).

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  echo "FAIL: scripts/_uv.sh is sourced by the other scripts; run check.sh, build.sh, review.sh or candidates.sh"
  exit 1
fi

# run_typlore COMMAND [ARGS...]: run COMMAND (a [project.scripts] entry point) with
# `uv run`, then exit with its status. typlore's commands end with PASS or FAIL and exit
# 0 or 1; when uv is missing or cannot run the command (exit 2 and up), this still ends
# with a FAIL line and exit 1.
run_typlore() {
  local root status=0
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  if ! command -v uv >/dev/null 2>&1; then
    echo "FAIL: typlore runs through uv, which is not installed: https://docs.astral.sh/uv/"
    exit 1
  fi
  # PYTHONDONTWRITEBYTECODE=1 is python -B: no __pycache__ lands in a wiki.
  # The caller's uv settings for other projects must not choose typlore's environment:
  # UV_PROJECT_ENVIRONMENT would sync typlore into another project's virtualenv, UV_PYTHON
  # would pick another interpreter, UV_WORKING_DIR would move a relative WIKI_DIR, and
  # UV_NO_SYNC would run a .venv that no longer matches uv.lock. How uv downloads (its
  # cache, index and offline settings) stays the caller's choice.
  # --locked: run exactly what uv.lock pins. --no-dev: a wiki needs no test tools.
  # --quiet: uv's own progress and warnings stay out of typlore's output.
  unset UV_PROJECT_ENVIRONMENT UV_PYTHON UV_WORKING_DIR UV_NO_SYNC
  PYTHONDONTWRITEBYTECODE=1 uv run --project "$root" --locked --no-dev --quiet "$@" || status=$?
  if [ "$status" -gt 1 ]; then
    echo "FAIL: $1 did not finish (uv exit $status); see the message above"
    exit 1
  fi
  exit "$status"
}
