"""A wiki laid out as skill/references/publishing.md says must survive GitHub Pages.

The wiki sits inside the repository it documents, with typlore at wiki/typlore, and is
built with the same command the workflow runs. Then the test applies the rules of the
Pages upload (no dot-files, no dot-folders) and follows every link in what is left.
"""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from helpers import GIT_ENV, ROOT, commit_files, git, make_repo

TEMPLATE = ROOT / "skill" / "templates" / "github-pages.yml"
BUILD_LINE = "wiki/typlore/scripts/build.sh wiki -y"     # the workflow's build step
NOTICE = "typlore. Copyright 2026 Pablo Jakubowicz. SPDX-License-Identifier: Apache-2.0"
LINK = re.compile(r'(?:href|src|data-tl-preview)="([^"]+)"')

# The layout SKILL.md's Init and page-authoring.md's page template describe; SkillLayout checks they agree.
TOML = 'name = "my-package"\nrepo = ".."\ntypst_root = "."\n'
WIKI_IMPORT = '#import "typlore/src/typlore.typ": *'      # wiki/wiki.typ
PAGE_IMPORT = '#import "../typlore/src/typlore.typ": *'   # wiki/pages/<slug>.typ

PAGE = PAGE_IMPORT + '''
#wiki-page(slug: "{slug}", title: "{title}", layer: "{layer}", commit: "{sha}",
  summary: "About {slug}.", up: {up})[
  #answer[The package says hello.#src("README.md", lines: 1)]
  #panel[How is it tested?][A workflow runs the tests.#src(".github/workflows/ci.yml", lines: (1, 2))]
  #panel[What does using it look like?][#example[`hello`][Hello.]]
]
'''


def pages_artifact(dist: Path) -> set[str]:
    """Paths that the Pages upload keeps: nothing under a name that starts with a dot."""
    kept = set()
    for path in dist.rglob("*"):
        rel = path.relative_to(dist)
        if path.is_file() and not any(part.startswith(".") for part in rel.parts):
            kept.add(rel.as_posix())
    return kept


def broken_links(dist: Path, kept: set[str]) -> list[str]:
    broken = []
    for name in sorted(kept):
        if not name.endswith(".html"):
            continue
        base = Path(name).parent
        for target in LINK.findall((dist / name).read_text(encoding="utf-8")):
            if re.match(r"[a-z]+:|#", target):
                continue                      # another site, or a place on this page
            if target.startswith("/"):
                broken.append(f"{name}: {target} starts at the host's root")
                continue
            path = target.split("#")[0].split("?")[0]
            resolved = (base / path).as_posix().removeprefix("./")
            if resolved not in kept:
                broken.append(f"{name}: {target}")
    return broken


class WikiBesideItsPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        repo = cls.tmp / "my-package"
        sha = make_repo(repo, {
            "README.md": "# my-package\nSays hello.\n",
            ".github/workflows/ci.yml": "name: CI\non: push\njobs: {}\n",
        })
        wiki = repo / "wiki"
        (wiki / "pages").mkdir(parents=True)
        for folder in ("src", "scripts"):       # typlore itself, where a submodule would put it
            shutil.copytree(ROOT / folder, wiki / "typlore" / folder,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("pyproject.toml", "uv.lock", ".python-version", "LICENSE"):
            shutil.copy(ROOT / name, wiki / "typlore" / name)
        (wiki / "typlore.toml").write_text(TOML)
        (wiki / "wiki.typ").write_text(
            WIKI_IMPORT + '\n#let cfg = toml("typlore.toml")\n'
            '#show: wiki.with(name: cfg.name)\n#index-page(title: "my-package wiki")\n'
            '#include "pages/what.typ"\n#include "pages/how.typ"\n')
        (wiki / "pages" / "what.typ").write_text(
            PAGE.format(slug="what", title="What is it?", layer="L0", sha=sha, up="none"))
        (wiki / "pages" / "how.typ").write_text(
            PAGE.format(slug="how", title="How does it work?", layer="L2", sha=sha, up="<what>"))
        (repo / ".gitignore").write_text("wiki/dist/\n")
        commit_files(repo, {}, "add the wiki")
        cls.repo, cls.dist, cls.sha = repo, wiki / "dist", sha
        # The workflow's build line, run from the repository root.
        cls.build = subprocess.run(BUILD_LINE.split(), cwd=repo, env=GIT_ENV, capture_output=True, text=True)
        assert cls.build.returncode == 0, cls.build.stdout + cls.build.stderr

    def test_the_workflow_build_line_builds_the_wiki_with_no_warnings(self):
        self.assertEqual(self.build.returncode, 0, self.build.stdout + self.build.stderr)
        self.assertIn("0 failures, 0 warnings", self.build.stdout)
        self.assertTrue((self.dist / "index.html").is_file())

    def test_every_link_resolves_after_the_pages_upload_drops_dot_files(self):
        kept = pages_artifact(self.dist)
        self.assertIn("search-index.js", kept)
        self.assertEqual(broken_links(self.dist, kept), [])

    def test_a_cited_dot_file_is_published_under_a_name_that_survives(self):
        kept = pages_artifact(self.dist)
        page = f"source/{self.sha}/_.github/workflows/ci.yml.html"
        self.assertIn(page, kept)
        self.assertIn(f'href="{page}#L1-L2"', (self.dist / "how.html").read_text())
        self.assertFalse(any(".github" in Path(k).parts for k in kept))

    def test_every_file_the_site_ships_starts_with_the_licence_notice(self):
        first = {name: (self.dist / name).read_text(encoding="utf-8").splitlines()[0]
                 for name in ("typlore.css", "typlore.js", "typlore-search.js")}
        self.assertEqual(first, {"typlore.css": f"/* {NOTICE} */", "typlore.js": f"// {NOTICE}",
                                 "typlore-search.js": f"// {NOTICE}"})

    def test_the_build_leaves_the_repository_clean(self):
        status = subprocess.run(["git", "-C", str(self.repo), "status", "--porcelain"],
                                env=GIT_ENV, capture_output=True, text=True).stdout
        self.assertEqual(status, "")


class WorkflowTemplate(unittest.TestCase):
    def test_it_runs_the_build_the_guide_describes_and_deploys_its_output(self):
        steps = yaml.safe_load(TEMPLATE.read_text())["jobs"]["build"]["steps"]
        self.assertEqual([re.sub(r"@.+", "@<ref>", step.get("uses", "run")) for step in steps],
                         ["actions/checkout@<ref>", "typst-community/setup-typst@<ref>", "astral-sh/setup-uv@<ref>",
                          "run", "actions/upload-pages-artifact@<ref>"])
        checkout, typst, _, build, upload = steps
        self.assertEqual(build["run"], BUILD_LINE)
        self.assertEqual(upload["with"]["path"], "wiki/dist")
        self.assertEqual(checkout["with"]["fetch-depth"], 0)
        self.assertEqual(typst["with"]["typst-version"], "0.15.1")
        self.assertIs(checkout["with"]["submodules"], True)

    def test_it_is_valid_yaml_with_a_build_and_a_deploy_job(self):
        doc = yaml.safe_load(TEMPLATE.read_text())
        self.assertEqual(set(doc["jobs"]), {"build", "deploy"})
        self.assertEqual(doc["jobs"]["deploy"]["permissions"], {"pages": "write", "id-token": "write"})
        self.assertEqual(doc["jobs"]["deploy"]["needs"], "build")


class ReadmeSetup(unittest.TestCase):
    """The README's "Use it in your project" steps, checked against typlore as it is."""

    def setUp(self):
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def lines(self, start: str) -> list[str]:
        """The README lines that start with `start`, without their indent."""
        return [s.strip() for s in self.readme.splitlines() if s.strip().startswith(start)]

    def line(self, start: str) -> str:
        found = self.lines(start)
        self.assertEqual(len(found), 1, f"README lines starting with {start!r}: {found}")
        return found[0]

    def test_its_submodule_command_is_the_one_the_publishing_guide_gives(self):
        guide = (ROOT / "skill" / "references" / "publishing.md").read_text(encoding="utf-8")
        self.assertIn(f"`{self.line('git submodule add ')}`", guide)

    def test_its_submodule_command_puts_typlore_where_the_build_line_runs_it(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        make_repo(tmp / "typlore", {"scripts/build.sh": "#!/bin/sh\n"})    # stands in for typlore on GitHub
        make_repo(tmp / "project", {"README.md": "# project\n"})
        command = self.line("git submodule add ")
        # git fetches the command's URL from the stand-in, and may use no protocol but file
        env = {**GIT_ENV, "GIT_ALLOW_PROTOCOL": "file", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_VALUE_0": command.split()[3],
               "GIT_CONFIG_KEY_0": f"url.{(tmp / 'typlore').as_uri()}.insteadOf"}
        added = subprocess.run(command, shell=True, cwd=tmp / "project", env=env, capture_output=True, text=True)
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(git(tmp / "project", "submodule", "status").split()[1], "wiki/typlore")
        self.assertTrue((tmp / "project" / BUILD_LINE.split()[0]).is_file())

    def test_its_skill_links_reach_the_skill_in_the_submodule(self):
        repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copytree(ROOT / "skill", repo / "wiki" / "typlore" / "skill")
        script = "\n".join(["set -e", self.line("mkdir -p "), *self.lines("ln -s ")])
        subprocess.run(script, shell=True, cwd=repo, check=True)
        skill = (ROOT / "skill" / "SKILL.md").read_text(encoding="utf-8")
        for folder in (".claude", ".agents"):   # Claude Code; Codex and Gemini CLI
            with self.subTest(folder):
                self.assertEqual((repo / folder / "skills" / "typlore" / "SKILL.md").read_text(encoding="utf-8"),
                                 skill)

    def test_every_script_it_runs_exists(self):
        named = set(re.findall(r"wiki/typlore/scripts/([\w.-]+)", self.readme))
        self.assertIn("build.sh", named)
        self.assertEqual([n for n in sorted(named) if not (ROOT / "scripts" / n).is_file()], [])


class SkillLayout(unittest.TestCase):
    """What the skill tells an agent to write is the layout WikiBesideItsPackage builds."""

    def setUp(self):
        self.skill = (ROOT / "skill" / "SKILL.md").read_text(encoding="utf-8")

    def test_init_writes_the_paths_and_import_the_built_wiki_uses(self):
        for line in [*TOML.splitlines()[1:], WIKI_IMPORT]:   # repo, typst_root, wiki.typ's import
            with self.subTest(line):
                self.assertIn(line, self.skill)

    def test_the_page_template_imports_typlore_as_the_built_pages_do(self):
        authoring = (ROOT / "skill" / "references" / "page-authoring.md").read_text(encoding="utf-8")
        self.assertIn(PAGE_IMPORT, authoring)

    def test_every_script_it_runs_by_path_exists(self):
        named = set(re.findall(r"wiki/typlore/scripts/([\w.-]+)", self.skill))
        self.assertIn("check.sh", named)
        self.assertEqual([n for n in sorted(named) if not (ROOT / "scripts" / n).is_file()], [])


if __name__ == "__main__":
    unittest.main()
