"""Integration coverage for the design-docs review findings."""
import json
import tempfile
import unittest
from pathlib import Path

from test_kit import Base, KIT, PY, git, load, old_project, run


def commit(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)


class StagedChecks(Base):
    def test_hook_rejects_bad_index_even_when_worktree_is_good(self):
        page = self.p.design / "README.md"
        clean = page.read_text()
        page.write_text(clean.replace("<!-- BEGIN GENERATED index", "<!-- BROKEN GENERATED index", 1))
        git(self.p.root, "add", "-A")
        page.write_text(clean)
        self.assertEqual(self.p.dd("check").returncode, 0)
        out = run("git", "-c", "user.name=t", "-c", "user.email=t@localhost",
                  "commit", "-qm", "try the broken index", cwd=self.p.root, check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("README.md has no generated index block", out.stdout + out.stderr)

    def test_hook_ignores_unstaged_changes_and_untracked_drafts(self):
        commit(self.p.root, "initial")
        self.assertEqual(self.p.dd("new", "An untracked draft", "--area", "core", "--draft").returncode, 0)
        page = self.p.design / "README.md"
        page.write_text(page.read_text().replace("<!-- BEGIN GENERATED index", "<!-- BROKEN GENERATED index", 1))
        (self.p.root / "hello.txt").write_text("hello\n")
        git(self.p.root, "add", "hello.txt")
        git(self.p.root, "commit", "-qm", "add hello.txt")
        self.assertEqual(git(self.p.root, "show", "HEAD:hello.txt").stdout, "hello\n")

    def test_staged_checks_use_the_index_for_python_references_and_diff(self):
        commit(self.p.root, "initial")
        check = self.p.root / "test_sample.py"
        check.write_text('NOTE = "test_real"\n')
        self.p.record("0002", "test-backed", enforced='["test_sample.py::test_real"]')
        self.p.sync()
        git(self.p.root, "add", "-A")
        check.write_text("def test_real():\n    assert True\n")
        out = self.p.dd("check", "--staged", "--diff", "HEAD", "--json")
        report = json.loads(out.stdout)
        self.assertEqual(out.returncode, 1)
        self.assertIn("test_sample.py has no test_real definition", "\n".join(report["errors"]))
        self.assertIn("test_sample.py", report["diff"]["changed_files"])
        self.assertEqual(self.p.dd("check").returncode, 0)

    def test_history_check_allows_annotations_and_rejects_staged_body_rewrites(self):
        commit(self.p.root, "initial")
        path = self.p.design / "0001-record-design-decisions.md"
        original = path.read_text()
        path.write_text(original + "\n## As built (2026-12-14)\n\nThe kit has been set up.\n")
        accepted = self.p.dd("check", "--history-base", "HEAD")
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        path.write_text(original.replace("Code shows what was built", "History changed"))
        git(self.p.root, "add", str(path))
        path.write_text(original)
        result = self.p.dd("check", "--staged", "--history-base", "HEAD")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Accepted decision text changed", result.stdout)


class DecisionState(Base):
    def test_competing_successors_require_an_accepted_reconciliation(self):
        self.p.record("0002", "retry-once")
        self.p.record("0003", "never-retry", extra='supersedes: ["0002"]\n')
        self.p.record("0004", "retry-twice", extra='supersedes: ["0002"]\n')
        self.p.sync()
        self.assertError("0002 has competing Accepted successors (0003, 0004)")
        self.p.record("0005", "settle-retries", extra='supersedes: ["0003", "0004"]\n')
        self.p.sync()
        self.assertClean()

    def test_proposal_is_never_shown_as_a_current_rule(self):
        self.p.record("0002", "never-retry", status="Proposed")
        page = self.p.design / "architecture-core.md"
        rule = "- **Never retry.** Why: [0002](0002-never-retry.md)."
        original = '---\npaths: ["src/**"]\n---\n\n' + page.read_text()
        page.write_text(original.replace("- _None yet._", rule))
        self.p.sync()
        self.assertError("a current rule cites Proposed record 0002")
        page.write_text(original + "\n## Proposed rules\n\n" + rule + "\n")
        self.p.sync()
        self.assertClean()
        area = json.loads(self.p.dd("context", "src/net.py", "--json").stdout)["areas"][0]
        self.assertEqual(area["rules"], [])
        self.assertEqual(area["proposed_rules"], [rule[2:]])

    def test_cross_area_citation_requires_declaration_and_owning_area_rule(self):
        operations = self.p.design / "architecture-operations.md"
        rule = "- **Retry twice.** Why: [0002](0002-retry-twice.md)."
        self.p.record("0002", "retry-twice", rule="")
        operations.write_text(operations.read_text().replace("\n## Components", f"\n{rule}\n\n## Components"))
        self.p.sync()
        self.assertError("list 'operations' in also-applies-to")
        self.p.record("0002", "retry-twice", rule="", extra='also-applies-to: ["operations"]\n')
        self.p.sync()
        self.assertError("isn't cited in its own area's Rules today")
        core = self.p.design / "architecture-core.md"
        core.write_text(core.read_text().replace("- _None yet._", rule))
        self.p.sync()
        self.assertClean()

    def test_duplicate_active_rule_ids_fail(self):
        page = self.p.design / "architecture-core.md"
        page.write_text(page.read_text().replace("- _None yet._",
                        "- **Retry twice.** Rule ID: `net.retries`. Call (2026-12-14): owner request.\n"
                        "- **Never retry.** Rule ID: `net.retries`. Call (2026-12-14): owner request."))
        self.assertError("duplicate active rule ID 'net.retries'")


class RemoteClaims(Base):
    def setUp(self):
        super().setUp()
        commit(self.p.root, "initial")
        self.remote = self.base / "origin.git"
        run("git", "init", "-q", "--bare", "-b", "main", self.remote)
        git(self.p.root, "remote", "add", "origin", str(self.remote))
        git(self.p.root, "push", "-q", "origin", "main")
        self.clone = self.base / "clone"
        run("git", "clone", "-q", self.remote, self.clone)

    def test_worktree_fetch_during_remote_claim_cannot_confirm_someone_elses_ref(self):
        linked = self.base / "linked"
        git(self.p.root, "worktree", "add", "-qb", "linked", linked)
        mod = load(self.p.script)
        real_git = mod.git
        winner = []

        def interleave(root, *args, stdin=None):
            if args[0] == "push" and not winner:
                ref = "refs/design-docs/records/0002"
                local = git(root, "rev-parse", ref).stdout.strip()
                self.assertEqual(run(PY, self.clone / "scripts" / "design_docs.py", "reserve", "--remote", "origin",
                                     cwd=self.clone).stdout.strip(), "0002")
                pattern = "refs/design-docs/records/*"
                git(linked, "fetch", "-q", "origin", f"+{pattern}:{pattern}")  # an older kit can still do this
                winner.append(git(root, "rev-parse", ref).stdout.strip())
                self.assertNotEqual(local, winner[0])
            return real_git(root, *args, stdin=stdin)

        mod.git = interleave
        self.assertEqual(mod.reserve(self.p.root, "records", "origin"), "0003")
        self.assertEqual(git(self.p.root, "rev-parse", "refs/design-docs/records/0002").stdout.strip(), winner[0])

    def test_old_clone_sees_records_committed_without_remote_claims(self):
        self.assertEqual(self.p.dd("new", "Switch storage", "--area", "core").returncode, 0)
        commit(self.p.root, "record 0002")
        git(self.p.root, "push", "-q", "origin", "main")
        self.assertEqual(run(PY, self.clone / "scripts" / "design_docs.py", "reserve", "--remote", "origin",
                             cwd=self.clone).stdout.strip(), "0003")

    def test_four_digit_width_limit_fails_before_creating_a_file(self):
        git(self.p.root, "update-ref", "refs/design-docs/records/9999", "HEAD")
        result = self.p.dd("new", "Too many records", "--area", "core")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no 4-digit numbers remain", result.stderr)
        self.assertFalse(list(self.p.design.glob("10000-*.md")))


class ReviewAndSetup(Base):
    def test_missing_diff_base_fails_and_base_branch_changes_are_excluded(self):
        commit(self.p.root, "initial")
        git(self.p.root, "switch", "-qc", "topic")
        (self.p.root / "topic.py").write_text("TOPIC = 1\n")
        commit(self.p.root, "topic change")
        git(self.p.root, "switch", "-q", "main")
        (self.p.root / "base.py").write_text("BASE = 1\n")
        commit(self.p.root, "base change")
        git(self.p.root, "switch", "-q", "topic")
        result = self.p.dd("check", "--diff", "main", "--json")
        self.assertEqual(json.loads(result.stdout)["diff"]["changed_files"], ["topic.py"])
        result = self.p.dd("check", "--diff", "missing-branch", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot resolve diff base", json.loads(result.stdout)["errors"][0])

    def test_stale_generated_pointer_is_removed_and_hand_written_rule_is_kept(self):
        page = self.p.design / "architecture-core.md"
        original = page.read_text()
        page.write_text('---\npaths: ["src/**"]\n---\n\n' + original)
        (self.p.design / "settings.json").write_text('{"SYNC_CLAUDE_RULES": true}\n')
        self.p.sync()
        generated = self.p.root / ".claude" / "rules" / "design-core.md"
        manual = generated.with_name("design-hand-written.md")
        manual.write_text("A human instruction.\n")
        self.assertTrue(generated.is_file())
        page.write_text(original)
        self.assertError("is an obsolete generated pointer")
        self.p.sync()
        self.assertFalse(generated.exists())
        self.assertEqual(manual.read_text(), "A human instruction.\n")
        self.assertClean()

    def test_linked_worktree_does_not_install_a_shared_hook(self):
        root = self.base / "plain"
        root.mkdir()
        git(root, "init", "-q", "-b", "main")
        git(root, "commit", "--allow-empty", "-qm", "initial")
        linked = self.base / "linked"
        git(root, "worktree", "add", "-qb", "linked", linked)
        result = run(PY, KIT / "new-project.py", linked, "--name", "Linked")
        self.assertIn("configure it in the primary worktree", result.stdout)
        self.assertFalse((root / ".git" / "hooks" / "pre-commit").exists())

    def test_tracked_hook_leaves_an_existing_hook_manager_active(self):
        root = self.base / "managed"
        root.mkdir()
        git(root, "init", "-q")
        git(root, "config", "core.hooksPath", "custom-hooks")
        result = run(PY, KIT / "new-project.py", root, "--name", "Managed", "--tracked-hook")
        self.assertIn("core.hooksPath already points elsewhere", result.stdout)
        self.assertEqual(git(root, "config", "--get", "core.hooksPath").stdout.strip(), "custom-hooks")
        self.assertFalse((root / ".githooks" / "pre-commit").exists())


class MigrationPreview(unittest.TestCase):
    def test_preview_preserves_notes_and_requires_explicit_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = old_project(root, "| [0001](0001-first.md) | First | Accepted |\n", {
                "0001-first.md": "# 0001. First\n\n- **Status:** Accepted\n",
            })
            readme, record = d / "README.md", d / "0001-first.md"
            note = "A human note about our rollout."
            readme.write_text(readme.read_text().replace("## Plans\n", f"## Plans\n\n{note}\n"))
            script = root / "scripts/design_docs.py"
            result = run(PY, script, "adopt", "--dry-run", cwd=root, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("supply a valid Date", result.stderr)
            self.assertFalse(record.read_text().startswith("---"))
            record.write_text(record.read_text().replace("- **Status:** Accepted\n",
                              "- **Status:** Accepted\n- **Date:** 2026-11-01\n"))
            commit_before = readme.read_bytes(), record.read_bytes()
            result = run(PY, script, "adopt", "--dry-run", cwd=root)
            self.assertIn("+    \"0001\"", result.stdout)
            self.assertEqual(commit_before, (readme.read_bytes(), record.read_bytes()))
            run(PY, script, "adopt", cwd=root)
            self.assertIn(note, readme.read_text())
            self.assertIn("No legacy records", run(PY, script, "adopt", cwd=root).stdout)
