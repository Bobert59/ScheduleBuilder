from __future__ import annotations

import copy
from dataclasses import asdict
from datetime import date, timedelta
from typing import Any

from .domain import DefaultRules

RULE_LABELS = {
    "allowed_weekdays": "Allowed weekdays",
    "unavailable_dates": "Unavailable dates",
    "start_date": "Join/start date",
    "end_date": "End/leave date",
    "forbidden_shifts": "Forbidden shifts",
    "allowed_shifts": "Allowed shifts",
    "forbidden_shift_weekdays": "Forbid shifts on weekdays",
    "min_total_shifts": "Minimum total shifts",
    "max_total_shifts": "Maximum total shifts",
    "max_overnights": "Maximum total overnights",
    "max_overnight_block_length": "Maximum overnight block",
    "max_weekend_days": "Maximum weekend days",
    "max_consecutive_days": "Maximum consecutive days",
    "rolling_limit": "Rolling shift limit",
    "long_weekend": "Long weekend mode",
}

WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def new_config() -> dict[str, Any]:
    start = date.today() + timedelta(days=1)
    end = start + timedelta(days=27)
    return {
        "schedule": {"start": start.isoformat(), "end": end.isoformat()},
        "base_target_hours": 120,
        "prorate_after_unavailable_days": 3,
        "default_rules": asdict(DefaultRules()),
        "quality_weights": {
            "hour_balance": 1,
            "weekend_single": 10_000,
            "isolated_workday": 20,
            "shift_88_singleton": 250,
            "shift_88_triple": 25,
        },
        "solver": {
            "max_time_per_phase_seconds": 60,
            "workers": 6,
            "random_seed": 2026,
            "log_progress": False,
        },
        "doctors": [],
    }


def new_doctor(name: str = "New Doctor") -> dict[str, Any]:
    return {
        "name": name,
        "mode": "default",
        "overnight_capable": False,
        "time_off": [],
        "assignments": {},
        "rules": [],
    }


def normalize_config(raw: dict[str, Any]) -> dict[str, Any]:
    """Fill GUI defaults without removing fields understood by the backend."""
    baseline = new_config()
    result = copy.deepcopy(raw)
    result.setdefault("schedule", baseline["schedule"])
    for key in ("base_target_hours", "prorate_after_unavailable_days"):
        result.setdefault(key, baseline[key])
    for section in ("default_rules", "quality_weights", "solver"):
        values = result.setdefault(section, {})
        if section == "default_rules" and "max_weekend_shifts" not in values and "max_weekend_pairs" in values:
            values["max_weekend_shifts"] = int(values.pop("max_weekend_pairs")) * 2
        for key, value in baseline[section].items():
            values.setdefault(key, value)
    doctors = result.setdefault("doctors", [])
    for doctor in doctors:
        doctor.setdefault("mode", "default")
        doctor.setdefault("overnight_capable", False)
        doctor.setdefault("time_off", [])
        doctor.setdefault("assignments", {})
        doctor.setdefault("rules", [])
        if "max_weekend_shifts" not in doctor and "max_weekend_pairs" in doctor:
            doctor["max_weekend_shifts"] = int(doctor.pop("max_weekend_pairs")) * 2
    return result


def time_off_label(item: Any) -> str:
    if isinstance(item, dict):
        return f"{item.get('start', '?')} through {item.get('end', '?')}"
    return str(item)


def rule_label(rule: dict[str, Any]) -> str:
    rule_type = str(rule.get("type", ""))
    title = RULE_LABELS.get(rule_type, rule_type or "Unknown rule")
    if rule_type == "allowed_weekdays":
        detail = ", ".join(str(day) for day in rule.get("weekdays", []))
    elif rule_type == "unavailable_dates":
        detail = f"{len(rule.get('dates', []))} date(s)"
    elif rule_type in {"start_date", "end_date"}:
        detail = str(rule.get("date", ""))
    elif rule_type in {"forbidden_shifts", "allowed_shifts"}:
        detail = ", ".join(rule.get("shifts", []))
    elif rule_type == "forbidden_shift_weekdays":
        detail = f"{', '.join(rule.get('shifts', []))} on {', '.join(rule.get('weekdays', []))}"
    elif rule_type == "rolling_limit":
        detail = f"max {rule.get('max_shifts', '?')} in {rule.get('window_days', '?')} days"
    elif rule_type == "long_weekend":
        detail = f"{rule.get('value', '?')} per schedule"
    else:
        detail = str(rule.get("value", ""))
    return f"{title}: {detail}" if detail else title


def suggested_output_name(config: dict[str, Any]) -> str:
    try:
        start = date.fromisoformat(config["schedule"]["start"])
        end = date.fromisoformat(config["schedule"]["end"])
    except (KeyError, TypeError, ValueError):
        return "Doctor_Schedule.xlsx"
    return f"{start:%b%d}_{end:%b%d}_Schedule.xlsx"


def format_elapsed(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def move_list_item(items: list[Any], index: int, offset: int) -> int:
    """Move one item by a relative offset and return its resulting index."""
    if not 0 <= index < len(items):
        return index
    target = max(0, min(len(items) - 1, index + offset))
    if target != index:
        items[index], items[target] = items[target], items[index]
    return target


def effective_weekend_limit(doctor: dict[str, Any], default: int) -> tuple[int, bool]:
    """Return the effective weekend cap and whether it is inherited."""
    personal = doctor.get("max_weekend_shifts")
    return (int(default), True) if personal is None else (int(personal), False)
