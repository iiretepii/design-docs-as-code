# Design documents

This folder records **why** {{PROJECT}} is built the way it is.

- [architecture.md](architecture.md) describes the system as it stands today: an overview of the parts and how data moves between them, with a page for each area.
- The numbered files are **decision records**. Each one captures a single decision: the context, what was chosen, the alternatives, and the consequences.
- The plans are the phased builds of the bigger changes.
- [templates/](templates/) has the templates for a record, an area page and a plan.

Decision records are history. When a decision changes, don't rewrite the old record. Add a new one that supersedes or amends it, and change the old record's status.

## Plans

Open:

- None yet.

Proposed, not started:

- None yet.

Finished:

- None yet.

## Index

Each record is listed once, under the area it's about, in number order. Superseded and rejected records are at the end. An area's architecture page says how that part works today.

{{AREA_SECTIONS}}
### Superseded and rejected

| # | Decision | Status |
|---|---|---|

## Adding a decision

1. Copy [templates/decision.md](templates/decision.md) to the next number, e.g. `0002-short-title.md`. The title states the decision as a sentence.
2. Fill it in. Keep it short: a reader should understand the decision in two minutes.
3. Add a row under its area in the index above, with a one-line title (160 characters at most), in the same commit as the change it describes.
4. Update that area's architecture page if its components or data changed, and [architecture.md](architecture.md) only if the areas or the data flow between them did.
5. When a decision changes, write a new record. Set the old one's status to `Superseded by NNNN` (and move its row to the last section) or `Accepted (amended by NNNN)`.
6. If the record you'd update already has five dated updates, write a new record that states the current design and supersedes it instead.

Statuses:

- **Proposed:** being discussed or not built yet
- **Accepted:** in effect
- **Accepted (amended by NNNN):** still in effect, but one part was changed by a later decision
- **Superseded by NNNN:** replaced by a later decision
- **Rejected:** considered and not done, kept so it isn't proposed again

A big change starts with a plan: copy [templates/plan.md](templates/plan.md) to `plan-<name>.md` and list it under Plans above. A new area gets a page from [templates/area.md](templates/area.md), a row in the overview's Areas table and a section in the index.

`python3 scripts/check_design_docs.py` checks this layout.
