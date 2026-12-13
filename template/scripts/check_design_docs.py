#!/usr/bin/env python3
"""Check the layout of the design docs: decision records, the index by area, the overview and its area pages.

    python3 scripts/check_design_docs.py [path/to/docs/design]

It checks the layout only: that every record is in the index once, under an area, with a one-line title and a
status that matches the record's own; that each area has a page linked both ways; that superseded records point
at records that exist; that plans are listed; and that links between the docs resolve. Whether the overview stays
short, and which area something belongs to, is for whoever reviews the change.

Exits 1 and lists the problems when there are any. Warnings (a record with too many updates, an area page grown
too long) are printed but don't fail it. Needs only Python 3.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

TITLE_MAX = 160  # characters in an index title
MAX_UPDATES = 5  # dated "## Update" sections before a record should be consolidated into a new one
PAGE_WORDS = 3000  # an architecture page past this should be split
LAST_SECTION = "Superseded and rejected"
OLD = ("Superseded", "Rejected")

ROW = re.compile(r"^\| \[(\d{4})\]\(([^)]+)\) \| (.+?) \| (.+) \|$")
HOW = re.compile(r"How it works: \[([^\]]+)\]\(([^)]+)\)")
LINK = re.compile(r"\]\(([^)\s]+)\)")
STATUS = re.compile(r"^- \*\*Status:\*\* *(.*)$", re.M)
WORD = re.compile(r"[A-Za-z]+")


def records(d: Path) -> dict[str, Path]:
    return {p.name[:4]: p for p in d.glob("[0-9][0-9][0-9][0-9]-*.md") if p.name[:4] != "0000"}


def read_index(d: Path) -> tuple[list[dict], list[dict]]:
    """The README's Index: its sections in order (name and text) and its rows, each with its section."""
    sections, rows, in_index = [], [], False
    for line in (d / "README.md").read_text().splitlines():
        if line.startswith("## "):
            in_index = line[3:].strip() == "Index"
            continue
        if not in_index:
            continue
        if line.startswith("### "):
            sections.append({"name": line[4:].strip(), "text": ""})
            continue
        if sections:
            sections[-1]["text"] += line + "\n"
        m = ROW.match(line)
        if m:
            rows.append({"num": m.group(1), "file": m.group(2), "title": m.group(3), "status": m.group(4),
                         "section": sections[-1]["name"] if sections else None})
    return sections, rows


def first_word(status: str) -> str:
    m = WORD.search(status)
    return m.group(0) if m else ""


def check(d: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    for name in ("README.md", "architecture.md"):
        if not (d / name).exists():
            return [f"{name} is missing from {d}"], []

    recs = records(d)
    sections, rows = read_index(d)
    pages = sorted(p.name for p in d.glob("architecture-*.md"))
    overview = (d / "architecture.md").read_text()
    readme = (d / "README.md").read_text()

    # Every record is in the index once, with its own file, under an area, with a one-line title.
    nums = [r["num"] for r in rows]
    for n in sorted(set(recs) - set(nums)):
        errors.append(f"{recs[n].name} isn't in the index (README.md)")
    for n in sorted(set(nums) - set(recs)):
        errors.append(f"the index lists {n}, but there's no {n}-*.md")
    for n in sorted({n for n in nums if nums.count(n) > 1}):
        errors.append(f"{n} is in the index more than once")
    for r in rows:
        if r["num"] in recs and r["file"] != recs[r["num"]].name:
            errors.append(f"the index row for {r['num']} links {r['file']}, not {recs[r['num']].name}")
        if len(r["title"]) > TITLE_MAX:
            errors.append(f"the index title for {r['num']} is {len(r['title'])} characters (at most {TITLE_MAX})")
        if not r["section"]:
            errors.append(f"{r['num']} is in the index but not under an area")
            continue
        old = r["status"].startswith(OLD)
        if old and r["section"] != LAST_SECTION:
            errors.append(f"{r['num']} is {first_word(r['status'])} but sits under {r['section']!r}, "
                          f"not {LAST_SECTION!r}")
        if not old and r["section"] == LAST_SECTION:
            errors.append(f"{r['num']} is under {LAST_SECTION!r} but its status is {r['status']!r}")
        for s in re.findall(r"Superseded by \[?(\d{4})", r["status"]):
            if s not in recs:
                errors.append(f"{r['num']} is superseded by {s}, which doesn't exist")

    # Each record says its own number, has a status, and agrees with its index row.
    by_num = {r["num"]: r for r in rows}
    for n, p in sorted(recs.items()):
        text = p.read_text()
        if not text.startswith(f"# {n}. "):
            errors.append(f"{p.name} doesn't start with '# {n}. ' and its decision")
        m = STATUS.search(text)
        if not m:
            errors.append(f"{p.name} has no '- **Status:**' line")
        elif n in by_num and first_word(m.group(1)) != first_word(by_num[n]["status"]):
            errors.append(f"{p.name} says {first_word(m.group(1))!r} but its index row says "
                          f"{first_word(by_num[n]['status'])!r}")
        updates = len(re.findall(r"^## Update", text, re.M))
        if updates > MAX_UPDATES and not (m and m.group(1).startswith(OLD)):
            warnings.append(f"{p.name} has {updates} updates: the next change is a new record that supersedes it")

    # Each area has a section in the index and a page, linked from the overview, which links back.
    claimed: dict[str, str] = {}
    for s in sections:
        if s["name"] == LAST_SECTION:
            continue
        hows = HOW.findall(s["text"])
        if len(hows) != 1:
            errors.append(f"the index section {s['name']!r} needs one 'How it works: [page](page)' line")
            continue
        page = hows[0][1]
        if not (d / page).exists():
            errors.append(f"the index section {s['name']!r} points to {page}, which doesn't exist")
        elif page in claimed:
            errors.append(f"{page} is the page of both {claimed[page]!r} and {s['name']!r}")
        claimed[page] = s["name"]
    if LAST_SECTION not in [s["name"] for s in sections]:
        errors.append(f"the index has no {LAST_SECTION!r} section at its end")
    elif sections[-1]["name"] != LAST_SECTION:
        errors.append(f"{LAST_SECTION!r} must be the index's last section")
    if not pages:
        errors.append("there are no area pages (architecture-<area>.md)")
    for page in pages:
        if page not in claimed:
            errors.append(f"{page} has no section in the index")
        if f"]({page})" not in overview:
            errors.append(f"{page} isn't linked from architecture.md")
        text = (d / page).read_text()
        if "](architecture.md)" not in text:
            errors.append(f"{page} doesn't link back to architecture.md")
        words = len(text.split())
        if words > PAGE_WORDS:
            warnings.append(f"{page} is {words} words: consider splitting the area")
    words = len(overview.split())
    if words > PAGE_WORDS:
        warnings.append(f"architecture.md is {words} words: the overview should stay short")

    # Every plan is listed.
    for p in sorted(d.glob("plan-*.md")):
        if f"]({p.name})" not in readme:
            errors.append(f"{p.name} isn't listed under Plans in README.md")

    # Links between the docs resolve.
    for p in sorted(d.glob("*.md")):
        for target in LINK.findall(p.read_text()):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                continue
            path = target.split("#", 1)[0]
            if path and not (p.parent / path).exists():
                errors.append(f"{p.name} links {target}, which doesn't exist")

    return errors, warnings


def main(argv: list[str]) -> int:
    d = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "design"
    if not d.is_dir():
        print(f"no design docs at {d}")
        return 1
    errors, warnings = check(d)
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}")
    if errors:
        print(f"{len(errors)} problem(s) in {d}")
        return 1
    print(f"design docs OK: {len(records(d))} records, {len(list(d.glob('architecture-*.md')))} areas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
