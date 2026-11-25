"""Shared test helpers: isolated git repos and throwaway wiki projects."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

# Ignore the user's git config (signing, hooks, default branch) in tests.
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=GIT_ENV, check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


def make_repo(path: Path, files: dict[str, str]) -> str:
    """Create a git repo with `files` committed; return the commit SHA."""
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    return commit_files(path, files)


def commit_files(repo: Path, files: dict[str, str], message: str = "update") -> str:
    for rel, text in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def make_wiki(project: Path, repo: Path, pages: dict[str, str]) -> Path:
    """Create project/src (typlore library) and project/wiki with `pages`.

    `pages` maps a slug to the page's Typst body (everything after the import).
    Returns the wiki directory.
    """
    shutil.copytree(ROOT / "src", project / "src",   # the Typst library, without the Python package
                    ignore=shutil.ignore_patterns("typlore", "__pycache__"))
    wiki = project / "wiki"
    (wiki / "pages").mkdir(parents=True)
    (wiki / "typlore.toml").write_text(
        f'name = "demo"\nrepo = "{repo}"\ntypst_root = ".."\n'
    )
    includes = "\n".join(f'#include "pages/{slug}.typ"' for slug in pages)
    (wiki / "wiki.typ").write_text(
        '#import "../src/typlore.typ": *\n'
        '#let cfg = toml("typlore.toml")\n'
        '#show: wiki.with(name: cfg.name)\n'
        "#index-page()\n" + includes + "\n"
    )
    for slug, body in pages.items():
        (wiki / "pages" / f"{slug}.typ").write_text(
            '#import "../../src/typlore.typ": *\n' + body
        )
    return wiki


def page(slug: str, sha: str, layer: str = "L0", up: str = "none",
         body: str = "Text.", sources: str = "()") -> str:
    return (
        f'#wiki-page(slug: "{slug}", title: "Page {slug}", layer: "{layer}", '
        f'commit: "{sha}", summary: "About {slug}.", up: {up}, sources: {sources})'
        f"[\n  {body}\n]\n"
    )
