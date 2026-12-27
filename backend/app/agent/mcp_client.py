"""Official MCP Streamable HTTP client used by the Genie agent.

Genie discovers tools dynamically from /mcp and invokes every action through the
real MCP protocol with the authenticated user's Bearer token.
"""

from contextlib import asynccontextmanager
import json
import os
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.config import settings


def resolve_mcp_url() -> str:
    """Resolve the loopback or configured MCP endpoint URL."""
    if settings.mcp_server_url.strip():
        return settings.mcp_server_url.strip().rstrip("/")
    port = os.environ.get("PORT", "").strip()
    if port and settings.environment.lower() == "production":
        return f"http://127.0.0.1:{port}/mcp"
    return settings.effective_mcp_url


@asynccontextmanager
async def open_mcp_session(bearer_token: str, mcp_url: str | None = None):
    """Open an authenticated Streamable HTTP MCP ClientSession."""
    url = (mcp_url or resolve_mcp_url()).rstrip("/")
    headers = {"Authorization": f"Bearer {bearer_token}"}
    async with streamablehttp_client(url, headers=headers, timeout=30.0, sse_read_timeout=60.0) as (
        read_stream,
        write_stream,
        _get_session_id,
    ):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            yield session


def mcp_tools_to_openai_schema(tools: list[Any]) -> list[dict]:
    """Convert MCP Tool definitions into OpenAI/Groq function-calling tool schemas."""
    openai_tools = []
    for tool in tools:
        schema = tool.inputSchema if hasattr(tool, "inputSchema") else {"type": "object", "properties": {}}
        if not isinstance(schema, dict):
            schema = {"type": "object", "properties": {}}
        openai_tools.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": schema,
                },
            }
        )
    return openai_tools


def parse_mcp_tool_result(result: Any) -> dict:
    """Extract structured JSON or text content from an MCP CallToolResult."""
    is_error = bool(getattr(result, "isError", False))

    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        # FastMCP sometimes wraps dict results under "result" depending on annotations.
        payload = structured["result"] if list(structured.keys()) == ["result"] and isinstance(structured["result"], dict) else structured
        return {"is_error": is_error, "data": payload}

    texts: list[str] = []
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text is not None:
            texts.append(text)
    raw = "\n".join(texts).strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return {"is_error": is_error, "data": parsed}
            return {"is_error": is_error, "data": {"result": parsed}}
        except json.JSONDecodeError:
            return {"is_error": is_error, "data": {"message": raw}}
    return {"is_error": is_error, "data": {}}
