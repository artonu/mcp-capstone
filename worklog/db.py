"""SQLite storage and input checks for the worklog.

Bad input raises ValueError with a short, readable message, which the MCP
server passes back to Claude. Totals are calculated in SQL, so Claude never
adds up hours itself.
"""

import calendar
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

DB_PATH = os.environ.get("WORKLOG_DB", str(Path(__file__).parent / "worklog.db"))

# Most rows one list or search returns, so a tool result stays small.
MAX_ROWS = 200

COLUMNS = "id, date, ticket_url, ticket_id, title, description, start_time, end_time, duration_min"

SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    date         TEXT    NOT NULL,   -- YYYY-MM-DD
    ticket_url   TEXT    NOT NULL,
    ticket_id    TEXT    NOT NULL,   -- e.g. PROJ-123, taken from the URL
    title        TEXT    NOT NULL,
    description  TEXT    NOT NULL DEFAULT '',
    start_time   TEXT    NOT NULL,   -- HH:MM
    end_time     TEXT    NOT NULL,   -- HH:MM
    duration_min INTEGER NOT NULL
);
"""

GROUP_COLUMNS = {"date": "date", "ticket": "ticket_id", "title": "title"}


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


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


def _find(conn: sqlite3.Connection, log_id: int) -> dict:
    row = conn.execute(f"SELECT {COLUMNS} FROM logs WHERE id = ?", (log_id,)).fetchone()
    if row is None:
        raise ValueError(f"No log with id {log_id}. Use get_logs or search_logs to find the id.")
    return dict(row)


def _list(where: str, params: tuple, order: str = "date, start_time") -> dict:
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM logs WHERE {where} ORDER BY {order} LIMIT ?",
            (*params, MAX_ROWS + 1),
        ).fetchall()
    return {
        "count": min(len(rows), MAX_ROWS),
        "truncated": len(rows) > MAX_ROWS,
        "logs": [dict(r) for r in rows[:MAX_ROWS]],
    }


def add_log(date, ticket_url, title, description, start_time, end_time) -> dict:
    data = _clean(date, ticket_url, title, description, start_time, end_time)
    with connect() as conn:
        cur = conn.execute(
            f"INSERT INTO logs ({', '.join(data)}) VALUES ({', '.join(':' + k for k in data)})",
            data,
        )
        return _find(conn, cur.lastrowid)


def edit_log(log_id: int, **changes) -> dict:
    changes = {k: v for k, v in changes.items() if v is not None}
    if not changes:
        raise ValueError("Nothing to change. Give at least one field to update.")
    with connect() as conn:
        m = {**_find(conn, log_id), **changes}
        data = _clean(m["date"], m["ticket_url"], m["title"],
                      m["description"], m["start_time"], m["end_time"])
        conn.execute(
            f"UPDATE logs SET {', '.join(k + ' = :' + k for k in data)} WHERE id = :id",
            {**data, "id": log_id},
        )
        return _find(conn, log_id)


def delete_log(log_id: int) -> dict:
    with connect() as conn:
        log = _find(conn, log_id)
        conn.execute("DELETE FROM logs WHERE id = ?", (log_id,))
        return log


def get_logs(start_date: str, end_date: str | None = None) -> dict:
    return _list("date BETWEEN ? AND ?", check_range(start_date, end_date))


def search_logs(query: str) -> dict:
    pattern = f"%{check_text(query, 'query')}%"
    return _list("ticket_id LIKE ? OR title LIKE ?", (pattern, pattern),
                 order="date DESC, start_time")


def get_ticket(ticket_id: str) -> dict:
    # Exact ticket id (PROJ-1 does not match PROJ-12); case does not matter.
    return _list("ticket_id = ? COLLATE NOCASE", (check_text(ticket_id, "ticket_id"),))


def totals(start_date: str, end_date: str | None, group_by: str) -> dict:
    """Exact total minutes and entry count per date, ticket or title (in SQL)."""
    start_date, end_date = check_range(start_date, end_date)
    if group_by not in GROUP_COLUMNS:
        raise ValueError(f"group_by '{group_by}' is not valid. Use one of: date, ticket, title.")
    column = GROUP_COLUMNS[group_by]  # from the allow-list, so safe in the SQL text
    order = "key" if group_by == "date" else "minutes DESC"
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {column} AS key, COUNT(*) AS entries, SUM(duration_min) AS minutes "
            f"FROM logs WHERE date BETWEEN ? AND ? GROUP BY key ORDER BY {order}",
            (start_date, end_date),
        ).fetchall()
    groups = [dict(r) for r in rows]
    return {
        "start_date": start_date,
        "end_date": end_date,
        "group_by": group_by,
        "total_entries": sum(g["entries"] for g in groups),
        "total_minutes": sum(g["minutes"] for g in groups),
        "groups": groups,
    }


def all_logs(start_date: str, end_date: str) -> list[dict]:
    """Every entry in a range, for reports (no row cap: reports go to a file)."""
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM logs WHERE date BETWEEN ? AND ? ORDER BY date, start_time",
            (start_date, end_date),
        ).fetchall()
    return [dict(r) for r in rows]
