"""Tests for sequence diagrams (src/typlore-sequence.typ) and timelines (src/typlore-timeline.typ)."""

import json
import re
import subprocess
import unittest
from typing import Any

from helpers import ROOT, build, colour_rules, drawings, make_repo, make_wiki, page, painted, temp_dir, text_versions
from typlore.claims import extract_claims
from typlore.layout import page_collisions

SEQUENCE = '''#let s = sequence(
  participants: (
    agent: (label: [Agent], kind: "actor"),
    ghr: (label: [ghr], kind: "component"),
    gh: (label: [GitHub], kind: "external"),
  ),
  messages: (
    (from: "agent", to: "ghr", label: [ghr call], body: [The agent asks ghr.#src("README.md", lines: 1)]),
    ("ghr", "ghr", [waits its turn]),
    ("ghr", "gh", [GET /search]),
    (from: "gh", to: "ghr", label: [200 + headers], reply: true, body: [GitHub answers.#src("README.md", lines: 2)]),
  ),
)
'''

TIMELINE = '''#timeline(caption: [Its history.], events: (
  (at: [v1.0], title: [No cache], body: [Every call asks GitHub.#src("README.md", lines: 1)]),
  (at: [v1.4], title: [Disk cache], kind: "store", body: [Answers are kept.#src("README.md", lines: 2)]),
  (at: [2026-11-20], title: [Budgets]),
))'''


def ask(code: str) -> Any:
    """Evaluate Typst `code` with the sequence and timeline files in scope."""
    res = subprocess.run(["typst", "eval", 'import "/typlore-sequence.typ": *\nimport "/typlore-timeline.typ": *\n' + code,
                          "--root", str(ROOT / "src"), "--features", "html"], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


class Scenes(unittest.TestCase):
    """A scene is what a figure shows, worked out once; the site and the print twin both draw it."""

    def test_a_sequence_lists_each_message_that_has_a_body_under_its_arrows_number(self):
        got = ask('let s = sequence(participants: (b: (label: "B", kind: "store"), a: (label: "A", kind: "actor")),\n'
                  '  messages: (("a", "b", "plain"), (from: "b", to: "a", label: "told", body: "Why."),\n'
                  '             (from: "a", to: "a", body: "Bare.")))\n'
                  'sequence-scene(s)')
        # messages 2 and 3 have a body; the legend is in the kit's order, not the participants'
        self.assertEqual(got, {"legend": ["actor", "store"], "sourced": [],
                               "steps": [{"n": 2, "title": "told", "body": "Why."}, {"n": 3, "title": None, "body": "Bare."}]})

    def test_a_timeline_keeps_its_events_in_the_order_given_and_fills_in_kind_and_body(self):
        got = ask('timeline-scene(((at: "v2", title: "Later", kind: "store", body: "Kept."), (at: "v1", title: "First")))')
        self.assertEqual(got, {"events": [{"kind": "store", "body": "Kept.", "at": "v2", "title": "Later"},
                                          {"kind": None, "body": None, "at": "v1", "title": "First"}]})


class Diagrams(unittest.TestCase):
    def setUp(self):
        self.project = temp_dir(self)
        self.builds = 0

    def compile(self, body: str):
        self.builds += 1  # a fresh project per call
        project = self.project / f"build{self.builds}"
        sha = make_repo(project / "repo", {"README.md": "one\ntwo\n"})
        wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})
        result = build(wiki)
        self.dist = wiki / "dist"
        html = (self.dist / "intro.html").read_text() if result.returncode == 0 else ""
        return result, html

    def test_a_sequence_is_drawn_once_with_a_legend_and_told_in_order_as_text(self):
        result, html = self.compile(SEQUENCE + "#sequence-figure(s, caption: [One call.])")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(html.count("<svg"), 1)
        self.assertIn("Figure\u00a01: One call.", html)
        self.assertEqual(re.findall(r'tl-swatch tl-k-(\w+)', html), ["actor", "component", "external"])
        self.assertEqual(text_versions(html), [
            "The sequence as text. Participants: Agent (Agent or person), ghr (Component), GitHub (External "
            "system). Messages, in order: Agent to ghr: ghr call ghr, to itself: waits its turn ghr to GitHub: "
            "GET /search GitHub to ghr: 200 + headers (reply)"])
        self.assertEqual(page_collisions(html), [])

    def test_a_sequence_maps_each_colour_it_paints_to_a_participant_or_message(self):
        result, html = self.compile(SEQUENCE + "#sequence-figure(s)")
        self.assertEqual(result.returncode, 0, result.stderr)
        (keys, svg), = drawings(html)
        self.assertEqual(keys["elements"], [["participant", "agent"], ["participant", "ghr"], ["participant", "gh"],
                                            ["message", "1"], ["message", "2"], ["message", "3"], ["message", "4"]])
        self.assertLessEqual(painted(svg), set(keys["keys"]))   # no colour that isn't a key
        roles = {tuple(keys["keys"][c]) for c in painted(svg)}
        self.assertLessEqual({(0, "fill"), (0, "ink"), (0, "line"), (3, "line"), (3, "ink"), (3, "plate"),
                              (3, "badge"), (3, "badge-ink")}, roles)
        self.assertIn('svg [fill="' + next(c for c, r in keys["keys"].items() if r == [0, "fill"]) + '"]', html)

    def test_each_key_of_a_sequence_shows_its_palette_colour_in_either_theme(self):
        result, html = self.compile(SEQUENCE + "#sequence-figure(s)")
        self.assertEqual(result.returncode, 0, result.stderr)
        palette = colour_rules((self.dist / "typlore.css").read_text(), ".tl-diagram")
        (keys, _), = drawings(html)
        rules = colour_rules(html, "#tl-dia-1")
        for key in keys["keys"]:   # participants and messages: lines, ink, plates, badges
            with self.subTest(key=key):
                light, dark = rules[("fill", key)]
                self.assertEqual(rules[("stroke", key)], (light, dark))
                self.assertEqual(palette[("fill", light)], (light, dark))

    def test_a_participant_may_not_take_a_message_name(self):
        result, _ = self.compile(SEQUENCE.replace("gh: (", "m2: (").replace('"gh"', '"m2"') + "#sequence-figure(s)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("participant id m2 is reserved (m<n> names messages)", result.stderr)

    def test_explained_messages_keep_their_arrow_numbers_and_read_as_claims(self):
        result, html = self.compile(SEQUENCE + "#sequence-figure(s)")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(re.findall(r'<li data-message="(\d+)">', html), ["1", "4"])
        self.assertEqual([c.claim for c in extract_claims(html)],
                         ['Message 1 "ghr call": The agent asks ghr.', 'Message 4 "200 + headers": GitHub answers.'])

    def test_a_message_must_name_a_participant(self):
        result, _ = self.compile(SEQUENCE.replace('("ghr", "gh", [GET', '("ghr", "github", [GET')
                                 + "#sequence-figure(s)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("message 3 names \"github\", which is not a participant (agent, ghr, gh)", result.stderr)

    def test_a_participant_kind_must_be_one_of_the_kits(self):
        result, _ = self.compile(SEQUENCE.replace('kind: "external"', 'kind: "cloud"') + "#sequence-figure(s)")
        self.assertIn('participant gh has kind "cloud"', result.stderr)

    def test_a_timeline_is_text_in_order_and_each_event_reads_as_a_claim(self):
        result, html = self.compile(TIMELINE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("<svg", html)                      # text, not a drawing
        self.assertEqual(re.findall(r'class="tl-timeline-at">([^<]+)<', html), ["v1.0", "v1.4", "2026-11-20"])
        self.assertIn('class="tl-timeline-dot tl-k-store"', html)
        # no space between an event's parts: in the event's grid a space would take a cell
        self.assertIn('<li class="tl-timeline-event"><span class="tl-timeline-at">v1.0</span>'
                      '<span class="tl-timeline-mark"><span class="tl-timeline-dot" aria-hidden="true"></span></span>'
                      '<strong>No cache</strong><div class="tl-timeline-body">', html)
        self.assertIn("Figure\u00a01: Its history.", html)
        self.assertEqual([c.claim for c in extract_claims(html)],
                         ['At v1.0, "No cache": Every call asks GitHub.', 'At v1.4, "Disk cache": Answers are kept.'])

    def test_a_timeline_needs_two_events_with_known_kinds(self):
        one, _ = self.compile('#timeline(events: ((at: [1], title: [Only]),))')
        self.assertIn("timeline() needs two or more events", one.stderr)
        bad, _ = self.compile(TIMELINE.replace('kind: "store"', 'kind: "cache"'))
        self.assertIn('timeline event kind "cache"', bad.stderr)


if __name__ == "__main__":
    unittest.main()
