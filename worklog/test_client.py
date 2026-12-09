"""Scripted test of the worklog server, using the course MCPClient.

Run from the project folder:  uv run worklog/test_client.py

It calls every tool, reads every resource and gets the prompts, then restarts
the server to check the logs were saved. It uses a temporary database and
reports folder, so your real worklog.db and reports/ are never touched.
"""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp import types  # noqa: E402
from mcp_client import MCPClient  # noqa: E402

URL = "https://jira.example.com/browse/PROJ-12"
failures = 0


def check(name: str, ok: bool, detail: str = ""):
    global failures
    failures += 0 if ok else 1
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if detail:
        print(f"       {detail[:160]}")


def data(result: types.CallToolResult):
    text = "\n".join(c.text for c in result.content if isinstance(c, types.TextContent))
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


async def main():
    tmp = tempfile.mkdtemp()
    env = {
        **os.environ,
        "WORKLOG_DB": str(Path(tmp) / "test.db"),
        "WORKLOG_REPORTS": str(Path(tmp) / "reports"),
    }
    server = str(ROOT / "worklog" / "mcp_worklog_server.py")

    async with MCPClient(
        # If using Python without UV, update command to 'python' and keep only `server` in args.
        command="uv", args=["run", "--project", str(ROOT), server], env=env
    ) as client:
        # ---- tools ----
        names = [t.name for t in await client.list_tools()]
        expected = {"add_log", "edit_log", "delete_log", "get_logs",
                    "search_logs", "get_totals", "generate_report"}
        check("list_tools", expected <= set(names), str(names))

        r = await client.call_tool("add_log", {
            "date": "2026-12-04", "ticket_url": URL, "title": "Fix login timeout",
            "start_time": "10:00", "end_time": "12:30", "description": "retry logic"})
        first = data(r)
        check("add_log", not r.isError and first["duration_min"] == 150, str(first))

        await client.call_tool("add_log", {
            "date": "2026-12-04", "ticket_url": "https://jira.example.com/browse/PROJ-15",
            "title": "Code review", "start_time": "14:00", "end_time": "15:00"})
        await client.call_tool("add_log", {
            "date": "2026-12-05", "ticket_url": URL, "title": "Login tests",
            "start_time": "9:00", "end_time": "10:30"})

        r = await client.call_tool("edit_log", {"log_id": first["id"], "end_time": "13:00"})
        check("edit_log end_time -> 13:00", data(r)["duration_min"] == 180, str(data(r)))

        r = await client.call_tool("get_logs", {"start_date": "2026-12-04"})
        check("get_logs one day", data(r)["count"] == 2, f"count={data(r)['count']}")

        r = await client.call_tool("get_logs", {"start_date": "2026-12-01", "end_date": "2026-12-31"})
        check("get_logs range", data(r)["count"] == 3, f"count={data(r)['count']}")

        r = await client.call_tool("search_logs", {"query": "proj-12"})
        check("search_logs by ticket id", data(r)["count"] == 2)

        r = await client.call_tool("search_logs", {"query": "review"})
        check("search_logs by title", data(r)["count"] == 1)

        r = await client.call_tool("get_totals", {
            "start_date": "2026-12-01", "end_date": "2026-12-31", "group_by": "ticket"})
        s = data(r)
        top = s["groups"][0]
        check("get_totals by ticket",
              s["total_minutes"] == 330 and top["key"] == "PROJ-12" and top["minutes"] == 270,
              f"total={s['total_minutes']} top={top['key']}:{top['minutes']}")

        r = await client.call_tool("generate_report", {
            "start_date": "2026-12-01", "end_date": "2026-12-31",
            "template": "monthly", "summary_text": "- Fixed the login timeout"})
        rep = data(r)
        check("generate_report monthly",
              not r.isError and Path(rep["path"]).exists() and "5h 30m" in rep["content"],
              rep.get("path", str(rep)))

        r = await client.call_tool("delete_log", {"log_id": first["id"]})
        check("delete_log", not r.isError)

        # ---- bad input gives clear errors ----
        bad = [
            ("add_log", {"date": "04-12-2026", "ticket_url": URL, "title": "x",
                         "start_time": "10:00", "end_time": "11:00"}, "is not valid"),
            ("add_log", {"date": "2026-12-04", "ticket_url": "jira/PROJ-1", "title": "x",
                         "start_time": "10:00", "end_time": "11:00"}, "not a valid link"),
            ("add_log", {"date": "2026-12-04", "ticket_url": URL, "title": "x",
                         "start_time": "12:00", "end_time": "11:00"}, "must be after"),
            ("edit_log", {"log_id": 999, "title": "x"}, "No log with id 999"),
            ("get_logs", {"start_date": "2026-12-05", "end_date": "2026-12-01"}, "is before"),
            ("generate_report", {"start_date": "2026-12-01", "end_date": "2026-12-31",
                                 "template": "nope"}, "not found"),
        ]
        for tool, args, expect in bad:
            r = await client.call_tool(tool, args)
            msg = data(r)
            check(f"{tool} bad input -> error", r.isError and expect in str(msg), str(msg))

        # ---- resources ----
        today = await client.read_resource("worklog://today")
        check("read worklog://today (direct)", isinstance(today, dict) and "logs" in today)

        tpl = await client.read_resource("worklog://templates")
        check("read worklog://templates (direct)", {"monthly", "daily", "by_ticket"} <= set(tpl), str(tpl))

        day = await client.read_resource("worklog://date/2026-12-04")
        check("read worklog://date/{date} (templated)", day["count"] == 1, f"count={day['count']}")

        ticket = await client.read_resource("worklog://ticket/PROJ-12")
        partial = await client.read_resource("worklog://ticket/PROJ-1")
        check("read worklog://ticket/{ticket_id} (templated, exact)",
              ticket["count"] == 1 and partial["count"] == 0,
              f"PROJ-12={ticket['count']}, PROJ-1={partial['count']}")

        src = await client.read_resource("worklog://templates/monthly")
        check("read worklog://templates/{name} (templated)", "{{" in src)

        # ---- prompts ----
        prompts = [p.name for p in await client.list_prompts()]
        check("list_prompts", {"log_work", "daily_summary", "monthly_report"} <= set(prompts), str(prompts))

        msgs = await client.get_prompt("monthly_report", {"month": "2026-12"})
        check("get_prompt monthly_report 2026-12",
              len(msgs) == 1 and "2026-12-31" in msgs[0].content.text)

        try:
            await client.get_prompt("monthly_report", {"month": "December"})
            check("get_prompt bad month -> error", False, "no error")
        except Exception as e:
            check("get_prompt bad month -> error", "YYYY-MM" in str(e), str(e))

    # ---- a new server process reads the same database ----
    async with MCPClient(command="uv", args=["run", "--project", str(ROOT), server], env=env) as client:
        r = await client.call_tool("get_logs", {"start_date": "2026-12-01", "end_date": "2026-12-31"})
        check("logs kept after restart (SQLite)", data(r)["count"] == 2, f"count={data(r)['count']}")

    print(f"\n{'All checks passed' if failures == 0 else f'{failures} check(s) failed'}")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
    sys.exit(1 if failures else 0)  # exit after the event loop has closed
