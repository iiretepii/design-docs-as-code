"""Each test here is a claim the README makes, broken the way a review broke it before the fix."""
import json
import re
import unittest

from test_kit import Base, git, run


def commit(root, message, *extra):
    git(root, "add", "-A")
    git(root, "commit", "-qm", message, *extra)


def with_rule(page, line):
    text = page.read_text()
    page.write_text(text.replace("- _None yet._", line, 1))
    return text


class RulesInAnyListForm(Base):
    def test_star_and_numbered_rules_are_checked_like_dash_rules(self):
        page = self.p.design / "architecture-core.md"
        for marker in ("*", "+", "1.", "2)"):
            clean = with_rule(page, f"{marker} **R.** Call (2026-12-14): x. Test: `tests/nowhere.py::test_x`.")
            self.assertError("a rule's test is missing (tests/nowhere.py doesn't exist)")
            page.write_text(clean)

    def test_a_numbered_rule_without_a_citation_fails(self):
        with_rule(self.p.design / "architecture-core.md", "1. **A rule that cites nothing.**")
        self.assertError("a rule cites no record")


class SkippedTests(Base):
    def test_a_test_that_never_runs_holds_no_rule(self):
        (self.p.root / "tests").mkdir()
        (self.p.root / "tests" / "test_x.py").write_text(
            "import pytest, unittest\n\n"
            "@pytest.mark.skip(reason='flaky')\ndef test_skipped():\n    assert False\n\n"
            "@pytest.mark.xfail\ndef test_xfail():\n    assert False\n\n"
            "@pytest.mark.skipif(False, reason='never')\ndef test_skipif():\n    assert True\n\n"
            "@unittest.skip('later')\nclass TestLater(unittest.TestCase):\n    def test_inner(self):\n        pass\n")
        page = self.p.design / "architecture-core.md"
        clean = page.read_text()
        for ref, expected in (("test_skipped", "marked @pytest.mark.skip"), ("test_xfail", "marked @pytest.mark.xfail"),
                              ("TestLater::test_inner", "marked @unittest.skip")):
            with_rule(page, f"- **R.** Call (2026-12-14): x. Test: `tests/test_x.py::{ref}`.")
            self.assertError(expected)
            page.write_text(clean)
        with_rule(page, "- **R.** Call (2026-12-14): x. Test: `tests/test_x.py::test_skipif`.")
        self.assertClean()


class Numbers(Base):
    def test_a_number_used_on_another_branch_is_not_claimed_again(self):
        commit(self.p.root, "initial")
        git(self.p.root, "checkout", "-q", "-b", "feature")
        (self.p.design / "0005-hand-numbered.md").write_text("# 0005. Numbered by hand\n")
        commit(self.p.root, "a record numbered by hand", "--no-verify")
        git(self.p.root, "checkout", "-q", "main")
        claimed = [self.p.dd("reserve").stdout.strip() for _ in range(2)]
        self.assertEqual(claimed, ["0006", "0007"])

    def test_a_claim_made_in_this_clone_only_says_so_when_the_repo_has_a_remote(self):
        commit(self.p.root, "initial")
        remote = self.base / "remote.git"
        run("git", "init", "-q", "--bare", remote)
        git(self.p.root, "remote", "add", "origin", str(remote))
        local = self.p.dd("new", "A decision", "--area", "core")
        self.assertEqual(local.returncode, 0, local.stdout + local.stderr)
        self.assertIn("is claimed in this clone only", local.stderr)
        shared = self.p.dd("new", "Another decision", "--area", "core", "--remote", "origin")
        self.assertEqual(shared.returncode, 0, shared.stdout + shared.stderr)
        self.assertNotIn("claimed in this clone only", shared.stderr)


class Context(Base):
    def test_context_says_when_no_area_declares_paths_for_the_files(self):
        (self.p.root / "src").mkdir()
        (self.p.root / "src" / "app.py").write_text("x = 1  # ADR 0001\n")
        out = self.p.dd("context", "src/app.py")
        self.assertIn("No area page declares `paths:`", out.stdout)
        self.assertIn("0001", out.stdout)


class DiffSummary(Base):
    def test_diff_lists_a_rule_whose_test_changed_while_its_page_did_not(self):
        (self.p.root / "tests").mkdir()
        test = self.p.root / "tests" / "test_sessions.py"
        test.write_text("def test_timeout():\n    assert 6 == 6\n")
        with_rule(self.p.design / "architecture-core.md", "- **Sessions close after 6 hours.** Call (2026-12-14): "
                  "owner preference. Test: `tests/test_sessions.py::test_timeout`.")
        commit(self.p.root, "a rule and its test")
        test.write_text("def test_timeout():\n    assert 2 == 2\n")
        out = self.p.dd("check", "--diff", "HEAD", "--json")
        rechecks = json.loads(out.stdout)["diff"]["rules_to_recheck"]
        self.assertEqual([r["tests"] for r in rechecks], [["tests/test_sessions.py"]])
        self.assertIn("Sessions close after 6 hours", rechecks[0]["rule"])
        self.assertIn("Rules whose tests changed", self.p.dd("check", "--diff", "HEAD").stdout)


class Components(Base):
    def test_a_components_path_must_match_the_end_of_a_file_in_the_project(self):
        (self.p.root / "app").mkdir()
        (self.p.root / "app" / "billing.py").write_text("x = 1\n")
        page = self.p.design / "architecture-core.md"
        clean = page.read_text()
        row = re.search(r"^\| _None yet_ \| \|.*$", clean, re.M).group(0)

        def table(code):
            page.write_text(clean.replace(row, f"| Billing | {code} | Bills people |", 1))

        for fine in ("`billing.py`", "`app/billing.py`", "`app/`", "`log-shipper` service", "`billing.charge` call"):
            table(fine)
            self.assertClean()
        table("`billing_old.py`")
        self.assertError("Components names `billing_old.py`, which matches no file in the project")

    def test_a_submodule_named_in_components_is_found_in_plain_and_staged_checks(self):
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-qm", "initial")
        head = git(self.p.root, "rev-parse", "HEAD").stdout.strip()
        git(self.p.root, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor/sdk")
        page = self.p.design / "architecture-core.md"
        row = re.search(r"^\| _None yet_ \| \|.*$", page.read_text(), re.M).group(0)
        page.write_text(page.read_text().replace(row, "| SDK | `vendor/sdk/` | The vendored SDK |", 1))
        git(self.p.root, "add", str(page))
        self.assertEqual(self.p.dd("check").returncode, 0, self.p.dd("check").stdout)
        staged = self.p.dd("check", "--staged")
        self.assertEqual(staged.returncode, 0, staged.stdout + staged.stderr)


class PlanStatusLine(Base):
    def test_a_plans_status_line_agrees_with_its_front_matter(self):
        plan = self.p.design / "plan-retries.md"

        def write(front, line):
            plan.write_text(f"---\nstatus: {front}\ndate: 2026-12-14\nrecords: []\n---\n\n# Plan: retries\n\n"
                            f"- **Status:** {line}\n")
            self.p.sync()

        write("open", "proposed (2026-12-14), not approved.")
        self.assertError("front matter says status 'open', but its '- **Status:**' line says 'proposed'")
        write("open", 'approved by the owner (2026-12-14, "Approve, start phase 1").')
        self.assertClean()
        write("finished", "finished (2026-12-20): every phase deployed.")
        self.assertClean()


class BlockComments(Base):
    def test_a_test_name_left_in_a_block_comment_doesnt_count(self):
        (self.p.root / "web").mkdir()
        (self.p.root / "web" / "retry.test.js").write_text(
            "/* retries_twice moved to the server's tests\n*/\ntest('retries_once', () => {});\n")
        page = self.p.design / "architecture-core.md"
        clean = with_rule(page, "- **R.** Call (2026-12-14): x. Test: `web/retry.test.js::retries_twice`.")
        self.assertError("web/retry.test.js has no retries_twice")
        page.write_text(clean)
        with_rule(page, "- **R.** Call (2026-12-14): x. Test: `web/retry.test.js::retries_once`.")
        self.assertClean()


if __name__ == "__main__":
    unittest.main()
