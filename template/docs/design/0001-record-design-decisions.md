# 0001. Record design decisions in the repo: numbered records, an overview with a page per area, an index by area, and plans for big changes

- **Status:** Accepted
- **Date:** {{DATE}}

## Context

{{PROJECT}} will make many design choices, and the people and AI agents working on it later will need to know why each was made. Code shows what was built, not why, or what was considered and turned down. Without the reasons, settled questions get reopened and choices get undone by someone who didn't know they were choices.

A single architecture page and a list of decisions in number order are easy to start with, but both grow with every decision until nobody reads them whole.

## Decision

1. **Every design choice gets a numbered record** in `docs/design/`, in the same commit as the change it describes. That includes new dependencies, storage and schema, hosting and cost, sign-in and security, outside services, and behaviour an agent relies on. A record states the decision in its title and gives the context, the decision, the alternatives and the consequences.
2. **Records are history.** An accepted record isn't rewritten. A later record supersedes or amends it, and the old one's status says so. Small findings go in a dated update at the end, five at most; after that, a new record states the current design and supersedes it.
3. **The overview is short, with a page per area.** `architecture.md` says what the system is, how its parts connect and how data moves between them. Each area's page lists its components and the data it keeps. The areas to start with: {{AREA_LIST}}.
4. **The index is grouped by area.** `README.md` lists each record once under its area, in number order, with a one-line title. Superseded and rejected records go at the end. Design work reads the overview, one area page and that area's part of the index, not every record.
5. **Big changes get a plan.** A proposal with options and a recommendation comes first, then the owner's calls as numbered questions, then Proposed records and `plan-<name>.md` with phases. Building starts only when the owner approves the plan, and each phase moves its records to Accepted with what was built.
6. **Agents are told, and the layout is checked.** `CLAUDE.md` gives AI agents these rules. `scripts/check_design_docs.py` checks the layout; it doesn't judge whether the overview stays short or which area something belongs to.

## Alternatives considered

- **No records, relying on commit messages and code comments:** the reasons end up scattered across history, and a reversal leaves no trace of what it reversed.
- **A wiki or documents outside the repo:** they drift from the code, and an agent working in the repo doesn't see them.
- **One architecture page and one list in number order:** fine at first, but later too long to read whole, and finding an area's records means reading all of them.

## Consequences

- Every design change carries a little writing, in the same commit.
- Someone decides which area a new record or component belongs to, and a change across areas updates two pages.
- The overview has to stay short. That's a review point, since the check can't judge it.
- **Revisit** if an area page grows past about 3,000 words (split the area), or if the areas stop matching how work on {{PROJECT}} divides.
