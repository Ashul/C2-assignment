"""FastAPI app: POST /ask (API key required) and GET /healthz."""
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import audit
from app.auth.keystore import seed_keystore
from app.auth.middleware import require_principal
from app.auth.resolver import Principal
from app.llm import LLMUnavailable


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_keystore()
    from app.ingest.indexer import ensure_index
    ensure_index()  # builds the index on first run
    yield


app = FastAPI(title="Secure Knowledge Assistant", lifespan=lifespan)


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
