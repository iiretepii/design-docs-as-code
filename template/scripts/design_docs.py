#!/usr/bin/env python3
"""Keep the design docs in step: decision records, area pages, plans and the index.

    python3 scripts/design_docs.py check        exits 1 and lists what's wrong (the default)
    python3 scripts/design_docs.py check --staged
                                                validates the exact files in the Git index
    python3 scripts/design_docs.py check --untested
                                                also lists the rules that cite no test
    python3 scripts/design_docs.py check --diff main
                                                also prints an alignment summary against the merge base
    python3 scripts/design_docs.py check --history-base main
                                                also checks changes to Accepted decision text
    python3 scripts/design_docs.py sync         rewrites the generated parts from the front matter
    python3 scripts/design_docs.py context [files...] [--diff main] [--json]
                                                prints the Rules today and ADR Y-statements that apply to those files
    python3 scripts/design_docs.py new "The decision, as a sentence" --area <area> [--draft]
                                                claims the next number (or writes a draft) from the template
    python3 scripts/design_docs.py finalize docs/design/draft-title.md
                                                claims a number for a draft record and renames it in place
    python3 scripts/design_docs.py reserve [kind]
                                                claims the next number of a kind (records, or one in NUMBERED)
    python3 scripts/design_docs.py renumber docs/design/NNNN-title.md
                                                moves a record that collided onto the next free number
    python3 scripts/design_docs.py merge-driver BASE OURS THEIRS
                                                git merge driver that auto-resolves conflicts in generated blocks
    python3 scripts/design_docs.py adopt [--dry-run]
                                                moves docs from the old layout (header bullets, a hand-kept index)

The generated parts sit between "<!-- BEGIN GENERATED name ... -->" and "<!-- END GENERATED name -->" lines: the
plans and the index in README.md, each record's header, and any path-scoped .claude/rules/ files. Don't edit them
by hand. After a merge conflict inside one, keep either side and run sync (or wire merge-driver via .gitattributes).

A number is claimed through git, as a ref (<RESERVE_REF_PREFIX>/<kind>/<number>) that must not exist yet, so agents
working in worktrees of one clone can't take the same number. With --remote, or RESERVE_REMOTE below, the claim is
pushed too, for agents working from other clones.

A claim made with --local exists only in this clone. Use the same reservation remote for all writers
that need to coordinate, or finalize an unnumbered draft when that remote is available.

Needs Python 3.9 and Git 2.31 or later. Copied from design-docs-as-code, version KIT_VERSION below.
Keep project settings in docs/design/settings.json so they survive upgrades.
"""
from __future__ import annotations

import argparse
import ast
import datetime
import difflib
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

# ---- Settings a project may change -------------------------------------------------------------------------------
KIT_VERSION = "2.3"         # the kit's version this copy came from; `--version` prints it
TITLE_MAX = 160             # characters in a record's title or summary: its line in the index
MAX_WORDS = 600             # words in a record, not counting its header, the owner's calls or "As built"
STRICT_FROM = "0000-00-00"  # compatibility with older projects that exempted records by date
PAGE_WORDS = 4000           # an area page or the overview past this gets a warning: split the area, not its rules
RESERVE_REMOTE = None       # e.g. "origin": claim numbers there as well, for agents working from other clones
RESERVE_REF_PREFIX = "refs/design-docs"  # change to "refs/notes/design-docs" if a host restricts custom refs
SYNC_CLAUDE_RULES = False   # True: generate .claude/rules/design-<area>.md when an area page declares paths:
NUMBERED = {                # kind: (its files, relative to the project; digits). Two files of a kind can't share one.
    "records": ("docs/design/[0-9][0-9][0-9][0-9]-*.md", 4),
    # "migrations": ("app/sql/[0-9][0-9][0-9]_*.sql", 3),
}
SETTINGS_FILE = Path("docs/design/settings.json")
CITATION = re.compile(r"\bADRs?[-\s]+(\d{4}(?:\s*(?:,\s*and|and|,)\s*\d{4}(?![\d-]))*)\b")  # e.g. ADR NNNN, ADRs NNNN, MMMM; not a date
SKIP_CITATIONS_IN = ("docs/design/",)       # paths whose citations aren't checked
# -------------------------------------------------------------------------------------------------------------------

OWN_STATUSES = ("Proposed", "Accepted", "Rejected")
IN_EFFECT = ("proposed", "accepted")       # allowed in Rules today and code citations: not superseded or rejected
ENDED = ("superseded", "rejected")          # listed last in the index, whatever IN_EFFECT allows
PLAN_STATUSES = ("proposed", "open", "on-hold", "finished")
PLAN_GROUPS = (("open", "Open"), ("proposed", "Proposed, not started"), ("on-hold", "On hold"),
               ("finished", "Finished"))
RECORD_KEYS = ("status", "date", "area", "summary", "rule", "builds-on", "amends", "supersedes", "related",
               "enforced-by")
AREA_KEYS = ("paths",)
PLAN_KEYS = ("status", "date", "summary", "records")
LINK_KEYS = (("builds-on", "Builds on", "Builds on"), ("amends", "Amends", "Would amend"),
             ("supersedes", "Supersedes", "Would supersede"), ("related", "Related", "Related"))
LAST_SECTION = "Superseded and rejected"
NONE_YET = "_None yet._"

BEGIN = "<!-- BEGIN GENERATED {name}: written by `python3 scripts/design_docs.py sync`; don't edit -->"
END = "<!-- END GENERATED {name} -->"
RULES_HEADING = re.compile(r"^## Rules today[ \t]*$", re.M)
PROPOSED_HEADING = re.compile(r"^## Proposed rules[ \t]*$", re.M)
LIST_ITEM = re.compile(r"^(?:[-*+]|\d{1,3}[.)])[ \t]+")  # a Markdown list item: -, *, + or 1. / 1)
RULE_ID = re.compile(r"\bRule ID:\s*`([a-z0-9]+(?:[._-][a-z0-9]+)*)`")
RECORD_LINK = re.compile(r"\[(\d{4})\]\((\d{4}-[^)\s#]+\.md)(?:#[^)]*)?\)")
SMALL_CALL = re.compile(r"\bCall\s*\((\d{4}-\d{2}-\d{2})\)\s*:\s*(\S.+)")
RULE_OPT_OUT = re.compile(r"^none\s*\([^)]*\S[^)]*\)$", re.I)
REVIEW_REASON = re.compile(r"^review\s*\([^)]*\S[^)]*\)$", re.I)
DOC_LINK = re.compile(r"\]\(([^)\s]+)\)")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK_ITEM = re.compile(r"^(\d{4})(?:\s+\((.+)\))?$", re.S)  # "0004", or "0004 (what it changed)"
BARE_ID = re.compile(r"(?<![\w/.\[-])(\d{4})(?![\w\]-])")   # a record number written out in a note (filtered by model)


# ---- Small helpers -------------------------------------------------------------------------------------------------

def read(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def write(p: Path, text: str) -> None:
    p.write_text(text, encoding="utf-8")


def words(text: str) -> int:
    return len(re.findall(r"\w+(?:['’]\w+)*", text))


def first_word(text: str) -> str:
    m = re.search(r"[A-Za-z]+", text)
    return m.group(0) if m else ""


def no_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def find_citations(line: str) -> list[str]:
    out: list[str] = []
    for m in CITATION.finditer(line):
        out.extend(re.findall(r"\d{4}", m.group(1)))
    return out


def _is_review(ref: str) -> bool:
    s = ref.strip()
    return s.lower() == "review" or bool(REVIEW_REASON.match(s))


BLOCK_COMMENT_SUFFIXES = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".css", ".scss", ".less", ".go", ".rs",
                          ".java", ".kt", ".c", ".h", ".cc", ".cpp", ".hpp", ".swift", ".cs", ".php", ".sql"}


def _strip_line_comments(text: str, suffix: str = "") -> str:
    suffix = suffix.lower()
    if suffix in BLOCK_COMMENT_SUFFIXES:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    markers = r"#|//|--" if suffix == ".sql" else r"#|//"
    return re.sub(rf"^[ \t]*(?:{markers}).*$", "", text, flags=re.M)


def _strip_sections(body: str, prefixes: tuple[str, ...]) -> str:
    """Drop specific level-2 sections (up to the next '## ' heading) without discarding later sections."""
    out, skipping = [], False
    for line in body.split("\n"):
        if line.startswith("## "):
            skipping = any(line[3:].startswith(p) for p in prefixes)
        if not skipping:
            out.append(line)
    return "\n".join(out)


def _glob_match(rel: str, pattern: str) -> bool:
    """Match a POSIX relative path against a glob pattern supporting '*', '?' and '**'."""
    rel = rel.lstrip("./")
    pat = pattern.strip().lstrip("./")
    if pat.endswith("/"):
        pat += "**"
    i, n, parts = 0, len(pat), ["^"]
    while i < n:
        if pat[i:i + 3] == "**/":
            parts.append("(?:.*/)?")
            i += 3
        elif pat[i:i + 2] == "**":
            parts.append(".*")
            i += 2
        elif pat[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(pat[i]))
            i += 1
    parts.append("$")
    return bool(re.match("".join(parts), rel))


def git(root: Path, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, input=stdin, env=env)


class ProjectError(ValueError):
    """Invalid project input or a Git operation that could not be completed."""


def settings(root: Path) -> SimpleNamespace:
    values = dict(TITLE_MAX=TITLE_MAX, MAX_WORDS=MAX_WORDS, PAGE_WORDS=PAGE_WORDS, STRICT_FROM=STRICT_FROM,
                  RESERVE_REMOTE=RESERVE_REMOTE, RESERVE_REF_PREFIX=RESERVE_REF_PREFIX, NUMBERED=NUMBERED,
                  SYNC_CLAUDE_RULES=SYNC_CLAUDE_RULES, LEGACY_RECORDS=[])
    path = root / SETTINGS_FILE
    if not path.exists():
        return SimpleNamespace(**values)
    try:
        data = json.loads(read(path))
    except (ValueError, OSError) as e:
        raise ProjectError(f"{SETTINGS_FILE}: {e}") from e
    if not isinstance(data, dict):
        raise ProjectError(f"{SETTINGS_FILE}: expected a JSON object")
    for key, value in data.items():
        if key not in values:
            raise ProjectError(f"{SETTINGS_FILE}: unknown setting {key!r}")
        if key == "RESERVE_REMOTE":
            valid = value is None or (isinstance(value, str) and bool(value) and not value.startswith("-"))
        elif key == "LEGACY_RECORDS":
            valid = isinstance(value, list) and all(isinstance(n, str) and re.fullmatch(r"[0-9]{4}", n) for n in value)
        elif key == "NUMBERED":
            valid = isinstance(value, dict) and all(
                re.fullmatch(r"[a-z0-9][a-z0-9-]*", kind) and kind != "records"
                and isinstance(spec, list) and len(spec) == 2 and isinstance(spec[0], str) and spec[0]
                and type(spec[1]) is int and spec[1] > 0 for kind, spec in value.items())
            if valid:
                value = {**NUMBERED, **value}
        elif key == "RESERVE_REF_PREFIX":
            valid = isinstance(value, str) and value.startswith("refs/") and bool(value.rstrip("/")[5:])
        elif key == "STRICT_FROM":
            valid = isinstance(value, str) and (value == "0000-00-00" or valid_date(value))
        else:
            valid = type(value) is type(values[key]) and (type(value) is not int or value > 0)
        if not valid:
            raise ProjectError(f"{SETTINGS_FILE}: invalid value for {key}")
        values[key] = value
    return SimpleNamespace(**values)


def valid_date(value: str) -> bool:
    if not DATE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


# ---- Front matter: "key: value" lines and lists --------------------------------------------------------------------

def parse_front(text: str) -> tuple[dict | None, str, list[str]]:
    """The front matter as a dict, the text after it, and any lines it couldn't read."""
    if not text.startswith("---\n"):
        return None, text, []
    end = text.find("\n---\n", 3)
    tail = end + 5
    if end < 0:
        if text.endswith("\n---"):
            end, tail = len(text) - 4, len(text)
        else:
            return None, text, ["its front matter has no closing '---' line"]
    data, errors, list_key = {}, [], None
    for line in text[4:end].split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"[ \t]*-[ \t]+(.*)$", line)
        if item and list_key:
            try:
                data[list_key].append(_item(item.group(1), list_key, errors))
            except ValueError as e:
                errors.append(f"can't read {list_key}: {e}")
            continue
        list_key = None
        m = re.match(r"([a-z][a-z-]*):(?:[ \t]+(.*))?$", line)
        if not m:
            errors.append(f"can't read the front matter line {line!r}")
            continue
        key, value = m.group(1), (m.group(2) or "").strip()
        if key in data:
            errors.append(f"duplicate front matter key {key!r}")
            continue
        if not value:
            data[key], list_key = [], key  # a list on the lines below, or nothing
            continue
        try:
            if value.startswith("["):
                if not value.endswith("]"):
                    raise ValueError("a list must close on the same line")
                data[key] = [_item(v, key, errors) for v in _split(value[1:-1])]
            else:
                data[key] = _scalar(value)
        except ValueError as e:
            errors.append(f"can't read {key}: {e}")
    return data, text[tail:], errors


def _item(raw: str, key: str, errors: list[str]) -> str:
    if re.fullmatch(r"\d+", raw.strip()):
        errors.append(f'quote {raw.strip()} in {key} ("{raw.strip()}"): a YAML reader takes it for a number')
    return _scalar(raw)


def _split(s: str) -> list[str]:
    items, cur, quote, escaped = [], "", None, False
    for ch in s:
        if quote:
            cur += ch
            if escaped:
                escaped = False
            elif ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote, cur = ch, cur + ch
        elif ch == ",":
            items.append(cur)
            cur = ""
        else:
            cur += ch
    items.append(cur)
    return [i.strip() for i in items if i.strip()]


def _scalar(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        try:
            return json.loads(v)
        except json.JSONDecodeError as e:
            raise ValueError(f"bad quoted text {v!r}") from e
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def _quote(v: str) -> str:
    plain = (v and v == v.strip() and ": " not in v and " #" not in v and not v.endswith(":")
             and v[0] not in "[]{}#&*!|>'\"%@`,?-")
    return v if plain else json.dumps(v, ensure_ascii=False)


def dump_front(data: dict, keys: tuple) -> str:
    lines = ["---"]
    for k in keys:
        if k not in data or data[k] in (None, "", []):
            continue
        v = data[k]
        if isinstance(v, list):
            items = [json.dumps(str(x), ensure_ascii=False) for x in v]
            one_line = f"{k}: [" + ", ".join(items) + "]"
            lines += [one_line] if len(one_line) <= 100 else [f"{k}:"] + [f"  - {i}" for i in items]
        else:
            lines.append(f"{k}: {_quote(str(v))}")
    return "\n".join(lines + ["---", ""])


def _joined(pairs: list[tuple[str, str]]) -> str:
    """Records, each with its note if it has one: "A, B", or "A: what it changed; B"."""
    if any(note for _, note in pairs):
        return "; ".join(f"{link}: {note}" if note else link for link, note in pairs)
    return ", ".join(link for link, _ in pairs)


def _list(v) -> list[str]:
    if v in (None, ""):
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


# ---- Generated blocks ----------------------------------------------------------------------------------------------

def block_pattern(name: str) -> re.Pattern:
    return re.compile(r"<!-- BEGIN GENERATED " + re.escape(name) + r"\b[^\n]*-->\n.*?<!-- END GENERATED "
                      + re.escape(name) + r" -->", re.S)


def make_block(name: str, content: str) -> str:
    body = content.strip("\n")
    return BEGIN.format(name=name) + "\n" + (body + "\n" if body else "") + END.format(name=name)


def replace_block(text: str, name: str, content: str) -> tuple[str, bool]:
    pat, block = block_pattern(name), make_block(name, content)
    if pat.search(text):
        return pat.sub(lambda _: block, text, count=1), True
    return text, False


def strip_blocks(text: str) -> str:
    return re.sub(r"<!-- BEGIN GENERATED ([a-z-]+)\b[^\n]*-->\n.*?<!-- END GENERATED \1 -->", "", text, flags=re.S)


# ---- The model -----------------------------------------------------------------------------------------------------

def _capital(name: str) -> str:
    """An area's name heads its section of the index, so it starts with a capital: a page titled "Architecture: the
    server" is "The server". A first word with capitals of its own, like "iOS", stays as it is."""
    return name[:1].upper() + name[1:] if name.split(" ", 1)[0].islower() else name


class Area:
    def __init__(self, slug: str, page: str, name: str, paths: list[str] | None = None,
                 front: dict | None = None, front_errors: list[str] | None = None):
        self.slug, self.page, self.name = slug, page, name
        self.paths = paths or []
        self.front = front
        self.front_errors = front_errors or []


class Record:
    def __init__(self, path: Path):
        self.path, self.num = path, path.name[:4]
        self.text = read(path)
        self.front, self.rest, self.front_errors = parse_front(self.text)
        self.front_text = self.text[: len(self.text) - len(self.rest)] if self.front is not None else ""
        f = self.front or {}
        self.status = str(f.get("status", "") or "")
        self.own = first_word(self.status)
        self.date = str(f.get("date", "") or "")
        self.area = str(f.get("area", "") or "")
        self.summary = str(f.get("summary", "") or "")
        self.rule = str(f.get("rule", "") or "")
        self.links: dict[str, list[str]] = {}
        self.notes: dict[tuple[str, str], str] = {}  # (key, record) -> the note on that link
        self.bad_links: list[tuple[str, str]] = []
        for k, _, _ in LINK_KEYS:
            self.links[k] = []
            for item in _list(f.get(k)):
                lm = LINK_ITEM.match(item.strip())
                if not lm:
                    self.bad_links.append((k, item))
                    continue
                self.links[k].append(lm.group(1))
                if lm.group(2):
                    self.notes[(k, lm.group(1))] = lm.group(2).strip()
        self.enforced = _list(f.get("enforced-by"))
        m = re.search(r"^# (\d{4})\. (.+)$", self.rest, re.M)
        self.h1_num, self.title = (m.group(1), m.group(2).strip()) if m else (None, "")

    @property
    def line(self) -> str:
        return self.summary or self.title

    @property
    def y_statement(self) -> str:
        """The first prose paragraph after the title and generated header, before the first '## ' heading."""
        body = no_comments(strip_blocks(self.rest))
        body = re.sub(r"^# \d{4}\. .*$", "", body, count=1, flags=re.M)
        head = re.split(r"^## ", body, maxsplit=1, flags=re.M)[0]
        for para in re.split(r"\n\s*\n", head.strip()):
            clean = " ".join(para.split())
            if clean:
                return clean
        return ""


PLAN_STATUS_WORDS = (("proposed", ("proposed",)), ("open", ("approved", "open")),
                     ("on-hold", ("on hold", "on-hold")), ("finished", ("finished",)))


class Plan:
    def __init__(self, path: Path):
        self.path = path
        self.text = read(path)
        self.front, self.rest, self.front_errors = parse_front(self.text)
        f = self.front or {}
        self.status = str(f.get("status", "") or "")
        self.date = str(f.get("date", "") or "")
        self.summary = str(f.get("summary", "") or "")
        self.records = _list(f.get("records"))
        line = re.search(r"^- \*\*Status:\*\*\s*(.+)$", no_comments(self.rest), re.M)
        said = line.group(1).strip().lower() if line else ""
        self.said_status = next((status for status, starts in PLAN_STATUS_WORDS if said.startswith(starts)), None)
        m = re.search(r"^# (?:Plan: )?(.+)$", self.rest, re.M)
        self.title = m.group(1).strip() if m else path.stem


class Model:
    def __init__(self, root: Path):
        self.root = root
        self.design = root / "docs" / "design"
        self.settings = settings(root)
        self.records: dict[str, Record] = {}
        self.duplicates: dict[str, list[str]] = {}
        for p in sorted(self.design.glob("[0-9][0-9][0-9][0-9]-*.md")):
            if p.name.startswith("0000"):
                continue
            r = Record(p)
            if r.num in self.records:
                self.duplicates.setdefault(r.num, [self.records[r.num].path.name]).append(p.name)
            else:
                self.records[r.num] = r
        self.plans = [Plan(p) for p in sorted(self.design.glob("plan-*.md"))]
        overview = self.design / "architecture.md"
        self.overview = read(overview) if overview.exists() else ""
        self.areas: list[Area] = []
        for page, slug in re.findall(r"\]\((architecture-([a-z0-9-]+)\.md)\)", no_comments(self.overview)):
            if slug in [a.slug for a in self.areas]:
                continue
            p, name, paths, front, front_errors = self.design / page, slug, [], None, []
            if p.exists():
                front, rest, front_errors = parse_front(read(p))
                paths = _list((front or {}).get("paths"))
                h = re.search(r"^# (?:Architecture: )?(.+)$", rest, re.M)
                name = h.group(1).strip() if h else slug
            self.areas.append(Area(slug, page, _capital(name), paths, front, front_errors))
        self.area_by_slug = {a.slug: a for a in self.areas}
        self.amended_by: dict[str, list[str]] = {n: [] for n in self.records}
        self.superseded_by: dict[str, list[str]] = {n: [] for n in self.records}
        for r in self.records.values():
            if r.own != "Accepted":
                continue  # a proposal's links take effect when it's accepted
            for n in r.links["amends"]:
                if n in self.amended_by and n != r.num:
                    self.amended_by[n].append(r.num)
            for n in r.links["supersedes"]:
                if n in self.superseded_by and n != r.num:
                    self.superseded_by[n].append(r.num)

    # Derived status
    def state(self, r: Record) -> str:
        if r.own == "Rejected":
            return "rejected"
        if self.superseded_by.get(r.num):
            return "superseded"
        return r.own.lower()

    def link(self, n: str) -> str:
        return f"[{n}]({self.records[n].path.name})" if n in self.records else n

    def linkify(self, text: str) -> str:
        """Record numbers written out in a note or status, as links (not inside `code`)."""
        parts = text.split("`")
        for i in range(0, len(parts), 2):
            parts[i] = BARE_ID.sub(lambda m: self.link(m.group(1)) if m.group(1) in self.records else m.group(1),
                                   parts[i])
        return "`".join(parts)

    def status_text(self, r: Record, linked: bool, short: bool = False) -> str:
        """The status as a reader sees it. short leaves out the notes, the record's own and its links' (for the
        index's tables)."""
        fmt = self.link if linked else (lambda n: n)

        def items(key: str, sources: list[str]) -> str:
            pairs = [(fmt(n), "" if short else self.records[n].notes.get((key, r.num), "")) for n in sources]
            return _joined(pairs)

        if self.state(r) == "superseded":
            status = "Superseded by " + items("supersedes", self.superseded_by[r.num])
        else:
            status = (r.own if short else r.status) or "(no status)"
            amenders = self.amended_by.get(r.num) if r.own != "Rejected" else []
            if amenders:
                note = "amended by " + items("amends", amenders)
                status = status[:-1] + "; " + note + ")" if status.endswith(")") else f"{status} ({note})"
        return self.linkify(status) if linked else status

    # Generated parts
    def record_header(self, r: Record) -> str:
        lines = [f"- **Status:** {self.status_text(r, True)}", f"- **Date:** {r.date}"]
        if r.area in self.area_by_slug:
            a = self.area_by_slug[r.area]
            lines.append(f"- **Area:** [{a.name}]({a.page})")
        for key, label, proposed_label in LINK_KEYS:
            if r.links[key]:
                name = proposed_label if r.own == "Proposed" else label
                lines.append(f"- **{name}:** " + ", ".join(
                    self.link(n) + (f" ({self.linkify(r.notes[(key, n)])})" if (key, n) in r.notes else "")
                    for n in r.links[key]))
        plans = [p for p in self.plans if r.num in p.records]
        if plans:
            lines.append("- **Plan:** " + ", ".join(f"[{p.title}]({p.path.name})" for p in plans))
        if r.enforced:
            lines.append("- **Enforced by:** " + ", ".join(e if _is_review(e) else f"`{e}`" for e in r.enforced))
        return "\n".join(lines)

    def table(self, rows: list[Record]) -> str:
        if not rows:
            return NONE_YET
        out = ["| # | Decision | Status |", "|---|---|---|"]
        for r in rows:
            line, status = r.line.replace("|", "\\|"), self.status_text(r, False, short=True).replace("|", "\\|")
            out.append(f"| [{r.num}]({r.path.name}) | {line} | {status} |")
        return "\n".join(out)

    def index_block(self) -> str:
        parts = []
        old = [r for r in self.records.values() if self.state(r) in ENDED]
        for a in self.areas:
            rows = [r for r in self.records.values() if r.area == a.slug and self.state(r) not in ENDED]
            parts.append(f"### {a.name}\n\nHow it works: [{a.page}]({a.page}).\n\n{self.table(rows)}\n")
        loose = [r for r in self.records.values() if r.area not in self.area_by_slug and self.state(r) not in ENDED]
        if loose:
            parts.append(f"### No area\n\n{self.table(loose)}\n")
        parts.append(f"### {LAST_SECTION}\n\n{self.table(old)}\n")
        return "\n".join(parts)

    def plans_block(self) -> str:
        parts = []
        for key, label in PLAN_GROUPS:
            items = [p for p in self.plans if p.status == key]
            if key == "on-hold" and not items:
                continue
            lines = [f"- {self.plan_line(p)}" for p in items] or ["- None yet."]
            parts.append(f"{label}:\n\n" + "\n".join(lines) + "\n")
        return "\n".join(parts)

    def plan_line(self, p: Plan) -> str:
        line = f"[{p.title}]({p.path.name})"
        if p.summary:
            return f"{line}: {p.summary}"
        if p.records:
            line += " (records " + _runs([self.link(n) for n in p.records], p.records) + ")"
        return line

    def area_block(self, a: Area) -> str:
        rows = [r for r in self.records.values() if r.area == a.slug and self.state(r) not in ENDED]
        old = [r for r in self.records.values() if r.area == a.slug and self.state(r) in ENDED]
        text = self.table(rows)
        if old:
            text += "\n\nSuperseded or rejected: " + ", ".join(self.link(r.num) for r in old) + "."
        return text

    def claude_rule_file(self, a: Area) -> str:
        front = "---\npaths:\n" + "".join(f"  - {json.dumps(p, ensure_ascii=False)}\n" for p in a.paths) + "---\n\n"
        body = (f"Before changing files here, read `docs/design/{a.page}` (its **Rules today** are the rules that hold "
                f"now) or run `python3 scripts/design_docs.py context <files>`.")
        return front + make_block("claude-rule", body) + "\n"

    def synced(self) -> dict[Path, str]:
        """What sync would write: every file it manages, as it should read."""
        out: dict[Path, str] = {}
        for r in self.records.values():
            if r.front is None or r.h1_num is None:
                continue
            rest, found = replace_block(r.rest, "header", self.record_header(r))
            if not found:
                m = re.search(r"^# \d{4}\. .*$", rest, re.M)
                block = make_block("header", self.record_header(r))
                rest = rest[: m.end()] + "\n\n" + block + "\n\n" + rest[m.end():].lstrip("\n")
            out[r.path] = r.front_text + rest
        readme = self.design / "README.md"
        if readme.exists():
            text = read(readme)
            text, _ = replace_block(text, "plans", self.plans_block())
            text, _ = replace_block(text, "index", self.index_block())
            out[readme] = text
        for a in self.areas:
            p = self.design / a.page
            if p.exists():
                text = read(p)
                new, found = replace_block(text, "records", self.area_block(a))
                if found:
                    out[p] = new  # keep legacy generated records block in sync, don't inject new ones
            if self.settings.SYNC_CLAUDE_RULES and a.paths:
                out[self.root / ".claude" / "rules" / f"design-{a.slug}.md"] = self.claude_rule_file(a)
        return out

    def managed_pointers(self) -> set[Path]:
        return {p for p in (self.root / ".claude" / "rules").glob("design-*.md")
                if p.is_file() and block_pattern("claude-rule").search(read(p))}


def _runs(links: list[str], nums: list[str]) -> str:
    """0101, 0102, 0103 → 0101–0103, keeping each end a link."""
    out, i = [], 0
    while i < len(nums):
        j = i
        while (j + 1 < len(nums) and nums[j].isdigit() and nums[j + 1].isdigit()
               and int(nums[j + 1]) == int(nums[j]) + 1):
            j += 1
        if j - i >= 2:
            out.append(f"{links[i]}–{links[j]}")
        else:
            out.extend(links[i: j + 1])
        i = j + 1
    return ", ".join(out)


# ---- check ---------------------------------------------------------------------------------------------------------

def _resolve(root: Path, ref: str, strict: bool = False, allow_review: bool = True) -> str | None:
    """None when a test, check or hook named by enforced-by or a rule exists; otherwise what's missing."""
    s = ref.strip()
    if allow_review:
        if REVIEW_REASON.match(s):
            return None
        if s.lower() == "review":
            return 'give a reason in brackets, like "review (visual layout)"' if strict else None
    path, *names = s.split("::")
    p = (root / path).resolve()
    if not path or Path(path).is_absolute() or not p.is_relative_to(root.resolve()):
        return "use a file path inside the project"
    if any(not name.strip() for name in names):
        return "write a name after each '::'"
    if not p.is_file():
        return f"{path} doesn't exist"
    if not names:
        return None
    if p.suffix == ".py":
        try:
            scope = ast.parse(p.read_bytes(), filename=path)
        except (SyntaxError, ValueError):
            return f"{path} is not valid Python"
        # A single name can refer to a unittest method; qualified names must be nested as written.
        classes_and_functions = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        for name in names:
            definition = next((node for node in ast.walk(scope)
                               if isinstance(node, classes_and_functions) and node.name == name), None)
            if definition is None:
                return f"{path} has no {name} definition"
            marker = _skip_marker(definition)
            if marker:
                return f"{path}: {name} is marked {marker}, so it doesn't run as a check"
            scope = definition
        return None
    text = _strip_line_comments(p.read_text(encoding="utf-8", errors="ignore"), p.suffix)
    for name in names:
        if not re.search(r"\b" + re.escape(name) + r"\b", text):
            return f"{path} has no {name}"
    return None


CODE_EXTENSIONS = {"py", "pyi", "js", "mjs", "cjs", "ts", "tsx", "jsx", "css", "scss", "html", "sql", "sh", "json",
                   "yml", "yaml", "toml", "ini", "cfg", "conf", "md", "txt", "go", "rs", "java", "kt", "rb", "php",
                   "c", "h", "cc", "cpp", "hpp", "swift", "cs", "lock"}
PATH_TOKEN = re.compile(r"[\w.@+-]+(?:/[\w.@+-]+)*/?")


def _component_paths(text: str) -> list[str]:
    """The backticked file paths in the Code column of an area page's '## Components' table."""
    m = re.search(r"^## Components[ \t]*$", text, re.M)
    if not m:
        return []
    rest = no_comments(text[m.end():])
    nxt = re.search(r"^## ", rest, re.M)
    out, col = [], None
    for line in (rest[: nxt.start()] if nxt else rest).split("\n"):
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if col is None:  # the header row says which column holds the code
            col = next((i for i, c in enumerate(cells) if c.lower() == "code"), 1)
            continue
        if col >= len(cells) or all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            continue
        for tok in (t.strip() for t in re.findall(r"`([^`]+)`", cells[col])):
            ext = tok.rsplit(".", 1)[-1].lower() if "." in tok.rsplit("/", 1)[-1] else ""
            if PATH_TOKEN.fullmatch(tok) and ("/" in tok or ext in CODE_EXTENSIONS):
                out.append(tok)
    return out


def _path_endings(paths: list[str]) -> set[str]:
    """Every ending of every listed file and folder, so 'billing.py' and 'app/billing.py' both match app/billing.py."""
    folders = {p.rsplit("/", i)[0] for p in paths for i in range(1, p.count("/") + 1)}
    out: set[str] = set()
    for p in set(paths) | folders:  # a submodule is listed like a file
        parts = p.split("/")
        out.update("/".join(parts[i:]) for i in range(len(parts)))
    return out


def _skip_marker(node: ast.AST) -> str | None:
    """'@pytest.mark.skip' and the like when a test is always skipped or expected to fail; skipif doesn't count."""
    for dec in getattr(node, "decorator_list", []):
        target, parts = (dec.func if isinstance(dec, ast.Call) else dec), []
        while isinstance(target, ast.Attribute):
            parts.append(target.attr)
            target = target.value
        if isinstance(target, ast.Name):
            parts.append(target.id)
        dotted = ".".join(reversed(parts))
        if dotted.endswith(("mark.skip", "mark.xfail")) or dotted in (
                "skip", "unittest.skip", "expectedFailure", "unittest.expectedFailure"):
            return "@" + dotted
    return None


def _rules(text: str, heading: re.Pattern = RULES_HEADING) -> list[str] | None:
    text = no_comments(text)
    m = heading.search(text)
    if not m:
        return None
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    section = rest[: nxt.start()] if nxt else rest
    bullets: list[str] = []
    for line in section.split("\n"):
        item = LIST_ITEM.match(line)
        if item:  # any list marker counts, so a rule can't slip past the check as "* " or "1. "
            bullets.append("- " + line[item.end():])
        elif bullets and line.startswith((" ", "\t")) and line.strip():
            bullets[-1] += " " + line.strip()
    return bullets


def _real_rules(rules: list[str] | None) -> list[str]:
    """The rules of a page, without its "_None yet._" placeholder."""
    return [b for b in rules or [] if b[2:].strip() != NONE_YET]


def rule_tests(rule: str) -> tuple[bool, list[str]]:
    marker = re.search(r"\bTests?:(.*)", rule)
    return (True, re.findall(r"`([^`]+)`", marker.group(1))) if marker else (False, [])


def untested(root: Path, model: Model | None = None) -> list[tuple[str, str]]:
    """Each rule in Rules today that names no test: (its page, the rule's first 100 characters)."""
    m, out = model or Model(Path(root)), []
    for a in m.areas:
        p = m.design / a.page
        rules = _rules(read(p)) if p.exists() else None
        for b in _real_rules(rules):
            if not rule_tests(b)[1]:
                out.append((a.page, b[2:102]))
    return out


def tracked_files(root: Path) -> list[Path] | None:
    """Tracked and untracked non-ignored files in the git repo (None outside a git repo)."""
    res = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if res.returncode:
        return None
    seen, out = set(), []
    for f in res.stdout.split("\0"):
        if f and f not in seen:
            seen.add(f)
            out.append(root / f)
    return out


@contextmanager
def staged_snapshot(root: Path):
    """Materialize raw index blobs, without working-tree files or Git checkout filters."""
    index = subprocess.run(["git", "-C", str(root), "ls-files", "--stage", "-z"], capture_output=True)
    if index.returncode:
        raise ProjectError("cannot read the Git index for --staged: " + os.fsdecode(index.stderr).strip())
    with tempfile.TemporaryDirectory(prefix="design-docs-index-") as temp:
        snapshot = Path(temp)
        paths, links = [], []
        with subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as blobs:
            try:
                for entry in filter(None, index.stdout.split(b"\0")):
                    info, name = entry.split(b"\t", 1)
                    mode, oid, stage = info.split()
                    if stage != b"0":
                        raise ProjectError("--staged cannot check an unmerged file: " + os.fsdecode(name))
                    if mode == b"160000":  # a submodule: an empty folder, so paths that name it still resolve
                        (snapshot / os.fsdecode(name)).mkdir(parents=True, exist_ok=True)
                        paths.append(snapshot / os.fsdecode(name))
                        continue
                    if mode not in (b"100644", b"100755", b"120000"):
                        continue
                    target = snapshot / os.fsdecode(name)
                    blobs.stdin.write(oid + b"\n")
                    blobs.stdin.flush()
                    header = blobs.stdout.readline().split()
                    if len(header) != 3 or header[1] != b"blob":
                        raise ProjectError("cannot read staged file " + os.fsdecode(name))
                    size = int(header[2])
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if mode == b"120000":
                        links.append((target, os.fsdecode(blobs.stdout.read(size))))
                    else:
                        with target.open("wb") as out:
                            while size:
                                data = blobs.stdout.read(min(size, 1024 * 1024))
                                if not data:
                                    raise ProjectError("incomplete staged file " + os.fsdecode(name))
                                out.write(data)
                                size -= len(data)
                        paths.append(target)
                    if blobs.stdout.read(1) != b"\n":
                        raise ProjectError("invalid staged file response for " + os.fsdecode(name))
            finally:
                blobs.stdin.close()
                blobs.stdout.close()
        if blobs.returncode:
            raise ProjectError("Git could not read the staged files")
        for target, dest in links:
            if not Path(dest).is_absolute() and (target.parent / dest).resolve().is_relative_to(snapshot.resolve()):
                target.symlink_to(dest)
                paths.append(target)
        yield snapshot, paths


def _supersedes_cycles(m: Model) -> list[list[str]]:
    """All cycles in the supersedes graph, each returned as [a, b, ..., a]."""
    state: dict[str, int] = {}  # 0/absent=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_sets: set[frozenset[str]] = set()

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for v in m.records[u].links["supersedes"]:
            if v not in m.records or v == u:
                continue
            if state.get(v) == 1:
                idx = stack.index(v)
                cyc = stack[idx:] + [v]
                key = frozenset(cyc[:-1])
                if key not in seen_sets:
                    seen_sets.add(key)
                    cycles.append(cyc)
            elif state.get(v, 0) == 0:
                dfs(v)
        stack.pop()
        state[u] = 2

    for n in m.records:
        if state.get(n, 0) == 0:
            dfs(n)
    return cycles


def check(root: Path, allow_drafts: bool = False, *, files: list[Path] | None = None,
          model: Model | None = None) -> tuple[list[str], list[str]]:
    """The problems (errors fail the check) and warnings, for the project at root."""
    root = Path(root)
    m = model or Model(root)
    cfg = m.settings
    d, E, W = m.design, [], []
    for name in ("README.md", "architecture.md"):
        if not (d / name).exists():
            return [f"docs/design/{name} is missing"], []
    today = datetime.date.today().isoformat()

    # Areas: linked from the overview, linking back, optional paths front matter, each with its rules.
    if not m.areas:
        E.append("architecture.md links no area pages (architecture-<area>.md)")
    linked = {a.page for a in m.areas}
    for p in sorted(d.glob("architecture-*.md")):
        if p.name not in linked:
            E.append(f"{p.name} isn't linked from architecture.md")
    cited_in_rules: set[tuple[str, str]] = set()
    rule_ids: dict[str, str] = {}
    listing = files if files is not None else tracked_files(root)
    known = _path_endings([f.relative_to(root).as_posix() for f in listing]) if listing is not None else None
    for a in m.areas:
        p = d / a.page
        if not p.exists():
            E.append(f"architecture.md links {a.page}, which doesn't exist")
            continue
        E += [f"{a.page}: {e}" for e in a.front_errors]
        for key in (a.front or {}):
            if key not in AREA_KEYS:
                E.append(f"{a.page}: unknown front matter key {key!r} (known: {', '.join(AREA_KEYS)})")
        text = read(p)
        if "](architecture.md)" not in text:
            E.append(f"{a.page} doesn't link back to architecture.md")
        bullets = _rules(text)
        if bullets is None:
            E.append(f"{a.page} has no '## Rules today' section")
        for active, rules in ((True, bullets), (False, _rules(text, PROPOSED_HEADING))):
            for b in _real_rules(rules):
                short = b[2:62] + ("…" if len(b) > 62 else "")
                cited = RECORD_LINK.findall(b)
                call = SMALL_CALL.search(b)
                if not cited and not call:
                    E.append(f"{a.page}: a rule cites no record (or Call (YYYY-MM-DD): reason): {short}")
                if call and not valid_date(call.group(1)):
                    E.append(f"{a.page}: invalid Call date {call.group(1)!r}: {short}")
                rule_id = RULE_ID.search(b)
                if "Rule ID:" in b and not rule_id:
                    E.append(f"{a.page}: write a backticked rule ID, such as 'billing.retry-limit': {short}")
                if active and rule_id:
                    rid = rule_id.group(1)
                    if rid in rule_ids:
                        E.append(f"{a.page}: duplicate active rule ID {rid!r} (already used in {rule_ids[rid]})")
                    rule_ids[rid] = a.page
                for n, fname in cited:
                    r = m.records.get(n)
                    if fname[:4] != n:
                        E.append(f"{a.page}: link [{n}]({fname}) doesn't match the file's number {fname[:4]}: {short}")
                    if r is None:
                        E.append(f"{a.page}: a rule cites {n}, which doesn't exist: {short}")
                        continue
                    state = m.state(r)
                    if state not in IN_EFFECT:
                        E.append(f"{a.page}: a rule cites {n}, which is {m.status_text(r, False, True)}: "
                                 f"cite the record in effect: {short}")
                    elif active and state == "proposed":
                        E.append(f"{a.page}: a current rule cites Proposed record {n}; move it to '## Proposed rules'")
                    elif active:
                        cited_in_rules.add((a.slug, n))
                has_tests, refs = rule_tests(b)
                if has_tests and not refs:
                    E.append(f"{a.page}: write a backticked test or check reference after 'Test:': {short}")
                for ref in refs:
                    missing = _resolve(root, ref, strict=False, allow_review=False)
                    if missing:
                        E.append(f"{a.page}: a rule's test is missing ({missing}): {short}")
        if known is not None:
            for token in _component_paths(text):
                if token.lstrip("./").rstrip("/") not in known:
                    E.append(f"{a.page}: Components names `{token}`, which matches no file in the project")
        page_wc = words(no_comments(strip_blocks(text)))
        if page_wc > cfg.PAGE_WORDS:
            W.append(f"{a.page} is {page_wc} words: consider splitting the area")
    overview_wc = words(no_comments(strip_blocks(m.overview)))
    if overview_wc > cfg.PAGE_WORDS:
        W.append(f"architecture.md is {overview_wc} words: the overview should stay short")

    # Unfinalized drafts.
    if not allow_drafts:
        for p in sorted(d.glob("draft-*.md")):
            E.append(f"{p.name} is an unfinalized draft: run "
                     f"`python3 scripts/design_docs.py finalize {p.relative_to(root)}` before committing")

    # Numbers: two files of a kind never share one.
    for p in sorted(d.glob("*.md")):
        prefix = re.match(r"^([0-9]+)-", p.name)
        if prefix and len(prefix.group(1)) != 4:
            E.append(f"{p.name}: record numbers are four digits")
    for kind, (pattern, width) in cfg.NUMBERED.items():
        seen: dict[str, list[str]] = {}
        for p in sorted(root.glob(pattern)):
            n = p.name[:width]
            if n.isdigit() and int(n):
                seen.setdefault(n, []).append(p.name)
        for n, names in sorted(seen.items()):
            if len(names) > 1:
                E.append(f"{len(names)} {kind} share the number {n}: {', '.join(names)}. Keep one and move the "
                         f"others: `python3 scripts/design_docs.py renumber <file>`" if kind == "records" else
                         f"{len(names)} {kind} share the number {n}: {', '.join(names)}")

    # Supersedes cycles (2-cycles and longer).
    for cyc in _supersedes_cycles(m):
        if len(cyc) == 3:
            E.append(f"{m.records[cyc[0]].path.name} and {m.records[cyc[1]].path.name} supersede each other")
        else:
            E.append("supersedes cycle: " + " → ".join(cyc))
    for n, successors in m.superseded_by.items():
        if len(successors) > 1:
            pending, visited, latest = successors[:], set(), set()
            while pending:
                successor = pending.pop()
                if successor in visited:
                    continue
                visited.add(successor)
                if m.superseded_by[successor]:
                    pending.extend(m.superseded_by[successor])
                else:
                    latest.add(successor)
            if len(latest) > 1:
                E.append(f"{n} has competing Accepted successors ({', '.join(sorted(latest))}); reconcile them "
                         "in an Accepted record that supersedes both")

    # Records.
    for n, r in m.records.items():
        where = r.path.name
        if r.front is None:
            E.append(f"{where} has no front matter (`python3 scripts/design_docs.py adopt` moves an old record)")
            continue
        E += [f"{where}: {e}" for e in r.front_errors]
        for key in r.front:
            if key not in RECORD_KEYS:
                E.append(f"{where}: unknown front matter key {key!r} (known: {', '.join(RECORD_KEYS)})")
        if r.h1_num != n:
            E.append(f"{where} doesn't have a '# {n}. ' title line")
        if r.own not in OWN_STATUSES:
            if r.own == "Superseded":
                E.append(f"{where}: 'Superseded' is worked out from the record that supersedes it. Set this one's "
                         "status back to Accepted, and list it under supersedes in the new record")
            else:
                E.append(f"{where}: status {r.status!r} must start with {', '.join(OWN_STATUSES)}")
        if ": " in r.status:
            E.append(f"{where}: put the status's note in brackets, without a colon: {r.status!r}")
        if not valid_date(r.date):
            E.append(f"{where}: date {r.date!r} isn't a valid YYYY-MM-DD date")
        if r.area not in m.area_by_slug:
            E.append(f"{where}: area {r.area!r} isn't one of {', '.join(a.slug for a in m.areas)}")
        if r.rule and not RULE_OPT_OUT.match(r.rule.strip()):
            E.append(f'{where}: rule {r.rule!r} must be "none (<reason>)"')
        for key, item in r.bad_links:
            E.append(f"{where}: {key} lists {item!r}: write a record number, with any note in brackets, like "
                     '"0004 (the retry limit)"')
        both = sorted(set(r.links["amends"]) & set(r.links["supersedes"]))
        if both:
            E.append(f"{where}: {', '.join(both)} listed under both amends and supersedes")
        for key, _, _ in LINK_KEYS:
            for t in r.links[key]:
                if t == n:
                    E.append(f"{where}: {key} lists the record itself")
                elif t not in m.records and t not in m.duplicates:
                    E.append(f"{where}: {key} lists {t}, which doesn't exist")
                elif key in ("amends", "supersedes") and t in m.records and m.records[t].own == "Rejected":
                    E.append(f"{where}: {key} lists {t}, which was rejected")
        strict = r.date >= cfg.STRICT_FROM and n not in cfg.LEGACY_RECORDS
        if r.summary and len(r.summary) > cfg.TITLE_MAX:
            E.append(f"{where}: its summary is {len(r.summary)} characters (at most {cfg.TITLE_MAX})")
        if strict and len(r.title) > cfg.TITLE_MAX:
            E.append(f"{where}: its title is {len(r.title)} characters (at most {cfg.TITLE_MAX})")
        if strict and r.own in ("Proposed", "Accepted"):
            body = no_comments(strip_blocks(r.rest))
            kept = _strip_sections(body, ("The owner's calls", "As built"))
            count = words(kept)
            if count > cfg.MAX_WORDS:
                E.append(f"{where} is {count} words (at most {cfg.MAX_WORDS}): state the decision, and move the research "
                         "to the plan or a linked notes file")
        if strict and r.own == "Accepted" and not r.enforced:
            E.append(f"{where}: name what enforces it in enforced-by: a test, a check, a hook, or "
                     '"review (<reason>)"')
        for ref in r.enforced:
            missing = _resolve(root, ref, strict=strict, allow_review=True)
            if missing:
                E.append(f"{where}: enforced-by names {ref!r}, but {missing}")
        if strict and m.state(r) == "accepted" and (r.area, n) not in cited_in_rules and not r.rule:
            E.append(f"{where}: accepted record isn't cited in its own area's Rules today "
                     '(add a rule there, or set rule: "none (<reason>)")')
        if r.date > today:
            W.append(f"{where} is dated {r.date}, after today")

    # Plans.
    for p in m.plans:
        if p.front is None:
            E.append(f"{p.path.name} has no front matter (status, date, records)")
            continue
        E += [f"{p.path.name}: {e}" for e in p.front_errors]
        for key in p.front:
            if key not in PLAN_KEYS:
                E.append(f"{p.path.name}: unknown front matter key {key!r} (known: {', '.join(PLAN_KEYS)})")
        if p.status not in PLAN_STATUSES:
            E.append(f"{p.path.name}: status {p.status!r} isn't one of {', '.join(PLAN_STATUSES)}")
        if not valid_date(p.date):
            E.append(f"{p.path.name}: date {p.date!r} isn't a valid YYYY-MM-DD date")
        for t in p.records:
            if t not in m.records:
                E.append(f"{p.path.name}: records lists {t}, which doesn't exist")
            elif p.status == "finished" and m.records[t].own == "Proposed":
                E.append(f"{p.path.name}: finished plan still lists Proposed record {t}")
        if p.said_status and p.status in PLAN_STATUSES and p.said_status != p.status:
            E.append(f"{p.path.name}: front matter says status {p.status!r}, but its '- **Status:**' line says "
                     f"{p.said_status!r}: make them agree")
        if p.status == "open" and p.records and all(t in m.records and m.records[t].own != "Proposed"
                                                    for t in p.records):
            W.append(f"{p.path.name} is open but has no Proposed records left: mark it finished?")

    # The generated parts are current.
    readme = read(d / "README.md")
    for name in ("plans", "index"):
        if not block_pattern(name).search(readme):
            E.append(f"README.md has no generated {name} block: add the lines "
                     f"'{BEGIN.format(name=name)}' and '{END.format(name=name)}' where it goes, then run sync")
    synced = m.synced()
    managed = m.managed_pointers()
    for path, text in synced.items():
        if path.parent != d and path.exists() and path not in managed:
            E.append(f"{path.relative_to(root)} is hand-written; move it before generating a pointer there")
            continue
        if not path.exists() or read(path) != text:
            E.append(f"{path.relative_to(root)} is out of date: run `python3 scripts/design_docs.py sync`")
    for path in sorted(managed - synced.keys()):
        E.append(f"{path.relative_to(root)} is an obsolete generated pointer: run `python3 scripts/design_docs.py sync`")

    # Links between the docs resolve.
    for p in sorted(d.glob("*.md")):
        for target in DOC_LINK.findall(no_comments(read(p))):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                continue
            path = target.split("#", 1)[0]
            if path and not (p.parent / path).exists():
                E.append(f"{p.name} links {target}, which doesn't exist")

    # Code cites records that exist; citing a superseded or proposed one is worth a look.
    if files is None:
        files = tracked_files(root)
    if files is not None:
        cites: dict[str, list[str]] = {}
        for f in files:
            rel = f.relative_to(root).as_posix()
            if (rel.startswith(SKIP_CITATIONS_IN) or not f.resolve().is_relative_to(root.resolve())
                    or not f.is_file() or f.stat().st_size > 2_000_000):
                continue
            data = f.read_bytes()
            if b"\0" in data[:4096]:
                continue
            for i, line in enumerate(data.decode("utf-8", "ignore").split("\n"), 1):
                for c in find_citations(line):
                    cites.setdefault(c, []).append(f"{rel}:{i}")
        for c, places in sorted(cites.items()):
            more = f" and {len(places) - 3} more" if len(places) > 3 else ""
            if c not in m.records and c not in m.duplicates:
                E.append(f"ADR {c} is cited but doesn't exist: {', '.join(places[:3])}{more}")
            elif c in m.records and m.state(m.records[c]) not in IN_EFFECT:
                W.append(f"ADR {c} ({m.status_text(m.records[c], False, True)}) is cited in "
                         f"{', '.join(places[:3])}{more}")
    return E, W


# ---- Claiming numbers ----------------------------------------------------------------------------------------------

def git_output(root: Path, *args: str, stdin: str | None = None) -> str:
    result = git(root, *args, stdin=stdin)
    if result.returncode:
        raise ProjectError(f"git {args[0]} failed: {result.stderr.strip() or 'unknown error'}")
    return result.stdout


def _remote_refs(root: Path, remote: str, pattern: str) -> dict[str, str]:
    return {ref: oid for oid, ref in (line.split("\t", 1) for line in
                                     git_output(root, "ls-remote", "--", remote, pattern).splitlines())}


def _matches_numbered_path(path: str, pattern: str) -> bool:
    # Path.glob uses '*' per path segment. Translate bracket sets too, for NUMBERED's digit patterns.
    parts, globs = path.split("/"), pattern.split("/")
    if "**" in globs:
        pos = globs.index("**")
        return any(_matches_numbered_path("/".join(parts[:pos] + parts[end:]), "/".join(globs[:pos] + globs[pos + 1:]))
                   for end in range(pos, len(parts) + 1))
    return len(parts) == len(globs) and all(fnmatch.fnmatchcase(p, g) for p, g in zip(parts, globs))


def _remote_numbered_files(root: Path, remote: str, pattern: str) -> list[str]:
    oid = _remote_refs(root, remote, "HEAD").get("HEAD")
    if not oid:
        return []
    if git(root, "cat-file", "-e", f"{oid}^{{tree}}").returncode:
        git_output(root, "fetch", "--no-tags", "--no-write-fetch-head", "--", remote, oid)
    return [Path(path).name for path in git_output(root, "ls-tree", "-r", "--name-only", "-z", oid).split("\0")
            if path and _matches_numbered_path(path, pattern)]


def _branch_numbered_files(root: Path, pattern: str) -> list[str]:
    """Numbered files on every local and remote-tracking branch, so a number used on another branch isn't claimed."""
    literal = []
    for part in pattern.split("/")[:-1]:
        if any(ch in part for ch in "*?["):
            break
        literal.append(part)
    folder = "/".join(literal)
    oids = dict.fromkeys(git(root, "for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes").stdout.split())
    if not oids:
        return []
    # One call finds each branch's copy of the folder; branches that share a copy are read once.
    found = git(root, "cat-file", "--batch-check",
                stdin="".join(f"{oid}:{folder}\n" if folder else f"{oid}^{{tree}}\n" for oid in oids)).stdout
    trees = dict.fromkeys(line.split()[0] for line in found.splitlines() if line.split()[1:2] == ["tree"])
    names: list[str] = []
    for tree in trees:
        res = git(root, "ls-tree", "-r", "--name-only", "-z", tree)
        names += [Path(f).name for f in res.stdout.split("\0")
                  if f and _matches_numbered_path(f"{folder}/{f}" if folder else f, pattern)]
    return names


def reserve(root: Path, kind: str = "records", remote: str | None = None) -> str:
    """Claim the next free number of a kind, atomically, and return it."""
    cfg = settings(root)
    if kind not in cfg.NUMBERED:
        raise ProjectError(f"no kind {kind!r}: add it to NUMBERED in {SETTINGS_FILE}")
    pattern, width = cfg.NUMBERED[kind]
    if git(root, "rev-parse", "--git-dir").returncode:
        sys.exit("claiming a number needs git: run it inside the project's repository")
    prefix = f"{cfg.RESERVE_REF_PREFIX.rstrip('/')}/{kind}/"
    git_output(root, "check-ref-format", prefix + "1")
    filenames = [p.name for p in root.glob(pattern)] + _branch_numbered_files(root, pattern)
    refs = git_output(root, "for-each-ref", "--format=%(refname)", prefix).splitlines()
    if remote:
        refs.extend(_remote_refs(root, remote, prefix + "*"))
        filenames.extend(_remote_numbered_files(root, remote, pattern))
    taken = {int(name[:width]) for name in filenames if name[:width].isdigit()}
    taken |= {int(r[len(prefix):]) for r in refs if r[len(prefix):].isdigit()}
    tree = git_output(root, "mktree", stdin="").strip()
    n = max(taken, default=0) + 1
    for _ in range(200):
        if n >= 10 ** width:
            raise ProjectError(f"{kind}: no {width}-digit numbers remain (next would be {n})")
        num, ref = str(n).zfill(width), f"{prefix}{str(n).zfill(width)}"
        # A commit of its own, so that two claims never point at the same object.
        commit = git_output(root, "-c", "user.name=design-docs", "-c", "user.email=design-docs@localhost",
                            "commit-tree", tree, "-m", f"claims {kind} {num} ({uuid.uuid4()})").strip()
        if git(root, "update-ref", ref, commit, "").returncode == 0:  # "" = the ref must not exist yet
            if not remote:
                return num
            pushed = git(root, "push", "--porcelain", f"--force-with-lease={ref}:", "--", remote, f"{commit}:{ref}")
            if pushed.returncode == 0 and any(line.startswith("*\t") for line in pushed.stdout.splitlines()):
                return num
            winner = _remote_refs(root, remote, ref).get(ref)
            if winner == commit:  # The server accepted our claim even if the connection failed afterward.
                return num
            git(root, "update-ref", "-d", ref, commit)
            if not winner:
                raise ProjectError(f"couldn't claim {kind} {num} on {remote}: {pushed.stderr.strip() or pushed.stdout.strip()}")
        n += 1
    sys.exit(f"couldn't claim a {kind} number")


# ---- Commands ------------------------------------------------------------------------------------------------------

def sync(root: Path) -> list[str]:
    model = Model(root)
    synced, managed = model.synced(), model.managed_pointers()
    changed = []
    for path in synced:
        if path.parent != model.design and path.exists() and path not in managed:
            raise ProjectError(f"{path.relative_to(root)} is hand-written; move it before generating a pointer there")
    for path, text in synced.items():
        if not path.exists() or read(path) != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            write(path, text)
            changed.append(str(path.relative_to(root)))
    for path in sorted(managed - synced.keys()):
        path.unlink()
        changed.append(str(path.relative_to(root)))
    return changed


def new(root: Path, title: str, area: str, remote: str | None, draft: bool = False) -> Path:
    m = Model(root)
    if area not in m.area_by_slug:
        sys.exit(f"no area {area!r}; the areas are: {', '.join(m.area_by_slug) or 'none'}")
    template = m.design / "templates" / "decision.md"
    if not template.exists():
        sys.exit(f"{template.relative_to(root)} is missing")
    if not title.strip() or any(ch in title for ch in "\n\r"):
        raise ProjectError("write the decision as a non-empty single-line title")
    if len(title) > m.settings.TITLE_MAX:
        print(f"note: the title is {len(title)} characters; the check wants {m.settings.TITLE_MAX} at most")
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].rstrip("-") or "decision"
    if draft:
        path = m.design / f"draft-{slug}.md"
        if path.exists():
            sys.exit(f"{path.relative_to(root)} already exists")
        text = read(template).replace("# NNNN. The decision, stated as a sentence", f"# DRAFT. {title}", 1)
        text = re.sub(r"^date: .*$", f"date: {datetime.date.today().isoformat()}", text, count=1, flags=re.M)
        text = re.sub(r"^area: .*$", f"area: {area}", text, count=1, flags=re.M)
        write(path, text)
        return path
    num = reserve(root, "records", remote)
    path = m.design / f"{num}-{slug}.md"
    text = read(template).replace("# NNNN. The decision, stated as a sentence", f"# {num}. {title}", 1)
    text = re.sub(r"^date: .*$", f"date: {datetime.date.today().isoformat()}", text, count=1, flags=re.M)
    text = re.sub(r"^area: .*$", f"area: {area}", text, count=1, flags=re.M)
    write(path, text)
    sync(root)
    return path


def finalize(root: Path, file: str, remote: str | None) -> Path:
    p = Path(file)
    p = (p if p.is_absolute() else Path.cwd() / p).resolve()
    if not re.match(r"^draft-.+\.md$", p.name) or not p.is_file():
        sys.exit(f"{file} isn't a draft record (docs/design/draft-title.md)")
    num = reserve(root, "records", remote)
    target = p.with_name(f"{num}-{p.name[len('draft-'):]}")
    text = re.sub(r"^# DRAFT\. ", f"# {num}. ", read(p), count=1, flags=re.M)
    write(target, text)
    p.unlink()
    design = root / "docs" / "design"
    for f in sorted(design.glob("*.md")):
        cur = read(f)
        if p.name in cur:
            updated = cur.replace(f"[DRAFT]({p.name}", f"[{num}]({target.name}").replace(p.name, target.name)
            write(f, updated)
    sync(root)
    return target


def renumber(root: Path, file: str, remote: str | None) -> None:
    p = Path(file)
    p = (p if p.is_absolute() else Path.cwd() / p).resolve()
    if not re.match(r"^\d{4}-.+\.md$", p.name) or not p.is_file():
        sys.exit(f"{file} isn't a record (docs/design/NNNN-title.md)")
    old = p.name[:4]
    num = reserve(root, "records", remote)
    target = p.with_name(f"{num}-{p.name[5:]}")
    write(target, re.sub(rf"^# {old}\. ", f"# {num}. ", read(p), count=1, flags=re.M))
    p.unlink()
    design = root / "docs" / "design"
    relinked = []
    for f in sorted(design.glob("*.md")):
        text = read(f)
        if p.name in text:
            updated = text.replace(f"[{old}]({p.name}", f"[{num}]({target.name}").replace(p.name, target.name)
            write(f, updated)
            relinked.append(f.name)
    sync(root)
    mentions = []
    files = set(tracked_files(root) or []) | set(design.glob("*.md"))
    for f in sorted(files):
        if f == target or not f.is_file() or f.stat().st_size > 2_000_000:
            continue
        raw = f.read_text(encoding="utf-8", errors="ignore")
        if f.parent == design:
            raw = strip_blocks(raw)
        for i, line in enumerate(raw.split("\n"), 1):
            unlinked = re.sub(r"\[\d{4}\]\(\d{4}-[^)]*\)", "", line)  # a link names its file, so it's never ambiguous
            if re.search(rf"(?<![\w-]){old}(?![\w-])", unlinked):
                mentions.append(f"{f.relative_to(root)}:{i}")
    print(f"{p.name} is now {target.name}.")
    if relinked:
        print("Links to it were updated in: " + ", ".join(relinked))
    if mentions:
        print(f"These lines mention {old}, which can mean either record; change the ones that mean this one to {num}:")
        for line in mentions[:40]:
            print(f"  {line}")
        if len(mentions) > 40:
            print(f"  … and {len(mentions) - 40} more")


def _review_base(root: Path, base: str) -> str | None:
    git_output(root, "rev-parse", "--git-dir")
    head = git(root, "rev-parse", "--verify", "HEAD")
    if base == "HEAD":
        return head.stdout.strip() if head.returncode == 0 else None
    target = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    if target.returncode or head.returncode:
        raise ProjectError(f"cannot resolve diff base {base!r} and HEAD to commits; fetch the base first")
    result = git(root, "merge-base", target.stdout.strip(), head.stdout.strip())
    if result.returncode:
        raise ProjectError(f"{base!r} and HEAD have no available merge base; fetch the base history")
    return result.stdout.strip()


def _changed_files(root: Path, base: str, staged: bool = False) -> tuple[str | None, list[str]]:
    comparison = _review_base(root, base)
    args = ["--cached"] if staged else []
    if comparison:
        args.append(comparison)
    elif not staged:
        out = [f for f in git_output(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
               if f]
        return None, list(dict.fromkeys(out))
    out = [f for f in git_output(root, "diff", "--name-only", "--no-renames", "-z", *args).split("\0") if f]
    if base == "HEAD" and not staged:
        out.extend(f for f in git_output(root, "ls-files", "-z", "--others", "--exclude-standard").split("\0") if f)
    return comparison, list(dict.fromkeys(out))


def history_errors(root: Path, git_root: Path, base: str, staged: bool) -> list[str]:
    comparison, changed = _changed_files(git_root, base, staged)
    if comparison is None:
        return []
    old_paths = set(git_output(git_root, "ls-tree", "-r", "--name-only", "-z", comparison, "--", "docs/design").split("\0"))
    changes = []
    for path in changed:
        if path not in old_paths or not re.fullmatch(r"docs/design/[0-9]{4}-[^/]+\.md", path):
            continue
        old_front, old_body, _ = parse_front(git_output(git_root, "show", f"{comparison}:{path}"))
        if first_word(str((old_front or {}).get("status", ""))) != "Accepted":
            continue
        p = root / path
        if not p.is_file():
            changes.append(f"{path}: keep the Accepted record in history; supersede it in a new record")
            continue
        _, new_body, _ = parse_front(read(p))
        sections = ("The owner's calls", "As built")
        if _strip_sections(block_pattern("header").sub("", old_body), sections).strip() != (
                _strip_sections(block_pattern("header").sub("", new_body), sections).strip()):
            changes.append(f"{path}: Accepted decision text changed; capture the change in a new record")
    return changes


def context_for(root: Path, files: list[str], diff_base: str | None = None) -> dict:
    """Gather the matching areas (Rules today), cited ADRs and enforced-by ADRs for a set of files."""
    root = Path(root).resolve()
    m = Model(root)
    rels: list[str] = []
    if diff_base:
        rels.extend(_changed_files(root, diff_base)[1])
    for f in files:
        p = Path(f)
        p = p.resolve() if p.is_absolute() else (root / p).resolve()
        try:
            rels.append(p.relative_to(root).as_posix())
        except ValueError:
            raise ProjectError(f"path is outside the project: {f}") from None
    rels = list(dict.fromkeys(rels))

    areas_out = []
    for a in m.areas:
        matched = [r for r in rels if any(_glob_match(r, pat) for pat in a.paths)]
        if matched:
            p = m.design / a.page
            text = read(p) if p.exists() else ""
            rules, proposed = [], [b[2:] for b in _real_rules(_rules(text, PROPOSED_HEADING))]
            for b in _real_rules(_rules(text)):
                cited = [m.state(m.records[n]) if n in m.records else None for n, _ in RECORD_LINK.findall(b)]
                if "proposed" in cited:
                    proposed.append(b[2:])
                elif all(state == "accepted" for state in cited):
                    rules.append(b[2:])
            areas_out.append({"slug": a.slug, "name": a.name, "page": f"docs/design/{a.page}",
                              "matched_files": matched, "rules": rules, "proposed_rules": proposed})

    cites: dict[str, list[str]] = {}
    for rel in rels:
        if rel.startswith(SKIP_CITATIONS_IN):
            continue
        f = root / rel
        if not f.resolve().is_relative_to(root) or not f.is_file() or f.stat().st_size > 2_000_000:
            continue
        data = f.read_bytes()
        if b"\0" in data[:4096]:
            continue
        for i, line in enumerate(data.decode("utf-8", "ignore").split("\n"), 1):
            for c in find_citations(line):
                cites.setdefault(c, []).append(f"{rel}:{i}")

    cited_records = []
    for c, places in sorted(cites.items()):
        if c in m.records:
            r = m.records[c]
            cited_records.append({"num": c, "title": r.title, "status": m.status_text(r, False),
                                  "y_statement": r.y_statement, "path": f"docs/design/{r.path.name}",
                                  "places": places})

    enforced_records = []
    rel_set = set(rels)
    for n, r in m.records.items():
        if m.state(r) != "accepted":
            continue
        hits = [ref for ref in r.enforced if not _is_review(ref) and ref.split("::", 1)[0] in rel_set]
        if hits:
            enforced_records.append({"num": n, "title": r.title, "y_statement": r.y_statement,
                                     "path": f"docs/design/{r.path.name}", "refs": hits})

    return {"files": rels, "areas": areas_out, "cited_records": cited_records, "enforced_records": enforced_records}


def format_context(ctx: dict) -> str:
    lines: list[str] = []
    if not ctx["files"]:
        return "no files specified"
    if not ctx["areas"] and not ctx["cited_records"] and not ctx["enforced_records"]:
        return "no matching area paths, ADR citations, or enforced-by records for: " + ", ".join(ctx["files"])
    if not ctx["areas"]:
        lines += ["No area page declares `paths:` that match these files, so no Rules today are shown here. Read the "
                  "area's page, docs/design/architecture-<area>.md, before changing them.", ""]
    for a in ctx["areas"]:
        lines.append(f"## Area: {a['name']} ({a['page']})")
        if a["rules"]:
            lines.extend(f"- {r}" for r in a["rules"])
        else:
            lines.append("- _None yet._")
        if a["proposed_rules"]:
            lines.extend(["", "Proposed rules:"] + [f"- {r}" for r in a["proposed_rules"]])
        lines.append("")
    if ctx["cited_records"]:
        lines.append("## Cited in these files")
        for r in ctx["cited_records"]:
            lines.append(f"- **{r['num']}. {r['title']}** [{r['status']}] ({r['path']}) — {', '.join(r['places'][:3])}")
            if r["y_statement"]:
                lines.append(f"  {r['y_statement']}")
        lines.append("")
    if ctx["enforced_records"]:
        lines.append("## Decisions pinned by these tests/checks")
        for r in ctx["enforced_records"]:
            lines.append(f"- **{r['num']}. {r['title']}** ({r['path']}) — {', '.join(r['refs'])}")
        lines.append("")
    return "\n".join(lines).rstrip()


def diff_summary(root: Path, base: str, *, git_root: Path | None = None, staged: bool = False) -> dict:
    """Summarize human-review alignment signals for changes relative to base."""
    root = Path(root).resolve()
    git_root = git_root or root
    comparison, changed = _changed_files(git_root, base, staged)
    docs_changed = [f for f in changed if f.startswith("docs/design/")]
    code_changed = [f for f in changed if not f.startswith("docs/design/")]
    ctx = context_for(root, [f for f in code_changed if (root / f).resolve().is_relative_to(root)])

    added_lines: list[tuple[str, str]] = []
    args = ["--cached"] if staged else []
    if comparison:
        args.append(comparison)
    for f in docs_changed:
        p = root / f
        if not p.is_file() or not p.resolve().is_relative_to(root):
            continue
        if not staged and (not comparison or git(git_root, "ls-files", "--error-unmatch", "--", f).returncode != 0):
            added_lines.extend((f"{f}:{i}", line) for i, line in enumerate(read(p).splitlines(), 1))
            continue
        line_num = 0
        for line in git_output(git_root, "diff", "--no-ext-diff", "--no-color", "--no-renames", "-U0",
                               *args, "--", f).splitlines():
            hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", line)
            if hunk:
                line_num = int(hunk.group(1))
            elif line_num and line.startswith("+"):
                added_lines.append((f"{f}:{line_num}", line[1:]))
                line_num += 1

    changed_set, rules_to_recheck = set(changed), []
    model = Model(root)
    for a in model.areas:
        page = model.design / a.page
        if not page.exists():
            continue
        rel_page = f"docs/design/{a.page}"
        for b in _real_rules(_rules(read(page))):
            tests = sorted({ref.split("::", 1)[0] for ref in rule_tests(b)[1]} & changed_set)
            if tests and rel_page not in changed_set:
                lead = re.match(r"\*\*(.+?)\*\*", b[2:])
                text = lead.group(1) if lead else b[2:]
                rules_to_recheck.append({"page": rel_page, "rule": text if len(text) <= 120 else text[:119] + "…",
                                         "tests": tests})

    new_calls, new_opt_outs, new_reviews = [], [], []
    for fname, line in added_lines:
        if SMALL_CALL.search(line):
            new_calls.append(f"{fname}: {line.strip()}")
        if re.match(r"""^\s*rule:\s*["']?none\b""", line, re.I):
            new_opt_outs.append(f"{fname}: {line.strip()}")
        if re.search(r"""["']review(?:\s*\([^)]*\))?["']""", line, re.I):
            new_reviews.append(f"{fname}: {line.strip()}")

    return {
        "base": base,
        "changed_files": changed,
        "docs_changed": docs_changed,
        "areas": ctx["areas"],
        "cited_records": ctx["cited_records"],
        "enforced_records": ctx["enforced_records"],
        "new_calls": new_calls,
        "new_opt_outs": new_opt_outs,
        "new_reviews": new_reviews,
        "rules_to_recheck": rules_to_recheck,
        "code_cited_without_doc_change": bool(ctx["cited_records"]) and not docs_changed,
    }


def format_diff_summary(summary: dict) -> str:
    lines = [f"Alignment summary vs {summary['base']}:"]
    if summary["areas"]:
        lines.append("  Areas touched: " + ", ".join(f"{a['name']} ({len(a['rules'])} rules)" for a in summary["areas"]))
    if summary["cited_records"]:
        note = " (docs/design/ unchanged — verify rules still hold)" if summary["code_cited_without_doc_change"] else ""
        lines.append("  Cited ADRs in changed files: "
                     + ", ".join(r["num"] for r in summary["cited_records"]) + note)
    if summary["enforced_records"]:
        lines.append("  ADRs pinned by changed tests: " + ", ".join(r["num"] for r in summary["enforced_records"]))
    if summary["rules_to_recheck"]:
        lines.append("  Rules whose tests changed, on pages this diff leaves alone (check each still says what its "
                     "test checks):")
        lines.extend(f"    {r['page']}: {r['rule']} ({', '.join(r['tests'])})" for r in summary["rules_to_recheck"])
    for label, key in (("New Call entries", "new_calls"), ("New rule opt-outs", "new_opt_outs"),
                       ("New review-only enforcers", "new_reviews")):
        if summary[key]:
            lines.append(f"  {label}:")
            lines.extend(f"    {item}" for item in summary[key])
    if len(lines) == 1:
        lines.append("  No design areas, cited ADRs, or review escape hatches touched.")
    return "\n".join(lines)


def merge_driver(base_path: Path, ours_path: Path, theirs_path: Path) -> int:
    """Git merge driver: ignore conflicts inside GENERATED blocks; resolve real conflicts normally."""
    gen_pat = re.compile(r"(<!-- BEGIN GENERATED ([a-z-]+)\b[^\n]*-->\n.*?<!-- END GENERATED \2 -->)", re.S)
    saved: dict[str, str] = {}

    def mask(text: str, remember: bool = False) -> str:
        def repl(m: re.Match) -> str:
            name = m.group(2)
            if remember and name not in saved:
                saved[name] = m.group(1)
            return f"<<<DESIGN_DOCS_GENERATED:{name}>>>"
        return gen_pat.sub(repl, text)

    ours_text = read(ours_path)
    theirs_text = read(theirs_path)
    base_text = read(base_path)
    ours_clean = mask(ours_text, remember=True)
    theirs_clean = mask(theirs_text, remember=True)
    base_clean = mask(base_text, remember=False)

    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        fo, fb, ft = t / "ours", t / "base", t / "theirs"
        write(fo, ours_clean)
        write(fb, base_clean)
        write(ft, theirs_clean)
        res = subprocess.run(["git", "merge-file", "-p", str(fo), str(fb), str(ft)], capture_output=True, text=True)
        if not 0 <= res.returncode <= 127:
            print(res.stderr.strip(), file=sys.stderr)
            return 129  # Git treats this as a driver failure and keeps the working copy.
        merged = re.sub(r"<<<DESIGN_DOCS_GENERATED:([a-z-]+)>>>",
                        lambda m: saved.get(m.group(1), make_block(m.group(1), "")), res.stdout)
        write(ours_path, merged)
        return 0 if res.returncode == 0 else 1


# ---- adopt: from header bullets and a hand-kept index to front matter and generated parts --------------------------

def _unlink(text: str) -> str:
    return re.sub(r"\[(\d{4})\]\([^)]*\)", r"\1", text)


def _outside_brackets(text: str) -> str:
    out, depth = [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


ADOPT_ID = r"(?!19\d\d|20\d\d)\d{4}"


def _ids(text: str) -> list[str]:
    """The record numbers a header line names, leaving out any its notes in brackets mention."""
    return list(dict.fromkeys(re.findall(rf"(?<![\w/.-])({ADOPT_ID})(?![\w-])", _outside_brackets(_unlink(text)))))


def _top_level(text: str, sep: str = ";") -> tuple[list[str], int | None]:
    """text split at each sep outside brackets, up to the bracket that closes a group text started inside (if
    any), and where that was."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return parts + [text[start:i]], i
            depth -= 1
        elif ch == sep and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    return parts + [text[start:]], None


def _group_end(text: str, j: int) -> int:
    """Where the bracketed group that starts at text[j] ends."""
    depth = 0
    for k in range(j, len(text)):
        depth += (text[k] == "(") - (text[k] == ")")
        if depth == 0:
            return k + 1
    return len(text)


def _links_in(text: str) -> list[tuple[str, str]]:
    """The records an old header line names, each with the note right after it: "[0034](...) (what it changed)"
    or "[0100](...): what it changed". Numbers inside a note aren't links of their own."""
    out, i = [], 0
    token = re.compile(rf"\[(\d{{4}})\]\([^)]*\)|(?<![\w/.-])({ADOPT_ID})(?![\w-])")
    while i < len(text):
        m = token.match(text, i)
        if not m:
            i = _group_end(text, i) if text[i] == "(" else i + 1
            continue
        n, j = m.group(1) or m.group(2), m.end()
        while j < len(text) and text[j] == " ":
            j += 1
        note = ""
        if text[j:j + 1] == "(":
            k = _group_end(text, j)
            note, j = text[j + 1:k - 1], k
        elif text[j:j + 1] == ":":
            parts, _ = _top_level(text[j + 1:])
            note = parts[0]
            j += 1 + len(parts[0])
        out.append((n, " ".join(_unlink(note).split())))
        i = j
    return out


def _part_before(before: str) -> str:
    """What an old status says was amended: '"opt-in" import' in 'Accepted; "opt-in" import amended by 0016'.
    Nothing when "Amended by" starts a sentence, or follows a closed bracket: "(see the update). Amended by 0016"."""
    piece = re.split(r"[;(]", before)[-1]
    piece = re.sub(r"^\s*(Accepted|Proposed|Rejected|Superseded)\b[;,.]?", "", piece).strip(" ,;")
    return "" if not piece or len(piece) > 80 or re.search(r"[.:)](\s|$)", piece) else piece


def _mentions_after(phrase: str, text: str) -> list[tuple[str, str]]:
    """The records listed right after each "Superseded by" or "amended by" in an old status, with what it says
    about each: "0016, 0125 and 0133", "0100: a note; 0103: a note", or "the floor amended by 0016 (a note); 0125".
    The list ends at the first part that isn't just numbers and a note: "Superseded by 0164 on 2026-12-12. It was
    Accepted (amended by 0042; 0044)" names only 0164. "; by 0110: a note" and ", and by 0122: a note" go on the
    list."""
    t, found = re.sub(rf"(?:[;,]\s*(?:and\s+)?|\s+and\s+)by\s+(?={ADOPT_ID}\b)", "; ", _unlink(text)), {}
    for m in re.finditer(re.escape(phrase), t, re.I):
        part = _part_before(t[:m.start()])
        for segment in _top_level(t[m.end():])[0]:
            run = re.match(rf"\s*({ADOPT_ID}(?:\s*(?:, and|,|and)\s*{ADOPT_ID})*)", segment)
            if not run:
                break
            ids = re.findall(ADOPT_ID, run.group(1))
            rest = segment[run.end():].strip()
            note = ""
            if rest[:1] == ":":
                note = rest[1:].strip()
            elif rest[:1] == "(":
                note = rest[1:_group_end(rest, 0) - 1].strip()
            for x in ids:
                said = " — ".join(p for p in (part, note if x == ids[-1] else "") if p)
                found[x] = found.get(x) or " ".join(said.split())
            part = ""
            if rest and not (rest[0] in ":(" and not re.search(r"\.\s+[A-Z]|superseded by|amended by", rest, re.I)):
                break
    return list(found.items())


def _drop_title(summary: str, title: str) -> str:
    """An old Plans line often restated the plan's title before saying where it stands. The list shows the title
    already, so keep only the rest."""
    def norm(s: str) -> str:
        s = re.sub(r"\([^)]*\)", "", _unlink(s)).lower()
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())
    m = re.search(r"\.\s+(?=[A-Z])", summary)
    first = summary[: m.start()] if m else summary
    if title and difflib.SequenceMatcher(None, norm(first), norm(title)).ratio() >= 0.75:
        return summary[m.end():].strip() if m else ""
    return summary


def _section(text: str, heading: str) -> tuple[int, int] | None:
    m = re.search(rf"^## {re.escape(heading)}[ \t]*$", text, re.M)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end():], re.M)
    return m.end(), (m.end() + nxt.start()) if nxt else len(text)


def _own_status(v1: str) -> str:
    """The record's own status from an old status line. "Superseded" and "amended by" are worked out now, so a
    status that names its amendments, or a part superseded ("Accepted; its hosting superseded by 0020", which
    becomes an amendment), keeps only its first word."""
    v = _unlink(v1).strip()
    word = first_word(v)
    if word == "Superseded":
        return "Accepted"
    if "amended by" in v.lower() or "superseded by" in v.lower():
        return word
    note = v[v.find(word) + len(word):].strip()
    colon = note.startswith(":")
    note = note.lstrip(":;, ").strip().replace(": ", " — ")
    return f"{word} — {note}" if note and colon else (f"{word} {note}" if note else word)


def _dropped_note(v1: str) -> str:
    """What an old status said of its own record that _own_status leaves out: a status that also named its
    amendments keeps only its first word, so "Accepted (amended by 0104: …); on hold since 2026-12-06" loses "on
    hold since 2026-12-06". Brackets and parts that name a record are what the links now carry; the rest is
    returned, for adopt to report."""
    v = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", _unlink(v1)).strip()
    if first_word(v) == "Superseded" or ("amended by" not in v.lower() and "superseded by" not in v.lower()):
        return ""  # a whole record superseded keeps nothing of its own: "It was Accepted" is history
    v = v[len(first_word(v)):]
    while True:  # innermost brackets first
        out = re.sub(r"\([^()]*\)", lambda g: "" if re.search(rf"\b{ADOPT_ID}\b", g.group(0)) else g.group(0), v)
        out = re.sub(r"\(([^()]*)\)", r"\1", out) if out == v else out
        if out == v:
            break
        v = out
    kept = [p.strip(" ,.;:—-") for p in re.split(r";|\. ", v) if not re.search(rf"\b{ADOPT_ID}\b", p)]
    return "; ".join(p for p in kept if len(p.split()) >= 2)


def adopt(root: Path, dry_run: bool = False) -> None:
    d = root / "docs" / "design"
    readme_path = d / "README.md"
    readme = read(readme_path)
    report: list[str] = []
    unresolved: list[str] = []
    planned: dict[Path, str] = {}
    if not dry_run and git(root, "rev-parse", "--is-inside-work-tree").returncode == 0:
        if git_output(root, "status", "--porcelain", "--untracked-files=all", "--", "docs/design").strip():
            raise ProjectError("adopt requires clean docs/design files; use adopt --dry-run to review the migration")

    # The old index: which section (and so which area page) each record sits under, its title and status.
    rows: dict[str, dict] = {}
    section_area: dict[str, str] = {}
    span = _section(readme, "Index")
    current = None
    for line in (readme[span[0]:span[1]] if span else "").split("\n"):
        if line.startswith("### "):
            current = line[4:].strip()
            continue
        how = re.search(r"How it works: \[[^\]]*\]\(architecture-([a-z0-9-]+)\.md\)", line)
        if how and current:
            section_area[current] = how.group(1)
        row = re.match(r"^\| \[(\d{4})\]\([^)]*\) \| (.+?) \| (.+) \|$", line)
        if row:
            rows[row.group(1)] = {"section": current, "title": row.group(2).strip(), "status": row.group(3).strip()}

    numbers: dict[str, list[str]] = {}
    for p in d.glob("[0-9][0-9][0-9][0-9]-*.md"):
        numbers.setdefault(p.name[:4], []).append(p.name)
    clashes = {n: names for n, names in numbers.items() if len(names) > 1 and n != "0000"}
    if clashes:
        sys.exit("records share a number; renumber them before adopting: "
                 + "; ".join(", ".join(sorted(v)) for v in clashes.values()))

    # Each old record: its title line, its header bullets (some run on to indented lines) and the rest.
    old: dict[str, dict] = {}
    for p in sorted(d.glob("[0-9][0-9][0-9][0-9]-*.md")):
        if p.name.startswith("0000"):
            continue
        text = read(p)
        if text.startswith("---\n"):
            continue
        lines = text.split("\n")
        if not re.match(r"# \d{4}\. ", lines[0]):
            unresolved.append(f"{p.name}: supply a '# NNNN. ' title line")
            continue
        i, header, key = 1, {}, None
        while i < len(lines) and not lines[i].strip():
            i += 1
        while i < len(lines):
            hm = re.match(r"- \*\*([^*:]+):?\*\*:? ?(.*)$", lines[i])
            if hm:
                key = hm.group(1).strip()
                header[key] = hm.group(2)
            elif key and lines[i].startswith((" ", "\t")) and lines[i].strip():
                cont = lines[i].strip()
                header[key] += ("; " + cont[2:]) if cont.startswith("- ") else (" " + cont)
            else:
                break
            i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i < len(lines) and lines[i].startswith("<!-- Keep Status and Date"):
            i += 1
        old[p.name[:4]] = {"path": p, "h1": lines[0], "title": lines[0][7:].strip(), "header": header,
                           "body": "\n".join(lines[i:]).lstrip("\n")}

    # Forward links from each record's own header; back-links in statuses become forward links on the other end.
    keymap = {"builds on": "builds-on", "amends": "amends", "will amend": "amends", "supersedes": "supersedes",
              "will supersede": "supersedes", "status": None, "date": None, "plan": None, "area": None}
    fwd = {n: {"builds-on": [], "amends": [], "supersedes": [], "related": []} for n in old}
    notes: dict[tuple[str, str, str], str] = {}  # (newer, key, older) -> what the newer one changed
    for n, o in old.items():
        for k, v in o["header"].items():
            target = keymap.get(k.lower(), "related")
            if not target:
                continue
            for x, note in _links_in(v):
                if x == n:
                    continue
                if x not in fwd[n][target]:
                    fwd[n][target].append(x)
                if note and not notes.get((n, target, x)):
                    notes[(n, target, x)] = note
    statuses = {n: (o["header"].get("Status", ""), rows.get(n, {}).get("status", "")) for n, o in old.items()}

    def mentions(n: str, phrase: str) -> list[tuple[str, str]]:
        found: dict[str, str] = {}
        for s in statuses[n]:
            for x, note in _mentions_after(phrase, s):
                found[x] = found.get(x) or note
        return list(found.items())

    # A status that starts with "Superseded" says the whole record was replaced. "Superseded by" later in a status,
    # as in "Accepted; its hosting superseded by 0020", replaced a part: the record stays in effect, amended.
    whole = {n for n in old if first_word(_unlink(statuses[n][0] or statuses[n][1]).strip()) == "Superseded"}
    superseded_by = {n: [x for x, _ in mentions(n, "Superseded by")] if n in whole else [] for n in old}
    partial = []
    for n, o in old.items():
        # "Supersedes" where the older record doesn't name this one as its successor replaced only a part of it.
        if first_word(_own_status(o["header"].get("Status", ""))) == "Accepted":
            for t in list(fwd[n]["supersedes"]):
                if t in old and n not in superseded_by[t]:
                    fwd[n]["supersedes"].remove(t)
                    if t not in fwd[n]["amends"]:
                        fwd[n]["amends"].append(t)
                    moved = notes.pop((n, "supersedes", t), "")
                    if moved and not notes.get((n, "amends", t)):
                        notes[(n, "amends", t)] = moved
                    partial.append(f"{n}→{t}")
    if partial:
        report.append(f"{len(partial)} 'Supersedes' lines became amends, because the older record stayed in effect: "
                      + ", ".join(partial))
    added = from_status = 0
    part_of = []
    for n in old:
        for key, phrase in (("supersedes", "Superseded by"), ("amends", "amended by")):
            for x, note in mentions(n, phrase):
                if x not in fwd or x == n:
                    continue
                k = key if key == "amends" or n in whole else "amends"
                if k != key and f"{x}→{n}" not in partial + part_of:
                    part_of.append(f"{x}→{n}")
                if n not in fwd[x][k]:
                    fwd[x][k].append(n)
                    added += 1
                if note and not notes.get((x, k, n)):
                    notes[(x, k, n)] = note
                    from_status += 1
    if part_of:
        report.append(f"{len(part_of)} statuses said only a part was superseded, so the newer record amends the "
                      "older one: " + ", ".join(part_of))
    if added:
        report.append(f"{added} links that only the older record's status or index row named were added to the "
                      "newer record's front matter")
    report.append(f"{len(notes)} links keep a note on what they changed ({from_status} of the notes from the older "
                  "record's status)")

    # Areas: from the index section. A superseded record takes its successor's area; a rejected one, the area of
    # a record its status or header names.
    area_of = {n: section_area.get(rows.get(n, {}).get("section") or "") for n in old}
    while True:
        assigned = 0
        for n in old:
            if area_of[n]:
                continue
            near = [x for x in old if n in fwd[x]["supersedes"]]
            near += re.findall(rf"(?<![\w/.-])({ADOPT_ID})(?![\w-])", _unlink(" ".join(statuses[n])))
            near += [x for k in ("builds-on", "amends", "related") for x in fwd[n][k]]
            matching = {area_of[x] for x in near if x != n and area_of.get(x)}
            if len(matching) == 1:
                area_of[n] = matching.pop()
                assigned += 1
        if not assigned:
            break
    m = Model(root)
    unplaced = [n for n in old if not area_of[n]]
    if unplaced:
        unresolved.append(f"no unambiguous area for {', '.join(unplaced)}; place them under an area in the old index")

    summaries, dropped = 0, []
    for n, o in old.items():
        status = _own_status(o["header"].get("Status") or rows.get(n, {}).get("status", ""))
        lost = _dropped_note(o["header"].get("Status", ""))
        if lost:
            dropped.append(f"{n} ({lost})")
        if first_word(status) not in OWN_STATUSES:
            unresolved.append(f"{o['path'].name}: supply a recognized Status (got {status!r})")
        date = re.search(r"\d{4}-\d{2}-\d{2}", o["header"].get("Date", ""))
        if not date or not valid_date(date.group(0)):
            unresolved.append(f"{o['path'].name}: supply a valid Date")
        front = {"status": status, "date": date.group(0) if date else "", "area": area_of[n]}
        title = rows.get(n, {}).get("title", "")
        if title and title != o["title"]:
            front["summary"] = title
            summaries += 1
        for k in ("builds-on", "amends", "supersedes", "related"):
            front[k] = [x + (f" ({notes[(n, k, x)]})" if notes.get((n, k, x)) else "") for x in sorted(fwd[n][k])]
        planned[o["path"]] = dump_front(front, RECORD_KEYS) + "\n" + o["h1"] + "\n\n" + o["body"]
    report.append(f"{len(old)} records moved to front matter; {summaries} keep their index line as a summary")
    if dropped:
        report.append(f"{len(dropped)} statuses also named their amendments, so they kept only their first word; "
                      "what else they said, to carry into Rules today where it's still true: " + "; ".join(dropped))

    # Plans: their group in the old Plans section becomes their status.
    groups = {"open": "open", "proposed, not started": "proposed", "proposed": "proposed", "on hold": "on-hold",
              "finished": "finished"}
    plan_info, group = {}, None
    span = _section(readme, "Plans")
    for line in (readme[span[0]:span[1]] if span else "").split("\n"):
        label = line.strip().rstrip(":").lower()
        if line.strip().endswith(":") and not line.startswith("-") and label in groups:
            group = groups[label]
            continue
        pm = re.match(r"- \[[^\]]*\]\((plan-[^)]+\.md)\):? ?(.*)$", line)
        if pm and group:
            plan_info[pm.group(1)] = {"status": group, "summary": pm.group(2).strip()}
    for p in sorted(d.glob("plan-*.md")):
        text = read(p)
        if text.startswith("---\n"):
            continue
        info = plan_info.get(p.name)
        if not info:
            old_status = re.search(r"^- \*\*Status:\*\* *([a-z-]+)", text, re.M | re.I)
            status = old_status.group(1).lower() if old_status else ""
            if status not in PLAN_STATUSES:
                unresolved.append(f"{p.name}: put it under its status in the old Plans list")
            else:
                report.append(f"{p.name} wasn't listed under Plans; it's marked {status}")
            info = {"status": status, "summary": ""}
        h1 = re.search(r"^# (?:Plan: )?(.+)$", text, re.M)
        info["summary"] = _drop_title(info["summary"], h1.group(1) if h1 else "")
        recs = re.search(r"^- \*\*Records?:\*\*(.*(?:\n[ \t]+.*)*)", text, re.M)
        ids = _ids(recs.group(1)) if recs else _ids(info["summary"])
        date = re.search(r"^- \*\*Date:\*\* *(\d{4}-\d{2}-\d{2})", text, re.M)
        if not date or not valid_date(date.group(1)):
            unresolved.append(f"{p.name}: supply a valid Date")
        front = {"status": info["status"], "date": date.group(1) if date else "", "summary": info["summary"],
                 "records": [x for x in ids if x in old or x in m.records]}
        planned[p] = dump_front(front, PLAN_KEYS) + "\n" + text

    if unresolved:
        raise ProjectError("resolve these migration inputs before applying:\n- " + "\n- ".join(unresolved))
    if not planned and all(block_pattern(n).search(readme) for n in ("plans", "index")):
        print("No legacy records or plans to adopt.")
        return

    # Replace known legacy lists, while keeping prose and any existing generated blocks for sync.
    for heading, name in (("Plans", "plans"), ("Index", "index")):
        span = _section(readme, heading)
        if not span:
            report.append(f"README.md has no '## {heading}' section: add the {name} block by hand")
            continue
        body = readme[span[0]:span[1]]
        if block_pattern(name).search(body):
            continue
        keep, known_group = [], False
        for line in body.split("\n"):
            clean = line.strip()
            if name == "plans":
                if clean.rstrip(":").lower() in groups and clean.endswith(":"):
                    known_group = True
                    continue
                entry = re.match(r"- \[[^\]]*\]\((plan-[^)]+\.md)\)", clean)
                if known_group and (clean == "- None yet." or (entry and entry.group(1) in plan_info)):
                    continue
            else:
                if clean.startswith("### "):
                    known_group = clean[4:] in {*section_area, LAST_SECTION}
                    if known_group:
                        continue
                if known_group and (re.match(r"How it works: \[[^\]]*\]\(architecture-[a-z0-9-]+\.md\)", clean)
                                    or re.match(r"^\| \[(\d{4})\]\([^)]*\) \| (.+?) \| (.+) \|$", clean)
                                    or clean == "| # | Decision | Status |"
                                    or re.fullmatch(r"\|[- :|]+\|", clean)):
                    continue
            keep.append(line)
        notes = "\n".join(keep).strip("\n")
        new_body = "\n\n" + (notes + "\n\n" if notes else "") + make_block(name, "") + "\n\n"
        readme = readme[: span[0]] + new_body + readme[span[1]:]
    planned[readme_path] = readme

    # Area pages get a Rules today section (records live in README.md's index).
    for a in m.areas:
        p = d / a.page
        if not p.exists():
            continue
        text = read(p)
        if RULES_HEADING.search(text):
            continue
        h = re.search(r"^## ", text, re.M)
        rules = ("## Rules today\n\n<!-- One line per rule this area keeps now, citing the record that explains it "
                 "(or Call (YYYY-MM-DD): reason for a small call) and the test that pins it. -->\n\n- "
                 + NONE_YET + "\n\n")
        text = text[: h.start()] + rules + text[h.start():] if h else text.rstrip("\n") + "\n\n" + rules
        planned[p] = text

    if old:
        config = root / SETTINGS_FILE
        values = json.loads(read(config)) if config.exists() else {}
        values["LEGACY_RECORDS"] = sorted(set(m.settings.LEGACY_RECORDS) | old.keys())
        planned[config] = json.dumps(values, indent=2) + "\n"
        report.append(f"{SETTINGS_FILE}: grandfathered exactly the {len(old)} converted records")

    # Render from the proposed files before applying any edits, so the preview includes generated changes.
    with tempfile.TemporaryDirectory(prefix="design-docs-adopt-") as tmp:
        preview = Path(tmp)
        shutil.copytree(d, preview / "docs" / "design")
        for p, text in planned.items():
            write(preview / p.relative_to(root), text)
        for p, text in Model(preview).synced().items():
            destination = root / p.relative_to(preview)
            if destination.parent != d and destination.exists() and not block_pattern("claude-rule").search(read(destination)):
                raise ProjectError(f"{destination.relative_to(root)} is hand-written; move it before generating a pointer")
            planned[destination] = text

    for p, text in sorted(planned.items()):
        before = read(p) if p.exists() else ""
        if before == text:
            continue
        if dry_run:
            name = p.relative_to(root).as_posix()
            print("".join(difflib.unified_diff(before.splitlines(keepends=True), text.splitlines(keepends=True),
                                              fromfile=f"a/{name}", tofile=f"b/{name}")), end="")
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            write(p, text)
    print("\n".join(f"- {line}" for line in report))
    if dry_run:
        print("Preview only. Run adopt to apply these changes.")
    print("Still by hand: the README's and CLAUDE.md's rules (see design-docs-as-code), and each area's Rules today.")


# ---- Command line --------------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                    help="the project (default: the folder above scripts/)")
    ap.add_argument("--version", action="version", version=f"design-docs-as-code {KIT_VERSION}")
    sub = ap.add_subparsers(dest="cmd")

    p_check = sub.add_parser("check")
    p_check.add_argument("--untested", action="store_true",
                         help="also list the rules in Rules today that cite no test")
    p_check.add_argument("--diff", nargs="?", const="HEAD", default=None, metavar="BASE",
                         help="also print an alignment review summary against BASE (default: HEAD)")
    p_check.add_argument("--staged", action="store_true", help="check the files in the Git index")
    p_check.add_argument("--history-base", metavar="BASE", help="also check Accepted decision text against the merge base")
    p_check.add_argument("--allow-drafts", action="store_true",
                         help="allow unfinalized draft-*.md records (useful in offline sandboxes)")
    p_check.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    sub.add_parser("sync")
    migration = sub.add_parser("adopt")
    migration.add_argument("--dry-run", action="store_true", help="preview the migration, without writing files")

    p_ctx = sub.add_parser("context")
    p_ctx.add_argument("files", nargs="*", help="files you are about to change or review")
    p_ctx.add_argument("--diff", nargs="?", const="HEAD", default=None, metavar="BASE",
                       help="include files changed relative to BASE (default: HEAD)")
    p_ctx.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    p_merge = sub.add_parser("merge-driver")
    p_merge.add_argument("base", type=Path)
    p_merge.add_argument("ours", type=Path)
    p_merge.add_argument("theirs", type=Path)

    for name in ("new", "finalize", "reserve", "renumber"):
        p = sub.add_parser(name)
        if name == "new":
            p.add_argument("title")
            p.add_argument("--area", required=True)
            p.add_argument("--draft", action="store_true",
                           help="write draft-<slug>.md without claiming a number (finish later with finalize)")
        elif name == "reserve":
            p.add_argument("kind", nargs="?", default="records")
        else:
            p.add_argument("file")
        p.add_argument("--remote", help="also claim the number on this git remote (overrides the project setting)")
        p.add_argument("--local", action="store_true", help="claim it in this clone only")

    args = ap.parse_args(argv)
    if args.cmd == "merge-driver":
        return merge_driver(args.base, args.ours, args.theirs)
    root = args.root.resolve()
    staged = getattr(args, "staged", False)
    if not staged and not (root / "docs" / "design").is_dir():
        print(f"no design docs at {root / 'docs' / 'design'}")
        return 1
    remote = None
    if args.cmd in ("new", "reserve", "finalize", "renumber") and not args.local and not getattr(args, "draft", False):
        remote = args.remote or settings(root).RESERVE_REMOTE
    if args.cmd == "sync":
        changed = sync(root)
        print("\n".join(f"updated {c}" for c in changed) or "everything generated was already current")
        return 0
    def local_only(num: str, kind: str = "records") -> None:
        if remote is None and git(root, "remote").stdout.strip():
            claimed = num if kind == "records" else f"{num} ({kind})"
            print(f"note: {claimed} is claimed in this clone only, so another clone can take the same number. Set "
                  f"RESERVE_REMOTE in {SETTINGS_FILE}, or pass --remote <remote>, so every clone claims through one "
                  "remote.", file=sys.stderr)
    if args.cmd == "new":
        path = new(root, args.title, args.area, remote, draft=args.draft)
        print(path.relative_to(root))
        if not args.draft:
            local_only(path.name[:4])
        return 0
    if args.cmd == "finalize":
        path = finalize(root, args.file, remote)
        print(path.relative_to(root))
        local_only(path.name[:4])
        return 0
    if args.cmd == "reserve":
        num = reserve(root, args.kind, remote)
        print(num)
        local_only(num, args.kind)
        return 0
    if args.cmd == "renumber":
        renumber(root, args.file, remote)
        return 0
    if args.cmd == "adopt":
        adopt(root, dry_run=args.dry_run)
        return 0
    if args.cmd == "context":
        ctx = context_for(root, args.files, diff_base=args.diff)
        print(json.dumps(ctx, indent=2) if args.json else format_context(ctx))
        return 0

    if staged:
        with staged_snapshot(root) as (snapshot, files):
            return report_check(snapshot, root, args, files=files)
    return report_check(root, root, args)


def report_check(root: Path, git_root: Path, args: argparse.Namespace, *, files: list[Path] | None = None) -> int:
    as_json = getattr(args, "json", False)
    allow_drafts = getattr(args, "allow_drafts", False)
    diff_base = getattr(args, "diff", None)
    history_base = getattr(args, "history_base", None)
    staged = getattr(args, "staged", False)
    m = Model(root)
    errors, warnings = check(root, allow_drafts=allow_drafts, files=files, model=m)
    loose = untested(root, m)
    rules = sum(len(_real_rules(_rules(read(m.design / a.page)))) for a in m.areas if (m.design / a.page).exists())
    accepted = [r for r in m.records.values() if m.state(r) == "accepted"]
    with_checks = sum(1 for r in accepted if any(not _is_review(ref) for ref in r.enforced))
    review_only = sum(1 for r in accepted if r.enforced and all(_is_review(ref) for ref in r.enforced))
    summary = None
    try:
        if history_base:
            errors.extend(history_errors(root, git_root, history_base, staged))
        if diff_base:
            summary = diff_summary(root, diff_base, git_root=git_root, staged=staged)
    except ProjectError as e:
        errors.append(str(e))

    if as_json:
        payload = {
            "ok": not errors,
            "errors": errors,
            "warnings": warnings,
            "counts": {
                "records": len(m.records),
                "accepted": len(accepted),
                "records_with_check_references": with_checks,
                "review_only": review_only,
                "areas": len(m.areas),
                "plans": len(m.plans),
                "rules": rules,
                "untested_rules": len(loose),
            },
        }
        if getattr(args, "untested", False):
            payload["untested"] = [{"page": pg, "rule": rule} for pg, rule in loose]
        if summary is not None:
            payload["diff"] = summary
        print(json.dumps(payload, indent=2))
        return 1 if errors else 0

    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}")
    if errors:
        print(f"{len(errors)} problem(s) in {git_root / 'docs' / 'design'}")
        return 1
    if getattr(args, "untested", False):
        for page, rule in loose:
            print(f"untested: {page}: {rule}")
    print(f"design docs OK: {len(m.records)} records ({with_checks} with check references, {review_only} review-only), "
          f"{len(m.areas)} areas, {len(m.plans)} plans; {rules} rules, {len(loose)} without a test")
    if summary is not None:
        print()
        print(format_diff_summary(summary))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ProjectError as error:
        if "check" in sys.argv[1:] and "--json" in sys.argv[1:]:
            print(json.dumps({"ok": False, "errors": [str(error)], "warnings": []}))
        else:
            print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
