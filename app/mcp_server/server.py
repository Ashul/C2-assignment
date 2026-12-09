"""MCP server (official Python SDK). HTTP transport is wrapped by the 401 middleware."""
import argparse
import os

from mcp.server.fastmcp import Context, FastMCP

from app.auth.middleware import HEADER, ApiKeyMiddleware
from app.auth.resolver import AuthError
from app.config import get_settings
from app.mcp_server import tools


def build_mcp(host: str = "0.0.0.0", port: int | None = None) -> FastMCP:
    mcp = FastMCP("secure-knowledge-assistant", host=host, port=port or get_settings().mcp_port,
                  stateless_http=True, json_response=True)

    def key_of(ctx: Context) -> str | None:
        req = ctx.request_context.request
        if req is not None:
            return req.headers.get(HEADER)
        return os.environ.get("SKA_API_KEY")  # stdio transport

    def guarded(fn, ctx, *a):
        try:
            return fn(key_of(ctx), *a)
        except AuthError:
            raise PermissionError("401 Unauthorized") from None

    @mcp.tool()
    def search_knowledge(query: str, ctx: Context, k: int = 5) -> dict:
        """Search the knowledge base visible to the caller's team. Returns passages with citations."""
        return guarded(tools.search_knowledge, ctx, query, k)

    @mcp.tool()
    def get_document_section(doc_id: str, section: str, ctx: Context) -> dict:
        """Fetch one section of a document by doc_id and section slug, number or heading."""
        return guarded(tools.get_document_section, ctx, doc_id, section)

    @mcp.tool()
    def list_sources(ctx: Context) -> dict:
        """List the documents the caller's team may read."""
        return guarded(tools.list_sources, ctx)

    return mcp


def build_http_app(port: int | None = None):
    return ApiKeyMiddleware(build_mcp(port=port).streamable_http_app())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--transport", choices=["stdio", "http"], default="http")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--host", default="0.0.0.0")
    a = ap.parse_args()
    from app.auth.keystore import seed_keystore
    from app.ingest.indexer import ensure_index
    seed_keystore()
    ensure_index()
    if a.transport == "stdio":
        build_mcp().run(transport="stdio")
    else:
        import uvicorn
        uvicorn.run(build_http_app(a.port), host=a.host, port=a.port or get_settings().mcp_port)


if __name__ == "__main__":
    main()
