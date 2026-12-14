---
status: Accepted
date: {{DATE}}
area: {{LAST_AREA}}
enforced-by: ["scripts/design_docs.py::check", "review (rule alignment and decision intent)"]
---

# 0001. Keep the design in the repo: area pages state today's rules, records say why, a script generates and checks the rest

In the context of {{PROJECT}}, built by people and AI agents who weren't there when each choice was made, facing settled questions reopened and choices undone by accident, we decided to keep area pages that state today's rules and decision records that say why, with generated navigation and reference checks, and not a wiki, commit messages alone, or a log of records with a hand-kept index, to have one place that says how an area works now and why, accepting a little writing in each commit that changes a rule.

## Context

Code shows what was built, not why, or what was considered and turned down. A log of decision records alone doesn't stay readable once records amend each other: learning how one part works means following chains of amendments. A hand-kept index and back-links drift from the records, and writers working in parallel can give different records the same number.

## Decision

1. **Area pages say how things work now.** `architecture.md` is a short overview. Each area's page has its **Rules today** (one line per rule, citing its record and its test), its components and its data. A change to a rule edits its line in the same commit as the code.
2. **Records say why,** for choices that are hard to reverse, cross areas, or trade one quality for another. A smaller call is a line in Rules today. Records are history: a changed decision is a new record that amends or supersedes the old one in its front matter.
3. **The rest is generated** by `scripts/design_docs.py sync`: each record's header, the index, the plans list, and any path-scoped `.claude/rules/` pointers from area `paths:`.
4. **Numbers are claimed through Git, not picked.** Worktrees of one clone share their claims; separate clones share them only by claiming through one remote. Two files with one number fail the check.
5. **The hook checks staged document integrity.** It checks metadata, links, generated parts, citations, and check references. Tests and review verify the code follows the rules.
6. **Big changes get a plan:** options and a recommendation, the owner's calls, Proposed records and a phased plan, built only once the owner approves it.

The areas to start with: {{AREA_LIST}}.

## Alternatives considered

- **Commit messages and code comments only:** the reasons scatter across history, and a reversal leaves no trace of what it reversed.
- **A wiki or documents outside the repo:** they drift from the code, and an agent working in the repo doesn't see them.
- **Records alone, with a hand-kept index:** the current design has to be pieced together from chains of amendments, and the index drifts from the records.

## Consequences

- A change to a rule carries a line of writing in the same commit; a real decision carries a short record.
- Someone decides which area a rule or a record belongs to.
- **Revisit** if an area page grows past about 4,000 words, where the check warns (split the area), or if the areas stop matching how work on {{PROJECT}} divides.
