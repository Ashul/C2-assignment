"""FastAPI app: POST /ask (API key required) and GET /healthz."""
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import audit
from app.auth.keystore import seed_keystore
from app.auth.middleware import require_principal
from app.auth.resolver import Principal
from app import dashboard_data
from app.llm import LLMUnavailable
from app.mcp_server import tools


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_keystore()
    from app.ingest.indexer import ensure_index
    ensure_index()  # builds the index on first run
    yield


app = FastAPI(title="Secure Knowledge Assistant", lifespan=lifespan)
STATIC_DIR = Path(__file__).resolve().parent.parent / "static" / "dashboard"
DASH_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; "
                               "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


@app.middleware("http")
async def dashboard_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/dashboard"):
        response.headers.update(DASH_HEADERS)
    return response


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Citation(BaseModel):
    doc_id: str
    title: str
    version: str
    section: str
    subsection: str
    label: str


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool


def get_runner():
    from app.agent.graph import run_agent
    return run_agent


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, principal: Principal = Depends(require_principal), runner=Depends(get_runner)):
    # Only the question text is read from the body. Team comes from the key.
    rid = uuid.uuid4().hex[:12]
    try:
        res = runner(body.question, principal)
    except LLMUnavailable:
        audit.log_event(principal.team, principal.key_id, "ask", body.question, "error", rid)
        return JSONResponse(status_code=503, content={"detail": "LLM backend unavailable"})
    audit.log_event(principal.team, principal.key_id, "ask", body.question,
                    "refused" if res["refused"] else "ok", rid)
    return AskResponse(answer=res["answer"], citations=res["citations"], refused=res["refused"])


class SourceRow(BaseModel):
    doc_id: str
    title: str
    version: str
    date: str
    team: str
    status: str


class SourcesResponse(BaseModel):
    team: str
    count: int
    sources: list[SourceRow]


class AuditEvent(BaseModel):
    ts: str
    team: str
    tool: str
    outcome: str
    query_sha256: str
    query_len: int
    request_id: str


class AuditResponse(BaseModel):
    team: str
    scope: str
    events: list[AuditEvent]


@app.get("/sources", response_model=SourcesResponse)
def sources(principal: Principal = Depends(require_principal)):
    """Documents visible to the caller's team (same logic as the MCP list_sources tool)."""
    docs = tools.visible_sources(principal.team)
    audit.log_event(principal.team, principal.key_id, "list_sources", "", "ok")
    return {"team": principal.team, "count": len(docs), "sources": docs}


@app.get("/audit/recent", response_model=AuditResponse)
def audit_recent(limit: int = Query(25, ge=1, le=100), principal: Principal = Depends(require_principal)):
    """Newest audit events of the caller's own team. Hash and length only, never raw text."""
    return {"team": principal.team, "scope": "own-team",
            "events": dashboard_data.recent_audit(principal.team, limit)}


@app.get("/eval/latest")
def eval_latest(principal: Principal = Depends(require_principal)):
    """Aggregate evaluation results only. No questions, answers or citation text."""
    return dashboard_data.latest_eval()


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/dashboard")


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


app.mount("/dashboard/assets", StaticFiles(directory=STATIC_DIR), name="dashboard-assets")
