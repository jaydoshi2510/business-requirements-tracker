#!/usr/bin/env python3
"""Business Requirements Tracker, a portfolio CLI for BA documentation concepts.

Tracks projects, requirements (functional / non-functional, MoSCoW priority,
status, source/stakeholder), user stories (As a / I want / So that), and
acceptance criteria (Given / When / Then), with a traceability view and a
coverage report. Python 3.10+ standard library only; data lives in SQLite.

This is a portfolio project demonstrating business-analysis documentation and
traceability concepts. The seed data is a fictional example.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

REQUIREMENT_TYPES = ("functional", "non-functional")
PRIORITIES = ("Must", "Should", "Could", "Won't")  # MoSCoW
STATUSES = ("draft", "approved", "in-progress", "done")
DEFAULT_DB = "requirements.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS requirements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    req_type TEXT NOT NULL CHECK (req_type IN ('functional', 'non-functional')),
    priority TEXT NOT NULL CHECK (priority IN ('Must', 'Should', 'Could', 'Won''t')),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'approved', 'in-progress', 'done')),
    source TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS user_stories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requirement_id INTEGER NOT NULL REFERENCES requirements(id) ON DELETE CASCADE,
    as_a TEXT NOT NULL,
    i_want TEXT NOT NULL,
    so_that TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'approved', 'in-progress', 'done')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS acceptance_criteria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id INTEGER REFERENCES user_stories(id) ON DELETE CASCADE,
    requirement_id INTEGER REFERENCES requirements(id) ON DELETE CASCADE,
    given_text TEXT NOT NULL,
    when_text TEXT NOT NULL,
    then_text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (story_id IS NOT NULL OR requirement_id IS NOT NULL)
);
"""


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def connect(db_path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def _validate(value: str, allowed: tuple[str, ...], label: str) -> str:
    if value not in allowed:
        raise ValueError(f"Invalid {label}: {value!r}. Expected one of: {', '.join(allowed)}")
    return value


def add_project(conn, name: str, description: str = "") -> int:
    if not name.strip():
        raise ValueError("Project name must not be empty.")
    cur = conn.execute(
        "INSERT INTO projects (name, description) VALUES (?, ?)",
        (name.strip(), description.strip()),
    )
    conn.commit()
    return int(cur.lastrowid)


def add_requirement(conn, project_id: int, title: str, description: str = "",
                    req_type: str = "functional", priority: str = "Should",
                    status: str = "draft", source: str = "") -> int:
    if not title.strip():
        raise ValueError("Requirement title must not be empty.")
    _validate(req_type, REQUIREMENT_TYPES, "requirement type")
    _validate(priority, PRIORITIES, "priority")
    _validate(status, STATUSES, "status")
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        raise ValueError(f"No project with id {project_id}.")
    cur = conn.execute(
        """INSERT INTO requirements
           (project_id, title, description, req_type, priority, status, source)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (project_id, title.strip(), description.strip(), req_type, priority,
         status, source.strip()),
    )
    conn.commit()
    return int(cur.lastrowid)


def add_story(conn, requirement_id: int, as_a: str, i_want: str, so_that: str,
              status: str = "draft") -> int:
    for label, value in (("as-a", as_a), ("i-want", i_want), ("so-that", so_that)):
        if not value.strip():
            raise ValueError(f"User story {label} must not be empty.")
    _validate(status, STATUSES, "status")
    if conn.execute("SELECT 1 FROM requirements WHERE id = ?",
                    (requirement_id,)).fetchone() is None:
        raise ValueError(f"No requirement with id {requirement_id}.")
    cur = conn.execute(
        """INSERT INTO user_stories (requirement_id, as_a, i_want, so_that, status)
           VALUES (?, ?, ?, ?, ?)""",
        (requirement_id, as_a.strip(), i_want.strip(), so_that.strip(), status),
    )
    conn.commit()
    return int(cur.lastrowid)


def add_criterion(conn, given: str, when: str, then: str,
                  story_id: int | None = None,
                  requirement_id: int | None = None) -> int:
    for label, value in (("given", given), ("when", when), ("then", then)):
        if not value.strip():
            raise ValueError(f"Acceptance criterion {label} must not be empty.")
    if story_id is None and requirement_id is None:
        raise ValueError("A criterion must link to a story (--story-id) "
                         "and/or a requirement (--requirement-id).")
    if story_id is not None and conn.execute(
            "SELECT 1 FROM user_stories WHERE id = ?", (story_id,)).fetchone() is None:
        raise ValueError(f"No user story with id {story_id}.")
    if requirement_id is not None and conn.execute(
            "SELECT 1 FROM requirements WHERE id = ?", (requirement_id,)).fetchone() is None:
        raise ValueError(f"No requirement with id {requirement_id}.")
    cur = conn.execute(
        """INSERT INTO acceptance_criteria
           (story_id, requirement_id, given_text, when_text, then_text)
           VALUES (?, ?, ?, ?, ?)""",
        (story_id, requirement_id, given.strip(), when.strip(), then.strip()),
    )
    conn.commit()
    return int(cur.lastrowid)


# --------------------------------------------------------------------------- #
# Queries
# --------------------------------------------------------------------------- #
def list_projects(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT p.*, COUNT(r.id) AS requirement_count
           FROM projects p LEFT JOIN requirements r ON r.project_id = p.id
           GROUP BY p.id ORDER BY p.id"""
    ).fetchall()
    return [dict(r) for r in rows]


def list_requirements(conn, project_id=None, status=None, priority=None,
                      req_type=None) -> list[dict]:
    clauses, params = [], []
    if project_id is not None:
        clauses.append("project_id = ?"); params.append(project_id)
    if status:
        clauses.append("status = ?"); params.append(_validate(status, STATUSES, "status"))
    if priority:
        clauses.append("priority = ?"); params.append(_validate(priority, PRIORITIES, "priority"))
    if req_type:
        clauses.append("req_type = ?"); params.append(_validate(req_type, REQUIREMENT_TYPES, "type"))
    sql = "SELECT * FROM requirements"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def list_stories(conn, requirement_id=None) -> list[dict]:
    if requirement_id is not None:
        rows = conn.execute(
            "SELECT * FROM user_stories WHERE requirement_id = ? ORDER BY id",
            (requirement_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM user_stories ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def list_criteria(conn, story_id=None, requirement_id=None) -> list[dict]:
    clauses, params = [], []
    if story_id is not None:
        clauses.append("story_id = ?"); params.append(story_id)
    if requirement_id is not None:
        clauses.append("requirement_id = ?"); params.append(requirement_id)
    sql = "SELECT * FROM acceptance_criteria"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def search(conn, query: str, project_id=None) -> list[dict]:
    """Case-insensitive substring search across requirement title/description/source."""
    like = f"%{query}%"
    sql = """SELECT * FROM requirements
             WHERE (title LIKE ? OR description LIKE ? OR source LIKE ?)"""
    params: list = [like, like, like]
    if project_id is not None:
        sql += " AND project_id = ?"; params.append(project_id)
    sql += " ORDER BY id"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def traceability(conn, project_id=None) -> list[dict]:
    """Requirement -> stories -> criteria (direct or via story), with status."""
    result = []
    for req in list_requirements(conn, project_id=project_id):
        stories = []
        for story in list_stories(conn, requirement_id=req["id"]):
            story = dict(story)
            story["criteria"] = list_criteria(conn, story_id=story["id"])
            stories.append(story)
        result.append({
            "requirement": req,
            "stories": stories,
            "direct_criteria": list_criteria(conn, requirement_id=req["id"]),
        })
    return result


def coverage_report(conn, project_id=None) -> dict:
    reqs = list_requirements(conn, project_id=project_id)
    total = len(reqs)
    with_stories = 0
    with_criteria = 0
    for entry in traceability(conn, project_id=project_id):
        if entry["stories"]:
            with_stories += 1
        has_criteria = bool(entry["direct_criteria"]) or any(
            s["criteria"] for s in entry["stories"])
        if has_criteria:
            with_criteria += 1
    pct = lambda n: round(100.0 * n / total, 1) if total else 0.0  # noqa: E731
    return {
        "total_requirements": total,
        "with_stories": with_stories,
        "with_stories_pct": pct(with_stories),
        "with_criteria": with_criteria,
        "with_criteria_pct": pct(with_criteria),
        "by_status": dict(Counter(r["status"] for r in reqs)),
        "by_priority": dict(Counter(r["priority"] for r in reqs)),
        "by_type": dict(Counter(r["req_type"] for r in reqs)),
        "total_stories": sum(len(e["stories"]) for e in traceability(conn, project_id)),
        "total_criteria": conn.execute(
            "SELECT COUNT(*) FROM acceptance_criteria").fetchone()[0]
            if project_id is None else sum(
                len(e["direct_criteria"]) + sum(len(s["criteria"]) for s in e["stories"])
                for e in traceability(conn, project_id)),
    }


def gap_report(conn, project_id=None) -> list[dict]:
    """List documentation gaps, blocking first.

    Blocking: a Must requirement with no acceptance criteria anywhere,
    or a requirement already approved, in progress, or done with no
    criteria, because "done" cannot be tested. Warning: no story and
    no direct criteria, a story with no criteria of its own, or no
    source/stakeholder recorded. A non-functional requirement with
    direct criteria and no story is not a gap.
    """
    gaps = []
    for entry in traceability(conn, project_id=project_id):
        r = entry["requirement"]
        criteria = len(entry["direct_criteria"]) + sum(
            len(story["criteria"]) for story in entry["stories"])
        def add(severity, issue):
            gaps.append({"severity": severity, "requirement_id": r["id"],
                         "title": r["title"], "issue": issue})
        if criteria == 0 and r["priority"] == "Must":
            add("blocking", "Must requirement has no acceptance criteria")
        elif criteria == 0 and r["status"] in ("approved", "in-progress", "done"):
            add("blocking", f"{r['status']} requirement has no acceptance criteria")
        if not entry["stories"] and not entry["direct_criteria"]:
            if criteria == 0 and r["priority"] != "Must" and r["status"] == "draft":
                add("warning", "no user story or acceptance criteria yet")
        for story in entry["stories"]:
            if not story["criteria"]:
                add("warning", f"user story US-{story['id']} has no acceptance criteria")
        if not r["source"]:
            add("warning", "no source or stakeholder recorded")
    order = {"blocking": 0, "warning": 1}
    gaps.sort(key=lambda g: (order[g["severity"]], g["requirement_id"], g["issue"]))
    return gaps


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
def export_markdown(conn, project_id=None) -> str:
    projects = list_projects(conn)
    if project_id is not None:
        projects = [p for p in projects if p["id"] == project_id]
    lines = ["# Requirements Specification", ""]
    for project in projects:
        lines += [f"## Project: {project['name']}", ""]
        if project["description"]:
            lines += [project["description"], ""]
        report = coverage_report(conn, project_id=project["id"])
        lines += [
            f"- Requirements: {report['total_requirements']}",
            f"- With user stories: {report['with_stories']} "
            f"({report['with_stories_pct']:.1f}%)",
            f"- With acceptance criteria: {report['with_criteria']} "
            f"({report['with_criteria_pct']:.1f}%)",
            "",
        ]
        for entry in traceability(conn, project_id=project["id"]):
            r = entry["requirement"]
            lines += [
                f"### REQ-{r['id']}: {r['title']}",
                "",
                f"- Type: {r['req_type']}",
                f"- Priority (MoSCoW): {r['priority']}",
                f"- Status: {r['status']}",
                f"- Source / stakeholder: {r['source'] or '(none recorded)'}",
                "",
            ]
            if r["description"]:
                lines += [r["description"], ""]
            for s in entry["stories"]:
                lines += [
                    f"**User story US-{s['id']}** ({s['status']}): "
                    f"As {s['as_a']}, I want {s['i_want']}, so that {s['so_that']}.",
                    "",
                ]
                for c in s["criteria"]:
                    lines.append(
                        f"- AC-{c['id']}: **Given** {c['given_text']}, "
                        f"**When** {c['when_text']}, **Then** {c['then_text']}.")
                if s["criteria"]:
                    lines.append("")
            for c in entry["direct_criteria"]:
                lines.append(
                    f"- AC-{c['id']} (direct): **Given** {c['given_text']}, "
                    f"**When** {c['when_text']}, **Then** {c['then_text']}.")
            if entry["direct_criteria"]:
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_csv(conn, project_id=None) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "project_id", "title", "description", "type",
                     "priority", "status", "source", "story_count", "criteria_count"])
    for entry in traceability(conn, project_id=project_id):
        r = entry["requirement"]
        criteria = len(entry["direct_criteria"]) + sum(
            len(s["criteria"]) for s in entry["stories"])
        writer.writerow([r["id"], r["project_id"], r["title"], r["description"],
                         r["req_type"], r["priority"], r["status"], r["source"],
                         len(entry["stories"]), criteria])
    return buf.getvalue()


def export_json(conn, project_id=None) -> str:
    data = {
        "projects": [p for p in list_projects(conn)
                     if project_id is None or p["id"] == project_id],
        "traceability": traceability(conn, project_id=project_id),
        "coverage": coverage_report(conn, project_id=project_id),
    }
    return json.dumps(data, indent=2) + "\n"


EXPORTERS = {"md": export_markdown, "csv": export_csv, "json": export_json}


# --------------------------------------------------------------------------- #
# Seed demo data (fictional)
# --------------------------------------------------------------------------- #
def seed_demo(conn) -> int:
    """Insert a fictional helpdesk-portal example. Returns the project id.

    Idempotent by project name: seeding twice does not duplicate the project.
    """
    existing = conn.execute(
        "SELECT id FROM projects WHERE name = ?", ("Helpdesk Portal (demo)",)
    ).fetchone()
    if existing:
        return int(existing["id"])

    pid = add_project(
        conn, "Helpdesk Portal (demo)",
        "Fictional example: a self-service portal where employees submit and "
        "track IT support tickets instead of emailing the helpdesk.")

    r1 = add_requirement(conn, pid, "Submit a support ticket",
        "Employees can create a ticket with category, urgency, and description.",
        "functional", "Must", "done", "IT Service Desk lead (stakeholder interview)")
    r2 = add_requirement(conn, pid, "Track ticket status",
        "Employees can see the current status and history of their tickets.",
        "functional", "Must", "in-progress", "Employee survey")
    r3 = add_requirement(conn, pid, "Email notifications on status change",
        "Requester is emailed when their ticket status changes or an agent replies.",
        "functional", "Should", "approved", "IT Service Desk lead")
    add_requirement(conn, pid, "Search the knowledge base",
        "Employees can search help articles before submitting a ticket.",
        "functional", "Could", "draft", "Employee survey")
    r5 = add_requirement(conn, pid, "Portal pages load quickly",
        "Key pages load within 2 seconds on the office network at peak load.",
        "non-functional", "Must", "approved", "IT operations")
    add_requirement(conn, pid, "Meet WCAG 2.2 AA accessibility",
        "Portal meets WCAG 2.2 AA so all employees can use it with assistive tech.",
        "non-functional", "Should", "draft", "HR / accessibility policy")

    s1 = add_story(conn, r1, "an employee", "to submit a support ticket online",
                   "I don't have to email the helpdesk and wait for a reply",
                   status="done")
    s2 = add_story(conn, r1, "a helpdesk agent", "tickets to arrive with a category and urgency",
                   "I can triage and assign them without a follow-up email",
                   status="done")
    s3 = add_story(conn, r2, "an employee", "to see my ticket's current status",
                   "I know whether anyone is working on it", status="in-progress")
    s4 = add_story(conn, r3, "an employee", "an email when my ticket is updated",
                   "I don't have to keep checking the portal", status="approved")

    add_criterion(conn, "I am signed in to the portal",
                  "I submit a ticket with a category, urgency, and description",
                  "I see a confirmation with a ticket number", story_id=s1)
    add_criterion(conn, "I submit a ticket without a description",
                  "I click Submit",
                  "the form shows an error and no ticket is created", story_id=s1)
    add_criterion(conn, "a ticket was submitted with category 'Password reset'",
                  "an agent opens the triage queue",
                  "the ticket shows its category and urgency", story_id=s2)
    add_criterion(conn, "my ticket is in progress",
                  "I open My Tickets",
                  "I see its status, assigned agent, and last update time", story_id=s3)
    add_criterion(conn, "the portal is under peak load (200 concurrent users)",
                  "an employee opens the ticket form",
                  "the page finishes loading within 2 seconds", requirement_id=r5)
    return pid


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _fmt_requirement(r: dict) -> str:
    return (f"REQ-{r['id']:<3} [{r['status']:<11}] [{r['priority']:<6}] "
            f"[{r['req_type']}] {r['title']}"
            + (f"  (source: {r['source']})" if r["source"] else ""))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tracker.py",
        description="Business requirements tracker: projects, requirements, "
                    "user stories, acceptance criteria, traceability, coverage.")
    p.add_argument("--db", default=DEFAULT_DB,
                   help=f"SQLite database file (default: {DEFAULT_DB})")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Create the database schema")
    sub.add_parser("seed", help="Load the fictional helpdesk-portal demo data")

    sp = sub.add_parser("add-project", help="Add a project")
    sp.add_argument("--name", required=True)
    sp.add_argument("--description", default="")
    sub.add_parser("list-projects", help="List projects")

    sp = sub.add_parser("add-requirement", help="Add a requirement")
    sp.add_argument("--project-id", type=int, required=True)
    sp.add_argument("--title", required=True)
    sp.add_argument("--description", default="")
    sp.add_argument("--type", dest="req_type", choices=REQUIREMENT_TYPES,
                    default="functional")
    sp.add_argument("--priority", choices=PRIORITIES, default="Should",
                    help="MoSCoW priority")
    sp.add_argument("--status", choices=STATUSES, default="draft")
    sp.add_argument("--source", default="", help="Source / stakeholder")

    sp = sub.add_parser("list-requirements", help="List / filter requirements")
    sp.add_argument("--project-id", type=int)
    sp.add_argument("--status", choices=STATUSES)
    sp.add_argument("--priority", choices=PRIORITIES)
    sp.add_argument("--type", dest="req_type", choices=REQUIREMENT_TYPES)

    sp = sub.add_parser("add-story", help="Add a user story to a requirement")
    sp.add_argument("--requirement-id", type=int, required=True)
    sp.add_argument("--as-a", required=True)
    sp.add_argument("--i-want", required=True)
    sp.add_argument("--so-that", required=True)
    sp.add_argument("--status", choices=STATUSES, default="draft")

    sp = sub.add_parser("list-stories", help="List user stories")
    sp.add_argument("--requirement-id", type=int)

    sp = sub.add_parser("add-criterion", help="Add a Given/When/Then criterion")
    sp.add_argument("--given", required=True)
    sp.add_argument("--when", required=True)
    sp.add_argument("--then", required=True)
    sp.add_argument("--story-id", type=int)
    sp.add_argument("--requirement-id", type=int)

    sp = sub.add_parser("list-criteria", help="List acceptance criteria")
    sp.add_argument("--story-id", type=int)
    sp.add_argument("--requirement-id", type=int)

    sp = sub.add_parser("trace", help="Traceability: requirement -> stories -> criteria")
    sp.add_argument("--project-id", type=int)

    sp = sub.add_parser("report", help="Coverage report")
    sp.add_argument("--project-id", type=int)

    sp = sub.add_parser("gaps", help="List documentation gaps, blocking first")
    sp.add_argument("--project-id", type=int)

    sp = sub.add_parser("search", help="Search requirements by keyword")
    sp.add_argument("query")
    sp.add_argument("--project-id", type=int)

    sp = sub.add_parser("export", help="Export a requirements spec")
    sp.add_argument("--format", choices=sorted(EXPORTERS), default="md")
    sp.add_argument("--output", help="Write to this file instead of stdout")
    sp.add_argument("--project-id", type=int)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    conn = connect(args.db)
    try:
        init_db(conn)
        cmd = args.command
        exit_code = 0

        if cmd == "init":
            print(f"Initialized database: {args.db}")
        elif cmd == "seed":
            pid = seed_demo(conn)
            report = coverage_report(conn, project_id=pid)
            print(f"Seeded demo project id={pid} "
                  f"({report['total_requirements']} requirements, "
                  f"{report['total_stories']} stories, "
                  f"{report['total_criteria']} acceptance criteria)")
        elif cmd == "add-project":
            print(f"Project created: id={add_project(conn, args.name, args.description)}")
        elif cmd == "list-projects":
            for proj in list_projects(conn):
                print(f"[{proj['id']}] {proj['name']} "
                      f"({proj['requirement_count']} requirements)")
                if proj["description"]:
                    print(f"    {proj['description']}")
        elif cmd == "add-requirement":
            rid = add_requirement(conn, args.project_id, args.title, args.description,
                                  args.req_type, args.priority, args.status, args.source)
            print(f"Requirement created: REQ-{rid}")
        elif cmd == "list-requirements":
            reqs = list_requirements(conn, args.project_id, args.status,
                                     args.priority, args.req_type)
            for r in reqs:
                print(_fmt_requirement(r))
            print(f"{len(reqs)} requirement(s)")
        elif cmd == "add-story":
            sid = add_story(conn, args.requirement_id, args.as_a, args.i_want,
                            args.so_that, args.status)
            print(f"User story created: US-{sid}")
        elif cmd == "list-stories":
            for s in list_stories(conn, args.requirement_id):
                print(f"US-{s['id']} (REQ-{s['requirement_id']}, {s['status']}): "
                      f"As {s['as_a']}, I want {s['i_want']}, so that {s['so_that']}.")
        elif cmd == "add-criterion":
            cid = add_criterion(conn, args.given, args.when, args.then,
                                args.story_id, args.requirement_id)
            print(f"Acceptance criterion created: AC-{cid}")
        elif cmd == "list-criteria":
            for c in list_criteria(conn, args.story_id, args.requirement_id):
                link = (f"US-{c['story_id']}" if c["story_id"]
                        else f"REQ-{c['requirement_id']}")
                print(f"AC-{c['id']} ({link}): Given {c['given_text']}, "
                      f"When {c['when_text']}, Then {c['then_text']}.")
        elif cmd == "trace":
            for entry in traceability(conn, args.project_id):
                r = entry["requirement"]
                print(_fmt_requirement(r))
                if not entry["stories"] and not entry["direct_criteria"]:
                    print("    (no stories or criteria yet, traceability gap)")
                for s in entry["stories"]:
                    print(f"  └─ US-{s['id']} [{s['status']}]: As {s['as_a']}, "
                          f"I want {s['i_want']}, so that {s['so_that']}.")
                    for c in s["criteria"]:
                        print(f"       └─ AC-{c['id']}: Given {c['given_text']}, "
                              f"When {c['when_text']}, Then {c['then_text']}.")
                for c in entry["direct_criteria"]:
                    print(f"  └─ AC-{c['id']} (direct): Given {c['given_text']}, "
                          f"When {c['when_text']}, Then {c['then_text']}.")
        elif cmd == "report":
            report = coverage_report(conn, args.project_id)
            print("Coverage report")
            print(f"  Requirements:            {report['total_requirements']}")
            print(f"  With user stories:       {report['with_stories']} "
                  f"({report['with_stories_pct']:.1f}%)")
            print(f"  With acceptance criteria:{report['with_criteria']:>3} "
                  f"({report['with_criteria_pct']:.1f}%)")
            print(f"  User stories:            {report['total_stories']}")
            print(f"  Acceptance criteria:     {report['total_criteria']}")
            for label, key in (("By status", "by_status"),
                               ("By priority (MoSCoW)", "by_priority"),
                               ("By type", "by_type")):
                breakdown = ", ".join(f"{k}={v}" for k, v in
                                      sorted(report[key].items())) or "(none)"
                print(f"  {label + ':':<25}{breakdown}")
        elif cmd == "gaps":
            gaps = gap_report(conn, args.project_id)
            blocking = sum(1 for g in gaps if g["severity"] == "blocking")
            print(f"Documentation gaps: {len(gaps)} ({blocking} blocking)")
            for g in gaps:
                print(f"[{g['severity'].upper()}] REQ-{g['requirement_id']} "
                      f"{g['title']}: {g['issue']}")
            if not gaps:
                print("No gaps found.")
            exit_code = 1 if blocking else 0
        elif cmd == "search":
            hits = search(conn, args.query, args.project_id)
            for r in hits:
                print(_fmt_requirement(r))
            print(f"{len(hits)} match(es) for {args.query!r}")
        elif cmd == "export":
            text = EXPORTERS[args.format](conn, args.project_id)
            if args.output:
                Path(args.output).write_text(text, encoding="utf-8")
                print(f"Wrote {args.format} export to {args.output} "
                      f"({len(text)} chars)")
            else:
                sys.stdout.write(text)
        return exit_code
    except (ValueError, sqlite3.IntegrityError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
