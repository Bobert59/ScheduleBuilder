from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook

from .domain import SHIFT_NAMES, HistorySchedule
from .errors import HistoryFormatError


_HEADER_RE = re.compile(
    r"^(?:(?P<weekday>[A-Za-z]{3,9})\s+)?(?P<month>[A-Za-z]{3,9})\s+(?P<day>\d{1,2})$"
)
_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_IGNORED_ROW_NAMES = {"on call"}


@dataclass(frozen=True)
class _SheetCandidate:
    sheet: object
    header_row: int
    date_columns: tuple[int, ...]
    dates: tuple[date, ...]


def _header_parts(value: object) -> tuple[int, int, int | None]:
    if isinstance(value, datetime):
        return value.month, value.day, value.weekday()
    if isinstance(value, date):
        return value.month, value.day, value.weekday()
    text = " ".join(
        str(value).replace("_x000D_", " ").replace("\r", " ").replace("\n", " ").split()
    )
    match = _HEADER_RE.match(text)
    if not match:
        raise HistoryFormatError(f"Unrecognized schedule date header: {value!r}.")
    try:
        month = datetime.strptime(match.group("month")[:3], "%b").month
    except ValueError as exc:
        raise HistoryFormatError(f"Unrecognized month in schedule header: {value!r}.") from exc
    weekday_text = match.group("weekday")
    weekday = None
    if weekday_text:
        weekday = _WEEKDAYS.get(weekday_text[:3].lower())
        if weekday is None:
            raise HistoryFormatError(f"Unrecognized weekday in schedule header: {value!r}.")
    return month, int(match.group("day")), weekday


def _shift_name(value: object) -> str | None:
    """Normalize shift cells, including labels Excel automatically converted to dates."""
    if value in (None, ""):
        return None
    if isinstance(value, (datetime, date)):
        candidate = f"{value.month}-{value.day}"
        return candidate if candidate in SHIFT_NAMES else None
    candidate = str(value).strip()
    return candidate if candidate in SHIFT_NAMES else None


def _find_date_header(sheet) -> tuple[int, list[int]]:
    """Find a row containing contiguous month/day headers, with or without weekdays."""
    for row in range(1, min(sheet.max_row, 10) + 1):
        columns = [
            column
            for column in range(2, sheet.max_column + 1)
            if sheet.cell(row=row, column=column).value not in (None, "")
        ]
        if not columns or columns != list(range(2, 2 + len(columns))):
            continue
        try:
            for column in columns:
                _header_parts(sheet.cell(row=row, column=column).value)
        except HistoryFormatError:
            continue
        return row, columns
    raise HistoryFormatError(
        "The Schedule sheet has no recognizable date-header row. Dates may be written as "
        "'Mon\\nAug 24' in one row or as weekday and month/day in two separate rows."
    )


def _weekday_above(sheet, header_row: int, column: int) -> int | None:
    if header_row <= 1:
        return None
    raw_value = sheet.cell(row=header_row - 1, column=column).value
    if raw_value in (None, ""):
        return None
    text = str(raw_value).strip()[:3].lower()
    return _WEEKDAYS.get(text)


def _dates_from_headers(
    sheet,
    header_row: int,
    date_columns: list[int],
    expected_end: date,
) -> tuple[date, ...]:
    parts = []
    for column in date_columns:
        month, day, weekday = _header_parts(sheet.cell(row=header_row, column=column).value)
        if weekday is None:
            weekday = _weekday_above(sheet, header_row, column)
        parts.append((month, day, weekday))

    title_years = {int(value) for value in _YEAR_RE.findall(sheet.title)}
    possible_years = {
        expected_end.year + offset for offset in range(-2, 3)
    } | {
        year + offset for year in title_years for offset in (-1, 0, 1)
    }
    candidates: list[tuple[date, ...]] = []
    first_month, first_day, _ = parts[0]
    for year in sorted(possible_years):
        try:
            first = date(year, first_month, first_day)
        except ValueError:
            continue
        dates = tuple(first + timedelta(days=offset) for offset in range(len(parts)))
        if all(
            (actual.month, actual.day) == (month, day)
            and (weekday is None or actual.weekday() == weekday)
            for actual, (month, day, weekday) in zip(dates, parts, strict=True)
        ):
            candidates.append(dates)
    if not candidates:
        raise HistoryFormatError(
            f"Worksheet {sheet.title!r} has date headers that do not form a continuous calendar."
        )
    return min(candidates, key=lambda dates: abs((dates[-1] - expected_end).days))


def _select_schedule_sheet(workbook, expected_end: date) -> tuple[_SheetCandidate, tuple[str, ...]]:
    candidates: list[_SheetCandidate] = []
    for sheet in workbook.worksheets:
        try:
            header_row, date_columns = _find_date_header(sheet)
            dates = _dates_from_headers(sheet, header_row, date_columns, expected_end)
        except HistoryFormatError:
            continue
        candidates.append(
            _SheetCandidate(sheet, header_row, tuple(date_columns), dates)
        )
    if not candidates:
        raise HistoryFormatError(
            "The history workbook has no worksheet with a recognizable schedule date row."
        )

    exact = [candidate for candidate in candidates if candidate.dates[-1] == expected_end]
    if exact:
        # Prefer the traditional name if a workbook happens to contain duplicate periods.
        selected = max(
            exact,
            key=lambda candidate: (candidate.sheet.title == "Schedule", workbook.index(candidate.sheet)),
        )
        return selected, ()

    selected = max(candidates, key=lambda candidate: candidate.dates[-1])
    warning = (
        f"No worksheet ends on the required history date {expected_end:%Y-%m-%d}. "
        f"Using the latest dated worksheet {selected.sheet.title!r} "
        f"({selected.dates[0]:%Y-%m-%d} to {selected.dates[-1]:%Y-%m-%d}) instead.",
    )
    return selected, warning


def read_history_workbook(path: str | Path, expected_end: date) -> HistorySchedule:
    source = Path(path)
    try:
        workbook = load_workbook(source, read_only=True, data_only=True)
    except (OSError, ValueError) as exc:
        raise HistoryFormatError(f"Could not open history workbook {source}: {exc}") from exc
    try:
        selected, warnings = _select_schedule_sheet(workbook, expected_end)
        sheet = selected.sheet
        date_header_row = selected.header_row
        date_columns = selected.date_columns
        dates = selected.dates

        assignments: dict[str, dict[date, str]] = {}
        open_lists: dict[date, list[str]] = {day: [] for day in dates}
        seen: set[str] = set()
        for row in range(date_header_row + 1, sheet.max_row + 1):
            raw_name = sheet.cell(row=row, column=1).value
            if raw_name in (None, ""):
                break
            name = str(raw_name).strip()
            is_open = name.upper().startswith("OPEN")
            if name.casefold() in _IGNORED_ROW_NAMES:
                continue
            key = name.casefold()
            if key in seen and not is_open:
                raise HistoryFormatError(f"Doctor {name!r} appears more than once in the Schedule sheet.")
            seen.add(key)
            doctor_assignments: dict[date, str] = {}
            for column, day in zip(date_columns, dates, strict=True):
                raw_shift = sheet.cell(row=row, column=column).value
                if raw_shift in (None, ""):
                    continue
                shift = _shift_name(raw_shift)
                if shift is None:
                    # Notes and unrelated assignments (ICU, cardio, 4pm-2am, etc.)
                    # are outside the optimizer's four supported ER shift types.
                    continue
                if is_open:
                    open_lists[day].append(shift)
                else:
                    doctor_assignments[day] = shift
            if not is_open:
                assignments[name] = doctor_assignments
            else:
                # The workbook's later coverage sections are not part of the ER DVM roster.
                break

        return HistorySchedule(
            source=source,
            dates=dates,
            assignments=assignments,
            open_shifts={day: tuple(shifts) for day, shifts in open_lists.items() if shifts},
            warnings=warnings,
        )
    finally:
        workbook.close()
