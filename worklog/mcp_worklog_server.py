"""Worklog MCP server (T4).

Run:      uv run worklog/mcp_worklog_server.py
Inspect:  uv run mcp dev worklog/mcp_worklog_server.py
Claude:   claude mcp add --scope project worklog -- uv run worklog/mcp_worklog_server.py
"""

from datetime import date
from typing import Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base
from pydantic import Field

import db
import reports

mcp = FastMCP("worklog", log_level="ERROR")


# ======================= Tools =======================
# Actions Claude decides to take: change data, or answer a question that
# needs parameters. Bad input raises ValueError -> a readable error result.


@mcp.tool(
    name="add_log",
    description="Add a work log entry for a ticket. Several entries per day are allowed. "
    "Returns the saved entry with its id and duration in minutes.",
)
def add_log(
    date: str = Field(description="Day of the work, YYYY-MM-DD"),
    ticket_url: str = Field(description="Full link to the ticket, e.g. https://jira.example.com/browse/PROJ-123"),
    title: str = Field(description="Short task title describing the work, e.g. 'Fix login timeout' (not the ticket id)"),
    start_time: str = Field(description="Start time, 24-hour HH:MM"),
    end_time: str = Field(description="End time, 24-hour HH:MM, after start_time"),
    description: str = Field(default="", description="What was done"),
):
    return db.add_log(date, ticket_url, title, description, start_time, end_time)


@mcp.tool(
    name="edit_log",
    description="Change an existing entry. Only the fields you give are changed. "
    "Returns the updated entry.",
)
def edit_log(
    log_id: int = Field(description="Id of the entry to change"),
    date: Optional[str] = Field(default=None, description="New day, YYYY-MM-DD"),
    ticket_url: Optional[str] = Field(default=None, description="New ticket link"),
    title: Optional[str] = Field(default=None, description="New title"),
    description: Optional[str] = Field(default=None, description="New description"),
    start_time: Optional[str] = Field(default=None, description="New start time, HH:MM"),
    end_time: Optional[str] = Field(default=None, description="New end time, HH:MM"),
):
    return db.edit_log(
        log_id, date=date, ticket_url=ticket_url, title=title,
        description=description, start_time=start_time, end_time=end_time,
    )


@mcp.tool(name="delete_log", description="Delete an entry by id. Returns the deleted entry.")
def delete_log(log_id: int = Field(description="Id of the entry to delete")):
    return db.delete_log(log_id)


@mcp.tool(
    name="get_logs",
    description="List entries for one day, or a date range when end_date is given. "
    "Returns the entries and their count.",
)
def get_logs(
    start_date: str = Field(description="First day, YYYY-MM-DD"),
    end_date: Optional[str] = Field(default=None, description="Last day, YYYY-MM-DD. Empty for one day."),
):
    return db.get_logs(start_date, end_date)


@mcp.tool(
    name="search_logs",
    description="Find entries whose ticket id (e.g. PROJ-123) or title contains the text. "
    "Not case-sensitive. Newest first.",
)
def search_logs(query: str = Field(description="Ticket id or part of a title")):
    return db.search_logs(query)


@mcp.tool(
    name="get_totals",
    description="Exact total time (minutes) and entry count for a date range, grouped by date, ticket or title. "
    "Use this for any hours question instead of adding numbers yourself.",
)
def get_totals(
    start_date: str = Field(description="First day, YYYY-MM-DD"),
    end_date: Optional[str] = Field(default=None, description="Last day, YYYY-MM-DD. Empty for one day."),
    group_by: Literal["date", "ticket", "title"] = Field(default="ticket", description="How to group the totals"),
):
    return db.totals(start_date, end_date, group_by)


@mcp.tool(
    name="generate_report",
    description="Fill a report template with the entries and totals for a date range and save it "
    "as a Markdown file. Returns the file path and the report text.",
)
def generate_report(
    start_date: str = Field(description="First day, YYYY-MM-DD"),
    end_date: str = Field(description="Last day, YYYY-MM-DD"),
    template: str = Field(default="monthly", description="Template name, see the worklog://templates resource"),
    summary_text: str = Field(default="", description="Short highlights written by you, placed in the report"),
):
    return reports.generate(start_date, end_date, template, summary_text)


# ======================= Resources =======================
# Read-only views the user attaches with @. No parameters to decide on.


@mcp.resource("worklog://today", mime_type="application/json")
def today_logs() -> dict:
    return db.get_logs(date.today().isoformat())


@mcp.resource("worklog://templates", mime_type="application/json")
def templates() -> list[str]:
    return reports.list_templates()


@mcp.resource("worklog://date/{date}", mime_type="application/json")
def logs_for_date(date: str) -> dict:
    return db.get_logs(db.check_date(date))


@mcp.resource("worklog://ticket/{ticket_id}", mime_type="application/json")
def logs_for_ticket(ticket_id: str) -> dict:
    return db.get_ticket(ticket_id)


@mcp.resource("worklog://templates/{name}", mime_type="text/plain")
def template_text(name: str) -> str:
    return reports.template_source(name)


# ======================= Prompts =======================
# Repeatable tasks run as slash commands. Arguments are single words,
# because Claude Code splits slash command arguments on spaces.


@mcp.prompt(
    name="log_work",
    description="Turn plain work notes into log entries.",
)
def log_work() -> list[base.Message]:
    return [
        base.UserMessage(
            f"""
I want to log my work. Today is {date.today().isoformat()}.

Ask me for my notes, then turn them into entries with the add_log tool, one call per task.
Notes look like: "PROJ-12 10:00-12:30 fixed login timeout, https://jira.example.com/browse/PROJ-12".

- If a ticket URL, start time or end time is missing, ask me instead of guessing.
- Use today's date unless the notes say another day.
- After saving, show a short table of the new entries and the total time.
"""
        )
    ]


@mcp.prompt(
    name="daily_summary",
    description="A short end-of-day summary for one date (YYYY-MM-DD).",
)
def daily_summary(
    day: str = Field(description="Date, YYYY-MM-DD"),
) -> list[base.Message]:
    day = db.check_date(day)
    return [
        base.UserMessage(
            f"""
Write my end-of-day summary for {day}.

1. Call get_logs for {day} and get_totals for {day} grouped by ticket.
2. Reply with: total time, one bullet per ticket (ticket id, time, what was done in a few words),
   and anything that looks unfinished.
Use only the numbers from the tools. Keep it under 150 words.
"""
        )
    ]


@mcp.prompt(
    name="monthly_report",
    description="Create and save a monthly report (month YYYY-MM, optional template name).",
)
def monthly_report(
    month: str = Field(description="Month, YYYY-MM"),
    template: str = Field(default="monthly", description="Template name"),
) -> list[base.Message]:
    start, end = db.check_month(month)
    template = reports.check_template(template)
    return [
        base.UserMessage(
            f"""
Create my monthly work report for {month} ({start} to {end}).

1. Call get_totals for {start} to {end} grouped by date, then grouped by ticket.
2. Write 3 to 5 short highlight bullets about the main work, based only on that data.
3. Call generate_report with start_date={start}, end_date={end}, template={template},
   and your bullets as summary_text.
4. Reply with the saved file path, the total hours from the tool, and the highlights.
Never calculate hours yourself.
"""
        )
    ]


if __name__ == "__main__":
    mcp.run(transport="stdio")
