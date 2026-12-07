"""Worklog MCP server (T4).

Run:      uv run worklog/mcp_worklog_server.py
Inspect:  uv run mcp dev worklog/mcp_worklog_server.py
Claude:   claude mcp add --scope project worklog -- uv run worklog/mcp_worklog_server.py
"""

from typing import Literal, Optional

from mcp.server.fastmcp import FastMCP
from pydantic import Field

import db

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


if __name__ == "__main__":
    mcp.run(transport="stdio")
