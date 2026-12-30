from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

from schedule_builder.errors import HistoryFormatError
from schedule_builder.history import read_history_workbook

from .helpers import make_history_workbook


class HistoryTests(unittest.TestCase):
    def test_imports_every_date_and_separates_open_rows(self) -> None:
        start = date(2026, 1, 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.xlsx"
            make_history_workbook(
                path,
                start,
                4,
                {
                    "Alice": {start: "O/N", start + timedelta(days=1): "O/N"},
                    "OPEN": {start + timedelta(days=2): "8-6"},
                },
            )
            history = read_history_workbook(path, expected_end=date(2026, 1, 4))
        self.assertEqual(len(history.dates), 4)
        self.assertEqual(history.overnight_count("Alice"), 2)
        self.assertEqual(history.open_shifts[start + timedelta(days=2)], ("8-6",))
        self.assertNotIn("OPEN", history.assignments)

    def test_uses_latest_dated_tab_with_warning_when_exact_period_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.xlsx"
            make_history_workbook(path, date(2026, 1, 1), 2, {"Alice": {}})
            history = read_history_workbook(path, expected_end=date(2026, 1, 3))
        self.assertEqual(history.dates[-1], date(2026, 1, 2))
        self.assertEqual(len(history.warnings), 1)
        self.assertIn("latest dated worksheet", history.warnings[0])

    def test_excel_date_values_are_restored_to_shift_labels(self) -> None:
        start = date(2026, 1, 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.xlsx"
            make_history_workbook(
                path,
                start,
                3,
                {
                    "Alice": {
                        start: datetime(2026, 2, 12),
                        start + timedelta(days=1): datetime(2026, 8, 6),
                        start + timedelta(days=2): datetime(2026, 8, 8),
                    }
                },
            )
            history = read_history_workbook(path, expected_end=date(2026, 1, 3))
        self.assertEqual(
            history.assignments["Alice"],
            {
                start: "2-12",
                start + timedelta(days=1): "8-6",
                start + timedelta(days=2): "8-8",
            },
        )

    def test_split_weekday_and_date_header_rows_are_supported(self) -> None:
        start = date(2026, 8, 24)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "split_headers.xlsx"
            make_history_workbook(
                path,
                start,
                4,
                {"Alice": {start: "8-6", start + timedelta(days=1): "O/N"}},
                split_headers=True,
            )
            history = read_history_workbook(path, expected_end=date(2026, 8, 27))
        self.assertEqual(history.dates[0], start)
        self.assertEqual(history.assignments["Alice"][start], "8-6")
        self.assertEqual(history.assignments["Alice"][start + timedelta(days=1)], "O/N")

    def test_selects_tab_that_ends_on_required_history_date(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "multi_sheet.xlsx"
            workbook = Workbook()
            older = workbook.active
            older.title = "Jan 1-Jan 2, 2026"
            self._populate_sheet(older, date(2026, 1, 1), 2, {"Older": {}})
            matching = workbook.create_sheet("Jan 3-Jan 4, 2026")
            self._populate_sheet(
                matching,
                date(2026, 1, 3),
                2,
                {"Matching": {date(2026, 1, 4): "O/N"}},
            )
            newest = workbook.create_sheet("Jan 5-Jan 6, 2026")
            self._populate_sheet(newest, date(2026, 1, 5), 2, {"Newest": {}})
            workbook.save(path)
            history = read_history_workbook(path, expected_end=date(2026, 1, 4))
        self.assertEqual(history.dates, (date(2026, 1, 3), date(2026, 1, 4)))
        self.assertIn("Matching", history.assignments)
        self.assertNotIn("Newest", history.assignments)
        self.assertEqual(history.warnings, ())

    def test_ignores_unknown_shifts_and_rows_after_open(self) -> None:
        start = date(2026, 1, 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sections.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Jan 1-Jan 3, 2026"
            self._populate_sheet(
                sheet,
                start,
                3,
                {
                    "Alice": {start: "ICU", start + timedelta(days=1): "8-6"},
                    "On call": {start: "AS"},
                    "OPEN": {start + timedelta(days=2): "2-12"},
                    "Later Coverage": {start: "8-8"},
                },
            )
            workbook.save(path)
            history = read_history_workbook(path, expected_end=start + timedelta(days=2))
        self.assertEqual(history.assignments["Alice"], {start + timedelta(days=1): "8-6"})
        self.assertNotIn("On call", history.assignments)
        self.assertNotIn("Later Coverage", history.assignments)
        self.assertEqual(history.open_shifts[start + timedelta(days=2)], ("2-12",))

    @staticmethod
    def _populate_sheet(sheet, start: date, days: int, rows: dict[str, dict[date, str]]) -> None:
        dates = [start + timedelta(days=offset) for offset in range(days)]
        for column, day in enumerate(dates, start=2):
            sheet.cell(1, column, f"{day:%a}\n{day:%b %d}")
        for row, (name, assignments) in enumerate(rows.items(), start=2):
            sheet.cell(row, 1, name)
            for column, day in enumerate(dates, start=2):
                sheet.cell(row, column, assignments.get(day))


if __name__ == "__main__":
    unittest.main()
