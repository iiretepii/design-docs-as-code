---
status: proposed
date: YYYY-MM-DD
records: ["NNNN", "NNNN"]
# summary: "a line for the index's Plans list, when the title isn't enough"
---

# Plan: what it builds, in a few words

- **Status:** proposed (YYYY-MM-DD), not approved. Nothing here starts until the owner answers the calls below and approves the plan.

<!--
Front matter: status is proposed, open (approved, being built), on-hold or finished, and places the plan in the
index's Plans list. records lists the records the plan builds; each record's header links back to the plan.

The status line above tells the story, in the owner's words:
  approved by the owner (YYYY-MM-DD, "Approve, start phase 1"). Phase 1 deployed (YYYY-MM-DD).
  finished (YYYY-MM-DD): every phase deployed.
  on hold (YYYY-MM-DD): why, and what would restart it.
-->

Why this change, in two or three sentences. The research and the reasoning are in the records; this page is the build.

## The owner's calls (open)

<!-- Rename to "The owner's calls (YYYY-MM-DD)" once they're answered, and write the answers in. -->

1. **The question?** The recommended answer first, then the alternatives, each with why.
2. **The question?** The recommended answer first, then the alternatives.

## What it delivers

| Part | What changes |
|---|---|
| | |

## Rules for every phase

- **Before committing:**
  - The tests pass, with new tests for every change.
  - Each record a phase completes moves from Proposed to Accepted, with what was built and what enforces it.
  - The area pages' Rules today, CLAUDE.md and the user guides change in the same commit when they're affected, and `python3 scripts/design_docs.py sync` and `check` have run.
- **Shipping:** the owner's OK before every commit, push and deploy.
- **Never:** the project's hard lines (what this work must not do, whatever a phase needs).

## Phase 0: ready

What has to be true before any code: accounts, keys, access, a decision from someone outside.

**Done when:** one line that can be checked.

## Phase 1: the first working slice

<!-- Add a dated status line under each phase as it's built:
**Status (YYYY-MM-DD):** built, with tests; what differs is in the "As built" section of NNNN. -->

1. What gets built, in order.

**Done when:** one line that can be checked.

## Phase 2: …

**Done when:** …

## Not in this plan

- What a reader might expect here but isn't part of it, and where it would go instead.
