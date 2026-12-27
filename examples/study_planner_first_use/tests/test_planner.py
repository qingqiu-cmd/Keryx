"""Behavior tests for StudyPlanner.

These tests describe the intended behavior; some fail until the project is fixed.
"""

import unittest
from datetime import date, timedelta

from study_planner.models import Task
from study_planner.reporting import overdue_tasks, weekly_minutes
from study_planner.validation import normalize_priority, parse_due_date, validate_minutes


class ValidationTests(unittest.TestCase):
    def test_parse_due_date(self):
        self.assertEqual(parse_due_date("2099-01-02"), "2099-01-02")

    def test_invalid_priority(self):
        with self.assertRaises(ValueError):
            normalize_priority("urgent")

    def test_minutes(self):
        self.assertEqual(validate_minutes("45"), 45)
        with self.assertRaises(ValueError):
            validate_minutes("0")


class ModelTests(unittest.TestCase):
    def test_completed_is_persisted(self):
        task = Task("1", "复习", "2099-01-01", completed=True)
        self.assertIn("completed", task.to_dict())


class ReportingTests(unittest.TestCase):
    def test_overdue(self):
        task = Task("1", "旧任务", "2000-01-01")
        self.assertEqual([item.id for item in overdue_tasks([task])], ["1"])

    def test_weekly_window_includes_seventh_day(self):
        start = date(2026, 12, 25)
        tasks = [
            Task("1", "今天", start.isoformat(), estimated_minutes=30),
            Task(
                "2",
                "第七天",
                (start + timedelta(days=6)).isoformat(),
                estimated_minutes=20,
            ),
        ]
        self.assertEqual(weekly_minutes(tasks, start), 50)


if __name__ == "__main__":
    unittest.main()
