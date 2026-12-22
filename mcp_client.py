"""Small synchronous bridge for Streamlit and LangGraph to an MCP stdio server."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from services import ServiceError, setting

SERVER = Path(__file__).with_name("mcp_server.py").resolve()


async def _exchange(name, arguments, root):
    names = {"google_search": ("GEMINI_API_KEY", "GEMINI_MODEL"),
             "tavily_search": ("TAVILY_API_KEY",)}
    env = {key: setting(key) for key in names.get(name, ()) if setting(key)}
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER), str(root)], env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            if not name:
                return {tool.name: tool.description for tool in tools}
            if name not in {tool.name for tool in tools}:
                return {"error": "Unknown MCP tool."}
            result = await session.call_tool(name, arguments)
            if result.isError:
                return {"error": "The MCP tool could not complete this request."}
            return result.structuredContent or json.loads(result.content[0].text)


def call(name=None, *, root=SERVER.parent, **arguments):
    try:
        data = asyncio.run(asyncio.wait_for(_exchange(name, arguments, root), timeout=100))
    except Exception as exc:
        raise ServiceError(f"MCP connection failed ({type(exc).__name__}). Check the local server.") from exc
    if "error" in data:
        raise ServiceError(data["error"])
    return data
