# Design docs that keep up: how the setup works, and a kit to start a project with it

This setup records **why** a project is built the way it is, in the repo, next to the code. A person or an AI agent can then find the reason behind any part of it, and nobody quietly undoes a decision they didn't know was one. It grew out of a project that reached about 170 decision records and five phased build plans, and it's laid out to stay readable at that size.

This repo has:

- this explainer;
- [`template/`](template/): the files a new project starts with;
- [`new-project.py`](new-project.py): copies the template into a project and fills in its name and areas;
- [`template/scripts/check_design_docs.py`](template/scripts/check_design_docs.py): the check that keeps the layout from drifting.

Both scripts need only Python 3.9 or later.

## Start a new project

```bash
git clone https://github.com/iiretepii/design-docs-as-code.git
```

```bash
python3 design-docs-as-code/new-project.py ~/Developer/my-project --name "My Project" --area "Core: the main features" --area "Operations: hosting, deploys, tooling, tests and these docs"
```

Each `--area` is `Name`, `Name: what's in it`, or `Name=slug: what's in it`; its page is `architecture-<slug>.md`. List the area that covers tooling and docs last, because the first record, about this setup itself, goes under it. Without `--area` you get Core and Operations.

It creates:

```
my-project/
├── CLAUDE.md                        the rules for AI agents (added to the end if the file exists)
├── scripts/check_design_docs.py     the layout check
└── docs/design/
    ├── README.md                    the index: plans, then records by area
    ├── architecture.md              the overview, with a row per area
    ├── architecture-core.md         one page per area
    ├── architecture-operations.md
    ├── 0001-record-design-decisions.md   the first record: this setup
    └── templates/
        ├── decision.md              a decision record
        ├── area.md                  an area page
        └── plan.md                  a phased plan
```

It never overwrites anything: it stops if `docs/design/` already has files. Then:

1. Describe the project at the top of `architecture.md`, and say what each area covers.
2. Hook the check into whatever runs before a commit (see [Keep it checked](#keep-it-checked)).
3. Commit it all as the project's first design commit.

To set it up by hand instead, copy `template/` into the project and replace the `{{…}}` placeholders. `{{AREA_SECTIONS}}` and `{{AREA_ROWS}}` become one index section and one overview row per area; the generated files show the format.

## The idea

Three kinds of document, each with one job, and a few rules about when each changes:

- **Decision records** say why. Each records one decision, numbered, and is never rewritten.
- **Architecture pages** say how things work today: a short overview, plus one page per area.
- **Plans** say how a big change gets built, in phases, after the owner (whoever makes the project's calls) has answered its open questions.

An index ties them together, grouped by the same areas as the architecture pages. Design work reads the overview, one area page and that area's part of the index, a few thousand words, rather than every record.

## The pieces

| File | What it holds | When it changes |
|---|---|---|
| `docs/design/NNNN-short-title.md` | One decision: context, decision, alternatives, consequences | Written once. Afterwards only its status, a dated update, an "As built" note or a smaller call is added |
| `docs/design/README.md` | The index: the plans, then every record under its area, then superseded and rejected records | With every new record, plan or status change |
| `docs/design/architecture.md` | The overview: what the system is, its areas, the diagram, how data moves between areas | Only when the areas or the flow between them change |
| `docs/design/architecture-<area>.md` | One area as it is today: its components (with their code and records) and the data it keeps | When that area's parts or data change |
| `docs/design/plan-<name>.md` | The phased build of one big change, with the owner's calls | While it's built; then it's listed as finished |
| `docs/design/templates/` | Templates for a record, an area page and a plan | Rarely |
| `CLAUDE.md` | The rules, for AI agents, read at the start of every session | When the rules change |
| `scripts/check_design_docs.py` | The layout check | Rarely |

What a change writes, and what design work reads:

| A change writes, in the same commit as the code | Design work reads |
|---|---|
| a new `NNNN-….md` record | `architecture.md`, the overview |
| its row, under its area in `README.md` | the area's `architecture-<area>.md` |
| the area's page, if its components or data changed | that area's section of the index |
| `architecture.md`, only if the areas or the flow changed | the records cited in the code being changed |

## A decision record

```markdown
# 0009. Never wake a device implicitly, and log every billable call

- **Status:** Accepted
- **Date:** 2026-11-21
- **Builds on:** [0001](0001-….md) (what this relies on)

## Context
## Decision
## Alternatives considered
## Consequences
```

- **The title states the decision** as a sentence, not a topic: "Keep maintenance events loose: free-text type plus JSON details", not "Maintenance events".
- **The header** has Status and Date, and as needed: **Builds on**, **Amends**, **Supersedes**, **Leads to**, **Plan**. These link records into a chain a reader can follow either way.
- **Context** gives the problem and the facts that forced a choice. Facts that change later, such as prices, API limits and versions, carry the date they were checked.
- **Alternatives considered** stops the same options being proposed again, with the reason each lost.
- **Consequences** says what gets easier, what gets harder, what to remember, and what would make us revisit it.
- **Keep it to a two-minute read.** The research can be long; the decision shouldn't be.

Sections added later, when they apply (the template has each one):

- **The owner's calls (date):** the answers to the open questions, in the owner's words where they gave them.
- **As built (date):** what was built, and what differs from the decision.
- **Update (date):** a small finding about the decision. Five at most (see below).
- **Smaller calls:** one dated line per small call, such as an order, a colour or a label.

### Statuses

| Status | Means | Where its index row goes |
|---|---|---|
| Proposed | Written, not agreed or not built yet | Under its area |
| Accepted | In effect | Under its area |
| Accepted (amended by NNNN) | In effect; a later record changed one part | Under its area |
| Superseded by NNNN | Replaced; kept as history | Superseded and rejected |
| Rejected | Considered and not done; kept so it isn't proposed again | Superseded and rejected |

A status can carry a short note in brackets, such as "Proposed (phase 1 built)" or "Rejected: not needed (0148)". The check compares only its first word with the record's own status line.

## The rules

1. **Same commit.** A change that makes, changes or reverses a design choice brings its record in the same commit. Design choices include new dependencies, storage and schema, hosting and cost, sign-in and security, outside services, and any behaviour an agent relies on.
2. **Records are history.** An accepted record isn't rewritten. When a decision changes, a new record supersedes or amends it, and the old record's status line and index row say so. Nothing else in the old record changes.
3. **Five updates, then consolidate.** Small findings go in dated `## Update` sections at the end of a record. Once it has five, the next change is a new record that states the current design and supersedes it. That record has three parts:
   - the design as it stands, checked against the code (where they differ, it follows the code);
   - the calls that still hold, one line each;
   - the calls no longer in effect, each with what replaced it.
4. **Small calls are one line.** An order, a colour or a label is a dated line in the record's "Smaller calls" list, not a section. Writing it down stops an agent undoing it, and one line keeps that cheap.
5. **Proposed becomes Accepted when built,** with an "As built" section saying what differs from the proposal.
6. **Conflicts are raised first.** A request that conflicts with an accepted record is pointed out before it's done, and doing it anyway means writing a record that supersedes the old one.
7. **Code cites records.** A comment like `# never wakes the device (ADR 0009)` leads a reader from the code to the reason. The code then shows which records a task should read.

## Big changes: proposal, calls, plan, build

A change too big for one record goes through these steps:

1. **Proposal.** Research, the options and a recommendation, in a conversation or a draft record.
2. **The owner's calls.** The open questions, numbered, each with the recommended answer first. Nothing is built while they're open.
3. **Records and a plan.** A Proposed record for each part, and `plan-<name>.md` from the template. The plan has:
   - a status line, the records it covers, and what it supersedes;
   - the owner's calls;
   - a table of what it delivers;
   - rules for every phase;
   - the phases, each ending with a "Done when" line;
   - what's not in the plan.

   It's listed under "Proposed, not started" in the index.
4. **Approval.** The plan's status line records who approved it, when, and their words, such as `approved by the owner (2026-12-10, "Approve, start phase 0")`. The plan moves to "Open".
5. **Build, phase by phase.** Each phase gets a dated status line in the plan as it's built. Its records move to Accepted, each with an "As built" section.
6. **Finished.** The plan moves to "Finished" in the index and stays as the record of how it was built.

A plan can also be recorded and parked: it's written, and stays listed as "Proposed, not started" until the owner picks it up.

## Areas: why the overview is split

At first, a single architecture page and a list of records in number order are enough. Both grow with every record. In the project this came from, at 162 records:

- the one architecture page was 9,100 words, read in parts rather than whole;
- the index was 5,900 words in number order, so finding one area's records meant reading all of them.

Splitting by area brought what a design task reads from about 15,000 words to 2,400–4,100.

So the kit starts split:

- **`architecture.md` stays short:** what the system is, a diagram of the parts, the Areas table, and the data flow between areas.
- **Each area page** has a Components table (component, code, role, with the records behind it) and a Data table (each table or store, and what it's for).
- **The index** groups records under the same areas, in number order within each.

Choosing areas:

- **Split by what a task touches,** such as accounts and security, the app, the server, or one outside integration. Three to nine areas is a good range.
- **A record that spans areas goes where a reader would look first.**
- **Split an area** when its page passes about 3,000 words. The check warns past that.
- **A new area** gets a page from `templates/area.md`, a row in the overview's Areas table, and a section in the index with a `How it works: [page](page).` line.

## How agents follow it

- **`CLAUDE.md`** carries the rules, so every agent session starts with them: same commit, read the overview and area first, records are history, five updates then consolidate, raise conflicts, plan big changes. The same text works in `AGENTS.md` or another agent's instructions file.
- **The citations in code** tell an agent which records apply to what it's changing.
- **The check** catches what an agent forgets: a missing index row, a status that disagrees, a broken link.
- **Optional:** a line in an agent's memory or user instructions, such as "every design decision gets a record; big features get a proposal, the owner's calls and a plan before any code".

## Keep it checked

`python3 scripts/check_design_docs.py [docs/design]` exits 1 and lists the problems. It checks:

- every record is in the index exactly once, with its own file, under an area;
- every index title fits on one line (160 characters);
- superseded and rejected records, and only those, are in the last section;
- each record starts with `# NNNN. ` and its own number, has a Status line, and its status agrees with the index;
- every "Superseded by NNNN" names a record that exists;
- each area has one index section and one page, the page is linked from the overview and links back;
- every plan is listed in the index;
- every link between the docs resolves.

It warns, without failing, when an accepted record has more than five updates or an architecture page passes 3,000 words. It doesn't judge whether the overview is short, or which area something belongs to: those are for review.

Run it wherever the project runs its checks:

**pytest:** add `tests/test_design_docs.py`:

```python
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_design_docs", ROOT / "scripts" / "check_design_docs.py")
check_design_docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_design_docs)


def test_design_docs_layout():
    errors, _warnings = check_design_docs.check(ROOT / "docs" / "design")
    assert not errors, "\n".join(errors)
```

**A git pre-commit hook:** add this line to `.git/hooks/pre-commit`:

```bash
python3 scripts/check_design_docs.py || exit 1
```

**CI:** add a step to the workflow that runs it:

```yaml
- run: python3 scripts/check_design_docs.py
```

## Writing them

- **Plain words, short sentences.** A record is read by someone who wasn't there, often an agent with no other context.
- **Real numbers only,** with where they came from and when. "Read 2026-12-10" beats a figure nobody can check.
- **The owner's words** when recording a call or an approval, quoted.
- **Link, don't repeat.** A record links the records it builds on rather than restating them, and the area page links records rather than copying them.
- **No secrets, personal data or real identifiers** in the docs, which are committed with the code.
