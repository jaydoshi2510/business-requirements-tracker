# Business Requirements Tracker

A small command-line tool for documenting software requirements the way a
business analyst would: projects, requirements with MoSCoW priority and a
named source/stakeholder, user stories, Given/When/Then acceptance criteria,
a traceability view, and a coverage report that shows where the gaps are.

> **Honest framing:** this is a portfolio project I built to practise and
> demonstrate business-analysis documentation and traceability concepts,
> alongside my IT support / application support background. The demo data is
> a fictional helpdesk-portal example, it is not work from a BA role.

## The problem

Requirements often live in scattered docs and chat threads. When that
happens, nobody can quickly answer basic questions: *Where did this
requirement come from? Which user stories implement it? How will we know
it's done? Which requirements have no acceptance criteria yet?* This tool
keeps those links explicit in one local database and can export a readable
requirements specification from them.

## Features

- **Projects**, group requirements by initiative.
- **Requirements**, title, description, type (`functional` /
  `non-functional`), MoSCoW priority (`Must` / `Should` / `Could` /
  `Won't`), status (`draft` / `approved` / `in-progress` / `done`), and
  source/stakeholder (who asked for it, and how it was elicited).
- **User stories**, *As a … / I want … / So that …*, linked to a
  requirement, with their own status.
- **Acceptance criteria**, *Given / When / Then*, linked to a user story
  and/or directly to a requirement (handy for non-functional requirements
  like performance, which often have no story).
- **Traceability view**, requirement → stories → criteria → status, with
  gaps called out explicitly.
- **Coverage report**, % of requirements with stories, % with acceptance
  criteria, and breakdowns by status, priority, and type.
- **Gaps report**, the specific requirements behind those percentages,
  blocking gaps first (a Must requirement, or one already approved, in
  progress, or done, with no acceptance criteria), then warnings (empty
  drafts, stories with no criteria, missing source). Exits `1` when a
  blocking gap exists, so it can gate a script or a review checklist.
- **Search & filter**, keyword search across title/description/source;
  filter by project, status, priority, or type.
- **Export**, a Markdown requirements specification, plus CSV and JSON.
- **Seed demo data**, a fictional helpdesk-portal project (6 requirements,
  4 stories, 5 acceptance criteria) so you can explore immediately.

## BA concepts used, briefly

- **Functional vs non-functional requirements**, what the system *does*
  (submit a ticket) vs how well it must do it (pages load in < 2 s, WCAG
  2.2 AA).
- **MoSCoW prioritization**, Must / Should / Could / Won't (this time),
  used to scope a release with stakeholders.
- **User stories**, requirements from the user's perspective, keeping the
  *why* ("so that…") attached to the *what*.
- **Acceptance criteria (Given/When/Then)**, testable conditions that define
  "done" before development starts.
- **Traceability**, following a requirement through stories and criteria
  to its status, so impact of a change (or a missing test) is visible.
- **Source/stakeholder**, recording where each requirement came from
  (interview, survey, policy) so it can be validated later.

## Tech

- Python 3.10+, **standard library only** (`argparse`, `sqlite3`, `csv`,
  `json`); nothing to install.
- SQLite database file, configurable with `--db` (default
  `requirements.db`, git-ignored).
- `unittest` test suite (26 tests) using temporary databases.

## Setup

```bash
git clone https://github.com/jaydoshi2510/business-requirements-tracker.git
cd business-requirements-tracker
python3 tracker.py seed        # load the fictional demo data
python3 tracker.py report
```

## Usage

Real output from the seeded demo:

```console
$ python3 tracker.py seed
Seeded demo project id=1 (6 requirements, 4 stories, 5 acceptance criteria)

$ python3 tracker.py report
Coverage report
  Requirements:            6
  With user stories:       3 (50.0%)
  With acceptance criteria:  3 (50.0%)
  User stories:            4
  Acceptance criteria:     5
  By status:               approved=2, done=1, draft=2, in-progress=1
  By priority (MoSCoW):    Could=1, Must=3, Should=2
  By type:                 functional=4, non-functional=2
```

The coverage numbers are deliberately imperfect: the demo includes
requirements with no stories yet (knowledge-base search, accessibility) so
the traceability gaps are visible rather than hidden. The `gaps` command
names them one by one:

```console
$ python3 tracker.py gaps
Documentation gaps: 4 (1 blocking)
[BLOCKING] REQ-3 Email notifications on status change: approved requirement has no acceptance criteria
[WARNING] REQ-3 Email notifications on status change: user story US-4 has no acceptance criteria
[WARNING] REQ-4 Search the knowledge base: no user story or acceptance criteria yet
[WARNING] REQ-6 Meet WCAG 2.2 AA accessibility: no user story or acceptance criteria yet
```

```console
$ python3 tracker.py trace
REQ-1   [done       ] [Must  ] [functional] Submit a support ticket  (source: IT Service Desk lead (stakeholder interview))
  └─ US-1 [done]: As an employee, I want to submit a support ticket online, so that I don't have to email the helpdesk and wait for a reply.
       └─ AC-1: Given I am signed in to the portal, When I submit a ticket with a category, urgency, and description, Then I see a confirmation with a ticket number.
       └─ AC-2: Given I submit a ticket without a description, When I click Submit, Then the form shows an error and no ticket is created.
  └─ US-2 [done]: As a helpdesk agent, I want tickets to arrive with a category and urgency, so that I can triage and assign them without a follow-up email.
       └─ AC-3: Given a ticket was submitted with category 'Password reset', When an agent opens the triage queue, Then the ticket shows its category and urgency.
REQ-2   [in-progress] [Must  ] [functional] Track ticket status  (source: Employee survey)
  └─ US-3 [in-progress]: As an employee, I want to see my ticket's current status, so that I know whether anyone is working on it.
       └─ AC-4: Given my ticket is in progress, When I open My Tickets, Then I see its status, assigned agent, and last update time.
REQ-3   [approved   ] [Should] [functional] Email notifications on status change  (source: IT Service Desk lead)
  └─ US-4 [approved]: As an employee, I want an email when my ticket is updated, so that I don't have to keep checking the portal.
REQ-4   [draft      ] [Could ] [functional] Search the knowledge base  (source: Employee survey)
    (no stories or criteria yet, traceability gap)
REQ-5   [approved   ] [Must  ] [non-functional] Portal pages load quickly  (source: IT operations)
  └─ AC-5 (direct): Given the portal is under peak load (200 concurrent users), When an employee opens the ticket form, Then the page finishes loading within 2 seconds.
REQ-6   [draft      ] [Should] [non-functional] Meet WCAG 2.2 AA accessibility  (source: HR / accessibility policy)
    (no stories or criteria yet, traceability gap)
```

Exporting a requirements specification (Markdown; `csv` and `json` also
available):

```console
$ python3 tracker.py export --format md --output spec.md
Wrote md export to spec.md (3022 chars)
```

```markdown
# Requirements Specification

## Project: Helpdesk Portal (demo)

Fictional example: a self-service portal where employees submit and track IT support tickets instead of emailing the helpdesk.

- Requirements: 6
- With user stories: 3 (50.0%)
- With acceptance criteria: 3 (50.0%)

### REQ-1: Submit a support ticket

- Type: functional
- Priority (MoSCoW): Must
- Status: done
- Source / stakeholder: IT Service Desk lead (stakeholder interview)

Employees can create a ticket with category, urgency, and description.

**User story US-1** (done): As an employee, I want to submit a support ticket online, so that I don't have to email the helpdesk and wait for a reply.

- AC-1: **Given** I am signed in to the portal, **When** I submit a ticket with a category, urgency, and description, **Then** I see a confirmation with a ticket number.
```

Adding your own data:

```bash
python3 tracker.py add-project --name "Customer Portal" --description "Self-service account portal"
python3 tracker.py add-requirement --project-id 2 --title "Reset password by email" \
  --type functional --priority Must --status approved --source "Support ticket analysis"
python3 tracker.py add-story --requirement-id 7 --as-a "a customer" \
  --i-want "to reset my password by email" --so-that "I don't have to call support"
python3 tracker.py add-criterion --story-id 5 \
  --given "I requested a reset link" --when "I open the link within 30 minutes" \
  --then "I can set a new password"
python3 tracker.py list-requirements --priority Must --status approved
python3 tracker.py search password
python3 tracker.py --db my-project.db report   # use a different database file
```

Run `python3 tracker.py --help` or `python3 tracker.py <command> --help`
for all subcommands: `init`, `seed`, `add-project`, `list-projects`,
`add-requirement`, `list-requirements`, `add-story`, `list-stories`,
`add-criterion`, `list-criteria`, `trace`, `report`, `gaps`, `search`,
`export`.

## Tests

```bash
python3 -m unittest discover -s tests -v
# Ran 26 tests ... OK
```

Tests cover CRUD and validation (bad priority/type/status, orphan links,
criteria with no link), seed idempotency, coverage math, traceability
structure, gap rules and exit codes, search/filter, all three export
formats, and the CLI end to end.

## Project structure

```
business-requirements-tracker/
├── tracker.py            # CLI, SQLite schema, queries, reports, exports, seed data
├── tests/
│   └── test_tracker.py   # 26 unittest tests (temporary databases)
├── README.md
├── LICENSE               # MIT
└── .gitignore            # ignores *.db, __pycache__, exported specs
```

## What this demonstrates

- Translating BA documentation practices, elicitation source tracking,
  MoSCoW prioritization, user stories, Given/When/Then acceptance criteria,
  and requirements traceability, into a working, tested tool.
- Relational data modelling in SQLite with foreign keys and check
  constraints enforcing the allowed types, priorities, and statuses.
- A clean `argparse` CLI with subcommands, validation with clear error
  messages, and Markdown/CSV/JSON export.
- Honest reporting: coverage percentages surface documentation gaps instead
  of hiding them.

## Future improvements

- Edit/delete commands and a change-history (audit) table per requirement.
- Requirement dependencies / conflict links ("REQ-3 depends on REQ-1").
- A traceability-matrix export (requirement × story × criterion grid).
- Import from CSV so an existing spreadsheet of requirements can be loaded.
- A small web UI on top of the same SQLite schema.

## License

MIT, see [LICENSE](LICENSE). © 2026 Jay Doshi.
