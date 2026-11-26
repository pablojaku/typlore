"""The claim review's verdicts for a wiki's current claims, kept in WIKI/reviews.json.

A verdict belongs to one claim id (typlore.review.claim_id): the claim, its block and
its cited lines. When any of them changes, the id changes, so the old verdict no longer
matches a current claim; it is dropped the next time verdicts are recorded.
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from typlore.cites import Citations
from typlore.findings import Finding, ReviewError
from typlore.git import Git
from typlore.review_items import Item, Loaded, build_items

REVIEWS = "reviews.json"
VERDICTS = ("supported", "partial", "unsupported")
PENDING = "pending"


def reviewed(wiki: Path) -> bool:
    """The wiki has a review: some verdicts were recorded once."""
    return (Path(wiki) / REVIEWS).is_file()


class Ledger:
    """The recorded verdicts, as they stand for `items`, the wiki's current claims."""

    def __init__(self, wiki: Path, items: list[Item]):
        self.path, self.items = Path(wiki) / REVIEWS, items
        self._verdicts: dict[str, dict] = self._read() if self.path.is_file() else {}

    def _read(self) -> dict[str, dict]:
        try:
            verdicts = json.loads(self.path.read_text(encoding="utf-8"))["reviews"]
        except (ValueError, KeyError, TypeError) as err:
            raise ReviewError(f"{self.path} is not a typlore review file: {err}") from err
        if not isinstance(verdicts, dict):
            raise ReviewError(f"{self.path} is not a typlore review file: `reviews` must map claim ids to "
                              "verdicts; fix it or delete the file and review again")
        bad = [k for k, v in verdicts.items() if not isinstance(v, dict) or v.get("verdict") not in VERDICTS]
        if bad:
            raise ReviewError(f"{self.path}: entries without a valid verdict: {', '.join(bad[:5])}")
        return verdicts

    def verdict(self, item: Item) -> dict | None:
        """The recorded verdict for this claim: verdict, note, by, date; None if not judged."""
        return self._verdicts.get(item.id)

    def status(self, item: Item) -> str:
        entry = self.verdict(item)
        return entry["verdict"] if entry else PENDING

    def pending(self, page: str | None = None) -> list[Item]:
        """The claims still to judge, in reading order, each id once."""
        seen: set[str] = set()
        out = []
        for item in self.items:
            if self.status(item) == PENDING and item.id not in seen and page in (None, item.page):
                seen.add(item.id)
                out.append(item)
        return out

    def findings(self) -> list[Finding]:
        """Unsupported claims fail; partly supported ones warn, and so does each page with
        claims not judged yet."""
        findings, waiting = [], {}
        for item in self.items:
            state = self.status(item)
            if state == PENDING:
                waiting[item.page] = waiting.get(item.page, 0) + 1
            elif state != "supported":
                note = self._verdicts[item.id].get("note") or "no note"
                level, what = ("FAIL", "not supported") if state == "unsupported" else ("WARN", "only partly supported")
                findings.append(Finding(level, item.page, f"claim {item.id} {item.label} is {what} by {item.source}: {note}"))
        for page, count in waiting.items():
            total = sum(1 for i in self.items if i.page == page)
            findings.append(Finding("WARN", page, f"{count} of {total} cited claims not reviewed (review: pending --page {page})"))
        return findings

    def summary(self) -> str:
        c = {key: 0 for key in (*VERDICTS, PENDING)}
        for item in self.items:
            c[self.status(item)] += 1
        return (f"{len(self.items)} cited claims: {c['supported']} supported, {c['partial']} partial, "
                f"{c['unsupported']} unsupported, {c[PENDING]} pending")

    def record(self, changes: list[tuple[Item, str, str]], by: str) -> int:
        """Record each (claim, verdict, note) and write reviews.json, in reading order, with
        only the current claims. Returns how many old verdicts that dropped. Every change is
        checked before anything is written: one bad verdict records none of them."""
        for item, verdict, note in changes:
            if verdict not in VERDICTS:
                raise ReviewError(f"{item.id}: verdict must be one of {', '.join(VERDICTS)}, got {verdict!r}")
            if verdict != "supported" and not note.strip():
                raise ReviewError(f"{item.id}: a {verdict} verdict needs a note that says what is missing")
        today = datetime.date.today().isoformat()
        for item, verdict, note in changes:
            self._verdicts[item.id] = {
                "verdict": verdict, "note": note.strip(), "by": by, "date": today,
                "page": item.page, "claim": item.claim, "source": item.source,
            }
        kept = {i.id: self._verdicts[i.id] for i in self.items if i.id in self._verdicts}
        dropped = len(self._verdicts) - len(kept)
        self._verdicts = kept
        text = json.dumps({"version": 1, "reviews": kept}, indent=2, ensure_ascii=False) + "\n"
        self.path.write_text(text, encoding="utf-8")
        return dropped


def check_review(wiki: Path, html: dict[str, str], cites: Citations, git: Git) -> tuple[list[Finding], str]:
    """The check's view of the claim review: findings, and a one-line summary of it.

    `html` maps each page's slug to its HTML. A wiki without reviews.json has not been
    reviewed: that is reported, not failed.
    """
    if not reviewed(wiki):
        return [], "not reviewed yet (no reviews.json; see the skill's Review step)"
    ledger = Ledger(wiki, build_items(Loaded(html, cites, git)))   # a ReviewError is a CheckError
    return ledger.findings(), ledger.summary()
