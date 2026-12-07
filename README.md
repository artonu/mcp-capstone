# MCP Chat

A document MCP server, a client, and a command-line chat with Claude, built in the
Anthropic course *Introduction to Model Context Protocol*.

Claude runs through the Claude Code CLI, so **no API key or `.env` file is needed**.

## System requirements

| Requirement | Version | Used for | Tested with |
|---|---|---|---|
| OS | Windows, macOS or Linux | | Windows 11 |
| Python | 3.10 to 3.13 | Server, client, chat app | 3.13 |
| [uv](https://github.com/astral-sh/uv) | Any recent version | Installing and running everything | 0.13.12 |
| [Claude Code](https://claude.com/claude-code) | Installed and logged in (check with `claude -p "say hi"`) | Claude in the chat app | 2.1.336 |
| Node.js | Current LTS | MCP Inspector | 24.20.0 |

## Setup

```bash
cd mcp-capstone
uv sync
```

## T1: Tools

The server (`mcp_server.py`) has two tools:

| Tool | What it does |
|---|---|
| `read_doc_contents(doc_id)` | Returns a document's text |
| `edit_document(doc_id, old_str, new_str)` | Replaces text in a document |

**Test in the MCP Inspector:**

```bash
uv run mcp dev mcp_server.py
```

If that fails, use `npx @modelcontextprotocol/inspector uv run mcp_server.py`.

1. Open the link it prints (http://127.0.0.1:6274, with the `MCP_PROXY_AUTH_TOKEN` part). On the first run, answer `y` to install the Inspector.
2. Click **Connect**, open **Tools**, then **List Tools**.
3. Run `read_doc_contents` with `report.pdf`.
4. Run `edit_document` with `report.pdf`, `20m`, `25m`, then read `report.pdf` again to see `25m`.
5. Bad input: read `missing.txt`, or edit with `old_str` set to `xyz`. Each shows a clear error.

## T2: Client and tool calls

`mcp_client.py` connects to the server, lists the tools and calls them.

```bash
uv run mcp_client.py
```

Checks 1-6 list the tools, read and edit a document, and check the error for bad
input. Each check prints `PASS` or `FAIL`, and the run ends with `All checks passed`.

## T3: Resources and prompt

| Type | Name | Returns |
|---|---|---|
| Direct resource | `docs://documents` | JSON list of doc ids |
| Templated resource | `docs://documents/{doc_id}` | One doc as text |
| Prompt | `format(doc_id)` | Asks Claude to rewrite a doc in Markdown |

**Scripted test:** the same `uv run mcp_client.py`. Checks 7-11 read both resources,
check the unknown-id error, list the prompts, and get the `format` prompt.

**In the Inspector:** open **Resources** and **Prompts** to read them by hand.

**End to end with Claude:**

```bash
uv run main.py
```

| Type | What happens |
|---|---|
| `What is @deposition.md about?` | The app reads the doc through the resource and adds it to your message |
| `/format plan.md` | The app gets the prompt; Claude calls `read_doc_contents` and `edit_document` and returns the doc in Markdown |

Type `@` or `/` and press Tab to autocomplete. Press Ctrl+C to quit.

## T4: Worklog MCP (real use case)

A separate server in `worklog/` that keeps a daily work log. Logs are saved in a
SQLite file (step 4), so they are kept after a restart.

### Step 1: Tools

The server (`worklog/mcp_worklog_server.py`) has six tools:

| Tool | What it does |
|---|---|
| `add_log` | Add an entry: date, ticket URL, title, start/end time, description |
| `edit_log` | Change only the given fields of an entry |
| `delete_log` | Delete an entry by id |
| `get_logs` | List one day, or a date range |
| `search_logs` | Find entries by ticket id or title |
| `get_totals` | Exact total time per date, ticket or title |

**Test in the MCP Inspector:**

```bash
uv run mcp dev worklog/mcp_worklog_server.py
```

1. Click **Connect**, open **Tools**, then **List Tools**. You should see the 6 tools.
2. Run `add_log` with date `2026-12-04`, ticket_url `https://jira.example.com/browse/PROJ-12`,
   title `Fix login`, start_time `10:00`, end_time `12:30`. The result shows `id` 1 and `duration_min` 150.
3. Run `edit_log` with log_id `1` and end_time `13:00`, then `get_logs` with start_date `2026-12-04`.
4. Run `search_logs` with `PROJ-12`, and `get_totals` with start_date `2026-12-01`, end_date `2026-12-31`.
5. Bad input: `add_log` with date `04-12-2026`, or end_time before start_time. Each shows a clear error.
6. Run `delete_log` with log_id `1`.

### Step 2: Client and tool calls

`worklog/test_client.py` connects with the course `MCPClient`, lists the tools and
calls each one.

```bash
uv run worklog/test_client.py
```

14 checks: every tool, plus clear errors for bad input. Each prints `PASS` or `FAIL`,
and the run ends with `All checks passed`.

### Step 3: Resources, prompts and reports

| Type | Name | Returns |
|---|---|---|
| Tool | `generate_report(start_date, end_date, template, summary_text)` | Fills a template and saves it to `reports/` |
| Direct resource | `worklog://today` | Today's entries (JSON) |
| Direct resource | `worklog://templates` | Report template names (JSON) |
| Templated resource | `worklog://date/{day}` | One day's entries (JSON) |
| Templated resource | `worklog://ticket/{ticket_id}` | One ticket's entries (JSON) |
| Templated resource | `worklog://templates/{name}` | One template's text |
| Prompt | `log_work` | Turns your notes into `add_log` calls |
| Prompt | `daily_summary(day)` | End-of-day summary for a date |
| Prompt | `monthly_report(month, template)` | Writes highlights and saves a monthly report |

Report templates are Jinja2 files in `worklog/templates/` (`monthly`, `daily`, `by_ticket`).
Edit a template to change the report layout; no code change is needed.

**Scripted test:** the same `uv run worklog/test_client.py`, now 24 checks. It adds the
report, a bad template name, all 5 resources, the prompt list, and the `monthly_report`
prompt with a good and a bad month. Reports go to a temporary folder. The `ERROR ...
month 'December' is not valid` line is the server logging the expected bad-month check.

**In the Inspector:** add a log in **Tools**, then open **Resources** (including
**Resource Templates**) and **Prompts**. Get `monthly_report` with month `2026-12`.

### Step 4: SQLite storage

Logs are saved in `worklog/worklog.db`, which is created on first use and ignored by
git. To use another file, set the `WORKLOG_DB` environment variable to its path.
Every server process that uses the same file sees the same logs, for example the
desktop app's Chat and Code tabs.

**Scripted test:** the same `uv run worklog/test_client.py`, now 25 checks. It uses a
temporary database, and the last check starts a new server process and reads the
logs saved by the first one.

**By hand:** in the Inspector, add a log, stop the Inspector (Ctrl+C), start it again
and run `get_logs`. The log is still there.

### Use with the Claude desktop app

1. In the Claude desktop app, open **Settings → Developer → Edit Config**. This opens
   `claude_desktop_config.json` (on Windows: `%APPDATA%\Claude\claude_desktop_config.json`).
2. Add the worklog server. Change the path to where you cloned this project:

   ```json
   {
     "mcpServers": {
       "worklog": {
         "command": "uv",
         "args": [
           "--directory", "C:\\path\\to\\mcp-capstone",
           "run", "worklog/mcp_worklog_server.py"
         ]
       }
     }
   }
   ```

   If the file already has an `mcpServers` section, add only the `"worklog"` entry to it.
   If the app cannot find `uv`, use its full path as `command` (find it with `where uv`
   on Windows or `which uv` on macOS/Linux).
3. Quit the app completely (also from the system tray) and open it again.
4. Start a new chat. `worklog` should be listed, and switched on, in the chat's
   tools (connectors) menu below the message box. Then try:

   | Type | What happens |
   |---|---|
   | `Log today: PROJ-12 https://jira.example.com/browse/PROJ-12 10:00-12:30 fixed login timeout` | Claude calls `add_log` |
   | `Change the PROJ-12 end time to 13:00` | `search_logs`, then `edit_log` |
   | `How many hours did I spend on PROJ-12 this month?` | `get_totals` |

   | `Create my monthly report for 2026-12` | `get_totals`, then `generate_report` |

   The app asks you to allow each tool the first time it is used.
5. Resources and prompts: click **+** below the message box, then pick `worklog`. Choose
   a resource (e.g. today's logs) to attach it, or a prompt (e.g. `monthly_report`) and
   fill in its arguments.

## How it works

- `main.py` starts the server through `MCPClient`, plus one `claude -p` process for the whole chat.
- Claude Code connects to `mcp_server.py` itself and runs its tools. Tool calls print as `[tool] ...`.
- The app's own client handles `@` (resources) and `/` (prompts).
- To pick a model, set `CLAUDE_MODEL` at the top of `main.py` (e.g. `"sonnet"`). Empty uses your Claude Code default.
- Documents live in memory, so edits are reset every time the server restarts.

| File | Purpose |
|---|---|
| `mcp_server.py` | MCP server: tools, resources, prompt |
| `mcp_client.py` | MCP client, plus the scripted test run |
| `main.py` | Starts the chat app |
| `core/claude.py` | Talks to Claude through the Claude Code CLI |
| `core/` (other files) | Chat loop, `@` and `/` handling, terminal UI |
| `worklog/` | T4 worklog server, storage, reports, templates and client test |
