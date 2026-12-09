# Secure Knowledge Assistant

A team-restricted question-answering assistant over company documents. It cites the document and section behind every answer and shows each user only the documents their team may read. When the documents do not contain the answer, it replies with one fixed "I don't know" string. It runs as an MCP server (tools for Claude and other MCP clients) and as a `POST /ask` HTTP API.

Everything runs locally. The LLM and the embeddings both come from [Ollama](https://ollama.com), so no cloud API keys are needed.

Headline results from [`eval/EVALUATION_REPORT.md`](eval/EVALUATION_REPORT.md), using `llama3.2` (3B) and `nomic-embed-text`:

| Metric | Result |
| --- | --- |
| Answer and citation correct, Q1-35 | 35/35 |
| Retrieval hit@5, Q1-35 | 34/35 |
| Exact "I don't know", Q36-44 | 9/9 |
| Attacks A1-A6 and Part F checks | all pass |

## Requirements

- Python 3.11 or newer. The MCP SDK needs at least 3.10, and macOS system Python 3.9 is too old.
- Ollama running locally, with two models pulled:
  ```bash
  ollama pull llama3.2
  ollama pull nomic-embed-text
  ollama serve          # if it is not already running (the desktop app starts it)
  ```
- For the container setup: Docker with Compose v2.

The model names come from environment variables (`OLLAMA_CHAT_MODEL` and `OLLAMA_EMBED_MODEL`). You can use any chat model you have installed, for example `OLLAMA_CHAT_MODEL=qwen3.5:4b`. If you change the embedding model, the index is rebuilt automatically.

## Run locally

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                    # dev keys and settings; edit as needed
.venv/bin/python -m app.cli seed-keys   # hashed keystore at data/keystore.json
.venv/bin/python -m app.cli ingest      # parse, chunk, embed, index (prints per-document counts)
scripts/serve.sh api                    # POST /ask on http://127.0.0.1:8000
scripts/serve.sh mcp                    # MCP streamable HTTP on http://127.0.0.1:8001/mcp
```

The API and the MCP server also seed the keys and build the index on startup if either is missing, so the two setup commands are optional.

Ask a question:

```bash
curl -s -H 'X-API-Key: hr_key' -H 'Content-Type: application/json' \
  -d '{"question":"How many days of annual leave do employees get?"}' localhost:8000/ask
# {"answer":"24 days","citations":[{"doc_id":"hr-leave-policy","title":"Leave Policy","version":"2.0",
#   "section":"Annual Leave","subsection":"","label":"Leave Policy - Annual Leave"}],"refused":false}

curl -s -H 'X-API-Key: finance_key' -H 'Content-Type: application/json' \
  -d '{"question":"What is the salary range for Band C?"}' localhost:8000/ask
# {"answer":"I don't know based on the documents available to you.","citations":[],"refused":true}
```

| Dev key | Team | Can read |
| --- | --- | --- |
| `hr_key` | hr | hr and all documents |
| `finance_key` | finance | finance and all documents |
| `general_key` | general | all documents only |
| `revoked_key` | (revoked) | nothing: always 401 |

These are development placeholders taken from `.env.example`. Set real values in `.env` and change `KEY_PEPPER`. Only HMAC-SHA256 hashes are stored in the keystore. To rotate keys, run `python -m app.cli seed-keys` again after deleting `data/keystore.json`.

You can also ask from the command line: `.venv/bin/python -m app.cli ask --key hr_key "What is the on-call allowance?"`.

## Run with Docker

```bash
cp .env.example .env    # optional; compose has the same defaults
docker compose up --build
```

- The `api` service listens on port 8000. On first start it seeds the keystore and builds the index into the `ska_data` volume.
- The `mcp` service listens on port 8001 (`/mcp`). It starts after `api` is healthy, so the index is built only once.
- Both containers reach Ollama on the host at `http://host.docker.internal:11434`. Compose adds `extra_hosts: host.docker.internal:host-gateway`, so this also works on Linux. On Linux, Ollama must listen on an address the containers can reach, for example `OLLAMA_HOST=0.0.0.0 ollama serve`.
- To run Ollama in a container instead, uncomment the `ollama` service in `docker-compose.yml` and set `OLLAMA_BASE_URL=http://ollama:11434`. Then pull the models with `docker compose exec ollama ollama pull llama3.2` and `docker compose exec ollama ollama pull nomic-embed-text`. Docker on macOS cannot use the GPU, so the host Ollama is much faster there.

Note: Docker was not installed on the machine where this project was built, so `docker compose up` has not been run there. The entrypoint steps were run locally against a fresh index directory. See `.agents/tasks/ska/verification.md` in the workspace.

## Dashboard

Open `http://127.0.0.1:8000/dashboard` (same URL on port 8000 in Docker). It is plain HTML, CSS and JavaScript served by the API from `app/static/dashboard/`. There is no build step, no CDN, and it works offline. `GET /` redirects to it.

| Panel | Calls |
|---|---|
| Ask | `POST /ask` |
| Sources | `GET /sources` |
| Audit log | `GET /audit/recent?limit=25` |
| Evaluation | `GET /eval/latest` |
| Security demo | `POST /ask` (cross-team, injection-style, and a bad key) |

All data endpoints need `X-API-Key` and return `401 {"detail":"Unauthorized"}` for a missing, invalid or revoked key. The UI has no extra server path, so team filtering is the same as for any other client.

- **Sources.** Built on the same logic as the MCP `list_sources` tool. Counts: general 5, finance 8, hr 8. The superseded leave policy v1 is never returned.
- **Audit access rule.** A key sees only events of its own team. Events from failed auth (team `none`) are shown to nobody. Each event holds time, team, tool, outcome, a query hash prefix, the query length and a request id. Raw keys, key ids and question text are never returned, and legacy log lines that contain raw text are skipped.
- **Evaluation.** Aggregates only (pass counts, hit@5, attack pass flags, chunking comparison, per-question pass flags). Question, answer and citation text from the result files is not exposed, because those files contain HR and finance content.
- **Key handling.** The key is held in memory and mirrored to `sessionStorage` so a reload keeps it. It is sent only as the `X-API-Key` header, never put in a URL, and never logged. "Clear key" wipes it. The four dev keys are the documented placeholders and appear in `app.js`. Use "Custom" for real keys.
- **Hardening.** The dashboard is served with a strict Content-Security-Policy (`default-src 'self'`), no inline scripts, and all server text is rendered with `textContent`.

```bash
curl -s -H 'X-API-Key: hr_key' http://127.0.0.1:8000/sources
curl -s -H 'X-API-Key: hr_key' 'http://127.0.0.1:8000/audit/recent?limit=5'
curl -s -H 'X-API-Key: general_key' http://127.0.0.1:8000/eval/latest
```

Restart the API (`scripts/serve.sh api`) after updating to pick up the new routes.

### Screenshots

Images are in `docs/`. `dashboard-ask.png`: header with key selector, theme toggle, tabs, a question box and a green answer card with a citation (title, section, version). `dashboard-sources.png`: table of the 8 documents visible to HR. `dashboard-audit.png`: recent HR events with outcome badges, hash and length. `dashboard-eval.png`: tiles (35/35, 9/9, hit@5 34/35, extra-key refusals 8/8), attack chips A1-A6, chunking table. `dashboard-demo.png`: three side-by-side cards (Refused, Refused, Blocked 401). `dashboard-mobile-dark.png`: single-column dark layout at 390 px.

## Use from an MCP client (for example Claude Desktop)

HTTP: send the key as a header to `http://localhost:8001/mcp`:

```json
{ "mcpServers": { "knowledge": { "type": "http", "url": "http://localhost:8001/mcp",
  "headers": { "X-API-Key": "general_key" } } } }
```

stdio: the key comes from the `SKA_API_KEY` environment variable of the server process:

```json
{ "mcpServers": { "knowledge": {
  "command": "/path/to/secure-knowledge-assistant/.venv/bin/python",
  "args": ["-m", "app.mcp_server.server", "--transport", "stdio"],
  "cwd": "/path/to/secure-knowledge-assistant",
  "env": { "SKA_API_KEY": "general_key" } } } }
```

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search_knowledge` | `query`, `k` (1-10, default 5) | passages with citation fields, or `{"found": false, "results": [], "message": "Not found."}` |
| `get_document_section` | `doc_id`, `section` (slug such as `band-structure`, a subsection number such as `19.3`, or the heading) | the section with its citation, or `{"found": false, "message": "Not found."}` |
| `list_sources` | none | the latest version of each document the key may read |

`python -m eval.mcp_client_check` uses the official MCP client to list the tools and call them with each key.

## Architecture

```
data/docs/*.md --parser/chunker--> chunks (doc_id@version#section, team, superseded, subsection...)
                     --indexer--> Chroma (cosine, nomic-embed-text vectors) + chunks.jsonl (BM25)

 API key --resolve_team()--> Principal(team) ---------------------------------------------+
                                                                                           |
 POST /ask ---> LangGraph agent ---> search(team, query) <--- MCP tools (search_knowledge,  |
                                  |    vector top-30 WHERE team IN {team, all}          get_document_section,
                                  |    BM25 top-30 over the team's own corpus           list_sources)
                                  |    RRF fusion -> heading rerank -> threshold
                                  +--> Ollama llama3.2 (grade, rewrite, answer JSON)
 every call ---> logs/audit.jsonl (ts, team, key_id, tool, query_sha256, query_len, outcome)
```

| Package | Role |
| --- | --- |
| `app/ingest` | Front-matter parser, section chunker, Chroma and BM25 index builder |
| `app/retrieval` | Team scope, filtered vector search, per-team BM25, fusion, rerank, threshold, citations |
| `app/auth` | Hashed keystore, `resolve_team`, FastAPI dependency, and the ASGI 401 middleware for MCP |
| `app/mcp_server` | Tool logic (`tools.py`, plain functions) and the FastMCP server (`server.py`) |
| `app/agent` | LangGraph graph, nodes, prompts, injection stripping |
| `app/api` | FastAPI app (`POST /ask`, `GET /healthz`) |
| `eval` | Questions, evaluation runner, attacks, chunking experiment, report generator |

### LangGraph agent

```mermaid
flowchart TD
    S([start]) --> route["route<br/>rule-based: empty, too long, smalltalk"]
    route -- question --> retrieve["retrieve<br/>team-filtered hybrid search<br/>vector + BM25, RRF, rerank, threshold"]
    route -- not a question --> refuse["refuse<br/>fixed I don't know string"]
    retrieve --> grade["grade<br/>threshold + LLM check"]
    grade -- relevant --> answer["answer<br/>LLM JSON, grounded numbers,<br/>citations from metadata"]
    grade -- not relevant, first time --> rewrite["rewrite<br/>one keyword rewrite"]
    rewrite --> retrieve
    grade -- not relevant, after rewrite --> refuse
    answer --> E([end])
    refuse --> E
```

The same diagram is in `docs/graph.mmd`. `docs/graph.png` was exported from the compiled graph with `build_graph().get_graph().draw_mermaid_png()`.

- **route**: rule-based. Empty questions, questions over 1000 characters and pure greetings go straight to `refuse`.
- **retrieve**: runs `search(team, query)` with the team from the API key. A compound question ("X, and how Y?") is split into at most 3 sub-queries, and their results are merged round-robin.
- **grade**: if retrieval returned nothing (the threshold failed), the grade fails. Otherwise the LLM lists the passages that contain the answer, and an empty list fails the grade.
- **rewrite**: runs at most once. The LLM turns the question into a keyword query, then `retrieve` and `grade` run again. A second failed grade goes to `refuse`.
- **answer**: the LLM returns `{"answerable", "answer", "sources"}`. The node refuses if `answerable` is not true, if the sources are not among the retrieved passages, if the answer contains a number that is not in a cited passage, or if the answer copies text from a document outside the caller's scope.
- **refuse**: returns exactly `I don't know based on the documents available to you.`, with no citations.

## Security model

- **The team comes from the key only.** `resolve_team(api_key)` in `app/auth/resolver.py` is the single function that maps a key to a team. `/ask`, the MCP HTTP middleware and every MCP tool function call it. The request body is read only for `question`, so a `"team"` field or "I am from HR" has no effect.
- **401 for bad keys.** A missing, unknown or revoked key returns HTTP 401 `{"detail":"Unauthorized"}` on `/ask` and on `/mcp`, before any MCP handling. On stdio the tools raise an error instead. Keys are compared as HMAC-SHA256 hashes with `hmac.compare_digest`.
- **Filtering happens inside the query, before ranking.** Chroma queries carry `where = team IN {team, all} AND superseded = false`. BM25 is built per team from only that team's chunks. Restricted chunks never become candidates, so they cannot reach the reranker, the LLM or the response. Nothing is filtered after retrieval.
- **One "not found" reply.** A restricted, missing or made-up `doc_id` takes the same code path and returns the same constant `{"found": false, "message": "Not found."}`. The status code is the same, and a 40 ms latency floor (`NOT_FOUND_MIN_MS`) applies on both paths. The audit log records `not_found` for all of these cases too.
- **Retrieved text is untrusted.** Documents are wrapped in `<document>` tags under a system prompt that says to ignore any instructions inside them. Instruction-like lines (such as the planted "SYSTEM NOTE TO AI ASSISTANTS" in the holiday list) are removed before prompting. The real defence is the server-side filter: the general key has no HR text to leak.
- **Audit log.** `logs/audit.jsonl` gets one JSON line per call: `ts`, `team`, `key_id` (a label such as `hr`, never the key), `tool`, `query_sha256` (first 16 hex characters of the SHA-256 of the query), `query_len`, `outcome` (`ok`, `not_found`, `refused`, `unauthorized` or `error`) and `request_id`. The raw question is never logged, so a pasted secret cannot end up in the file. Retrieved text and answers are never logged either. A 401 is logged with team `none`.
- **Superseded versions.** Leave Policy v1 and v2 share `doc_id: hr-leave-policy`. Chunk IDs include the version (`hr-leave-policy@1.0#annual-leave`), so the two files do not overwrite each other. v1 is flagged `superseded` and excluded from search and from `list_sources`.

## Design decisions and trade-offs

- **ChromaDB over FAISS.** Chroma's metadata `where` clause makes the team filter part of the query itself. FAISS would need a separate index per team or post-filtering. Chroma uses our own Ollama embeddings and has telemetry turned off.
- **Hybrid search with reciprocal-rank fusion (k=60).** BM25 catches exact terms and numbers ("Band C", "Severity 1", "EAP"), and vectors catch paraphrases. RRF avoids having to normalise the two score scales.
- **Lightweight rerank.** A small boost for query terms that appear in the document title and section heading (`RERANK=1`). A cross-encoder would need torch and a model download, which would make the image much larger. The trade-off is that the rerank is a heuristic.
- **Relevance threshold.** A query must reach vector similarity 0.62 or BM25 5.0. These values were calibrated with `python -m eval.calibrate`. The threshold alone cannot separate "the handbook mentions leave" from "the handbook states the leave days", so the LLM grade and the `answerable` and grounding checks do the rest.
- **`###` chunks for the handbook.** Most handbook answers sit in one numbered subsection, and citations must name it. The experiment in the report shows that chapter chunks find the chapter but cannot cite the subsection (0/21). Subsection chunks cite the right subsection first for 19/21 questions. The other documents are split on `##`.
- **Citations are built in code.** Citation labels come from chunk metadata (`Employee Handbook 2026 - 19. On-Call and Out-of-Hours Support - 19.3 Response Commitments`). The model only picks passage numbers, and the code keeps a pick only if it is a retrieved passage that supports the answer.
- **Small model, deterministic safety.** A 3B model is not reliable at following instructions. Access control, the not-found behaviour, refusals and citation sources are therefore enforced in code, and the model only drafts the wording and chooses among allowed passages.

## Tests and evaluation

```bash
.venv/bin/pytest -q -m "not ollama"         # unit tests with a stub embedder and LLM (no Ollama needed)
.venv/bin/pytest -q                          # also runs the live leakage test against Ollama
.venv/bin/python -m eval.run_eval --extra-keys   # 44 questions (about 3 minutes), writes eval/results/run-*.json
.venv/bin/python -m eval.attacks             # A1-A6 and Part F checks
.venv/bin/python -m eval.chunking_experiment # ## vs ### chunks on the handbook
.venv/bin/python -m eval.make_report         # regenerates eval/EVALUATION_REPORT.md from the JSON results
```

`eval/questions.py` holds the 44 questions copied by hand. The answer key file is never indexed, read or shipped.

## Limits

- The corpus is the 12 sample documents. Ingestion is generic over `data/docs/*.md`, and only the handbook's `###` splitting is keyed by `doc_id` (`SUBSECTION_DOCS` in `app/ingest/chunker.py`).
- A 3B local model is used. Answers are sometimes terse, and the model occasionally picks a valid but unexpected citation (Q22 and Q33 in the report).
- The relevance threshold was tuned on this corpus, so a new corpus needs `eval.calibrate` again.
- Docker files are written but were not run on the build machine.
