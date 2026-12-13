#!/usr/bin/env python3
"""Set up the design docs in a new (or existing) project.

    python3 new-project.py ~/Developer/my-project --name "My Project" \\
        --area "Core: the main features" \\
        --area "Accounts and security=accounts: sign-in, sessions and permissions" \\
        --area "Operations: hosting, deploys, tooling, tests and these docs"

Each --area is "Name", "Name: what's in it" or "Name=slug: what's in it"; its page is architecture-<slug>.md.
The slug comes from the name when you don't give one. List the area that covers tooling and docs last: the first
record, about this setup itself, goes under it. Without --area you get Core and Operations.

It creates docs/design/ (the overview, a page per area, the index, the first record and the templates) and
scripts/check_design_docs.py, adds the design-decisions section to CLAUDE.md (creating it if needed), and runs
the check. It never overwrites: it stops if docs/design/ already has files or the check script already exists.
Needs only Python 3.
"""
from __future__ import annotations

import argparse
import datetime
import re
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent / "template"
DEFAULT_AREAS = ["Core: the main features", "Operations: hosting, deploys, tooling, tests and these docs"]
SECTION = "## Design decisions"


def parse_area(spec: str) -> dict:
    name, _, scope = spec.partition(":")
    name, _, slug = name.partition("=")
    name, scope = name.strip(), scope.strip()
    slug = slug.strip() or re.sub(r"^the-", "", re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))
    if not name or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        sys.exit(f"can't make an area from {spec!r}: give it a name, and a slug of letters, digits and dashes")
    return {"name": name, "slug": slug, "page": f"architecture-{slug}.md", "scope": scope}


def fill(text: str, values: dict) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def words_list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path, help="the project's folder (created if it doesn't exist)")
    ap.add_argument("--name", required=True, help="the project's name, as people say it")
    ap.add_argument("--area", action="append", default=[], help='"Name", "Name: what\'s in it" or "Name=slug: ..."')
    args = ap.parse_args()

    target = args.target.expanduser().resolve()
    design, check = target / "docs" / "design", target / "scripts" / "check_design_docs.py"
    if design.exists() and any(design.iterdir()):
        sys.exit(f"{design} already has files; this only sets up a project that has none")
    if check.exists():
        sys.exit(f"{check} already exists")

    areas = [parse_area(a) for a in (args.area or DEFAULT_AREAS)]
    slugs = [a["slug"] for a in areas]
    if len(set(slugs)) != len(slugs):
        sys.exit(f"two areas have the same slug: {slugs}")

    today = datetime.date.today().isoformat()
    first = (KIT / "docs/design/0001-record-design-decisions.md").read_text()
    first_title = first.splitlines()[0].removeprefix("# 0001. ")
    sections = []
    for i, a in enumerate(areas):
        rows = ""
        if i == len(areas) - 1:
            rows = f"| [0001](0001-record-design-decisions.md) | {first_title} | Accepted |\n"
        sections.append(f"### {a['name']}\n\nHow it works: [{a['page']}]({a['page']}).\n\n"
                        f"| # | Decision | Status |\n|---|---|---|\n{rows}")
    values = {
        "PROJECT": args.name,
        "DATE": today,
        "AREA_SECTIONS": "\n".join(sections),
        "AREA_ROWS": "\n".join(f"| [{a['name']}]({a['page']}) | {a['scope'] or '…'} |" for a in areas),
        "AREA_LIST": words_list([f"[{a['name']}]({a['page']})" for a in areas]),
    }

    design.mkdir(parents=True, exist_ok=True)
    shutil.copytree(KIT / "docs/design/templates", design / "templates")
    for name in ("README.md", "architecture.md", "0001-record-design-decisions.md"):
        (design / name).write_text(fill((KIT / "docs/design" / name).read_text(), values))
    area_template = (KIT / "docs/design/templates/area.md").read_text()
    for a in areas:
        scope = a["scope"] or "… (what this area covers)"
        (design / a["page"]).write_text(fill(area_template, {"AREA": a["name"], "DATE": today, "SCOPE": scope}))

    check.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(KIT / "scripts/check_design_docs.py", check)
    check.chmod(0o755)

    claude_template = fill((KIT / "CLAUDE.md").read_text(), values)
    claude = target / "CLAUDE.md"
    if not claude.exists():
        claude.write_text(claude_template)
        claude_note = "created CLAUDE.md"
    elif SECTION in claude.read_text():
        claude_note = f"CLAUDE.md already has a '{SECTION}' section; left it as it is"
    else:
        section = claude_template[claude_template.index(SECTION):]
        existing = claude.read_text().rstrip("\n")
        claude.write_text(existing + "\n\n" + section)
        claude_note = "added the design-decisions section to the end of CLAUDE.md"

    print(f"Set up the design docs for {args.name} in {target}:")
    print(f"  docs/design/: README.md, architecture.md, 0001, templates/ and {len(areas)} area page(s): "
          + ", ".join(a["page"] for a in areas))
    print("  scripts/check_design_docs.py")
    print(f"  {claude_note}")
    print(flush=True)
    result = subprocess.run([sys.executable, str(check), str(design)])
    print()
    print("Next: describe the project at the top of docs/design/architecture.md, fill in what each area covers,")
    print("and run the check before each commit (see design-docs-as-code's README for pytest, pre-commit and CI).")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
