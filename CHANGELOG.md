# Changelog

## 2.3 (unreleased)

- The local hook now checks Git's index. The optional `--history-base` check guards Accepted decision text from the merge base. `--diff` reports missing history as an error and includes line numbers in review signals.
- Python symbol references are checked for actual class or function definitions. The JSON count previously called `test_enforced` is now `records_with_check_references`. Project tests still run in the project's own test runner.
- Put Proposed rules in a separate section. Cross-area citations use `also-applies-to`. The checker rejects competing Accepted replacements until a later decision reconciles them.
- Remote reservations inspect the default branch and push the individual claim object. A four-digit range stops at `9999`. Existing numeric IDs and offline draft workflows are supported.
- `adopt --dry-run` previews changes. Converted IDs are recorded in `docs/design/settings.json`. Keep project settings in that file when replacing the checker.
- The installer preserves existing hook managers. Update an installed hook to use `check --staged` when upgrading.
