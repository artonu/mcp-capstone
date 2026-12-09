import asyncio
import sys
import os
import shutil
from pathlib import Path
from contextlib import AsyncExitStack

from mcp_client import MCPClient
from core.claude import Claude

from core.cli_chat import CliChat
from core.cli import CliApp

# Claude runs through the Claude Code CLI (your Claude Code login), so no
# API key or .env file is needed. Set a model here, e.g. "sonnet" or "opus",
# or leave it empty to use your Claude Code default.
CLAUDE_MODEL = ""


async def main():
    # Extra servers, named after their file: mcp_worklog_server.py -> "worklog".
    extra_servers = {
        Path(script).stem.removeprefix("mcp_").removesuffix("_server"): script
        for script in sys.argv[1:]
    }
    clients = {}

    # Use uv when it is installed, otherwise the current Python.
    command, args = (
        ("uv", ["run", "mcp_server.py"])
        if shutil.which("uv")
        else (sys.executable, ["mcp_server.py"])
    )

    # Claude Code connects to the same MCP server(s) and runs their tools.
    mcp_servers = {"documents": {"command": command, "args": args}}
    for name, script in extra_servers.items():
        mcp_servers[name] = {"command": "uv", "args": ["run", script]}
    claude_service = Claude(
        model=CLAUDE_MODEL,
        mcp_servers=mcp_servers,
        cwd=os.path.dirname(os.path.abspath(__file__)),
    )

    async with AsyncExitStack() as stack:
        doc_client = await stack.enter_async_context(
            MCPClient(command=command, args=args)
        )
        clients["doc_client"] = doc_client

        for name, script in extra_servers.items():
            clients[name] = await stack.enter_async_context(
                # Pass the full environment, so WORKLOG_DB reaches this copy too.
                MCPClient(command="uv", args=["run", script], env=dict(os.environ))
            )

        chat = CliChat(
            doc_client=doc_client,
            clients=clients,
            claude_service=claude_service,
        )

        cli = CliApp(chat)
        await cli.initialize()
        try:
            await cli.run()
        finally:
            claude_service.close()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
