# {{PROJECT}}: notes for agents

Start with `README.md` and `docs/design/architecture.md`.

## Design decisions: always keep `docs/design/` current

- Before changing an area, read its page, `docs/design/architecture-<area>.md`. Its **Rules today** are the rules that hold now; the records it cites, and those cited in the code you're changing, say why. `python3 scripts/design_docs.py context <files>` lists those records, and the rules of any area whose `paths:` match the files.
- Put planned behavior under **Proposed rules**, and keep Rules today to what ships now.
- A change to how an area works edits that area's Rules today in the same commit: the rule's line, citing its record and the test that pins it. A small call (an order, a colour, a label) goes there too with `Call (YYYY-MM-DD): <reason>` — no record needed.
- A choice that is hard to reverse, crosses areas, or trades one quality for another also gets a decision record in the same commit: `python3 scripts/design_docs.py new "The decision, as a sentence" --area <area>` (or `--draft` offline, then `finalize` before committing). Never pick a record number by hand.
- Accepted records are history: don't rewrite them. A changed decision is a new record that lists the old one under `amends` or `supersedes` in its front matter, and updates the rules in Rules today that it changes. Never edit a generated block; `python3 scripts/design_docs.py sync` writes them.
- Each accepted record names what enforces it in `enforced-by` (a test, a check or a hook, or `"review (<why untestable>)"`), stays under 600 words, and appears in its area's Rules today (or sets `rule: "none (<reason>)"`).
- If a request conflicts with an accepted record or a rule in Rules today, point that out before doing it.
- Big changes are designed before they're built: options and a recommendation first, then the owner's calls as numbered questions, then Proposed records and a phased plan (`docs/design/templates/plan.md`). Build only after the owner approves the plan.
- When code follows from a record, cite it in a comment, e.g. `(ADR NNNN)` with its number.
- Run `python3 scripts/design_docs.py sync`, stage the generated changes, and run `check --staged` before committing. Run the project's test suite to verify behavior.

## Where the rules are

Each area's conventions are its page's **Rules today**, not lines here. Read the page before changing the area:

| Working on | Area page |
|---|---|
{{AREA_TABLE}}

## Hard lines

The few rules that hold everywhere and cost most when broken. Each is also a rule on its area's page, with a test.

- _None yet: add one when a rule must never be broken, whatever area the work is in._
