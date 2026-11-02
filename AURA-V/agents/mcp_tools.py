"""Agents reach tools only through MCP. Uses the HTTP server if it is running, else an in-process MCP connection."""
import asyncio
import json

from mcp import Client

from core import config

URL = f"http://{config.MCP_HOST}:{config.MCP_PORT}/mcp"


def _decode(result):
    if getattr(result, "structured_content", None):
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    text = "\n".join(getattr(c, "text", "") for c in (result.content or []))
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


async def _call_many(target, calls):
    out = {}
    async with Client(target) as client:
        for key, name, args in calls:
            try:
                res = await client.call_tool(name, args)
                out[key] = {"error": _decode(res)} if getattr(res, "is_error", False) else _decode(res)
            except Exception as e:
                out[key] = {"error": str(e)}
    return out


def call_tools(calls):
    """calls: list of (key, tool_name, args). Returns {key: result}. One MCP session for the whole batch."""
    try:
        return asyncio.run(_call_many(URL, calls)), "mcp-http"
    except Exception:
        from mcp_server.server import mcp as server  # same tools, MCP protocol in-process
        return asyncio.run(_call_many(server, calls)), "mcp-inprocess"


def call_tool(name, **args):
    return call_tools([(name, name, args)])[0][name]
