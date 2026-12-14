# Design docs that keep up: how the setup works, and a kit to start a project with it

This setup keeps a project's design in the repo, next to the code: **how each part works now**, and **why** it was built that way. A person or an AI agent can find the rules a part keeps, the reason behind each one, and the test that holds it, so nobody quietly undoes a decision they didn't know was one.

It grew out of a project built mostly by AI agents, which reached 173 decision records in three weeks. Its first layout, a numbered log of records with a hand-kept index, stopped working at that size. The project's own measurements:

- **Records were amended faster than anyone could read them.** 79 of the 173 (46%) had been amended by later records, 25 of them by three or more. Working out one part's current rules could mean following a chain of up to 47 records, and the records came to 210,000 words, more than the code.
- **The hand-kept links drifted.** For 20 records, the record and the index named different amending records.
- **Parallel agents collided.** On one day, agents working in parallel wrote two different records numbered 0174 and three different migrations numbered 059.

This version keeps what worked and changes the rest:

- **What it keeps:** records in the repo, in the same commit as the code, with titles that state the decision.
- **What changes:**
  - each area's page says how things work now;
  - everything that cross-references something else is generated;
  - numbers are claimed rather than picked;
  - a check enforces the rules before each commit.

This repo has:

- this explainer;
- [`template/`](template/): the files a new project starts with;
- [`new-project.py`](new-project.py): copies the template into a project, fills in its name and areas, and installs the check;
- [`template/scripts/design_docs.py`](template/scripts/design_docs.py): one script that generates, checks, claims numbers and moves old projects over;
- [`tests/`](tests/): tests of the kit itself (`python3 -m unittest discover -s tests`).

Everything needs only Python 3.9 or later and git.

## Start a new project

```bash
git clone https://github.com/iiretepii/design-docs-as-code.git
```

```bash
python3 design-docs-as-code/new-project.py ~/Developer/my-project --name "My Project" --area "Core: the main features" --area "Operations: hosting, deploys, tooling, tests and these docs"
```

Each `--area` is `Name`, `Name: what's in it`, or `Name=slug: what's in it`; its page is `architecture-<slug>.md`. List the area that covers tooling and docs last, because the first record, about this setup itself, goes under it. Without `--area` you get Core and Operations. Add `--ci github` for a GitHub Actions workflow that runs the check, and `--no-hook` to skip the git hook.

It creates:

```
my-project/
├── CLAUDE.md                        the rules for AI agents (added to the end if the file exists; AGENTS.md too)
├── .git/hooks/pre-commit            runs the check before every commit (left alone if a hook exists)
├── scripts/design_docs.py           generates, checks, and claims numbers
└── docs/design/
    ├── README.md                    the index: plans, then records by area (generated)
    ├── architecture.md              the overview, with a row per area
    ├── architecture-core.md         one page per area: Rules today, components, data, records
    ├── architecture-operations.md
    ├── 0001-record-design-decisions.md   the first record: this setup
    └── templates/
        ├── decision.md              a decision record
        ├── area.md                  an area page
        └── plan.md                  a phased plan
```

It never overwrites anything: it stops if `docs/design/` already has files. Then describe the project at the top of `architecture.md`, say what each area covers, and commit it all as the project's first design commit.

## The idea

Three layers, each with one job:

1. **Area pages say how things work now.** Each area's page starts with its **Rules today**: one line per rule the area keeps, citing the record that explains it and the test that pins it. The page is edited in place, in the same commit as the code that changes a rule. It's what an agent reads before touching the area.
2. **Decision records say why.** One decision each, with its context, the alternatives and the consequences. They're history: a changed decision is a new record that amends or supersedes the old one, and the old one's text isn't touched.
3. **Checks and tests hold it.** Each record names what enforces it, and the check runs before every commit.

Everything that points from one document to another is **generated** from the records' front matter:

- each record's header, including "amended by" and "superseded by";
- the index;
- the plans list;
- each area's list of records.

Nobody edits those by hand, so they can't drift.

| File | What it holds | When it changes |
|---|---|---|
| `docs/design/architecture-<area>.md` | One area as it is today: Rules today, components, data, its records (generated) | With every change to a rule, part or table of the area |
| `docs/design/NNNN-short-title.md` | One decision: front matter, then context, decision, alternatives, consequences | Written once. Later only its status, "The owner's calls" or "As built" |
| `docs/design/README.md` | The plans and the index (generated), and how to change the design | By sync |
| `docs/design/architecture.md` | The overview: what the system is, its areas, the diagram, how data moves between areas | Only when the areas or the flow between them change |
| `docs/design/plan-<name>.md` | The phased build of one big change, with the owner's calls | While it's built |
| `CLAUDE.md` / `AGENTS.md` | The rules, for AI agents, read at the start of every session | When the rules change |
| `scripts/design_docs.py` | The check, sync, and claiming numbers | Rarely; its settings are at the top |

## Rules today

The part of an area page that matters most:

```markdown
## Rules today

- **A session with no update for 6 hours is closed as interrupted when a new one starts.** Why: [0015](0015-session-timeouts.md). Test: `tests/test_sessions.py::test_stale_session_closes`.
- **Lists sort by the name people gave things, then by the date they were added.** Why: [0042](0042-names-first.md).
```

- **One line per rule,** stated as the rule, not as history. "Sessions close after 6 hours", not "0015 said 8 hours, but 0031 changed it".
- **Each line cites the record in effect.** The check fails a line that cites a superseded record, so the line moves forward when the decision does.
- **A test where one fits,** written as `Test:` and a path, with `::name` if you like. The check fails when the file or name doesn't exist.
- **Small calls go here too:** an order, a colour or a label. One line stops an agent undoing it, and it costs no record.

## A decision record

```markdown
---
status: Accepted
date: 2026-11-21
area: devices
builds-on: ["0001"]
amends: ["0004 (the retry limit)"]
enforced-by: ["tests/test_devices.py::test_never_wakes"]
---

# 0009. Never wake a device implicitly, and log every billable call

In the context of …, facing …, we decided … and not …, to achieve …, accepting ….

## Context
## Decision
## Alternatives considered
## Consequences
```

- **When a record is needed:** a choice that is hard to reverse, crosses areas, or trades one quality for another. Anything smaller is a line in Rules today.
- **The title states the decision** as a sentence, not a topic: "Keep maintenance events loose: free-text type plus JSON details", not "Maintenance events". It's the record's line in the index, 160 characters at most. A record can add `summary:` for a fuller index line.
- **The first paragraph is a Y-statement:** the context, the concern, the choice, what it wasn't, what it gains and what it costs, in one sentence. An agent can stop reading there.
- **Links are written only on the newer record:** `builds-on`, `amends`, `supersedes`, and `related` for anything looser. A note in brackets says what it changed: `"0004 (the retry limit)"`. Sync shows each link and its note on both records: "Amends: 0004 (the retry limit)" on this one, and "Accepted (amended by 0009: the retry limit)" on the other. Record numbers are quoted, so any YAML reader keeps the leading zeros.
- **`status`** is the record's own: Proposed, Accepted or Rejected, with a note in brackets if needed. "Superseded by" and "amended by" are worked out from the records that supersede or amend it, and only once those are Accepted. A proposal changes nothing until it's accepted.
- **`enforced-by`** names what fails when the decision is broken: a test (`tests/test_x.py::test_y`), a check or a hook, or `review` when nothing can check it. It's needed once the record is Accepted, and the check confirms the file and name exist.
- **Under 600 words,** not counting the owner's calls or "As built". The research goes in the plan, or a notes file the record links.
- **Sections added later,** when they apply: "The owner's calls (date)", in the owner's words, and "As built (date)", saying what was built and what differs.

## Numbers that can't collide

Agents working in parallel pick the same "next number". So numbers are claimed, never picked:

```bash
python3 scripts/design_docs.py new "Use SQLite for local storage" --area core
```

This claims the next number and writes `docs/design/NNNN-use-sqlite-for-local-storage.md` from the template.

- **How a claim works:** it's a git ref, `refs/design-docs/records/NNNN`, created only if it doesn't exist yet. Git refs are shared by every worktree of a clone, so two agents on one machine can't take the same number.
- **With `--remote origin`,** or `RESERVE_REMOTE = "origin"` at the top of the script, the claim is also pushed, with `--force-with-lease` set so it fails if someone else has the number. That covers agents working from other clones and cloud agents. The remote has to accept refs outside branches and tags. A plain bare repository does, and the kit's tests use one; check your host before relying on it. These refs aren't fetched by a normal `git fetch`, so they don't clutter anyone's branches.
- **A claim made offline** with `--local`, when `RESERVE_REMOTE` is set, lives only in your clone. Push its ref with the commit that adds the record, `git push origin main refs/design-docs/records/NNNN`, or another clone can take the number; `new` reminds you.
- **The check fails on two files with one number** anyway: the backstop for work done without the script. `python3 scripts/design_docs.py renumber docs/design/NNNN-title.md` moves one of them to the next free number. It updates links that name the file and lists the other places that mention the old number, since only a person can tell which record those mean.
- **Other numbered files** work the same way. Add a kind to `NUMBERED` at the top of the script, for example `"migrations": ("app/sql/[0-9][0-9][0-9]_*.sql", 3)`. `python3 scripts/design_docs.py reserve migrations` then claims the next migration number, and the check fails on a repeated one.

## The rules

1. **Same commit.** A change to how an area works updates its Rules today in the same commit as the code, and a real decision brings its record.
2. **Records are history.** An accepted record's text isn't rewritten. A changed decision is a new record that amends or supersedes it.
3. **Generated means generated.** Nobody edits a generated block. After a merge conflict inside one, keep either side and run `python3 scripts/design_docs.py sync`. A block sits between `<!-- BEGIN GENERATED … -->` and `<!-- END GENERATED … -->` comments: a Markdown viewer with raw HTML turned off shows them as text, so a viewer you build for the docs should hide HTML comments.
4. **Numbers are claimed** with `new` or `reserve`, never picked by hand.
5. **Proposed becomes Accepted when built,** with "As built" and `enforced-by`.
6. **Conflicts are raised first.** A request that conflicts with an accepted record, or a rule in Rules today, is pointed out before it's done.
7. **Code cites records.** A comment like `# never wakes the device (ADR 0009)` leads from the code to the reason. The check fails on a citation of a record that doesn't exist, and warns on one that's been superseded.

## Big changes: proposal, calls, plan, build

A change too big for one record goes through these steps:

1. **Proposal.** Research, the options and a recommendation, in a conversation or a draft.
2. **The owner's calls.** The open questions, numbered, each with the recommended answer first. Nothing is built while they're open.
3. **Records and a plan.** A Proposed record for each part, and `plan-<name>.md` from the template, with:
   - front matter giving its status (`proposed`, `open`, `on-hold` or `finished`) and the records it builds;
   - the owner's calls;
   - the phases, each with a "Done when" line.
4. **Approval.** The plan's status line records who approved it, when and in what words, and its front matter moves to `open`.
5. **Build, phase by phase.** Each phase's records move to Accepted, with "As built", `enforced-by`, and the area's Rules today.
6. **Finished.** The plan's status moves to `finished` and it stays as the record of how it was built.

## How agents follow it

- **`CLAUDE.md`** (and `AGENTS.md` for other agents) carries the rules in a few lines: read the area's Rules today first, change it in the same commit, claim numbers, records are history, raise conflicts, plan big changes. Keep the file short and let it point at the docs: agents follow a short file better than a long one.
  - **Conventions live on the area pages,** not in `CLAUDE.md`. The template's has a table of which page to read for which work, and a few **hard lines**: the rules that hold everywhere and cost most when broken. Each hard line is also a rule on its page, with a test. In the project the kit came from, moving the conventions out halved the file, to about 1,000 words.
- **The area pages** are what an agent reads before a change. Rules today are short enough to read whole.
- **The citations in code** tell an agent which records apply to what it's changing.
- **The pre-commit hook and CI** catch what an agent forgets: a missed sync, a rule citing an old record, a test that was renamed, a number taken twice.
- **Optional:** where your agent supports instructions scoped to paths (Claude Code's `.claude/rules/` files with `paths:`), point each area's code at its page, so reading the code loads a reminder to read the area's rules. Point, don't copy: a file that says "read Rules today in `architecture-<area>.md`" and repeats only the area's hard line can't drift from the page.

## Keep it checked

`python3 scripts/design_docs.py check` exits 1 and lists the problems. It checks that:

- every record has front matter with a known status, a date and an area, and its title line has its own number;
- every link in front matter names a record that exists, and nothing amends or supersedes a rejected record;
- no two records, or two files of any kind in `NUMBERED`, share a number;
- the generated parts (headers, index, plans, area lists) are what sync would write;
- every area page is linked from the overview, links back, and has Rules today; every rule cites a record in effect, and its tests exist;
- each record from `STRICT_FROM` on is at most 600 words with a title of 160 characters or fewer, and an accepted one names an `enforced-by` that exists;
- every plan has a known status and its records exist;
- every link between the docs resolves;
- every `ADR NNNN` cited in tracked files exists.

It warns, without failing, when an area page or the overview passes 4,000 words, or code cites a superseded record. Rules today are what fill a page, so split the area rather than trim its rules. When it passes, it counts the rules and how many name no test; `check --untested` lists those, the first place to look for a rule that guards something and isn't pinned. It doesn't judge whether a rule is right, or which area something belongs to: those are for review.

Run it wherever the project runs its checks:

**pytest:** add `tests/test_design_docs.py`:

```python
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("design_docs", ROOT / "scripts" / "design_docs.py")
design_docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(design_docs)


def test_design_docs():
    errors, _warnings = design_docs.check(ROOT)
    assert not errors, "\n".join(errors)
```

**A git pre-commit hook:** `new-project.py` installs one. By hand, add this line to `.git/hooks/pre-commit`:

```bash
python3 scripts/design_docs.py check || exit 1
```

**CI:** `new-project.py --ci github` writes `.github/workflows/design-docs.yml`; elsewhere, add a step that runs `python3 scripts/design_docs.py check`.

## Moving a project from the old layout

Projects set up with the first version of this kit have records with `- **Status:**` header bullets and a hand-kept index. On a clean working tree:

```bash
cp design-docs-as-code/template/scripts/design_docs.py my-project/scripts/
python3 my-project/scripts/design_docs.py adopt
```

`adopt` converts the project in four steps:

1. **The records:** each record's header bullets become front matter.
   - Its area comes from its section in the old index. A superseded record takes its successor's area.
   - An index line that differs from the record's title becomes its `summary`.
   - "Superseded by" and "amended by", whether the record's own status said so or only the index did, become links on the newer record.
   - What each link changed is kept as its note: from the newer record's link line ("Amends: 0034 (the period buttons)") or, failing that, the older record's status ("the floor amended by 0125").
   - "Will amend", "Will supersede", "Informs" and similar fields become `amends`, `supersedes` or `related`.
   - A "Supersedes" whose older record stayed in effect becomes `amends`. So does a "superseded by" in a status that starts with Accepted: "Accepted; its hosting superseded by 0020" means 0020 amends it.
2. **The plans** get front matter from the old Plans lists.
3. **The README's plans and index** become generated blocks. The text around them stays.
4. **Each area page** gets an empty Rules today. `STRICT_FROM` is set to the day after the newest record converted, so those records, even one written that day, keep their length and needn't name what enforces them.

Then `git diff` shows every change. Three things are left to do by hand:

- the README's and `CLAUDE.md`'s wording;
- the old `check_design_docs.py` and its test;
- filling in each area's Rules today from its records. That's the work that pays. adopt's report lists what a status said beyond its links (a status that also named its amendments keeps only its first word, like "Accepted"), so an "on hold" isn't lost.

## Updating a copy of the script

Each project has its own copy of `scripts/design_docs.py`; `python3 scripts/design_docs.py --version` names the kit's version it came from. Fix a defect in the kit first, with a test, then copy the script into each project again and set its settings at the top (`STRICT_FROM`, `PAGE_WORDS`, `RESERVE_REMOTE`, `NUMBERED`) back to the project's.

## Writing them

- **Plain words, short sentences.** A rule or a record is read by someone who wasn't there, often an agent with no other context.
- **Real numbers only,** with where they came from and when. "Read 2026-12-10" beats a figure nobody can check.
- **The owner's words** when recording a call or an approval, quoted.
- **Link, don't repeat.** A rule links its record rather than restating the reasoning, and a record links the records it builds on.
- **No secrets, personal data or real identifiers** in the docs, which are committed with the code.

## Where the ideas come from

- **[MADR](https://adr.github.io/madr/):** front matter for a record's metadata, and a Confirmation section that says how a decision is checked (`enforced-by` here).
- **[Y-statements](https://ozimmer.ch/practices/2020/04/27/ArchitectureDecisionMaking.html):** a decision in one sentence.
- **[PEP 1](https://peps.python.org/pep-0001/):** once settled, a proposal is a historical document, and the current behaviour lives in the reference docs. The area pages play that part here.
- **[OpenSpec](https://github.com/Fission-AI/OpenSpec):** specs that say what's true now, kept apart from the changes made to them.
- **Fitness functions** such as [ArchUnit](https://github.com/TNG/ArchUnit): rules that run as tests.
- **Numbering:**
  - [adr-tools issue #102](https://github.com/npryce/adr-tools/issues/102), sequential numbers colliding across branches;
  - [log4brains](https://github.com/thomvaill/log4brains), IDs that can't collide;
  - [KEPs](https://github.com/kubernetes/enhancements/blob/master/keps/README.md), numbers given by an issue.
