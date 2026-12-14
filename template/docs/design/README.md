# Design documents

This folder records how {{PROJECT}} works and **why**.

- [architecture.md](architecture.md) is the overview: the parts, how they connect and how data moves between them, with a page for each area. An area page's **Rules today** are the rules that hold now.
- The numbered files are **decision records**. Each one captures a single decision: the context, what was chosen, the alternatives and the consequences. They're history: a changed decision is a new record that amends or supersedes the old one.
- The plans are the phased builds of the bigger changes.
- [templates/](templates/) has the templates for a record, an area page and a plan.

The lists below are generated from the front matter of the records and plans. Run `python3 scripts/design_docs.py sync` rather than editing them.

## Plans

<!-- BEGIN GENERATED plans: written by `python3 scripts/design_docs.py sync`; don't edit -->
<!-- END GENERATED plans -->

## Index

Each record is listed once, under its area, in number order. Superseded and rejected records are at the end.

<!-- BEGIN GENERATED index: written by `python3 scripts/design_docs.py sync`; don't edit -->
<!-- END GENERATED index -->

## Changing the design

1. **A rule changes:** edit its line in the area page's Rules today, in the same commit as the code, citing the record that explains it (or `Call (YYYY-MM-DD): <reason>` for a small call) and the test that pins it.
2. **A real decision** (hard to reverse, crossing areas, or trading one quality for another): `python3 scripts/design_docs.py new "The decision, as a sentence" --area <area>` claims the next number and writes the record (use `--draft` offline, then `finalize` before committing). Never pick a number by hand: agents working in parallel would take the same one.
3. **A decision changes:** a new record lists the old one under `amends` or `supersedes` in its front matter, and updates the rules in Rules today that it changes. The old record's text isn't edited; sync updates its header and the index.
4. Before committing: run `python3 scripts/design_docs.py sync`, stage the changes, and run `python3 scripts/design_docs.py check --staged`. Run the project's tests to verify behavior.

A big change starts with a plan: copy [templates/plan.md](templates/plan.md) to `plan-<name>.md`. A new area gets a page from [templates/area.md](templates/area.md) and a row in the overview's Areas table.
