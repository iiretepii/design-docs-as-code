# {{PROJECT}}: notes for Claude

Start with `README.md` and `docs/design/architecture.md`.

## Design decisions: always keep `docs/design/` current

- Any change that makes, changes or reverses a design choice needs a decision record **in the same commit**. That includes new dependencies, storage or schema changes, hosting or cost changes, sign-in and security, outside services, and behaviour an agent relies on.
  1. Copy `docs/design/templates/decision.md` to the next number. The title states the decision as a sentence.
  2. Add a row under its area in the index in `docs/design/README.md`, with a one-line title (160 characters at most).
  3. Update the area's page (`docs/design/architecture-<area>.md`) if its components or data changed. `docs/design/architecture.md` is the overview, changed only when the areas or the data flow between them do.
- For design work, read the overview, the area's page and that area's part of the index, not every record. Follow the record numbers cited in the code you're changing.
- Accepted records are history: don't rewrite them. Write a new record and set the old one's status to `Superseded by NNNN` or `Accepted (amended by NNNN)`. Small findings about an existing decision can go in a dated `## Update` section at the end of that record. When it already has five, write a new record that states the current design and supersedes it instead. A small call (an order, a colour, a label) is one dated line in its record's "Smaller calls" list, not a section of its own.
- Building something a record marks **Proposed** means changing it to Accepted and adding what was built ("As built").
- If a request conflicts with an accepted record, point that out before doing it.
- Big changes are designed before they're built: options and a recommendation first, then the owner's calls asked as numbered questions, then Proposed records and a phased plan (`docs/design/templates/plan.md`). Build only after the owner approves the plan, and write the approval, in their words, into its status line.
- When code follows from a record, cite it in a comment, e.g. `(ADR 0007)`, so the next reader can find the reason.
- `python3 scripts/check_design_docs.py` checks the layout and must pass before committing.
