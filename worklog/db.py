"""Storage and input checks for the worklog.

Bad input raises ValueError with a short, readable message, which the MCP
server passes back to Claude. Logs are kept in memory while the server runs.
"""

import calendar
import re
from datetime import datetime
from urllib.parse import urlparse

_logs: list[dict] = []
_next_id = 1

GROUP_COLUMNS = {"date": "date", "ticket": "ticket_id", "title": "title"}


# ---------- input checks ----------


def _check_datetime(value: str, fmt: str, name: str, hint: str) -> str:
    """Check a date or time string against a strptime format, e.g. "%Y-%m-%d".

    Returns it in that exact format ("9:00" -> "09:00"), or raises a clear error.
    """
    try:
        return datetime.strptime(value.strip(), fmt).strftime(fmt)
    except (ValueError, AttributeError):
        raise ValueError(f"{name} '{value}' is not valid. Use {hint}.")


def check_date(value: str, name: str = "date") -> str:
    return _check_datetime(value, "%Y-%m-%d", name, "YYYY-MM-DD, e.g. 2026-12-04")


def check_time(value: str, name: str) -> str:
    return _check_datetime(value, "%H:%M", name, "24-hour HH:MM, e.g. 09:30")


def check_month(value: str) -> tuple[str, str]:
    """'2026-12' -> ('2026-12-01', '2026-12-31')."""
    month = _check_datetime(value, "%Y-%m", "month", "YYYY-MM, e.g. 2026-12")
    year, mon = map(int, month.split("-"))
    return f"{month}-01", f"{month}-{calendar.monthrange(year, mon)[1]:02d}"


def check_range(start_date: str, end_date: str | None) -> tuple[str, str]:
    start_date = check_date(start_date, "start_date")
    end_date = check_date(end_date, "end_date") if end_date else start_date
    if end_date < start_date:
        raise ValueError(f"end_date {end_date} is before start_date {start_date}.")
    return start_date, end_date


def check_text(value: str, name: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{name} cannot be empty.")
    return value


def check_url(url: str) -> str:
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            f"ticket_url '{url}' is not a valid link. "
            "Use a full URL, e.g. https://jira.example.com/browse/PROJ-123."
        )
    return url


def ticket_id_from_url(url: str) -> str:
    """PROJ-123 from a Jira-style URL, otherwise the last part of the path."""
    match = re.search(r"\b[A-Z][A-Z0-9]+-\d+\b", url)
    return match.group(0) if match else url.rstrip("/").rsplit("/", 1)[-1]


def _clean(date, ticket_url, title, description, start_time, end_time) -> dict:
    ticket_url = check_url(ticket_url)
    start_time = check_time(start_time, "start_time")
    end_time = check_time(end_time, "end_time")
    if end_time <= start_time:  # HH:MM strings sort in time order
        raise ValueError(
            f"end_time {end_time} must be after start_time {start_time} on the same day."
        )
    minutes = (datetime.strptime(end_time, "%H:%M")
               - datetime.strptime(start_time, "%H:%M")).seconds // 60
    return {
        "date": check_date(date),
        "ticket_url": ticket_url,
        "ticket_id": ticket_id_from_url(ticket_url),
        "title": check_text(title, "title"),
        "description": (description or "").strip(),
        "start_time": start_time,
        "end_time": end_time,
        "duration_min": minutes,
    }


# ---------- operations ----------


def _find(log_id: int) -> dict:
    for log in _logs:
        if log["id"] == log_id:
            return log
    raise ValueError(f"No log with id {log_id}. Use get_logs or search_logs to find the id.")


def _in_range(start_date: str, end_date: str) -> list[dict]:
    logs = [log for log in _logs if start_date <= log["date"] <= end_date]
    return sorted(logs, key=lambda log: (log["date"], log["start_time"]))


def add_log(date, ticket_url, title, description, start_time, end_time) -> dict:
    global _next_id
    log = {"id": _next_id, **_clean(date, ticket_url, title, description, start_time, end_time)}
    _next_id += 1
    _logs.append(log)
    return log


def edit_log(log_id: int, **changes) -> dict:
    changes = {k: v for k, v in changes.items() if v is not None}
    if not changes:
        raise ValueError("Nothing to change. Give at least one field to update.")
    log = _find(log_id)
    m = {**log, **changes}
    log.update(_clean(m["date"], m["ticket_url"], m["title"],
                      m["description"], m["start_time"], m["end_time"]))
    return log


def delete_log(log_id: int) -> dict:
    log = _find(log_id)
    _logs.remove(log)
    return log


def get_logs(start_date: str, end_date: str | None = None) -> dict:
    logs = _in_range(*check_range(start_date, end_date))
    return {"count": len(logs), "logs": logs}


def search_logs(query: str) -> dict:
    query = check_text(query, "query").lower()
    logs = [log for log in _logs
            if query in log["ticket_id"].lower() or query in log["title"].lower()]
    logs.sort(key=lambda log: (log["date"], log["start_time"]), reverse=True)
    return {"count": len(logs), "logs": logs}


def totals(start_date: str, end_date: str | None, group_by: str) -> dict:
    """Exact total minutes and entry count per date, ticket or title."""
    start_date, end_date = check_range(start_date, end_date)
    if group_by not in GROUP_COLUMNS:
        raise ValueError(f"group_by '{group_by}' is not valid. Use one of: date, ticket, title.")
    column = GROUP_COLUMNS[group_by]

    groups: dict[str, dict] = {}
    for log in _in_range(start_date, end_date):
        g = groups.setdefault(log[column], {"key": log[column], "entries": 0, "minutes": 0})
        g["entries"] += 1
        g["minutes"] += log["duration_min"]

    result = list(groups.values())
    if group_by != "date":
        result.sort(key=lambda g: g["minutes"], reverse=True)
    return {
        "start_date": start_date,
        "end_date": end_date,
        "group_by": group_by,
        "total_entries": sum(g["entries"] for g in result),
        "total_minutes": sum(g["minutes"] for g in result),
        "groups": result,
    }
