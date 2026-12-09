import json
from datetime import date
from typing import List
from mcp.shared.exceptions import McpError
from mcp.types import Prompt, PromptMessage

from core.chat import Chat
from core.claude import Claude
from mcp_client import MCPClient

# @ mentions for the worklog server (used only when it is connected).
WORKLOG_MENTIONS = {"today": "worklog://today", "templates": "worklog://templates"}
WORKLOG_PREFIXES = {
    "date:": "worklog://date/",
    "ticket:": "worklog://ticket/",
    "templates:": "worklog://templates/",
}


class CliChat(Chat):
    def __init__(
        self,
        doc_client: MCPClient,
        clients: dict[str, MCPClient],
        claude_service: Claude,
    ):
        super().__init__(clients=clients, claude_service=claude_service)

        self.doc_client: MCPClient = doc_client
        self.worklog_client: MCPClient | None = clients.get("worklog")
        self.prompt_clients: dict[str, MCPClient] = {}
        self.prompt_args: dict[str, list[str]] = {}

    async def run(self, query: str) -> str:
        try:
            return await super().run(query)
        except (McpError, ValueError) as e:
            return f"Error: {e}"

    async def list_prompts(self) -> list[Prompt]:
        # Prompts from every server; remember which server owns each one.
        prompts = []
        for client in self.clients.values():
            for prompt in await client.list_prompts():
                self.prompt_clients[prompt.name] = client
                self.prompt_args[prompt.name] = [a.name for a in prompt.arguments or []]
                prompts.append(prompt)
        return prompts

    async def list_docs_ids(self) -> list[str]:
        # Everything @ can mention: doc ids, plus worklog mentions.
        ids = await self.doc_client.read_resource("docs://documents")
        if self.worklog_client:
            names = await self.worklog_client.read_resource("worklog://templates")
            ids += [*WORKLOG_MENTIONS, *WORKLOG_PREFIXES]
            ids += [f"templates:{name}" for name in names]
        return ids

    async def get_doc_content(self, doc_id: str) -> str:
        return await self.doc_client.read_resource(f"docs://documents/{doc_id}")

    def _worklog_uri(self, mention: str) -> str | None:
        if not self.worklog_client:
            return None
        if mention in WORKLOG_MENTIONS:
            return WORKLOG_MENTIONS[mention]
        for prefix, base in WORKLOG_PREFIXES.items():
            if mention.startswith(prefix) and len(mention) > len(prefix):
                return base + mention[len(prefix):]
        return None

    async def _extract_resources(self, query: str) -> str:
        mentions = dict.fromkeys(
            w[1:].rstrip("?!,;") for w in query.split() if w.startswith("@")
        )
        doc_ids = await self.doc_client.read_resource("docs://documents")

        context = ""
        for mention in mentions:
            if mention in doc_ids:
                content = await self.get_doc_content(mention)
                context += f'\n<document id="{mention}">\n{content}\n</document>\n'
            elif uri := self._worklog_uri(mention):
                content = await self.worklog_client.read_resource(uri)
                if not isinstance(content, str):
                    content = json.dumps(content, indent=1)
                context += f'\n<resource uri="{uri}">\n{content}\n</resource>\n'
        return context

    async def _process_command(self, query: str) -> bool:
        if not query.startswith("/"):
            return False

        words = query.split()
        command = words[0][1:]
        client = self.prompt_clients.get(command)
        if client is None:
            raise ValueError(f"unknown command /{command}")

        # Words after the command fill the prompt's arguments in order.
        args = dict(zip(self.prompt_args[command], words[1:]))
        messages = await client.get_prompt(command, args)

        self.messages += convert_prompt_messages_to_message_params(messages)
        return True

    async def _process_query(self, query: str):
        if await self._process_command(query):
            return

        added_resources = await self._extract_resources(query)

        prompt = f"""
        Today is {date.today().isoformat()}.

        The user has a question:
        <query>
        {query}
        </query>

        The following context may be useful in answering their question:
        <context>
        {added_resources}
        </context>

        Note the user's query might contain mentions like "@report.docx" or "@today". The "@" is only
        a way of mentioning a document or worklog data. The actual name of the document would be "report.docx".
        If the mentioned content is included in this prompt, you don't need to use an additional tool to read it.
        Answer the user's question directly and concisely. Start with the exact information they need.
        Don't refer to or mention the provided context in any way - just use it to inform your answer.
        """

        self.messages.append({"role": "user", "content": prompt})


def convert_prompt_message_to_message_param(
    prompt_message: "PromptMessage",
) -> dict:
    role = "user" if prompt_message.role == "user" else "assistant"

    content = prompt_message.content

    # Check if content is a dict-like object with a "type" field
    if isinstance(content, dict) or hasattr(content, "__dict__"):
        content_type = (
            content.get("type", None)
            if isinstance(content, dict)
            else getattr(content, "type", None)
        )
        if content_type == "text":
            content_text = (
                content.get("text", "")
                if isinstance(content, dict)
                else getattr(content, "text", "")
            )
            return {"role": role, "content": content_text}

    if isinstance(content, list):
        text_blocks = []
        for item in content:
            # Check if item is a dict-like object with a "type" field
            if isinstance(item, dict) or hasattr(item, "__dict__"):
                item_type = (
                    item.get("type", None)
                    if isinstance(item, dict)
                    else getattr(item, "type", None)
                )
                if item_type == "text":
                    item_text = (
                        item.get("text", "")
                        if isinstance(item, dict)
                        else getattr(item, "text", "")
                    )
                    text_blocks.append({"type": "text", "text": item_text})

        if text_blocks:
            return {"role": role, "content": text_blocks}

    return {"role": role, "content": ""}


def convert_prompt_messages_to_message_params(
    prompt_messages: List[PromptMessage],
) -> List[dict]:
    return [
        convert_prompt_message_to_message_param(msg) for msg in prompt_messages
    ]
