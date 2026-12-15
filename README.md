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

## Install the requirements

Skip any step whose check command already works.

### 1. uv

| OS | Command |
|---|---|
| macOS / Linux | `curl -LsSf https://astral.sh/uv/install.sh \| sh` (or on macOS: `brew install uv`) |
| Windows (PowerShell) | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |

Then open a new terminal (on macOS/Linux you can instead run `source $HOME/.local/bin/env`).
Check: `uv --version`.

### 2. Python 3.10 to 3.13

You do not need to install Python yourself. If your system Python is missing, or newer
than 3.13, `uv sync` (below) downloads a matching version for this project. To install
one yourself: `uv python install 3.13`.

### 3. Claude Code CLI (for the chat app only)

The chat app (`main.py`) sends every message to Claude through the `claude` command.
The scripted tests and the MCP Inspector work without it.

You need a Claude account with Claude Code access: a Claude Pro, Max, Team or
Enterprise plan, or an Anthropic Console account with API billing.

**a. Install** (pick one):

| OS | Command |
|---|---|
| macOS / Linux / WSL | `curl -fsSL https://claude.ai/install.sh \| bash` |
| macOS (Homebrew) | `brew install --cask claude-code` |
| Windows (PowerShell) | `irm https://claude.ai/install.ps1 \| iex` |
| Any OS with Node.js 18+ | `npm install -g @anthropic-ai/claude-code` (do not use `sudo`) |

Then open a new terminal. Check: `claude --version`.

If you get `command not found: claude`, the install folder is not on your `PATH`.
The installer puts it in `~/.local/bin`; on macOS (zsh) add it with:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

On Ubuntu (bash) use `~/.bashrc` instead of `~/.zshrc`.

**b. Log in:** run `claude` once. It opens your browser to sign in; choose your
Claude account (or the Console account). Then type `/exit` to quit.

**c. Check:** `claude -p "say hi"` prints a short reply. If it does, the chat app can use it.

To update later: `claude update`. Troubleshooting: run `claude doctor`, or see the
[Claude Code setup docs](https://docs.claude.com/en/docs/claude-code/setup).

### 4. Node.js (for the MCP Inspector only)

Install the LTS version from [nodejs.org](https://nodejs.org), or with `brew install node`
on macOS, or with [nvm](https://github.com/nvm-sh/nvm) (`nvm install --lts`) on macOS/Linux.
Check: `node --version`.

## Setup

```bash
git clone <this repository's URL> mcp-capstone   # or download and unzip it
cd mcp-capstone
uv sync
```

`uv sync` creates `.venv/` and installs the packages. Check that everything works
(no Claude Code needed):

```bash
uv run mcp_client.py            # ends with "All checks passed"
uv run worklog/test_client.py   # ends with "All checks passed"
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
| Templated resource | `worklog://date/{date}` | One day's entries (JSON) |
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

### Step 5: Chat app with both servers

The T1-T3 chat app can also connect to the worklog server:

```bash
uv run main.py worklog/mcp_worklog_server.py
```

Claude can then use the document tools and the 7 worklog tools in one chat. `@` and `/`
work for both servers (press Tab to autocomplete):

| Type | What happens |
|---|---|
| `Log today: PROJ-12 https://jira.example.com/browse/PROJ-12 10:00-12:30 fixed login timeout` | Claude calls `add_log` |
| `@today what did I do?` | Adds today's logs to your message |
| `@date:2026-12-08`, `@ticket:PROJ-12`, `@templates`, `@templates:monthly` | Adds that worklog resource |
| `/daily_summary 2026-12-08` | Runs the prompt; words after the command fill its arguments in order |
| `/monthly_report 2026-12 by_ticket` | Saves a monthly report with the `by_ticket` template |

A bad date, month or command prints the server's error and the chat keeps going. The
logs are in the same `worklog/worklog.db` that the desktop app uses.

### Use with the Claude desktop app

1. In the Claude desktop app, open **Settings → Developer → Edit Config**. This opens
   `claude_desktop_config.json` (on Windows: `%APPDATA%\Claude\claude_desktop_config.json`;
   on macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`).
   There is no Claude desktop app for Linux, so skip this section there.
2. Add the worklog server. Change the path to where you cloned this project
   (on macOS, e.g. `"/Users/you/mcp-capstone"`; find it with `pwd` in the project folder):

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
5. The desktop Chat tab shows only an on/off toggle for a local server, so it uses the
   tools only. To use the resources and prompts, use the chat app (step 5) or the Inspector.

## Architecture

Two MCP servers, both built with the Python MCP SDK (FastMCP) and both talking over stdio:
- **Documents server** (`mcp_server.py`, T1-T3, the course project).
- **Worklog server** (`worklog/mcp_worklog_server.py`, T4, a real use case).

The same rule decides each feature's type:
- **Tool:** Claude decides when to use it, or it changes data.
- **Resource:** read-only data the user chooses to attach.
- **Prompt:** a repeatable task the user starts.

### System diagram

```mermaid
flowchart LR
    U([User])

    subgraph CHAT["CLI chat app: main.py"]
        UI["CliApp + CliChat<br/>@ mentions<br/>/ commands"]
        MC["MCPClient<br/>one per server<br/>mcp_client.py"]
        CL["Claude class<br/>core/claude.py<br/>every model call<br/>goes through here"]
        CC["Claude Code CLI<br/>claude -p<br/>child process,<br/>one per chat<br/>runs the tool loop<br/>own MCP client"]
    end

    subgraph COPYA["Server copies A"]
        DSA["mcp_server.py"]
        WSA["mcp_worklog_server.py"]
    end

    subgraph COPYB["Server copies B"]
        DSB["mcp_server.py"]
        WSB["mcp_worklog_server.py"]
    end

    LLM(["Claude model<br/>Anthropic"])
    DESK["Claude desktop app<br/>Chat or Code tab"]
    WSC["mcp_worklog_server.py"]
    SQL[("worklog.db<br/>SQLite<br/>one shared file")]

    U --> UI
    U --> DESK
    UI -->|"@ and /"| MC
    UI -->|"prompt text"| CL
    MC -->|"resources,<br/>prompts"| DSA
    MC -->|"resources,<br/>prompts"| WSA
    CL <-->|"pipes, stream-json<br/>stdin: new messages<br/>stdout: tool events,<br/>final result"| CC
    CC <-->|"1 or more<br/>model calls<br/>per message"| LLM
    CC -->|"tool calls"| DSB
    CC -->|"tool calls"| WSB
    DESK -->|"tools"| WSC
    WSA --> SQL
    WSB --> SQL
    WSC --> SQL
```

Every arrow to a server is MCP over stdio, and a stdio server talks to only the process that started it, so each client starts its own copy.
- **Chat app:** two copies of each server: copies A for the app's `MCPClient` (`@` and `/`), copies B for Claude Code (tool calls).
- **Documents server:** each copy keeps its own documents in memory.
- **Worklog server:** every copy opens the same `worklog.db`, so they all see the same logs. Inside each copy, `db.py` checks the input and runs the SQL, and `reports.py` fills `templates/*.md` into `reports/*.md`.
- **Scripted tests** (`mcp_client.py`, `worklog/test_client.py`) start their own copy the same way and are not drawn.


### The CLI chat app (host for both servers)

`uv run main.py` connects to the documents server only. Adding `worklog/mcp_worklog_server.py` also connects the worklog server. Extra servers are named after their file, so this one is `worklog`.

1. **`@` mentions:** `CliChat` reads the resource from the server that owns it and adds the text to the message.
   - Documents: `@deposition.md`.
   - Worklog: `@today`, `@templates`, `@date:<date>`, `@ticket:<id>`, `@templates:<name>`.
2. **`/` commands:** `CliChat` finds the server that owns the prompt (from `list_prompts()`). The words after the command fill its arguments in order, e.g. `/monthly_report 2026-12 by_ticket`.
3. **Sending to Claude:** `core/claude.py` writes the message (a normal message starts with today's date) to `claude -p` through stdin (stream-json) and reads the events back.
4. **Tool calls:** Claude Code runs the tool loop itself, on its own server copies. The app prints each call as `[tool] ...`.
5. **The reply:** the result event comes back with `stop_reason="end_turn"`, so the course's tool loop is never needed.
6. **Errors:** a bad command, argument or date prints the server's error, and the chat keeps going.
7. **Model:** set `CLAUDE_MODEL` at the top of `main.py` (e.g. `"sonnet"`). Empty uses your Claude Code default.

| Decision | Reason |
|---|---|
| Claude Code CLI instead of the API | No API key or `.env`; it uses the Claude Code login. |
| One `claude -p` process for the whole chat | Claude keeps the conversation history; the app sends only new messages. |
| `--strict-mcp-config`, `--tools ""` and `--allowedTools mcp__documents mcp__worklog` | Claude sees only this project's tools: none of my other MCP servers, and no Bash or Edit. |
| One chat app for both servers | Less code than a second app, and Claude can combine both servers in one chat (edit a doc, then log the time). |
| `@` and `/` sent to the server that owns them | Each server keeps its own names; the app needs no server-specific prompt code. |
| Full environment passed to the worklog server | `WORKLOG_DB` reaches every copy, so the app and Claude use the same database. |


### Part 1: Documents server (T1-T3, course project)

| Type | Name | Why this type |
|---|---|---|
| Tool | `read_doc_contents(doc_id)` | Claude decides when it needs a document's text, e.g. in the middle of `/format`. |
| Tool | `edit_document(doc_id, old_str, new_str)` | Changes data. |
| Direct resource | `docs://documents` | A list of doc ids with no arguments, used for `@` autocomplete. |
| Templated resource | `docs://documents/{doc_id}` | The user attaches a doc with `@`, so Claude gets the text without a tool call. |
| Prompt | `format(doc_id)` | A tested, repeatable instruction ("rewrite in Markdown"), started with `/format`. |

| Decision | Reason |
|---|---|
| Documents kept in memory (a Python dict, as in the course) | Simple; they are reset on restart. |
| Known limitation | Each server copy has its own documents. An edit made by Claude (copy B) does not show in a later `@` mention (copy A). |


### Part 2: Worklog server (T4, real use case)

A daily work log for Jira-style tickets. Hosts: the CLI chat app, or the Claude desktop app (the desktop Chat tab uses the tools only).

1. **The request:** the user asks in plain words (*"Log PROJ-12, 10:00-12:30, fixed login"*), or attaches a resource with `@`, or runs a prompt with `/`.
2. **The tool call:** Claude chooses a tool, and the server checks the input in `db.py`. Bad input becomes a clear error that Claude can fix.
3. **Storage:** data is written to SQLite. Every process that opens the same file sees the same logs.
4. **Totals and reports:** totals are added up in SQL, and reports are filled from templates, so Claude never does the arithmetic.

| Type | Name | Why this type |
|---|---|---|
| Tool | `add_log`, `edit_log`, `delete_log` | Change data. Claude fills the fields from plain language, and the server checks them. |
| Tool | `get_logs`, `search_logs` | Claude picks the date range or search text, often in the middle of a task (e.g. find the id, then edit). |
| Tool | `get_totals` | Exact minutes from SQL, because language models are unreliable at adding times. |
| Tool | `generate_report` | Writes a file, which is a side effect. Claude provides only the highlight text. |
| Direct resource | `worklog://today` | The most common view, attached with no arguments. |
| Direct resource | `worklog://templates` | Lists the report styles available. |
| Templated resource | `worklog://date/{date}` | The user brings one day into the chat as context. |
| Templated resource | `worklog://ticket/{ticket_id}` | One ticket's entries, exact match (unlike the `search_logs` tool, which finds partial text). |
| Templated resource | `worklog://templates/{name}` | Shows a template's text before it is used. |
| Prompt | `log_work` | Turns rough notes into `add_log` calls. It asks for missing data instead of guessing. |
| Prompt | `daily_summary(day)` | A fixed end-of-day recipe: get the logs and totals, then write a summary of under 150 words. |
| Prompt | `monthly_report(month, template)` | A fixed recipe: totals by date, then by ticket, then highlights, then `generate_report`. It checks the month before Claude runs. |

| Decision | Reason |
|---|---|
| A separate server | A real tool I would use every day, usable from any MCP host. |
| Local stdio server and SQLite file | Work logs are personal. Nothing leaves the machine, and there are no keys or secrets. Logs are kept after a restart, and every server copy shares them. |
| Input checks in `db.py` (date, time, URL, end after start) | One place for the rules. The error text tells Claude how to fix the input. |
| SQL values passed as parameters; `group_by` taken from an allow-list | Blocks SQL injection. |
| `MAX_ROWS = 200` on lists, report output cut at 4,000 characters | Keeps tool results small enough for Claude's context. The full report is in the file. |
| Report layout in Jinja2 templates (`StrictUndefined`) | A layout changes without code changes, and a typo in a template shows an error. |
| Built in 5 steps: tools, client, resources and prompts, SQLite, chat app | Each commit works and has its own test (25 scripted checks, plus 31 chat tests run through the chat app). |

## Files

| File | Purpose |
|---|---|
| `mcp_server.py` | MCP server: tools, resources, prompt |
| `mcp_client.py` | MCP client, plus the scripted test run |
| `main.py` | Starts the chat app |
| `core/claude.py` | Talks to Claude through the Claude Code CLI |
| `core/` (other files) | Chat loop, `@` and `/` handling, terminal UI |
| `worklog/` | T4 worklog server, storage, reports, templates and client test |
