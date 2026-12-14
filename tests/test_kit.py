"""Tests for the kit: new-project.py and template/scripts/design_docs.py.

    python3 -m unittest discover -s tests

Only the standard library and git.
"""
from __future__ import annotations

import datetime
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(*args, cwd=None, check=True) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, check=check,
                          stdin=subprocess.DEVNULL)


def git(root: Path, *args) -> subprocess.CompletedProcess:
    return run("git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args, cwd=root)


def load(script: Path):
    spec = importlib.util.spec_from_file_location(f"design_docs_{id(script)}", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Project:
    """A project set up by new-project.py, in a git repository, with Core and Operations areas."""

    def __init__(self, base: Path, name: str = "proj"):
        self.root = base / name
        self.root.mkdir()
        git(self.root, "init", "-q")
        run(PY, KIT / "new-project.py", self.root, "--name", "Demo", "--area", "Core: the main features",
            "--area", "Operations: tooling, tests and these docs")
        self.design = self.root / "docs" / "design"
        self.script = self.root / "scripts" / "design_docs.py"

    def dd(self, *args) -> subprocess.CompletedProcess:
        return run(PY, self.script, *args, cwd=self.root, check=False)

    def check(self) -> tuple[list[str], list[str]]:
        return load(self.script).check(self.root)

    def record(self, num: str, slug: str, status: str = "Accepted", area: str = "core", extra: str = "",
               body: str = "A short decision.", enforced: str = '["review (test fixture)"]',
               rule: str = '"none (test fixture)"') -> Path:
        front = f"status: {status}\ndate: 2026-12-01\narea: {area}\n{extra}"
        if rule and "rule:" not in extra:
            front += f"rule: {rule}\n"
        if enforced:
            front += f"enforced-by: {enforced}\n"
        p = self.design / f"{num}-{slug}.md"
        p.write_text(f"---\n{front}---\n\n# {num}. {slug.replace('-', ' ').capitalize()}\n\n{body}\n")
        return p

    def sync(self) -> None:
        out = self.dd("sync")
        assert out.returncode == 0, out.stdout + out.stderr


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.p = Project(self.base)

    def tearDown(self):
        self._tmp.cleanup()

    def assertError(self, fragment: str):
        errors, _ = self.p.check()
        self.assertTrue(any(fragment in e for e in errors), f"no error with {fragment!r} in:\n" + "\n".join(errors))

    def assertClean(self):
        errors, _ = self.p.check()
        self.assertEqual(errors, [])


class NewProject(Base):
    def test_a_new_project_passes_with_its_first_record_generated_into_the_index(self):
        self.assertClean()
        readme = (self.p.design / "README.md").read_text()
        self.assertIn("| [0001](0001-record-design-decisions.md) |", readme)
        ops = readme.index("### Operations")
        self.assertGreater(readme.index("[0001]"), ops)
        self.assertIn("design_docs.py check", (self.p.root / ".git" / "hooks" / "pre-commit").read_text())
        self.assertIn("## Design decisions", (self.p.root / "AGENTS.md").read_text())
        self.assertIn("@AGENTS.md", (self.p.root / "CLAUDE.md").read_text())
        # Area pages stay slim: no duplicated generated records table, and Operations starts with 0001's rule.
        ops_page = (self.p.design / "architecture-operations.md").read_text()
        self.assertNotIn("BEGIN GENERATED records", ops_page)
        self.assertIn("[0001](0001-record-design-decisions.md)", ops_page)

    def test_agents_md_points_at_the_area_pages_and_has_hard_lines(self):
        text = (self.p.root / "AGENTS.md").read_text()
        self.assertIn("## Where the rules are", text)
        self.assertIn("| the main features | `core` |", text)
        self.assertIn("## Hard lines", text)
        self.assertNotIn("{{", text)

    def test_tracked_hook_installs_into_githooks(self):
        other = self.base / "tracked"
        other.mkdir()
        git(other, "init", "-q")
        out = run(PY, KIT / "new-project.py", other, "--name", "Tracked", "--tracked-hook")
        self.assertIn(".githooks/pre-commit", out.stdout)
        self.assertTrue((other / ".githooks" / "pre-commit").is_file())
        self.assertEqual(git(other, "config", "--get", "core.hooksPath").stdout.strip(), ".githooks")

    def test_the_script_says_which_kit_it_came_from(self):
        out = self.p.dd("--version").stdout
        self.assertRegex(out, r"^design-docs-as-code \d+\.\d+")

    def test_it_never_overwrites(self):
        out = run(PY, KIT / "new-project.py", self.p.root, "--name", "Again", check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("already has files", out.stderr)

    def test_an_existing_hook_is_left_alone(self):
        other = self.base / "other"
        other.mkdir()
        git(other, "init", "-q")
        (other / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\necho mine\n")
        out = run(PY, KIT / "new-project.py", other, "--name", "Other")
        self.assertIn("left alone", out.stdout)
        self.assertEqual((other / ".git" / "hooks" / "pre-commit").read_text(), "#!/bin/sh\necho mine\n")


class Numbers(Base):
    def test_two_records_with_one_number_fail(self):
        self.p.record("0002", "use-postgres")
        self.p.record("0002", "use-sqlite")
        self.p.sync()
        self.assertError("2 records share the number 0002")

    def test_reserve_takes_the_next_number_and_never_the_same_twice(self):
        self.assertEqual(self.p.dd("reserve").stdout.strip(), "0002")
        self.assertEqual(self.p.dd("reserve").stdout.strip(), "0003")
        tree = git(self.p.root, "mktree").stdout.strip()
        commit = git(self.p.root, "commit-tree", tree, "-m", "someone else").stdout.strip()
        git(self.p.root, "update-ref", "refs/design-docs/records/0004", commit)
        self.assertEqual(self.p.dd("reserve").stdout.strip(), "0005")

    def test_worktrees_of_one_clone_share_the_claims(self):
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "docs")
        git(self.p.root, "worktree", "add", "-q", str(self.base / "wt"))
        self.assertEqual(self.p.dd("reserve").stdout.strip(), "0002")
        other = run(PY, self.base / "wt" / "scripts" / "design_docs.py", "reserve", cwd=self.base / "wt")
        self.assertEqual(other.stdout.strip(), "0003")

    def test_clones_claim_through_the_remote(self):
        remote = self.base / "remote.git"
        run("git", "init", "-q", "--bare", remote)
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "docs")
        git(self.p.root, "remote", "add", "origin", str(remote))
        git(self.p.root, "push", "-q", "origin", "HEAD:refs/heads/main")
        clone = self.base / "clone"
        run("git", "clone", "-q", "--branch", "main", remote, clone)
        self.assertEqual(self.p.dd("reserve", "--remote", "origin").stdout.strip(), "0002")
        theirs = run(PY, clone / "scripts" / "design_docs.py", "reserve", "--remote", "origin", cwd=clone)
        self.assertEqual(theirs.stdout.strip(), "0003")

        # A race: the clone claims a number someone else pushed after it last looked. The push is refused as
        # stale, and it moves on to the next number.
        mod = load(clone / "scripts" / "design_docs.py")
        real_git, skipped = mod.git, []

        def blind_first_fetch(root, *args, stdin=None):
            if args[:1] == ("fetch",) and not skipped:
                skipped.append(args)
                return subprocess.CompletedProcess(args, 0, "", "")
            return real_git(root, *args, stdin=stdin)

        self.assertEqual(self.p.dd("reserve", "--remote", "origin").stdout.strip(), "0004")
        git(clone, "update-ref", "-d", "refs/design-docs/records/0003")  # it forgets its own, too
        mod.git = blind_first_fetch
        self.assertEqual(mod.reserve(clone, "records", "origin"), "0005")

    def test_new_writes_a_numbered_record_that_passes(self):
        out = self.p.dd("new", "Use SQLite for local storage", "--area", "core")
        self.assertEqual(out.returncode, 0, out.stderr)
        path = self.p.design / "0002-use-sqlite-for-local-storage.md"
        self.assertEqual(out.stdout.strip(), "docs/design/0002-use-sqlite-for-local-storage.md")
        text = path.read_text()
        self.assertIn("# 0002. Use SQLite for local storage", text)
        self.assertIn("area: core", text)
        self.assertIn(f"date: {datetime.date.today().isoformat()}", text)
        self.assertIn("- **Status:** Proposed", text)
        self.assertClean()

    def test_renumber_moves_a_collision_and_fixes_its_links(self):
        self.p.record("0002", "use-postgres")
        self.p.record("0002", "use-sqlite", extra='related: ["0001"]\n')
        (self.p.design / "0001-record-design-decisions.md").write_text(
            (self.p.design / "0001-record-design-decisions.md").read_text()
            + "\nSee [0002](0002-use-sqlite.md).\n")
        out = self.p.dd("renumber", "docs/design/0002-use-sqlite.md")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue((self.p.design / "0003-use-sqlite.md").exists())
        self.assertIn("# 0003. ", (self.p.design / "0003-use-sqlite.md").read_text())
        self.assertIn("[0003](0003-use-sqlite.md)", (self.p.design / "0001-record-design-decisions.md").read_text())
        self.assertNotIn("README.md:", out.stdout)
        self.assertClean()


class Links(Base):
    def test_status_and_index_are_worked_out_from_forward_links(self):
        self.p.record("0002", "amend-the-first", extra='amends: ["0001"]\n')
        self.p.record("0003", "replace-the-second", extra='supersedes: ["0002"]\n')
        self.p.sync()
        self.assertClean()
        first = (self.p.design / "0001-record-design-decisions.md").read_text()
        self.assertIn("- **Status:** Accepted (amended by [0002](0002-amend-the-first.md))", first)
        second = (self.p.design / "0002-amend-the-first.md").read_text()
        self.assertIn("- **Status:** Superseded by [0003](0003-replace-the-second.md)", second)
        readme = (self.p.design / "README.md").read_text()
        last = readme.index("### Superseded and rejected")
        self.assertGreater(readme.index("| [0002]"), last)
        self.assertLess(readme.index("| [0003]"), last)

    def test_a_link_can_say_what_it_changed_and_both_records_show_it(self):
        self.p.record("0002", "renumber-things", extra='amends: ["0001 (how numbers are picked, see 0001)"]\n')
        self.p.sync()
        self.assertClean()
        self.assertIn("- **Status:** Accepted (amended by [0002](0002-renumber-things.md): how numbers are picked, "
                      "see [0001](0001-record-design-decisions.md))",
                      (self.p.design / "0001-record-design-decisions.md").read_text())
        self.assertIn("- **Amends:** [0001](0001-record-design-decisions.md) (how numbers are picked, see "
                      "[0001](0001-record-design-decisions.md))", (self.p.design / "0002-renumber-things.md").read_text())
        readme = (self.p.design / "README.md").read_text()
        self.assertIn("| Accepted (amended by 0002) |", readme)  # the index keeps it short

    def test_long_link_lists_go_on_lines_of_their_own(self):
        self.p.record("0002", "first-part")
        self.p.record("0003", "second-part")
        self.p.record("0004", "both", extra="amends:\n  - \"0002 (a long note about the first part of it)\"\n"
                                            "  - \"0003 (a long note about the second part of it)\"\n")
        self.p.sync()
        self.assertClean()
        mod = load(self.p.script)
        front = mod.parse_front((self.p.design / "0004-both.md").read_text())[0]
        self.assertEqual(front["amends"], ["0002 (a long note about the first part of it)",
                                           "0003 (a long note about the second part of it)"])
        dumped = mod.dump_front(front, mod.RECORD_KEYS)
        self.assertIn('amends:\n  - "0002 (a long note about the first part of it)"\n', dumped)
        self.assertEqual(mod.parse_front(dumped + "\n# 0004. Both\n")[0], front)

    def test_record_numbers_are_quoted_so_yaml_readers_keep_them(self):
        self.p.record("0002", "amend-it", extra="amends: [0001]\n")
        self.p.sync()
        self.assertError('quote 0001 in amends ("0001")')

    def test_a_list_can_start_at_the_margin(self):
        self.p.record("0002", "amend-it", extra='amends:\n- "0001 (the numbering)"\n')
        self.p.sync()
        self.assertClean()

    def test_a_link_note_goes_in_brackets(self):
        self.p.record("0002", "amend-it", extra='amends: ["0001 how numbers are picked"]\n')
        self.p.sync()
        self.assertError("write a record number, with any note in brackets")

    def test_a_proposal_changes_nothing_until_it_is_accepted(self):
        self.p.record("0002", "maybe-replace", status="Proposed", extra='supersedes: ["0001"]\n')
        self.p.sync()
        self.assertClean()
        self.assertIn("- **Status:** Accepted\n", (self.p.design / "0001-record-design-decisions.md").read_text())
        self.assertIn("- **Would supersede:** [0001]", (self.p.design / "0002-maybe-replace.md").read_text())

    def test_a_link_to_a_record_that_does_not_exist_fails(self):
        self.p.record("0002", "amend-nothing", extra='amends: ["0999"]\n')
        self.p.sync()
        self.assertError("amends lists 0999, which doesn't exist")

    def test_a_hand_edited_generated_block_fails_until_sync(self):
        first = self.p.design / "0001-record-design-decisions.md"
        first.write_text(first.read_text().replace("- **Status:** Accepted", "- **Status:** Rejected"))
        self.assertError("0001-record-design-decisions.md is out of date")
        self.p.sync()
        self.assertClean()

    def test_superseded_is_not_written_by_hand(self):
        self.p.record("0002", "old-way", status="Superseded by 0001")
        self.p.sync()
        self.assertError("'Superseded' is worked out")

    def test_a_status_note_needs_brackets_not_a_colon(self):
        self.p.record("0002", "not-needed", status="Rejected: not needed", enforced="")
        self.p.sync()
        self.assertError("put the status's note in brackets")


class Rules(Base):
    def test_an_accepted_record_names_what_enforces_it_and_it_exists(self):
        self.p.record("0002", "no-enforcer", enforced="")
        self.p.record("0003", "missing-test", enforced='["tests/test_nothing.py::test_x"]')
        self.p.record("0004", "missing-name", enforced='["scripts/design_docs.py::no_such_function"]')
        self.p.record("0005", "real-check", enforced='["scripts/design_docs.py::reserve"]')
        self.p.sync()
        errors, _ = self.p.check()
        joined = "\n".join(errors)
        self.assertIn("0002-no-enforcer.md: name what enforces it", joined)
        self.assertIn("tests/test_nothing.py doesn't exist", joined)
        self.assertIn("has no no_such_function", joined)
        self.assertNotIn("0005-real-check", joined)

    def test_a_record_over_the_word_budget_fails(self):
        self.p.record("0002", "long-winded", body="word " * 700)
        self.p.sync()
        self.assertError("0002-long-winded.md is ")

    def test_the_owner_calls_and_as_built_do_not_count_toward_the_budget(self):
        body = "Short.\n\n## The owner's calls (2026-12-01)\n\n" + "word " * 700 + "\n\n## As built (2026-12-02)\n\nx\n"
        self.p.record("0002", "with-calls", body=body)
        self.p.sync()
        self.assertClean()

    def test_rules_today_cite_records_in_effect_and_tests_that_exist(self):
        self.p.record("0002", "old-rule")
        self.p.record("0003", "new-rule", extra='supersedes: ["0002"]\n')
        page = self.p.design / "architecture-core.md"
        text = page.read_text().replace(
            "- _None yet._",
            "- **Rule one.** Why: [0003](0003-new-rule.md). Test: `scripts/design_docs.py::sync`.\n"
            "- **Rule two.** Why: [0002](0002-old-rule.md).\n"
            "- **Rule three, with no reason.**\n"
            "- **Rule four.** Why: [0003](0003-new-rule.md). Test: `tests/test_missing.py`.")
        page.write_text(text)
        self.p.sync()
        errors, _ = self.p.check()
        joined = "\n".join(errors)
        self.assertNotIn("Rule one", joined)
        self.assertIn("a rule cites 0002, which is Superseded by 0003", joined)
        self.assertIn("a rule cites no record", joined)
        self.assertIn("a rule's test is missing (tests/test_missing.py doesn't exist)", joined)

    def test_check_counts_the_rules_without_a_test_and_lists_them_when_asked(self):
        self.p.record("0002", "a-rule")
        page = self.p.design / "architecture-core.md"
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Pinned.** Why: [0002](0002-a-rule.md). Test: `scripts/design_docs.py::sync`.\n"
            "- **Loose.** Why: [0002](0002-a-rule.md)."))
        self.p.sync()
        out = self.p.dd("check").stdout
        self.assertIn("3 rules, 1 without a test", out)
        self.assertIn("1 test-enforced, 1 review-only", out)
        self.assertNotIn("untested:", out)
        listed = self.p.dd("check", "--untested").stdout
        self.assertIn("untested: architecture-core.md: **Loose.**", listed)
        self.assertNotIn("Pinned", listed)

    def test_code_cites_records_that_exist(self):
        self.p.record("0002", "old-rule")
        self.p.record("0003", "new-rule", extra='supersedes: ["0002"]\n')
        self.p.sync()
        (self.p.root / "app.py").write_text("# keeps the device asleep (ADR 0001)\n# old (ADR 0002)\n# ADR 0099\n")
        git(self.p.root, "add", "app.py")
        errors, warnings = self.p.check()
        self.assertTrue(any("ADR 0099 is cited but doesn't exist: app.py:3" in e for e in errors), errors)
        self.assertTrue(any("ADR 0002 (Superseded by 0003) is cited in app.py:2" in w for w in warnings), warnings)
        self.assertFalse(any("0001" in e for e in errors))


class Plans(Base):
    def test_plans_are_listed_by_their_status_and_their_records_link_back(self):
        (self.p.design / "plan-big-change.md").write_text(
            '---\nstatus: open\ndate: 2026-12-01\nrecords: ["0001"]\n---\n\n# Plan: the big change\n\nWhy.\n')
        self.p.sync()
        self.assertClean()
        readme = (self.p.design / "README.md").read_text()
        open_list = readme[readme.index("Open:"): readme.index("Proposed, not started:")]
        self.assertIn("[the big change](plan-big-change.md) (records [0001]", open_list)
        self.assertIn("- **Plan:** [the big change](plan-big-change.md)",
                      (self.p.design / "0001-record-design-decisions.md").read_text())

    def test_a_plan_needs_a_known_status(self):
        (self.p.design / "plan-x.md").write_text('---\nstatus: someday\ndate: 2026-12-01\n---\n\n# Plan: x\n')
        self.p.sync()
        self.assertError("status 'someday' isn't one of")


class Areas(Base):
    def test_an_area_name_starts_with_a_capital_unless_its_first_word_has_its_own(self):
        for slug, title in (("core", "the core"), ("operations", "iOS and tooling")):
            page = self.p.design / f"architecture-{slug}.md"
            page.write_text(re.sub(r"^# Architecture: .*$", f"# Architecture: {title}", page.read_text(), count=1,
                                   flags=re.M))
        self.p.record("0002", "use-postgres")
        self.p.sync()
        self.assertClean()
        readme = (self.p.design / "README.md").read_text()
        self.assertIn("### The core\n", readme)
        self.assertIn("### iOS and tooling\n", readme)
        self.assertIn("- **Area:** [The core](architecture-core.md)", (self.p.design / "0002-use-postgres.md").read_text())



class OldStatusLines(unittest.TestCase):
    """adopt reads who amended or superseded a record from the old status lines, whose shapes vary."""

    def test_the_numbers_listed_after_superseded_by_or_amended_by(self):
        dd = load(KIT / "template" / "scripts" / "design_docs.py")
        cases = [
            ("Superseded by", "Superseded by [0164](a.md) on 2026-12-12, which states the current design "
             "([0163](b.md)). It was Accepted (amended by [0042](c.md), [0044](d.md): a note; [0096](e.md): another)",
             ["0164"]),
            ("Superseded by", "Superseded by [0108](a.md) (2026-12-06: the token is gone; a connector sends its own). "
             "Before that: Accepted, amended by [0028](b.md) (a note); [0097](c.md): another", ["0108"]),
            ("amended by", "Accepted; its name amended by [0020](a.md) (a note); [0110](b.md): another", ["0020", "0110"]),
            ("amended by", "Accepted (amended by [0100](a.md): a note; [0103](b.md): another; [0104](c.md): a third)",
             ["0100", "0103", "0104"]),
            ("amended by", "Accepted (amended by 0016, 0028, 0096 and 0107)", ["0016", "0028", "0096", "0107"]),
            ("amended by", "Accepted; one part amended by [0016](a.md) (a note); another part amended by [0125](b.md)",
             ["0016", "0125"]),
        ]
        for phrase, text, want in cases:
            with self.subTest(text=text[:40]):
                self.assertEqual([n for n, _ in dd._mentions_after(phrase, text)], want)

    def test_what_a_status_says_each_record_changed(self):
        dd = load(KIT / "template" / "scripts" / "design_docs.py")
        said = dd._mentions_after("amended by", 'Accepted; "opt-in" import amended by [0016](a.md) (scope now '
                                                "default); the floor amended by [0125](b.md); [0130](c.md): a note")
        self.assertEqual(said, [("0016", '"opt-in" import — scope now default'), ("0125", "the floor"),
                                ("0130", "a note")])

V1_README = """# Design documents

Intro.

## Plans

Open:

- [plan-big.md](plan-big.md): the big change (0002–0003). Phase 1 is built.

Proposed, not started:

- None yet.

Finished:

- None yet.

## Index

Each record is listed once.

### Core

How it works: [architecture-core.md](architecture-core.md).

| # | Decision | Status |
|---|---|---|
| [0001](0001-first.md) | The first decision, as the index puts it | Accepted (amended by 0002) |
| [0002](0002-second.md) | Second | Accepted |
| [0005](0005-fifth.md) | Fifth | Accepted |

### Operations

How it works: [architecture-operations.md](architecture-operations.md).

| # | Decision | Status |
|---|---|---|

### Superseded and rejected

| # | Decision | Status |
|---|---|---|
| [0003](0003-third.md) | Third | Superseded by [0005](0005-fifth.md) |
| [0004](0004-fourth.md) | Fourth | Rejected: not needed (see [0005](0005-fifth.md)) |

## Adding a decision

1. Copy the template to the next number.
"""


class Adopt(unittest.TestCase):
    def test_an_old_layout_moves_to_front_matter_and_generated_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root / "docs" / "design"
            d.mkdir(parents=True)
            (root / "scripts").mkdir()
            (root / "scripts" / "design_docs.py").write_text((KIT / "template/scripts/design_docs.py").read_text())
            (d / "architecture.md").write_text(
                "# Architecture\n\n| Area | What |\n|---|---|\n| [Core](architecture-core.md) | main |\n"
                "| [Operations](architecture-operations.md) | tooling |\n")
            for slug in ("core", "operations"):
                (d / f"architecture-{slug}.md").write_text(
                    f"# Architecture: {slug.capitalize()}\n\nPart of the [overview](architecture.md).\n\n"
                    "## Components\n\n| A | B |\n|---|---|\n")
            (d / "README.md").write_text(V1_README)
            heads = {
                "0001-first.md": "# 0001. The first decision\n\n- **Status:** Accepted; its first part amended by "
                                 "[0002](0002-second.md) (a note that names 0004); its second part amended by "
                                 "[0005](0005-fifth.md)\n- **Date:** 2026-11-01\n",
                "0002-second.md": "# 0002. Second\n\n- **Status:** Accepted\n- **Date:** 2026-11-02\n"
                                  "- **Builds on:**\n  - [0001](0001-first.md)\n"
                                  "- **Supersedes:** [0001](0001-first.md) (only how it names things)\n",
                "0003-third.md": "# 0003. Third\n\n- **Status:** Superseded by [0005](0005-fifth.md)\n"
                                 "- **Date:** 2026-11-03\n",
                "0004-fourth.md": "# 0004. Fourth\n\n- **Status:** Rejected: not needed (see [0005](0005-fifth.md))\n"
                                  "- **Date:** 2026-11-04\n",
                "0005-fifth.md": "# 0005. Fifth\n\n- **Status:** Accepted\n- **Date:** 2026-11-05\n"
                                 "- **Supersedes:** [0003](0003-third.md) (consolidated per [0002](0002-second.md))\n"
                                 "- **Informs:** [0001](0001-first.md)\n",
            }
            for name, head in heads.items():
                (d / name).write_text(head + "\n## Context\n\nWhy it was needed.\n")
            (d / "plan-big.md").write_text(
                "# Plan: the big change\n\n- **Status:** approved by the owner\n- **Date:** 2026-11-02\n"
                "- **Records:**\n  - [0002](0002-second.md): one part\n  - [0003](0003-third.md): another\n")
            (d / "plan-small.md").write_text(
                "# Plan: a small change\n\n- **Status:** proposed\n- **Date:** 2026-11-05\n"
                "- **Record:** [0005](0005-fifth.md). It holds the reasons.\n")

            out = run(PY, root / "scripts" / "design_docs.py", "adopt", cwd=root)
            self.assertIn("5 records moved to front matter", out.stdout)
            mod = load(root / "scripts" / "design_docs.py")
            errors, _ = mod.check(root)
            self.assertEqual(errors, [])

            second = (d / "0002-second.md").read_text()
            self.assertIn('builds-on: ["0001"]', second)
            self.assertIn('amends: ["0001 (only how it names things)"]', second)  # its Supersedes kept 0001 in effect
            first = (d / "0001-first.md").read_text()
            self.assertIn("status: Accepted\n", first)
            self.assertIn("- **Status:** Accepted (amended by [0002](0002-second.md): only how it names things; "
                          "[0005](0005-fifth.md): its second part)", first)  # 0005's note comes from 0001's status
            self.assertNotIn("supersedes", second)  # its "Supersedes" left 0001 in effect, so it amends it
            self.assertIn("'Supersedes' lines became amends, because the older record stayed in effect: 0002→0001",
                          out.stdout)
            self.assertIn("summary: The first decision, as the index puts it\n---\n\n# 0001.", (d / "0001-first.md").read_text())
            third = (d / "0003-third.md").read_text()
            self.assertIn("status: Accepted\n", third)
            self.assertIn("area: core", third)  # its successor's area
            self.assertIn("- **Status:** Superseded by [0005](0005-fifth.md): consolidated per "
                          "[0002](0002-second.md)\n", third)
            fourth = (d / "0004-fourth.md").read_text()
            self.assertIn("status: Rejected — not needed (see 0005)", fourth)
            self.assertIn("- **Status:** Rejected — not needed (see [0005](0005-fifth.md))", fourth)
            self.assertIn("area: core", fourth)  # the area of the record its status names
            fifth = (d / "0005-fifth.md").read_text()
            self.assertIn('supersedes: ["0003 (consolidated per 0002)"]', fifth)  # not 0002, named in a note
            self.assertIn("- **Supersedes:** [0003](0003-third.md) (consolidated per [0002](0002-second.md))", fifth)
            self.assertNotIn("0004", (d / "0004-fourth.md").read_text().split("---")[1].replace("0004-", ""))
            self.assertIn('related: ["0001"]', fifth)
            plan = (d / "plan-big.md").read_text()
            self.assertTrue(plan.startswith('---\nstatus: open\ndate: 2026-11-02\nsummary: Phase 1 is built.\n'), plan)
            self.assertIn('records: ["0002", "0003"]', plan)
            self.assertIn('records: ["0005"]', (d / "plan-small.md").read_text())
            self.assertIn("plan-small.md wasn't listed under Plans; it's marked proposed", out.stdout)
            readme = (d / "README.md").read_text()
            self.assertIn("## Adding a decision", readme)
            self.assertIn("Each record is listed once.", readme)
            self.assertEqual(len(re.findall(r"BEGIN GENERATED (plans|index)", readme)), 2)
            self.assertIn("## Rules today", (d / "architecture-core.md").read_text())
            # the rules apply from the day after the newest record converted (0005, 2026-11-05)
            self.assertIn('STRICT_FROM = "2026-11-06"', (root / "scripts" / "design_docs.py").read_text())

    def test_a_part_superseded_in_a_status_leaves_the_record_in_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = ("| [0001](0001-first.md) | First | Accepted (amended by 0002) |\n"
                    "| [0002](0002-second.md) | Second | Accepted |\n"
                    "| [0003](0003-third.md) | Third | Accepted |\n"
                    "| [0004](0004-fourth.md) | Fourth | Accepted |\n")
            d = old_project(root, rows, {
                # The newer record says "Supersedes" too.
                "0001-first.md": "# 0001. First\n\n- **Status:** Accepted; its hosting superseded by "
                                 "[0002](0002-second.md) once the server exists\n- **Date:** 2026-11-01\n",
                "0002-second.md": "# 0002. Second\n\n- **Status:** Accepted\n- **Date:** 2026-11-02\n"
                                  "- **Supersedes:** the hosting part of [0001](0001-first.md)\n",
                # Only the older record's status says so.
                "0003-third.md": "# 0003. Third\n\n- **Status:** Accepted; its name superseded by "
                                 "[0004](0004-fourth.md)\n- **Date:** 2026-11-03\n",
                "0004-fourth.md": "# 0004. Fourth\n\n- **Status:** Accepted\n- **Date:** 2026-11-04\n",
            })
            out = run(PY, root / "scripts" / "design_docs.py", "adopt", cwd=root)
            errors, _ = load(root / "scripts" / "design_docs.py").check(root)
            self.assertEqual(errors, [])
            second = (d / "0002-second.md").read_text()
            self.assertNotIn("supersedes", second.split("---")[1])
            self.assertIn('amends: ["0001', second)
            self.assertIn('amends: ["0003 (its name)"]', (d / "0004-fourth.md").read_text())
            self.assertIn("status: Accepted\n", (d / "0001-first.md").read_text())  # its own status, without the part
            self.assertIn("- **Status:** Accepted (amended by [0002](0002-second.md)", (d / "0001-first.md").read_text())
            self.assertIn("- **Status:** Accepted (amended by [0004](0004-fourth.md): its name)",
                          (d / "0003-third.md").read_text())
            readme = (d / "README.md").read_text()
            core = readme[readme.index("### Core"): readme.index("### Operations")]
            self.assertIn("[0001]", core)
            self.assertIn("[0003]", core)
            self.assertNotIn("[0001]", readme[readme.index("### Superseded and rejected"):])
            self.assertIn("'Supersedes' lines became amends, because the older record stayed in effect: 0002→0001",
                          out.stdout)
            self.assertIn("1 statuses said only a part was superseded, so the newer record amends the older one: "
                          "0004→0003", out.stdout)

    def test_a_note_in_a_status_is_only_what_it_says_about_that_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = "".join(f"| [{n}]({n}-r.md) | R{n} | Accepted |\n" for n in ("0001", "0002", "0003", "0004"))
            d = old_project(root, rows, {
                # "Amended by" starts a sentence after a closed bracket: nothing before it is about 0004.
                "0001-r.md": "# 0001. R0001\n\n- **Status:** Accepted (2026-11-01), built in phase 1 ([see the "
                             "update](#update)). Amended by [0004](0004-r.md): one change.\n- **Date:** 2026-11-01\n",
                # "…, and by" and "; by" carry the list on.
                "0002-r.md": "# 0002. R0002\n\n- **Status:** Accepted (amended by [0003](0003-r.md): a change, and "
                             "by [0004](0004-r.md): another; by [0001](0001-r.md): an older one)\n"
                             "- **Date:** 2026-11-02\n",
                "0003-r.md": "# 0003. R0003\n\n- **Status:** Accepted\n- **Date:** 2026-11-03\n",
                "0004-r.md": "# 0004. R0004\n\n- **Status:** Accepted\n- **Date:** 2026-11-04\n",
            })
            run(PY, root / "scripts" / "design_docs.py", "adopt", cwd=root)
            errors, _ = load(root / "scripts" / "design_docs.py").check(root)
            self.assertEqual(errors, [])
            self.assertIn('amends: ["0001 (one change.)", "0002 (another)"]', (d / "0004-r.md").read_text())
            self.assertIn('amends: ["0002 (a change)"]', (d / "0003-r.md").read_text())
            self.assertIn('amends: ["0002 (an older one)"]', (d / "0001-r.md").read_text())

    def test_adopt_reports_what_a_status_said_besides_its_amendments(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = "".join(f"| [{n}]({n}-r.md) | R{n} | Accepted |\n" for n in ("0001", "0002"))
            old_project(root, rows, {
                "0001-r.md": "# 0001. R0001\n\n- **Status:** Accepted (amended by [0002](0002-r.md): a change); on "
                             "hold since 2026-11-05, waiting on a vendor\n- **Date:** 2026-11-01\n",
                "0002-r.md": "# 0002. R0002\n\n- **Status:** Accepted\n- **Date:** 2026-11-02\n",
            })
            out = run(PY, root / "scripts" / "design_docs.py", "adopt", cwd=root).stdout
            self.assertIn("0001 (on hold since 2026-11-05, waiting on a vendor)", out)
            self.assertNotIn("0002 (", out.split("kept only their first word")[-1])

    def test_records_written_the_day_it_runs_keep_the_old_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            today = datetime.date.today()
            tomorrow = (today + datetime.timedelta(days=1)).isoformat()
            long = " ".join(["word"] * 700)
            d = old_project(root, "| [0001](0001-first.md) | First | Accepted |\n", {
                "0001-first.md": f"# 0001. First\n\n- **Status:** Accepted\n- **Date:** {today.isoformat()}\n\n"
                                 f"{long}\n",
            })
            run(PY, root / "scripts" / "design_docs.py", "adopt", cwd=root)
            script = root / "scripts" / "design_docs.py"
            self.assertIn(f'STRICT_FROM = "{tomorrow}"', script.read_text())
            errors, _ = load(script).check(root)
            self.assertEqual(errors, [])  # 700 words and no enforced-by, but written before the rules
            (d / "0002-second.md").write_text(f"---\nstatus: Accepted\ndate: {tomorrow}\narea: core\n"
                                              f'enforced-by: ["review"]\n---\n\n# 0002. Second\n\n{long}\n')
            run(PY, script, "sync", cwd=root)
            errors, _ = load(script).check(root)
            self.assertTrue(any(e.startswith("0002-second.md is 70") for e in errors), errors)


def old_project(root: Path, rows: str, heads: dict) -> Path:
    """A project in the old layout: Core and Operations area pages (titled in lower case, as some projects do),
    a README index with these rows under Core, and records with header bullets."""
    d = root / "docs" / "design"
    d.mkdir(parents=True)
    (root / "scripts").mkdir()
    (root / "scripts" / "design_docs.py").write_text((KIT / "template/scripts/design_docs.py").read_text())
    (d / "architecture.md").write_text(
        "# Architecture\n\n| Area | What |\n|---|---|\n| [Core](architecture-core.md) | main |\n"
        "| [Operations](architecture-operations.md) | tooling |\n")
    for slug in ("core", "operations"):
        (d / f"architecture-{slug}.md").write_text(
            f"# Architecture: {slug}\n\nPart of the [overview](architecture.md).\n\n## Components\n\n| A | B |\n|---|---|\n")
    table = "| # | Decision | Status |\n|---|---|---|\n"
    (d / "README.md").write_text(
        "# Design documents\n\n## Plans\n\nOpen:\n\n- None yet.\n\n## Index\n\nEach record is listed once.\n\n"
        f"### Core\n\nHow it works: [architecture-core.md](architecture-core.md).\n\n{table}{rows}\n"
        f"### Operations\n\nHow it works: [architecture-operations.md](architecture-operations.md).\n\n{table}\n"
        f"### Superseded and rejected\n\n{table}\n")
    for name, head in heads.items():
        (d / name).write_text(head + "\n## Context\n\nWhy it was needed.\n")
    return d


class AlignmentAndFixes(Base):
    def test_small_call_passes_without_a_record_and_still_checks_tests(self):
        page = self.p.design / "architecture-core.md"
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Sort lists by name first.** Call (2026-12-14): owner preference. Test: `scripts/design_docs.py::sync`.\n"
            "- **Bad test on call.** Call (2026-12-14): owner preference. Test: `tests/missing.py`."))
        self.p.sync()
        errors, _ = self.p.check()
        joined = "\n".join(errors)
        self.assertNotIn("Sort lists by name first", joined)
        self.assertIn("a rule's test is missing (tests/missing.py doesn't exist)", joined)

    def test_a_proposed_record_can_be_cited_in_rules_today_and_in_code(self):
        # A Proposed record whose first part is built and running is cited where it applies (as in 2.1).
        self.p.record("0002", "not-built-yet", status="Proposed", enforced="", rule="")
        page = self.p.design / "architecture-core.md"
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Not shipped yet.** Why: [0002](0002-not-built-yet.md)."))
        (self.p.root / "draft_app.py").write_text("# (ADR 0002)\n")
        self.p.sync()
        errors, warnings = self.p.check()
        self.assertFalse(any("0002" in e for e in errors), errors)
        self.assertFalse(any("ADR 0002" in w for w in warnings), warnings)

    def test_a_proposed_record_stays_under_its_area_when_only_accepted_ones_may_be_cited(self):
        # IN_EFFECT says what may be cited; it doesn't decide where the index lists a record.
        self.p.script.write_text(self.p.script.read_text().replace(
            'IN_EFFECT = ("proposed", "accepted")', 'IN_EFFECT = ("accepted",)'))
        self.p.record("0002", "not-built-yet", status="Proposed", enforced="", rule="")
        self.p.sync()
        readme = (self.p.design / "README.md").read_text()
        ended = readme.split("### Superseded and rejected", 1)[1]
        self.assertIn("0002", readme.split("### Superseded and rejected", 1)[0])
        self.assertNotIn("0002", ended)

    def test_accepted_record_must_appear_in_rules_today_or_declare_rule_none(self):
        self.p.record("0002", "orphan", rule="")
        self.p.record("0003", "one-off", rule='"none (one-time migration)"')
        self.p.record("0004", "bad-opt-out", rule='"none"')
        self.p.sync()
        errors, _ = self.p.check()
        joined = "\n".join(errors)
        self.assertIn("0002-orphan.md: accepted record isn't cited in any area's Rules today", joined)
        self.assertNotIn("0003-one-off", joined)
        self.assertIn("0004-bad-opt-out.md: rule 'none' must be \"none (<reason>)\"", joined)

    def test_bare_review_fails_and_commented_out_test_fails(self):
        (self.p.root / "sample_tests.py").write_text("# def test_disabled(): pass\ndef test_live(): pass\n")
        self.p.record("0002", "bare-review", enforced='["review"]')
        self.p.record("0003", "commented-test", enforced='["sample_tests.py::test_disabled"]')
        self.p.record("0004", "live-test", enforced='["sample_tests.py::test_live"]')
        self.p.sync()
        errors, _ = self.p.check()
        joined = "\n".join(errors)
        self.assertIn('0002-bare-review.md: enforced-by names \'review\', but give a reason in brackets', joined)
        self.assertIn("0003-commented-test.md: enforced-by names 'sample_tests.py::test_disabled', but sample_tests.py has no test_disabled", joined)
        self.assertNotIn("0004-live-test", joined)

    def test_a_rule_citing_an_amended_record_needn_t_cite_the_amendment(self):
        # An amendment changes one part of a record, not every rule that cites it.
        self.p.record("0002", "base-rule", rule="")
        self.p.record("0003", "amend-rule", extra='amends: ["0002 (stricter limit)"]\n', rule="")
        page = self.p.design / "architecture-core.md"
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Base rule.** Why: [0002](0002-base-rule.md)."))
        self.p.sync()
        errors, _ = self.p.check()
        self.assertFalse(any("amended by" in e for e in errors), errors)
        # 0003 still needs a rule of its own somewhere, or rule: none (...).
        page.write_text(page.read_text().replace(
            "Why: [0002](0002-base-rule.md).",
            "Why: [0002](0002-base-rule.md), [0003](0003-amend-rule.md)."))
        self.assertClean()

    def test_a_date_after_a_citation_is_not_a_record_number(self):
        (self.p.root / "app.py").write_text("# sent before the charger ramped up (ADR 0001, 2026-12-02 and later)\n"
                                            "# ADRs 0001, 0001 and 0001\n")
        errors, _ = self.p.check()
        self.assertFalse(any("2026" in e for e in errors), errors)

    def test_generated_blocks_do_not_count_toward_a_pages_words(self):
        page = self.p.design / "architecture-core.md"
        filler = "<!-- BEGIN GENERATED records: written by sync -->\n" + "word " * 5000 + "\n<!-- END GENERATED records -->\n"
        page.write_text(page.read_text() + "\n" + filler)
        _, warnings = self.p.check()
        self.assertFalse(any("architecture-core.md is" in w for w in warnings), warnings)

    def test_many_amendments_ask_for_no_consolidating_record(self):
        # Rules today hold the current design, so a much-amended record needs no record that rewrites it.
        self.p.record("0002", "base")
        self.p.record("0003", "amend-1", extra='amends: ["0002"]\n')
        self.p.record("0004", "amend-2", extra='amends: ["0002"]\n')
        self.p.record("0005", "amend-3", extra='amends: ["0002"]\n')
        self.p.sync()
        errors, warnings = self.p.check()
        self.assertEqual(errors, [])
        self.assertFalse(any("amended" in w for w in warnings), warnings)

    def test_link_number_mismatch_in_rules_today_fails(self):
        self.p.record("0002", "real")
        page = self.p.design / "architecture-core.md"
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Mismatched link.** Why: [0001](0002-real.md)."))
        self.p.sync()
        self.assertError("link [0001](0002-real.md) doesn't match the file's number 0002")

    def test_supersedes_three_cycle_and_amends_supersedes_overlap_fail(self):
        self.p.record("0002", "a", extra='supersedes: ["0004"]\n')
        self.p.record("0003", "b", extra='supersedes: ["0002"]\n')
        self.p.record("0004", "c", extra='supersedes: ["0003"]\n')
        self.p.record("0005", "both", extra='amends: ["0001"]\nsupersedes: ["0001"]\n')
        self.p.sync()
        errors, _ = self.p.check()
        joined = "\n".join(errors)
        self.assertIn("supersedes cycle:", joined)
        self.assertIn("0001 listed under both amends and supersedes", joined)

    def test_section_scoped_word_count_cannot_be_bypassed_by_early_as_built(self):
        body = "## As built (2026-12-01)\n\nBuilt.\n\n## Decision\n\n" + "word " * 650
        self.p.record("0002", "sneaky-long", body=body)
        self.p.sync()
        self.assertError("0002-sneaky-long.md is ")

    def test_untracked_files_and_multi_citations_are_checked(self):
        self.p.record("0002", "second")
        self.p.sync()
        # Untracked file (not git-added) with ADR-0002 and multi-citation ADRs 0001, 0099
        (self.p.root / "new_untracked.py").write_text("# ADR-0002\n# ADRs 0001, 0099\n")
        errors, _ = self.p.check()
        self.assertTrue(any("ADR 0099 is cited but doesn't exist: new_untracked.py:2" in e for e in errors), errors)
        self.assertFalse(any("0002" in e for e in errors))

    def test_four_digit_records_above_0999_linkify_without_matching_years(self):
        self.p.record("1000", "thousandth", extra='amends: ["0001 (see 1000 in 2026)"]\n')
        self.p.sync()
        self.assertClean()
        first = (self.p.design / "0001-record-design-decisions.md").read_text()
        self.assertIn("[1000](1000-thousandth.md): see [1000](1000-thousandth.md) in 2026", first)

    def test_plan_coherence_checks_date_and_finished_proposed_records(self):
        self.p.record("0002", "still-proposed", status="Proposed", enforced="", rule="")
        (self.p.design / "plan-bad.md").write_text(
            '---\nstatus: finished\ndate: 2026-99\nrecords: ["0002"]\n---\n\n# Plan: bad\n')
        (self.p.design / "plan-done.md").write_text(
            '---\nstatus: open\ndate: 2026-12-01\nrecords: ["0001"]\n---\n\n# Plan: done\n')
        self.p.sync()
        errors, warnings = self.p.check()
        joined = "\n".join(errors)
        self.assertIn("plan-bad.md: date '2026-99' isn't YYYY-MM-DD", joined)
        self.assertIn("plan-bad.md: finished plan still lists Proposed record 0002", joined)
        self.assertTrue(any("plan-done.md is open but has no Proposed records left" in w for w in warnings), warnings)

    def test_html_comment_in_architecture_overview_does_not_create_phantom_area(self):
        arch = self.p.design / "architecture.md"
        arch.write_text(arch.read_text() + "\n<!-- Example: [Ghost](architecture-ghost.md) -->\n")
        self.assertClean()

    def test_split_handles_escaped_trailing_backslash(self):
        mod = load(self.p.script)
        self.assertEqual(mod._split(r'"foo\\", "bar"'), [r'"foo\\"', '"bar"'])


class ContextAndDiff(Base):
    def test_area_paths_generate_claude_rules_and_power_context_command(self):
        page = self.p.design / "architecture-core.md"
        page.write_text('---\npaths: ["src/core/**"]\n---\n\n' + page.read_text())
        self.p.record(
            "0002", "never-wake",
            body="In the context of devices, we decided never to wake implicitly.\n\n## Context\n\nDetails.\n",
            enforced='["tests/test_core.py::test_sleep"]',
            rule="",
        )
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Never wake implicitly.** Why: [0002](0002-never-wake.md). Test: `tests/test_core.py::test_sleep`."))
        (self.p.root / "src" / "core").mkdir(parents=True)
        (self.p.root / "src" / "core" / "worker.py").write_text("# Keep asleep (ADR 0002)\n")
        (self.p.root / "tests").mkdir(exist_ok=True)
        (self.p.root / "tests" / "test_core.py").write_text("def test_sleep():\n    assert True\n")
        self.p.sync()
        self.assertClean()
        rule_file = self.p.root / ".claude" / "rules" / "design-core.md"
        self.assertFalse(rule_file.exists())         # off by default: SYNC_CLAUDE_RULES = False

        # turned on, sync generates .claude/rules/design-core.md pointing at the page
        self.p.script.write_text(self.p.script.read_text().replace("SYNC_CLAUDE_RULES = False", "SYNC_CLAUDE_RULES = True"))
        self.p.sync()
        self.assertClean()
        self.assertTrue(rule_file.is_file())
        rule_text = rule_file.read_text()
        self.assertIn('"src/core/**"', rule_text)
        self.assertIn("docs/design/architecture-core.md", rule_text)

        # context command returns matching area rules, cited ADR Y-statement, and enforced-by records
        out = self.p.dd("context", "src/core/worker.py", "tests/test_core.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Area: Core", out.stdout)
        self.assertIn("Never wake implicitly.", out.stdout)
        self.assertIn("In the context of devices, we decided never to wake implicitly.", out.stdout)
        self.assertIn("Decisions pinned by these tests/checks", out.stdout)

        # JSON output is valid and structured
        jout = self.p.dd("context", "src/core/worker.py", "--json")
        data = json.loads(jout.stdout)
        self.assertEqual(data["areas"][0]["slug"], "core")
        self.assertEqual(data["cited_records"][0]["num"], "0002")

    def test_check_diff_and_json_output_summarize_human_review_signals(self):
        page = self.p.design / "architecture-core.md"
        page.write_text('---\npaths: ["src/core/**"]\n---\n\n' + page.read_text())
        self.p.sync()
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "initial")

        # Now add a Call, a rule opt-out, a review-only enforcer, and a code file citing ADR 0001
        self.p.record("0002", "copy-tweak", enforced='["review (visual copy)"]', rule='"none (one-time tweak)"')
        page.write_text(page.read_text().replace(
            "- _None yet._",
            "- **Use concise labels.** Call (2026-12-14): owner preference."))
        (self.p.root / "src" / "core").mkdir(parents=True)
        (self.p.root / "src" / "core" / "ui.py").write_text("# (ADR 0001)\n")
        self.p.sync()

        out = self.p.dd("check", "--diff", "HEAD")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("Alignment summary vs HEAD:", out.stdout)
        self.assertIn("Areas touched: Core", out.stdout)
        self.assertIn("New Call entries:", out.stdout)
        self.assertIn("New rule opt-outs:", out.stdout)
        self.assertIn("New review-only enforcers:", out.stdout)

        jout = self.p.dd("check", "--diff", "HEAD", "--json")
        self.assertEqual(jout.returncode, 0, jout.stdout + jout.stderr)
        payload = json.loads(jout.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["diff"]["new_calls"]), 1)
        self.assertEqual(len(payload["diff"]["new_opt_outs"]), 1)
        self.assertEqual(len(payload["diff"]["new_reviews"]), 1)


class ParallelAgents(Base):
    def test_draft_and_finalize_workflow_for_offline_agents(self):
        out = self.p.dd("new", "Use SQLite offline", "--area", "core", "--draft")
        self.assertEqual(out.returncode, 0, out.stderr)
        draft = self.p.design / "draft-use-sqlite-offline.md"
        self.assertTrue(draft.is_file())
        self.assertIn("# DRAFT. Use SQLite offline", draft.read_text())

        # check fails on unfinalized draft unless --allow-drafts is passed
        self.assertError("draft-use-sqlite-offline.md is an unfinalized draft")
        ok_offline = self.p.dd("check", "--allow-drafts")
        self.assertEqual(ok_offline.returncode, 0, ok_offline.stdout + ok_offline.stderr)

        # finalize claims the real number, renames, updates H1 and syncs
        fin = self.p.dd("finalize", "docs/design/draft-use-sqlite-offline.md")
        self.assertEqual(fin.returncode, 0, fin.stderr)
        self.assertEqual(fin.stdout.strip(), "docs/design/0002-use-sqlite-offline.md")
        self.assertFalse(draft.exists())
        final = self.p.design / "0002-use-sqlite-offline.md"
        self.assertIn("# 0002. Use SQLite offline", final.read_text())
        self.assertClean()

    def test_custom_reserve_ref_prefix(self):
        s = self.p.script.read_text().replace(
            'RESERVE_REF_PREFIX = "refs/design-docs"',
            'RESERVE_REF_PREFIX = "refs/notes/design-docs"',
        )
        self.p.script.write_text(s)
        num = self.p.dd("reserve").stdout.strip()
        self.assertEqual(num, "0002")
        refs = git(self.p.root, "for-each-ref", "--format=%(refname)", "refs/notes/design-docs/records/").stdout
        self.assertIn("refs/notes/design-docs/records/0002", refs)

    def test_merge_driver_resolves_conflicts_inside_generated_blocks_cleanly(self):
        # Wire up the built-in merge driver for docs/design/*.md
        git(self.p.root, "config", "merge.design-docs.driver",
            f"{PY} {self.p.script} merge-driver %O %A %B")
        (self.p.root / ".gitattributes").write_text("docs/design/*.md merge=design-docs\n")
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "base")

        # Branch A adds 0002 amending 0001 and syncs (modifies README.md + 0001 header)
        git(self.p.root, "checkout", "-q", "-b", "branch-a")
        self.p.record("0002", "from-a", extra='amends: ["0001 (branch a)"]\n')
        self.p.sync()
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "add 0002")

        # Branch B (from main) adds 0003 amending 0001 and syncs (modifies same lines in README.md + 0001 header)
        git(self.p.root, "checkout", "-q", "main")
        git(self.p.root, "checkout", "-q", "-b", "branch-b")
        self.p.record("0003", "from-b", extra='amends: ["0001 (branch b)"]\n')
        self.p.sync()
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "add 0003")

        # Merging branch-a into branch-b succeeds with zero conflicts!
        merged = run("git", "-c", "user.name=t", "-c", "user.email=t@localhost",
                     "merge", "--no-edit", "branch-a", cwd=self.p.root, check=False)
        self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)
        self.p.sync()
        self.assertClean()
        first = (self.p.design / "0001-record-design-decisions.md").read_text()
        self.assertIn("[0002](0002-from-a.md)", first)
        self.assertIn("[0003](0003-from-b.md)", first)


if __name__ == "__main__":
    unittest.main()
