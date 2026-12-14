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
scripts/design_docs.py, adds the design-decisions section to AGENTS.md (creating it if needed) and points CLAUDE.md
at @AGENTS.md, installs a git pre-commit hook that runs the check (unless --no-hook, or a hook is already there;
use --tracked-hook for a repo-tracked .githooks/pre-commit), writes a GitHub Actions workflow with --ci github, then
generates the index and runs the check.
It never overwrites: it stops if docs/design/ already has files or scripts/design_docs.py exists.
Needs Python 3.9 or later, and git for the hook.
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
HOOK = """#!/bin/sh
# Keep the design docs in step (design-docs-as-code): generated parts current, links and rules intact.
python3 scripts/design_docs.py check --staged || exit 1
"""
FIRST_RULE = (
    "- **Accepted records name a check or give a review reason. Records with ongoing rules are cited in their "
    "area.** Why: [0001](0001-record-design-decisions.md). Test: `scripts/design_docs.py::check`."
)
WORKFLOW = """name: design docs
on: [push, pull_request, merge_group]
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
        with:
          fetch-depth: 0
          persist-credentials: false
      - env:
          DESIGN_DOCS_BASE: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}
        run: |
          if [ -n "$DESIGN_DOCS_BASE" ]; then
            python3 scripts/design_docs.py check --history-base "$DESIGN_DOCS_BASE" --diff "$DESIGN_DOCS_BASE"
          else
            python3 scripts/design_docs.py check
          fi
"""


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


def add_section(path: Path, template: str) -> str:
    if not path.exists():
        path.write_text(template)
        return f"created {path.name}"
    if SECTION in path.read_text():
        return f"{path.name} already has a '{SECTION}' section; left it as it is"
    path.write_text(path.read_text().rstrip("\n") + "\n\n" + template[template.index(SECTION):])
    return f"added the design-decisions section to the end of {path.name}"


def add_claude_pointer(path: Path, template: str) -> str:
    if not path.exists():
        path.write_text(template)
        return f"created {path.name} (points at @AGENTS.md)"
    text = path.read_text()
    if SECTION in text or "@AGENTS.md" in text:
        return f"{path.name} already references design decisions; left it as it is"
    path.write_text(text.rstrip("\n") + "\n\n@AGENTS.md\n")
    return f"added @AGENTS.md pointer to the end of {path.name}"


def plan_hook(target: Path, tracked: bool = False) -> tuple[Path | None, bool, str]:
    def git(*args):
        return subprocess.run(["git", "-C", str(target), *args], capture_output=True, text=True)

    repo = git("rev-parse", "--show-toplevel")
    if repo.returncode or Path(repo.stdout.strip()).resolve() != target:
        return None, False, "no pre-commit hook: run the hook setup from the root of an initialized Git repository"
    where = git("rev-parse", "--path-format=absolute", "--git-path", "hooks")
    git_dir = git("rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
    dirs = git_dir.stdout.splitlines()
    if where.returncode or git_dir.returncode or len(dirs) != 2 or dirs[0] != dirs[1]:
        return None, False, "no pre-commit hook installed: configure it in the primary worktree"
    active = (target / where.stdout.strip()).resolve()
    git_config = git("config", "--get", "core.hooksPath")
    if git_config.returncode not in (0, 1):
        return None, False, "no pre-commit hook installed: could not read core.hooksPath"
    hooks = (target / ".githooks").resolve() if tracked else active
    set_hooks_path = tracked and git_config.returncode == 1
    if tracked and git_config.returncode == 0 and active != hooks:
        return None, False, "core.hooksPath already points elsewhere; add the design docs check to the active hook"
    if set_hooks_path and active.exists() and any(
            p.is_file() and not p.name.endswith(".sample") and p.stat().st_mode & 0o111 for p in active.iterdir()):
        return None, False, "the current hooks directory has active hooks; add the design docs check there"
    if not hooks.is_relative_to(target):
        return None, False, "the active hooks directory is outside the project; add the design docs check there"
    hook = hooks / "pre-commit"
    if hook.exists():
        if "design_docs.py check --staged" in hook.read_text(errors="ignore"):
            return None, set_hooks_path, "the pre-commit hook already runs the staged check"
        return (None, False, f"{hook} already exists, so it was left alone: add or update the line "
                "'python3 scripts/design_docs.py check --staged || exit 1'")
    return hook, set_hooks_path, ""


def install_hook(target: Path, plan: tuple[Path | None, bool, str]) -> str:
    hook, set_hooks_path, note = plan
    if hook is not None:
        hook.parent.mkdir(parents=True, exist_ok=True)
        with hook.open("x", encoding="utf-8") as out:
            out.write(HOOK)
        hook.chmod(0o755)
        note = f"installed a pre-commit hook that runs the staged check ({hook.relative_to(target)})"
    if set_hooks_path:
        configured = subprocess.run(["git", "-C", str(target), "config", "--local", "core.hooksPath", ".githooks"])
        if configured.returncode:
            return note + "; could not activate .githooks in Git config"
        return note + " and set core.hooksPath"
    return note


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path, help="the project's folder (created if it doesn't exist)")
    ap.add_argument("--name", required=True, help="the project's name, as people say it")
    ap.add_argument("--area", action="append", default=[], help='"Name", "Name: what\'s in it" or "Name=slug: ..."')
    ap.add_argument("--no-hook", action="store_true", help="don't install the git pre-commit hook")
    ap.add_argument("--tracked-hook", action="store_true",
                    help="install the hook at .githooks/pre-commit and set git core.hooksPath")
    ap.add_argument("--ci", choices=["github"], help="also write a CI workflow that runs the check")
    args = ap.parse_args()

    target = args.target.expanduser().resolve()
    design, script = target / "docs" / "design", target / "scripts" / "design_docs.py"
    if design.exists() and any(design.iterdir()):
        sys.exit(f"{design} already has files; this only sets up a project that has none "
                 "(to move docs from the old layout, copy the script and run its adopt command)")
    if script.exists():
        sys.exit(f"{script} already exists")

    areas = [parse_area(a) for a in (args.area or DEFAULT_AREAS)]
    slugs = [a["slug"] for a in areas]
    if len(set(slugs)) != len(slugs):
        sys.exit(f"two areas have the same slug: {slugs}")
    hook_plan = None if args.no_hook else plan_hook(target, tracked=args.tracked_hook)

    today = datetime.date.today().isoformat()
    values = {
        "PROJECT": args.name,
        "DATE": today,
        "AREA_ROWS": "\n".join(f"| [{a['name']}]({a['page']}) | {a['scope'] or '…'} |" for a in areas),
        "AREA_LIST": words_list([f"[{a['name']}]({a['page']})" for a in areas]),
        "LAST_AREA": areas[-1]["slug"],
        "AREA_TABLE": "\n".join(f"| {a['scope'] or a['name']} | `{a['slug']}` |" for a in areas),
    }

    design.mkdir(parents=True, exist_ok=True)
    shutil.copytree(KIT / "docs/design/templates", design / "templates")
    for name in ("README.md", "architecture.md", "0001-record-design-decisions.md"):
        (design / name).write_text(fill((KIT / "docs/design" / name).read_text(), values))
    area_template = (KIT / "docs/design/templates/area.md").read_text()
    for i, a in enumerate(areas):
        scope = a["scope"] or "… (what this area covers)"
        page_text = fill(area_template, {"AREA": a["name"], "DATE": today, "SCOPE": scope})
        if i == len(areas) - 1:
            page_text = page_text.replace("- _None yet._", FIRST_RULE, 1)
        (design / a["page"]).write_text(page_text)

    script.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(KIT / "scripts/design_docs.py", script)
    script.chmod(0o755)

    agents_template = fill((KIT / "AGENTS.md").read_text(), values)
    claude_template = fill((KIT / "CLAUDE.md").read_text(), values)
    notes = [
        add_section(target / "AGENTS.md", agents_template),
        add_claude_pointer(target / "CLAUDE.md", claude_template),
    ]
    if hook_plan is not None:
        notes.append(install_hook(target, hook_plan))
    if args.ci == "github":
        workflow = target / ".github" / "workflows" / "design-docs.yml"
        if workflow.exists():
            notes.append(f"{workflow.relative_to(target)} already exists; left it as it is")
        else:
            workflow.parent.mkdir(parents=True, exist_ok=True)
            workflow.write_text(WORKFLOW)
            notes.append(f"wrote {workflow.relative_to(target)}")

    subprocess.run([sys.executable, str(script), "--root", str(target), "sync"], capture_output=True, check=True)
    print(f"Set up the design docs for {args.name} in {target}:")
    print(f"  docs/design/: README.md, architecture.md, 0001, templates/ and {len(areas)} area page(s): "
          + ", ".join(a["page"] for a in areas))
    print("  scripts/design_docs.py")
    for note in notes:
        print(f"  {note}")
    print(flush=True)
    result = subprocess.run([sys.executable, str(script), "--root", str(target), "check"])
    print()
    print("Next: describe the project at the top of docs/design/architecture.md, say what each area covers, and")
    print("commit it all as the project's first design commit.")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
