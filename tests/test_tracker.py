"""Tests for tracker.py, run: python3 -m unittest discover -s tests -v"""

import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tracker  # noqa: E402


class TrackerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "test.db")
        self.conn = tracker.connect(self.db)
        tracker.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()


class TestCrud(TrackerTestCase):
    def test_add_and_list_project(self):
        pid = tracker.add_project(self.conn, "Portal", "Demo")
        projects = tracker.list_projects(self.conn)
        self.assertEqual(len(projects), 1)
        self.assertEqual(projects[0]["id"], pid)
        self.assertEqual(projects[0]["requirement_count"], 0)

    def test_add_requirement_defaults_and_fields(self):
        pid = tracker.add_project(self.conn, "Portal")
        rid = tracker.add_requirement(
            self.conn, pid, "Login", "Users sign in", "functional",
            "Must", "approved", "Security team")
        reqs = tracker.list_requirements(self.conn, project_id=pid)
        self.assertEqual(reqs[0]["id"], rid)
        self.assertEqual(reqs[0]["priority"], "Must")
        self.assertEqual(reqs[0]["source"], "Security team")

    def test_invalid_priority_type_status_rejected(self):
        pid = tracker.add_project(self.conn, "Portal")
        with self.assertRaises(ValueError):
            tracker.add_requirement(self.conn, pid, "X", priority="Urgent")
        with self.assertRaises(ValueError):
            tracker.add_requirement(self.conn, pid, "X", req_type="technical")
        with self.assertRaises(ValueError):
            tracker.add_requirement(self.conn, pid, "X", status="shipped")

    def test_requirement_requires_existing_project(self):
        with self.assertRaises(ValueError):
            tracker.add_requirement(self.conn, 999, "Orphan")

    def test_story_and_criterion_linkage(self):
        pid = tracker.add_project(self.conn, "Portal")
        rid = tracker.add_requirement(self.conn, pid, "Login")
        sid = tracker.add_story(self.conn, rid, "a user", "to sign in",
                                "I can see my tickets")
        cid = tracker.add_criterion(self.conn, "valid credentials",
                                    "I submit the form", "I reach the dashboard",
                                    story_id=sid)
        self.assertEqual(tracker.list_stories(self.conn, rid)[0]["id"], sid)
        self.assertEqual(tracker.list_criteria(self.conn, story_id=sid)[0]["id"], cid)

    def test_criterion_must_link_somewhere(self):
        with self.assertRaises(ValueError):
            tracker.add_criterion(self.conn, "a", "b", "c")

    def test_criterion_can_link_directly_to_requirement(self):
        pid = tracker.add_project(self.conn, "Portal")
        rid = tracker.add_requirement(self.conn, pid, "Fast pages",
                                      req_type="non-functional")
        tracker.add_criterion(self.conn, "peak load", "page opens",
                              "it loads in 2s", requirement_id=rid)
        self.assertEqual(len(tracker.list_criteria(self.conn, requirement_id=rid)), 1)


class TestSeedTraceReport(TrackerTestCase):
    def setUp(self):
        super().setUp()
        self.pid = tracker.seed_demo(self.conn)

    def test_seed_counts(self):
        report = tracker.coverage_report(self.conn, self.pid)
        self.assertEqual(report["total_requirements"], 6)
        self.assertEqual(report["total_stories"], 4)
        self.assertEqual(report["total_criteria"], 5)

    def test_seed_is_idempotent(self):
        again = tracker.seed_demo(self.conn)
        self.assertEqual(again, self.pid)
        self.assertEqual(len(tracker.list_projects(self.conn)), 1)
        self.assertEqual(tracker.coverage_report(self.conn)["total_requirements"], 6)

    def test_coverage_percentages(self):
        report = tracker.coverage_report(self.conn, self.pid)
        # Stories on REQ 1,2,3 of 6; criteria (via story or direct) on REQ 1,2,5.
        self.assertEqual(report["with_stories"], 3)
        self.assertEqual(report["with_stories_pct"], 50.0)
        self.assertEqual(report["with_criteria"], 3)
        self.assertEqual(report["with_criteria_pct"], 50.0)

    def test_breakdowns(self):
        report = tracker.coverage_report(self.conn, self.pid)
        self.assertEqual(report["by_priority"], {"Must": 3, "Should": 2, "Could": 1})
        self.assertEqual(report["by_type"], {"functional": 4, "non-functional": 2})
        self.assertEqual(report["by_status"]["done"], 1)
        self.assertEqual(report["by_status"]["draft"], 2)

    def test_traceability_structure(self):
        trace = tracker.traceability(self.conn, self.pid)
        self.assertEqual(len(trace), 6)
        first = trace[0]
        self.assertEqual(first["requirement"]["title"], "Submit a support ticket")
        self.assertEqual(len(first["stories"]), 2)
        self.assertEqual(len(first["stories"][0]["criteria"]), 2)
        # Knowledge-base requirement is an intentional traceability gap.
        gaps = [e for e in trace if not e["stories"] and not e["direct_criteria"]]
        self.assertEqual(len(gaps), 2)

    def test_empty_report_is_zero_not_crash(self):
        conn = tracker.connect(str(Path(self.tmp.name) / "empty.db"))
        tracker.init_db(conn)
        report = tracker.coverage_report(conn)
        self.assertEqual(report["total_requirements"], 0)
        self.assertEqual(report["with_stories_pct"], 0.0)
        conn.close()


class TestSearchFilterExport(TrackerTestCase):
    def setUp(self):
        super().setUp()
        self.pid = tracker.seed_demo(self.conn)

    def test_search_matches_title_and_source(self):
        self.assertEqual(len(tracker.search(self.conn, "ticket")), 4)
        self.assertEqual(len(tracker.search(self.conn, "survey")), 2)
        self.assertEqual(len(tracker.search(self.conn, "nonexistent-xyz")), 0)

    def test_filters(self):
        self.assertEqual(len(tracker.list_requirements(
            self.conn, priority="Must")), 3)
        self.assertEqual(len(tracker.list_requirements(
            self.conn, req_type="non-functional")), 2)
        self.assertEqual(len(tracker.list_requirements(
            self.conn, status="draft")), 2)

    def test_export_markdown_spec(self):
        md = tracker.export_markdown(self.conn, self.pid)
        self.assertIn("# Requirements Specification", md)
        self.assertIn("REQ-1: Submit a support ticket", md)
        self.assertIn("As an employee, I want", md)
        self.assertIn("**Given**", md)
        self.assertIn("Priority (MoSCoW): Must", md)

    def test_export_csv_rows(self):
        rows = list(csv.DictReader(io.StringIO(
            tracker.export_csv(self.conn, self.pid))))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]["title"], "Submit a support ticket")
        self.assertEqual(rows[0]["story_count"], "2")
        self.assertEqual(rows[0]["criteria_count"], "3")

    def test_export_json_structure(self):
        data = json.loads(tracker.export_json(self.conn, self.pid))
        self.assertEqual(data["coverage"]["total_requirements"], 6)
        self.assertEqual(len(data["traceability"]), 6)
        self.assertEqual(data["projects"][0]["name"], "Helpdesk Portal (demo)")


class TestCli(TrackerTestCase):
    def test_cli_seed_report_export(self):
        self.assertEqual(tracker.main(["--db", self.db, "seed"]), 0)
        self.assertEqual(tracker.main(["--db", self.db, "report"]), 0)
        self.assertEqual(tracker.main(["--db", self.db, "trace"]), 0)
        out = Path(self.tmp.name) / "spec.md"
        self.assertEqual(tracker.main(
            ["--db", self.db, "export", "--format", "md",
             "--output", str(out)]), 0)
        self.assertIn("Requirements Specification", out.read_text())

    def test_cli_add_flow(self):
        self.assertEqual(tracker.main(
            ["--db", self.db, "add-project", "--name", "CLI Project"]), 0)
        self.assertEqual(tracker.main(
            ["--db", self.db, "add-requirement", "--project-id", "1",
             "--title", "Do a thing", "--priority", "Must"]), 0)
        self.assertEqual(tracker.main(
            ["--db", self.db, "search", "thing"]), 0)

    def test_cli_error_returns_1(self):
        self.assertEqual(tracker.main(
            ["--db", self.db, "add-requirement", "--project-id", "999",
             "--title", "Orphan"]), 1)


if __name__ == "__main__":
    unittest.main()


class TestGapReport(TrackerTestCase):
    def test_seed_gaps(self):
        pid = tracker.seed_demo(self.conn)
        gaps = tracker.gap_report(self.conn, pid)
        blocking = [g for g in gaps if g["severity"] == "blocking"]
        # REQ-3 is approved with a story but no acceptance criteria.
        self.assertEqual([g["requirement_id"] for g in blocking], [3])
        # Warnings: US-4 has no criteria, REQ-4 and REQ-6 are empty drafts.
        self.assertEqual(len(gaps), 4)
        self.assertEqual(gaps[0]["severity"], "blocking")

    def test_must_without_criteria_is_blocking(self):
        pid = tracker.add_project(self.conn, "Portal")
        tracker.add_requirement(self.conn, pid, "Login", priority="Must",
                                status="draft", source="Security team")
        gaps = tracker.gap_report(self.conn, pid)
        self.assertEqual(gaps[0]["severity"], "blocking")
        self.assertIn("Must requirement", gaps[0]["issue"])

    def test_direct_criteria_without_story_is_not_a_gap(self):
        pid = tracker.add_project(self.conn, "Portal")
        rid = tracker.add_requirement(
            self.conn, pid, "Fast pages", req_type="non-functional",
            priority="Must", status="approved", source="IT operations")
        tracker.add_criterion(self.conn, "peak load", "page opens",
                              "it loads in 2s", requirement_id=rid)
        self.assertEqual(tracker.gap_report(self.conn, pid), [])

    def test_missing_source_warns(self):
        pid = tracker.add_project(self.conn, "Portal")
        rid = tracker.add_requirement(self.conn, pid, "Login",
                                      priority="Could", status="draft")
        tracker.add_criterion(self.conn, "valid credentials",
                              "I submit the form", "I reach the dashboard",
                              requirement_id=rid)
        gaps = tracker.gap_report(self.conn, pid)
        self.assertEqual(len(gaps), 1)
        self.assertIn("no source", gaps[0]["issue"])

    def test_gaps_cli_exit_codes(self):
        self.assertEqual(tracker.main(["--db", self.db, "gaps"]), 0)
        tracker.main(["--db", self.db, "seed"])
        self.assertEqual(tracker.main(["--db", self.db, "gaps"]), 1)
