"""A wiki's typlore.toml: its name, the documented repo, the Typst entry file and root."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from typlore.findings import CheckError


@dataclass(frozen=True)
class Config:
    name: str
    repo: Path
    entry: Path
    root: Path
    repo_url: str | None = None   # where the repo is online: lets a citation link to its lines
    site_url: str | None = None   # where the built wiki is published, e.g. https://owner.github.io/repo/

    @property
    def pdf(self) -> str:
        return pdf_name(self.name)


def pdf_name(wiki_name: str) -> str:
    """The PDF's file name in the site: the wiki's name, safe in a URL ("My App" -> my-app-wiki.pdf)."""
    stem = re.sub(r"[^a-z0-9]+", "-", wiki_name.lower()).strip("-")
    return f"{stem}-wiki.pdf" if stem else "wiki.pdf"


def load_config(wiki: Path, repo_override: str | None = None) -> Config:
    path = wiki / "typlore.toml"
    if not path.is_file():
        raise CheckError(f"no typlore.toml in {wiki}. See skill/SKILL.md, section Init")
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as err:
        raise CheckError(f"{path} is not valid TOML: {err}") from err
    for key in ("name", "repo"):
        if key not in data:
            raise CheckError(f"typlore.toml needs `{key}`")
    for key in ("name", "repo", "entry", "typst_root", "repo_url", "site_url"):
        if key in data and not isinstance(data[key], str):
            raise CheckError(f'typlore.toml: `{key}` must be a quoted string, like {key} = "..."')
    repo = Path(repo_override) if repo_override else wiki / data["repo"]
    return Config(
        name=data["name"],
        repo=repo.resolve(),
        entry=(wiki / data.get("entry", "wiki.typ")).resolve(),
        root=(wiki / data.get("typst_root", ".")).resolve(),
        repo_url=data.get("repo_url"),
        site_url=data.get("site_url"),
    )
