"""Talks to Claude through the Claude Code CLI instead of the Anthropic API.

No ANTHROPIC_API_KEY is needed: the `claude` command uses your Claude Code
login. One `claude` process runs for the whole chat (stream-json in and out),
so it keeps the conversation history and one connection to the MCP server(s).

Claude Code runs the MCP tools itself, so every response comes back with
stop_reason "end_turn" and the tool loop in core/chat.py never has to run.
"""

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Optional

SYSTEM_PROMPT = (
    "You are a helpful assistant inside a small command-line chat app. "
    "Use the MCP tools you have when they help. Answer clearly and concisely."
)


@dataclass
class TextBlock:
    text: str
    type: str = "text"


@dataclass
class Message:
    """The parts of an Anthropic Message that the chat app reads."""

    content: list[TextBlock] = field(default_factory=list)
    stop_reason: str = "end_turn"


def _to_text(content: Any) -> str:
    """Turns message content (str, blocks or dicts) into plain text."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict):
            if block.get("type") == "text":
                parts.append(block.get("text", ""))
        elif getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts)


class Claude:
    def __init__(
        self,
        model: str = "",
        mcp_servers: Optional[dict] = None,
        cwd: Optional[str] = None,
    ):
        self.model = model
        self.mcp_servers = mcp_servers or {}
        self.cwd = cwd
        self._proc: Optional[subprocess.Popen] = None
        self._sent = 0  # how many chat messages Claude has already seen

    # ---- message helpers (same interface as the original class) ----

    def add_user_message(self, messages: list, message):
        content = message.content if isinstance(message, Message) else message
        messages.append({"role": "user", "content": content})

    def add_assistant_message(self, messages: list, message):
        content = message.content if isinstance(message, Message) else message
        messages.append({"role": "assistant", "content": content})

    def text_from_message(self, message: Message) -> str:
        return "\n".join(b.text for b in message.content if b.type == "text")

    # ---- the claude process ----

    def _start(self):
        exe = shutil.which("claude")
        if not exe:
            raise RuntimeError(
                "The 'claude' command was not found. Install Claude Code and "
                "log in with `claude` first."
            )

        cmd = [
            exe,
            "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",  # required by stream-json output
            "--system-prompt", SYSTEM_PROMPT,
            "--tools", "",  # no built-in tools (Bash, Edit, ...): MCP only
            "--permission-mode", "dontAsk",
            "--no-session-persistence",
        ]
        if self.model:
            cmd += ["--model", self.model]
        if self.mcp_servers:
            cmd += [
                "--mcp-config", json.dumps({"mcpServers": self.mcp_servers}),
                "--strict-mcp-config",  # ignore the user's other MCP servers
                # allow every tool of our servers, e.g. "mcp__documents"
                "--allowedTools", *[f"mcp__{name}" for name in self.mcp_servers],
            ]

        self._proc = subprocess.Popen(
            cmd,
            cwd=self.cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

    def close(self):
        if self._proc and self._proc.poll() is None:
            self._proc.stdin.close()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def _new_messages_as_text(self, messages: list) -> str:
        """Builds one prompt from the messages Claude has not seen yet."""
        new = messages[self._sent:]
        if len(new) == 1 and new[0]["role"] == "user":
            return _to_text(new[0]["content"])
        # Several messages (e.g. from an MCP prompt): label each one.
        return "\n\n".join(
            f"[{m['role']}]\n{_to_text(m['content'])}" for m in new
        )

    def chat(
        self,
        messages,
        system=None,
        temperature=1.0,
        stop_sequences=[],
        tools=None,
        thinking=False,
        thinking_budget=1024,
    ) -> Message:
        # system, temperature, stop_sequences, thinking and tools are kept for
        # the same call signature; Claude Code gets the tools from the MCP
        # servers directly, and the CLI does not take the other settings.
        if self._proc is None or self._proc.poll() is not None:
            self._start()
            self._sent = 0

        prompt = self._new_messages_as_text(messages)
        self._proc.stdin.write(
            json.dumps(
                {
                    "type": "user",
                    "message": {"role": "user", "content": prompt},
                }
            )
            + "\n"
        )
        self._proc.stdin.flush()

        # Read events until this turn's "result" event.
        for line in self._proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            if event.get("type") == "assistant":
                for block in event["message"].get("content", []):
                    if block.get("type") == "tool_use":
                        name = block["name"].split("__")[-1]
                        print(f"[tool] {name} {json.dumps(block['input'])}")

            if event.get("type") == "result":
                # +1 for the assistant reply the caller appends next
                self._sent = len(messages) + 1
                text = event.get("result", "")
                if event.get("is_error"):
                    raise RuntimeError(f"Claude Code error: {text}")
                return Message(content=[TextBlock(text=text)])

        code = self._proc.wait()
        self._proc = None
        raise RuntimeError(
            f"The claude process stopped (exit code {code}). "
            "Run `claude` once in a terminal to check you are logged in."
        )
