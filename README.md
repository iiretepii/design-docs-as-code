# Design docs that keep up: how the setup works, and a kit to start a project with it

Keep current design rules and their rationale next to the code. The kit generates navigation and checks document structure and references. Project tests verify behavior, and review keeps the rules aligned with what ships.

It grew out of one project, built mostly by AI agents, which wrote 173 decision records in three weeks (2026-11-21 to 2026-12-12). Its first layout, a numbered log of records with a hand-kept index, became hard to use. An outside review measured the project on 2026-12-13. The figures describe that one project, so read them as what went wrong there, not as rates to expect:

- **Records were amended faster than anyone could read them.** 79 of the 173 (46%) had been amended by later records, 25 of them by three or more. Finding a record's current state meant reading one record for the median record, nine or more for one record in ten, and 47 at worst. One question, how charging sessions are closed, took 23 records and 33,000 words to answer. The records came to 210,000 words, more than the 183,000 words of code.
- **The hand-kept links drifted.** For 20 records, the record and the index named different amending records.
- **Parallel agents collided.** On one day, agents on separate branches wrote two different records numbered 0174 and three different migrations numbered 059.

This version keeps what worked and changes the rest:

- **What it keeps:** records in the repo, in the same commit as the code, with titles that state the decision.
- **What changes:**
  - each area's page says how things work now;
  - the index, record headers, and backlinks are generated;
  - numbers are claimed rather than picked;
  - the installed local hook checks the staged design docs and references.

This repo has:

- this explainer;
- [`template/`](template/): the files a new project starts with;
- [`new-project.py`](new-project.py): copies the template into a project, fills in its name and areas, and installs the check;
- [`template/scripts/design_docs.py`](template/scripts/design_docs.py): one script that generates, checks, claims numbers and moves old projects over;
- [`tests/`](tests/): tests of the kit itself (`python3 -m unittest discover -s tests`).

Everything needs only Python 3.9 or later and Git 2.31 or later.

## Start a new project

```bash
git clone https://github.com/iiretepii/design-docs-as-code.git
```

```bash
mkdir -p ~/Developer/my-project
git -C ~/Developer/my-project init
python3 design-docs-as-code/new-project.py ~/Developer/my-project --name "My Project" --area "Core: the main features" --area "Operations: hosting, deploys, tooling, tests and these docs"
```

Each `--area` is `Name`, `Name: what's in it`, or `Name=slug: what's in it`; its page is `architecture-<slug>.md`. List the area that covers tooling and docs last, because the first record, about this setup itself, goes under it (with its first rule already in `Rules today`). Without `--area` you get Core and Operations. Add `--ci github` for a GitHub Actions workflow that runs the check, `--tracked-hook` for a repo-tracked `.githooks/pre-commit`, and `--no-hook` to skip the git hook.

It creates:

```
my-project/
├── AGENTS.md                        the rules for AI agents (canonical; added to the end if the file exists)
├── CLAUDE.md                        points Claude Code at @AGENTS.md (no duplicated rules)
├── .git/hooks/pre-commit            checks staged files (or .githooks/ with --tracked-hook)
├── scripts/design_docs.py           generates, checks, pulls context, and claims numbers
└── docs/design/
    ├── README.md                    the index: plans, then records by area (generated)
    ├── architecture.md              the overview, with a row per area
    ├── architecture-core.md         one page per area: Rules today, components, data (optional paths: front matter)
    ├── architecture-operations.md
    ├── 0001-record-design-decisions.md   the first record: this setup
    └── templates/
        ├── decision.md              a decision record
        ├── area.md                  an area page
        └── plan.md                  a phased plan
```

The installer stops if `docs/design/` already has files or the checker already exists. It leaves a configured hook manager in place. In a linked worktree, configure the hook separately from the primary checkout. Then describe the project at the top of `architecture.md`, say what each area covers, and commit it all as the project's first design commit.

## The idea

Three layers, each with one job:

1. **Area pages say how things work now.** Each area's page starts with its **Rules today**: one line per rule the area keeps, citing the record that explains it and the test that pins it. The page is edited in place, in the same commit as the code that changes a rule. It's what an agent reads before touching the area.
2. **Decision records say why.** One decision each, with its context, the alternatives and the consequences. They're history: a changed decision is a new record that amends or supersedes the old one, and the old one's text isn't touched.
3. **Checks and tests hold it.** Name the check, test, or review that verifies each record. The installed hook validates the files in the Git index. Run the project's own tests in CI.

These navigation and status details are **generated** from the front matter:

- each record's header, including "amended by" and "superseded by";
- the index (grouped by area, with superseded and rejected at the end);
- the plans list;
- with `"SYNC_CLAUDE_RULES": true` in settings, path-scoped `.claude/rules/design-<area>.md` pointers when an area page declares `paths:`.

Run `sync` after changing the inputs. The checker flags stale generated content. Area pages stay focused on `Rules today`, components and data, and link to the index in `README.md`.

| File | What it holds | When it changes |
|---|---|---|
| `docs/design/architecture-<area>.md` | One area as it is today: optional `paths:`, Rules today, components, data | With every change to a rule, part or table of the area |
| `docs/design/NNNN-short-title.md` | One decision: front matter, then context, decision, alternatives, consequences | Written once. Later only its status, "The owner's calls" or "As built" |
| `docs/design/README.md` | The plans and the index (generated), and how to change the design | By sync |
| `docs/design/architecture.md` | The overview: what the system is, its areas, the diagram, how data moves between areas | Only when the areas or the flow between them change |
| `docs/design/plan-<name>.md` | The phased build of one big change, with the owner's calls | While it's built |
| `AGENTS.md` / `CLAUDE.md` | The rules, for AI agents (single-sourced in `AGENTS.md`; `CLAUDE.md` imports `@AGENTS.md`) | When the rules change |
| `scripts/design_docs.py` | The check, sync, context lookup, merge driver, and claiming numbers | Rarely; keep project settings in `docs/design/settings.json` |

## Rules today

The part of an area page that matters most:

```markdown
## Rules today

- **A session with no update for 6 hours is closed as interrupted when a new one starts.** Why: [0015](0015-session-timeouts.md). Test: `tests/test_sessions.py::test_stale_session_closes`.
- **Lists sort by the name people gave things, then by the date they were added.** Call (2026-12-14): owner preference ("always alphabetical first"). Test: `tests/test_lists.py::test_sort_order`.
```

- **One line per rule,** stated as the rule, not as history. "Sessions close after 6 hours", not "0015 said 8 hours, but 0031 changed it". Every list item under the heading is a rule, whether it starts with `-`, `*`, `+` or a number, so none slips past the check.
- **Each current rule cites an Accepted record in effect.** Use an optional `## Proposed rules` section for planned or partially shipped changes and keep the current behavior in Rules today. When a record is amended, update the affected lines and cite the amending record there.
- **An Accepted record appears in its own area's Rules today** unless it explicitly sets `rule: "none (<reason>)"` for a decision with no ongoing rule. Other areas' pages may cite it too.
- **Give important rules a stable ID** with an optional `Rule ID:` followed by a backticked identifier such as `billing.retry-limit`. The checker rejects duplicate IDs in current rules.
- **A test where one fits,** written as `Test:` and a backticked path, with `::name` if you like. In a Python file the name must be a class or function definition, nested as written, and not marked to always skip or fail (`@pytest.mark.skip`, `xfail`, `@unittest.skip`; `skipif` is fine). In other languages the name must appear outside comments. The check doesn't run the test or read what it asserts: that's for the project's test runner and its reviewers.
- **Small calls go here too:** an order, a colour or a label. Tag them `Call (YYYY-MM-DD): <reason>` so they cost no record, carry provenance for future agents, and stand out in code review.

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
- **`status`** is the record's own: Proposed, Accepted or Rejected, with a note in brackets if needed. Reverse links take effect when the successor is Accepted. If two successors supersede the same decision, resolve the disagreement in one Accepted successor or a later Accepted record that supersedes both.
- **`enforced-by`** names what verifies the decision: a test (`tests/test_x.py::test_y`), a check or a hook, or `"review (<why human review is needed>)"`. It's needed once the record is Accepted. The checker verifies the reference and the project's own CI runs the test.
- **`rule`** is omitted when the record is cited in `Rules today`. Set `rule: "none (<reason>)"` only when an accepted record adds no ongoing rule (such as a one-time migration).
- **Under 600 words,** not counting the owner's calls or "As built". The research goes in the plan, or a notes file the record links.
- **Sections added later,** when they apply: "The owner's calls (date)", in the owner's words, and "As built (date)", saying what was built and what differs.

## Reserving numbers across worktrees and clones

Agents working in parallel pick the same "next number". So numbers are claimed, never picked:

```bash
python3 scripts/design_docs.py new "Use SQLite for local storage" --area core
```

This claims the next number and writes `docs/design/NNNN-use-sqlite-for-local-storage.md` from the template.

- **How a claim works:** it's a git ref, `<RESERVE_REF_PREFIX>/records/NNNN` (default `refs/design-docs/records/NNNN`), created only if it doesn't exist yet. Git refs are shared by every worktree of one clone, so agents in worktrees of one clone can't take the same number. Separate clones share nothing until they claim through one remote (next point), and without one, `new` and `reserve` say the number was claimed in this clone only. Numbers used by files on any local or remote-tracking branch are skipped too, so a record numbered by hand on a fetched branch isn't claimed again.
- **With `--remote origin`,** or `"RESERVE_REMOTE": "origin"` in `docs/design/settings.json`, the allocator checks the remote's claims and numbered files on its default branch. It pushes a unique claim object only to an absent ref. For cross-clone coordination, have every writer reserve on the same writable remote before publishing and keep those refs. Use the duplicate check on the merge result as a backstop. If the host restricts custom top-level refs, try a supported namespace such as `refs/notes/design-docs`.
- **Offline or sandboxed agents** can write `draft-<slug>.md` with `new --draft`. `check --allow-drafts` skips the draft-presence error while checking the rest of the docs. Run `finalize` against the shared remote before integrating. `--local` limits coordination to the current clone. The allocator reports an exhausted range before it creates an ID wider than the configured format.
- **The check fails on two files with one number** anyway: the backstop for work done without the script, and for clones that didn't claim through one remote, which can still choose the same number. `python3 scripts/design_docs.py renumber docs/design/NNNN-title.md` moves one of them to the next free number, updates links (both label and target), runs `sync`, and lists any remaining ambiguous bare-number mentions.
- **Parallel PRs and generated-block conflicts:** configure this merge driver in the Git environment that performs the merge. The driver handles generated blocks and surfaces ordinary text conflicts:

  ```bash
  git config merge.design-docs.driver "python3 scripts/design_docs.py merge-driver %O %A %B"
  echo "docs/design/*.md merge=design-docs" >> .gitattributes
  ```

  Then run `python3 scripts/design_docs.py sync` after merging to regenerate exact blocks. Git runs a merge driver only where it's configured, for a merge or rebase on that machine. GitHub's merge button and merge queue don't run it, so when generated blocks conflict in a pull request, merge or rebase locally, then sync.
- **Other numbered files** work the same way. Add a kind to `NUMBERED` in the settings file, for example `{"NUMBERED": {"migrations": ["app/sql/[0-9][0-9][0-9]_*.sql", 3]}}`. `python3 scripts/design_docs.py reserve migrations` claims the next migration number.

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

- **`AGENTS.md`** (with `CLAUDE.md` importing `@AGENTS.md`) carries the rules in one place: read the area's Rules today first, change it in the same commit, claim numbers, records are history, raise conflicts, plan big changes. Keep it focused on instructions the project needs and link to the relevant area pages.
  - **Conventions live on the area pages,** not in `AGENTS.md`. The template's has a table of which page to read for which work, and a few **hard lines**: the rules that hold everywhere and cost most when broken. Each hard line is also a rule on its page, with a test. In the project the kit came from, moving the conventions out cut the file from 2,193 words to 1,011 (2026-12-14).
- **Path-scoped context (`paths:` + `context`):** add optional `paths: ["src/billing/**"]` front matter to an area page. Then:
  - `python3 scripts/design_docs.py context <files...>` (or `--diff main`, `--json`) gives an agent the matching area's current rules, a labeled list of proposed rules, Y-statements of ADRs cited in those files, and decisions that reference those tests;
  - with `"SYNC_CLAUDE_RULES": true` (off by default), `python3 scripts/design_docs.py sync` writes `.claude/rules/design-<area>.md` pointers and removes obsolete generated pointers.

  Without `paths:`, `context` lists only the records cited in the files, and says that no area matched them.
- **The citations in code** (`ADR 0009`, `ADR-0009`, or `ADRs 0009, 0014`) tell an agent which records apply to what it's changing.
- **The pre-commit hook and CI** catch structural problems, including missed syncs, orphaned Accepted records, invalid rule citations, missing check references, and duplicate numbers.
- **Human review alignment (`check --diff main`):** compares against the merge base and prints affected areas, cited ADRs, and the locations of added `Call (...)`, `rule: none (...)`, and `review (...)` lines. It also lists rules whose cited test changed while their area page didn't, so a reviewer can confirm each rule still says what its test checks. Fetch the base history before using this command in a shallow checkout. Behavior changes and the need for updates remain reviewer decisions.

## Not proven yet

- **That area pages stay right.** In the project this came from, agents checking each area against its code (2026-12-14) found 31 errors in the pages' Components and Tables, written earlier. The check now catches a Components path that matches no file, but not a wrong description.
- **That agents do better with them.** Nobody has measured whether agents answer more correctly, or break fewer rules, with area pages and `context` than with a record index. To find out on your project, give agents the same tasks both ways, and compare correct answers, regressions caught, review effort, and time or tokens.

## Keep it checked

`python3 scripts/design_docs.py check` exits 1 and lists the problems. It checks that:

- every record has front matter with a known status, a date and an area, and its title line has its own number;
- every link in front matter names a record that exists, nothing amends or supersedes a rejected record, nothing both amends and supersedes the same record, and `supersedes` has no cycles;
- no two records, or two files of any kind in `NUMBERED`, share a number, and no unfinalized `draft-*.md` records remain (unless `--allow-drafts`);
- the generated parts (headers, index, plans, and any `.claude/rules/` pointers) are what sync would write;
- every area page is linked from the overview, links back, and has Rules today. Each current rule cites an Accepted record in effect or a dated `Call (YYYY-MM-DD): <reason>`, and its check references resolve. Each backticked path in the page's Components table matches the end of a tracked file;
- each new record fits the length limits. An Accepted record names `enforced-by` and appears under its own area's current rules, unless it sets `rule: "none (<reason>)"`;
- every plan has a known status, valid date, and existing records, its `- **Status:**` line agrees with its front matter, and a finished plan lists no Proposed records;
- every link between the docs resolves;
- every `ADR NNNN` cited in tracked or untracked non-ignored files exists.

It warns when a page exceeds 4,000 words, an open plan has no Proposed records left, or code cites a superseded or rejected record. `check --untested` lists current rules without check references. JSON reports Accepted records with file references under `records_with_check_references` and review-only records separately.

Use `check --staged` to validate the exact files staged for a commit. Add `--history-base <ref>` to guard the decision text and existence of records already Accepted at the merge base. Generated headers and the owner's calls and As built sections can still be updated.

**What it doesn't check.** It doesn't run tests or read what they assert, so a rule can cite a real test that checks something else. It can't tell when a rule's words stop matching the code, when two rules contradict each other, or when a commit changes behavior without touching a page: `check --diff` lists the rules whose tests changed, but someone has to read them. A Components path counts as found when any tracked file ends with it. Accepted records' text is guarded only where `--history-base` runs: the workflow from `--ci github` runs it on pull requests, but the local hook and a direct push to the default branch don't.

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
python3 scripts/design_docs.py check --staged || exit 1
```

**CI:** `new-project.py --ci github` writes `.github/workflows/design-docs.yml`. Make the design check required on the merge result and run the project's own tests as part of CI. Elsewhere, add a step that runs `python3 scripts/design_docs.py check` on the merge result.

## Moving a project from the old layout

Projects set up with the first version of this kit have records with `- **Status:**` header bullets and a hand-kept index. On a clean working tree:

```bash
cp design-docs-as-code/template/scripts/design_docs.py my-project/scripts/
python3 my-project/scripts/design_docs.py adopt --dry-run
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
4. **Each area page** gets an empty Rules today. `adopt` records the converted IDs in `docs/design/settings.json`, so those records keep their length and legacy enforcement rules. New records from the same day use the current checks.

The preview shows proposed file changes. Supply an unambiguous area, status, and date when the old layout lacks them. Commit or set aside any changes under `docs/design/` before applying.

Then `git diff` shows every change. Three things are left to do by hand:

- the README's and `CLAUDE.md`'s wording;
- the old `check_design_docs.py` and its test;
- filling in each area's Rules today from its records. That's the work that pays. adopt's report lists what a status said beyond its links (a status that also named its amendments keeps only its first word, like "Accepted"), so an "on hold" isn't lost.

## Updating a copy of the script

Each project has its own copy of `scripts/design_docs.py`. `python3 scripts/design_docs.py --version` reports the kit version. Keep project settings in `docs/design/settings.json` so you can replace the script without copying settings between versions. Supported overrides include `TITLE_MAX`, `MAX_WORDS`, `PAGE_WORDS`, `RESERVE_REMOTE`, `RESERVE_REF_PREFIX`, `SYNC_CLAUDE_RULES`, and extra `NUMBERED` kinds. `adopt` manages `LEGACY_RECORDS`. Move any older script-level overrides into the JSON file before upgrading. Existing projects can retain their `STRICT_FROM` cutoff for compatibility.

When upgrading an installed 2.2 hook, change its command to `python3 scripts/design_docs.py check --staged || exit 1`. Move any Proposed rule out of Rules today, and update consumers of the old `test_enforced` JSON field. See [the changelog](CHANGELOG.md) for release notes.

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
