---
status: Proposed
date: YYYY-MM-DD
area: <area>
# also-applies-to: ["another-area"]
# summary: "a fuller line for the index, when the title isn't enough (160 characters at most)"
# rule: "none (only when an accepted decision sets no ongoing rule in Rules today)"
builds-on: []
amends: []
supersedes: []
enforced-by: []
---

# NNNN. The decision, stated as a sentence

In the context of (the situation), facing (the concern), we decided (the option) and not (the alternatives), to achieve (the quality we wanted), accepting (the cost).

## Context

What problem or constraint forced a choice? Facts that may change later, such as prices, limits and versions, carry the date you checked them.

## Decision

What we're doing, in one or two paragraphs or a short numbered list.

## Alternatives considered

- **Option A:** why not
- **Option B:** why not

## Consequences

What gets easier, what gets harder, what we now have to remember, and what would make us revisit this.

<!--
Front matter:
- status: Proposed, Accepted or Rejected, with a short note in brackets if needed: "Proposed (phase 1 built)".
  "Superseded" and "amended by" aren't written here: they're worked out from the records that supersede or amend
  this one.
- area: the slug of an area page, architecture-<area>.md.
- also-applies-to: slugs for any additional areas whose pages cite this decision.
- builds-on, amends, supersedes: the records this one builds on or changes, as ["0003", "0012"]. Say what it changed
  in brackets: ["0003 (the retry limit)"]. The links are written only here, on the newer record: sync shows them,
  notes and all, in the other records' headers and the index.
- enforced-by: what fails when the decision is broken. A test ("tests/test_x.py::test_y"), a check or a hook
  ("scripts/check_x.sh"), or "review (<reason>)" for human review. Needed once Accepted. Project CI runs the tests.
- rule: omit when this record is cited in its area's Rules today. Set "none (<reason>)" only when an accepted
  decision sets no ongoing rule (e.g. a one-time migration).

Keep the record under 600 words: the research goes in the plan or a notes file it links. The rule this decision
sets goes on the area page's Rules today, in the same commit.

Sections added later, when they apply:

## The owner's calls (YYYY-MM-DD)

- **The question:** the answer, in the owner's words where they gave them.

## As built (YYYY-MM-DD)

What was built, and what differs from the decision above. Set the status to Accepted in the same commit.
-->
