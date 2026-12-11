"""Spike S5 client: lists the tools with their annotations, calls both, checks auth and the REST route."""

import asyncio
import json
import sys
import urllib.error
import urllib.request

from mcp import ClientSession
import httpx2
from mcp.client.streamable_http import streamable_http_client

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
TOKEN = "spike-token"


def http_get(path, token):
    request = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


async def main():
    results = {}
    http_client = httpx2.AsyncClient(headers={"Authorization": f"Bearer {TOKEN}"})
    async with streamable_http_client(BASE + "/mcp/", http_client=http_client) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            results["tools"] = [tool.model_dump(by_alias=True, exclude_none=True, mode="json") for tool in tools.tools]
            search = await session.call_tool("search_knowledge", {"query": "remote work allowance", "themes": ["Human Resources"]})
            results["search_knowledge"] = search.model_dump(by_alias=True, exclude_none=True, mode="json")
            write = await session.call_tool("write_file", {"filename": "a.txt", "content": "hello"})
            results["write_file"] = write.model_dump(by_alias=True, exclude_none=True, mode="json")
    results["admin_with_token"] = http_get("/admin/api/ping", TOKEN)
    results["admin_without_token"] = http_get("/admin/api/ping", None)
    results["mcp_without_token"] = http_get("/mcp/", None)[0]
    print(json.dumps(results, indent=2))


asyncio.run(main())
