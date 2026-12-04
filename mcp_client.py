import sys
import asyncio
from typing import Optional, Any
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client


class MCPClient:
    def __init__(
        self,
        command: str,
        args: list[str],
        env: Optional[dict] = None,
    ):
        self._command = command
        self._args = args
        self._env = env
        self._session: Optional[ClientSession] = None
        self._exit_stack: AsyncExitStack = AsyncExitStack()

    async def connect(self):
        server_params = StdioServerParameters(
            command=self._command,
            args=self._args,
            env=self._env,
        )
        stdio_transport = await self._exit_stack.enter_async_context(
            stdio_client(server_params)
        )
        _stdio, _write = stdio_transport
        self._session = await self._exit_stack.enter_async_context(
            ClientSession(_stdio, _write)
        )
        await self._session.initialize()

    def session(self) -> ClientSession:
        if self._session is None:
            raise ConnectionError(
                "Client session not initialized or cache not populated. Call connect_to_server first."
            )
        return self._session

    async def list_tools(self) -> list[types.Tool]:
        result = await self.session().list_tools()
        return result.tools

    async def call_tool(
        self, tool_name: str, tool_input: dict
    ) -> types.CallToolResult | None:
        return await self.session().call_tool(tool_name, tool_input)

    async def list_prompts(self) -> list[types.Prompt]:
        # TODO: Return a list of prompts defined by the MCP server
        return []

    async def get_prompt(self, prompt_name, args: dict[str, str]):
        # TODO: Get a particular prompt defined by the MCP server
        return []

    async def read_resource(self, uri: str) -> Any:
        # TODO: Read a resource, parse the contents and return it
        return []

    async def cleanup(self):
        await self._exit_stack.aclose()
        self._session = None
        # Windows: let asyncio finish closing the server's pipes before the
        # event loop shuts down, or Python prints "Exception ignored in
        # _ProactorBasePipeTransport.__del__" on exit.
        await asyncio.sleep(0.1)

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.cleanup()


# For testing (T2): a scripted run that lists the tools and calls each one.
# Run from the project folder: uv run mcp_client.py


def result_text(result: types.CallToolResult) -> str:
    return "\n".join(
        item.text for item in result.content if isinstance(item, types.TextContent)
    )


async def main():
    async with MCPClient(
        # If using Python without UV, update command to 'python' and remove "run" from args.
        command="uv",
        args=["run", "mcp_server.py"],
    ) as client:
        failures = 0

        def check(name: str, ok: bool, detail: str):
            nonlocal failures
            failures += 0 if ok else 1
            print(f"[{'PASS' if ok else 'FAIL'}] {name}\n       {detail}")

        # 1. List the tools
        tools = await client.list_tools()
        names = [t.name for t in tools]
        check(
            "list_tools",
            {"read_doc_contents", "edit_document"} <= set(names),
            f"tools: {names}",
        )

        # 2. Read a document
        result = await client.call_tool("read_doc_contents", {"doc_id": "report.pdf"})
        text = result_text(result)
        check("read_doc_contents report.pdf", not result.isError and "20m" in text, text)

        # 3. Edit it, then read it again to see the change
        result = await client.call_tool(
            "edit_document",
            {"doc_id": "report.pdf", "old_str": "20m", "new_str": "25m"},
        )
        check("edit_document 20m -> 25m", not result.isError, result_text(result))

        result = await client.call_tool("read_doc_contents", {"doc_id": "report.pdf"})
        text = result_text(result)
        check("read after edit shows 25m", "25m" in text, text)

        # 4. Bad input returns a clear error
        result = await client.call_tool("read_doc_contents", {"doc_id": "missing.txt"})
        check("read unknown doc gives an error", result.isError, result_text(result))

        result = await client.call_tool(
            "edit_document",
            {"doc_id": "report.pdf", "old_str": "xyz", "new_str": "abc"},
        )
        check("edit missing text gives an error", result.isError, result_text(result))

        print(f"\n{'All checks passed' if failures == 0 else f'{failures} check(s) failed'}")
        if failures:
            sys.exit(1)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
