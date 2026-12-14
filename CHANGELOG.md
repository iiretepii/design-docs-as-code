# Changelog

## 2.3 (unreleased)

- The local hook now checks Git's index. The optional `--history-base` check guards Accepted decision text from the merge base. `--diff` reports missing history as an error and includes line numbers in review signals.
- Python symbol references are checked for actual class or function definitions. The JSON count previously called `test_enforced` is now `records_with_check_references`. Project tests still run in the project's own test runner.
- Put Proposed rules in a separate section. The checker rejects competing Accepted replacements until a later decision reconciles them.
- Remote reservations inspect the default branch and push the individual claim object. A four-digit range stops at `9999`. Existing numeric IDs and offline draft workflows are supported.
- `adopt --dry-run` previews changes. Converted IDs are recorded in `docs/design/settings.json`. Keep project settings in that file when replacing the checker.
- The installer preserves existing hook managers. Update an installed hook to use `check --staged` when upgrading.
- Rules written as `*`, `+` or numbered list items are checked like `-` items. A cited Python test marked to always skip or fail (`@pytest.mark.skip`, `xfail`, `@unittest.skip`) fails the check; `skipif` doesn't.
- `reserve` skips numbers used by files on any local or remote-tracking branch. `new`, `finalize` and `reserve` say when a number was claimed in this clone only, though the repository has a remote.
- Each backticked path in an area page's Components table must match the end of a tracked file, and a plan's `- **Status:**` line must agree with its front matter. A test's name left in a `/* */` comment (C-like languages) or a `--` comment (SQL) no longer counts.
- `check --diff` lists rules whose cited test changed while their area page didn't. `context` says when no area's `paths:` matched the files.
- The README gives the source and date of its figures, and says what the check doesn't check and what isn't proven yet.
