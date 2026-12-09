"""Live check against a running MCP server with the official MCP client.

usage: python -m eval.mcp_client_check [http://localhost:8001/mcp]
"""
import asyncio
import json
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/mcp"


async def with_key(key: str):
    async with streamablehttp_client(URL, headers={"X-API-Key": key}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = [t.name for t in (await s.list_tools()).tools]
            src = json.loads((await s.call_tool("list_sources", {})).content[0].text)["sources"]
            nf1 = (await s.call_tool("get_document_section", {"doc_id": "hr-salary-bands", "section": "band-structure"})).content[0].text
            nf2 = (await s.call_tool("get_document_section", {"doc_id": "made-up-doc", "section": "x"})).content[0].text
            print(f"{key}: tools={sorted(tools)} list_sources={len(src)} "
                  f"titles={[d['title'] for d in src]}")
            if key != "hr_key":
                print(f"  restricted vs made-up identical: {nf1 == nf2} -> {nf1!r}")


async def main():
    for k in ("general_key", "finance_key", "hr_key"):
        await with_key(k)


if __name__ == "__main__":
    asyncio.run(main())
