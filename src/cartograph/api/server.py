from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from src.cartograph.agent.budget import UsageLimitReached
from src.cartograph.api.server_helpers import known_repo_path, write_ignore
from src.cartograph.ingest.remote import clone_or_update, head_commit, is_git_url
from src.cartograph.orchestrator import Orchestrator

_orch: Orchestrator | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    _require_orch()
    yield


app = FastAPI(title="cartograph", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_methods=["*"], allow_headers=["*"],
)


class IndexRequest(BaseModel):
    repo: str
    incremental: bool = True
    # Written to .cartographignore before the first walk, so a big repo can
    # exclude vendored/generated trees WITHOUT paying to embed them once first.
    ignore: str | None = None


class AskRequest(BaseModel):
    question: str


def _require_orch() -> Orchestrator:
    global _orch
    if _orch is None:
        _orch = Orchestrator()
    return _orch


def _require_index() -> Orchestrator:
    # Shared guard so "nothing indexed yet" is a friendly 400, not a 500.
    orch = _require_orch()
    if orch.artifacts is None or orch.runner is None:
        raise HTTPException(
            status_code=400,
            detail="No repo indexed yet — POST /index with a repo path first.",
        )
    return orch


@app.get("/status")
def status():
    orch = _require_orch()
    if orch.artifacts is None:
        return {"indexed": False}

    artifacts = orch.artifacts
    return {
        "indexed": True,
        "repo": artifacts.repo,
        "chunk_count": len(artifacts.chunks),
        "file_count": len({c.file_path for c in artifacts.chunks}),
        "symbol_count": len(artifacts.repo_map.symbols),
        "languages": sorted({c.language for c in artifacts.chunks if c.language}),
        "wiki_ready": orch.wiki is not None,
        "head_sha": orch.repo_record.head_sha if orch.repo_record else None,
        "indexed_at": orch.repo_record.indexed_at if orch.repo_record else None,
        "commit": head_commit(artifacts.repo),
    }


@app.get("/repos")
def repos():
    orch = _require_orch()
    return {
        "current": orch.artifacts.repo if orch.artifacts else None,
        "repos": [
            {
                "path": r.path,
                "head_sha": r.head_sha,
                "indexed_at": r.indexed_at,
                "chunk_count": r.chunk_count,
                "commit": head_commit(r.path),
            }
            for r in orch.db.list_repos()
        ],
    }


class IgnoreRequest(BaseModel):
    repo: str
    content: str


@app.get("/ignore")
def get_ignore(repo: str):
    orch = _require_orch()
    ignore_file = known_repo_path(orch, repo) / ".cartographignore"
    if not ignore_file.is_file():
        return {"repo": repo, "exists": False, "content": ""}
    try:
        return {"repo": repo, "exists": True, "content": ignore_file.read_text()}
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Could not read ignore file: {e}") from e


@app.put("/ignore")
def put_ignore(req: IgnoreRequest):
    orch = _require_orch()
    content = write_ignore(known_repo_path(orch, req.repo), req.content)
    return {"repo": req.repo, "exists": bool(content), "content": content}


class SwitchRequest(BaseModel):
    repo: str


@app.post("/repos/switch")
def switch_repo(req: SwitchRequest):
    orch = _require_orch()
    try:
        return orch.switch_repo(req.repo)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Switch failed: {e}") from e


@app.post("/index")
def index(req: IndexRequest):
    # Synchronous: a large repo can take minutes, every embedding call
    # happens inline. A deliberate simplification, not an oversight.
    orch = _require_orch()

    # A git URL (or owner/repo shorthand) is cloned into settings.clone_path
    # first; everything downstream still works on a local directory.
    if is_git_url(req.repo):
        try:
            repo_path = clone_or_update(req.repo)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
    else:
        repo_path = req.repo
        if not Path(repo_path).is_dir():
            raise HTTPException(
                status_code=400,
                detail=f"Not a directory or git URL: {req.repo}",
            )

    if req.ignore is not None:
        write_ignore(Path(repo_path), req.ignore)

    try:
        summary = orch.index(repo_path, req.incremental)
        summary["commit"] = head_commit(repo_path)
        return summary
    except UsageLimitReached as e:
        raise HTTPException(status_code=429, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {e}") from e


@app.post("/ask")
def ask(req: AskRequest):
    orch = _require_index()
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question must not be empty.")
    try:
        return orch.ask(req.question).model_dump()
    except UsageLimitReached as e:
        # Account-level lockout is distinct from a failed question: 429 +
        # the reset hint lets the UI say "try again around 3pm".
        raise HTTPException(
            status_code=429,
            detail={"message": str(e), "reset_at": e.reset_at.isoformat() if e.reset_at else None},
        ) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Question failed: {e}") from e


@app.post("/ask/stream")
async def ask_stream(req: AskRequest):
    # The timeline is live: the runner reports each tool call to on_event as
    # it happens, handed to the event loop via call_soon_threadsafe. Answer
    # TEXT is still chunked after the fact — true token streaming is separate.
    orch = _require_index()
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    async def event_stream():
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def on_event(step):
            loop.call_soon_threadsafe(queue.put_nowait, step.model_dump())

        # Runner is blocking; keep the event loop free so the client
        # connection stays responsive while it works.
        task = asyncio.create_task(asyncio.to_thread(orch.ask, req.question, on_event))

        while not task.done() or not queue.empty():
            try:
                step = await asyncio.wait_for(queue.get(), timeout=0.25)
            except asyncio.TimeoutError:
                continue
            yield {"event": "step", "data": json.dumps(step)}

        try:
            answer = await task
        except UsageLimitReached as e:
            yield {"event": "error", "data": json.dumps({
                "kind": "usage_limit",
                "message": str(e),
                "reset_at": e.reset_at.isoformat() if e.reset_at else None,
            })}
            yield {"event": "done", "data": "[DONE]"}
            return
        except Exception as e:
            yield {"event": "error", "data": json.dumps({"kind": "error", "message": str(e)})}
            yield {"event": "done", "data": "[DONE]"}
            return

        for step in answer.steps:
            yield {"event": "step", "data": json.dumps(step.model_dump())}

        # Chunk the text so the UI can type it out progressively.
        text = answer.text
        for i in range(0, len(text), 24):
            yield {"event": "token", "data": json.dumps({"text": text[i:i + 24]})}
            await asyncio.sleep(0)  # let the server flush between chunks

        yield {"event": "result", "data": json.dumps({
            "grounded": answer.grounded,
            "citations": [c.model_dump() for c in answer.citations],
            "tokens_used": answer.tokens_used,
            "cost_usd": answer.cost_usd,
            "trace": answer.trace,
            "steps": [s.model_dump() for s in answer.steps],
        })}
        yield {"event": "done", "data": "[DONE]"}

    return EventSourceResponse(event_stream())


@app.get("/wiki")
def wiki(resume: bool = True, max_pages: int | None = None):
    # Synchronous and slow on first call (one agent investigation per page);
    # cached after. A usage-limit lockout returns 200 with paused=true and
    # whatever pages completed, rather than failing.
    orch = _require_index()
    try:
        return orch.build_wiki(resume=resume, max_pages=max_pages)
    except UsageLimitReached as e:
        raise HTTPException(
            status_code=429,
            detail={"message": str(e), "reset_at": e.reset_at.isoformat() if e.reset_at else None},
        ) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Wiki generation failed: {e}") from e


@app.post("/wiki/retry")
def retry_wiki():
    orch = _require_index()
    try:
        return orch.retry_failed_pages()
    except UsageLimitReached as e:
        raise HTTPException(
            status_code=429,
            detail={"message": str(e), "reset_at": e.reset_at.isoformat() if e.reset_at else None},
        ) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Wiki retry failed: {e}") from e


@app.get("/source")
def source(
    file: str = Query(..., description="Repo-relative path, as it appears in a Citation"),
    start: int = Query(1, ge=1),
    end: int | None = Query(None, ge=1),
    context: int = Query(0, ge=0, le=50),
):
    # Path traversal is refused: `file` must resolve inside the indexed
    # repo, or this would serve any file the server process can read.
    orch = _require_index()
    repo_root = Path(orch.artifacts.repo).resolve()
    target = (repo_root / file).resolve()
    if not target.is_relative_to(repo_root):
        raise HTTPException(status_code=400, detail="Path outside the indexed repo.")
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"No such file: {file}")

    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError) as e:
        raise HTTPException(status_code=400, detail=f"Cannot read {file}: {e}") from e

    last = end or start
    first_line = max(1, start - context)
    last_line = min(len(lines), last + context)
    return {
        "file": file,
        "start_line": first_line,
        "end_line": last_line,
        "total_lines": len(lines),
        "code": "\n".join(lines[first_line - 1:last_line]),
    }


# Serves the built frontend (`web/dist`, from `npm run build`) when present,
# so a single container can run the whole app with no separate frontend
# process or CORS setup. A no-op in normal dev — `web/dist` only exists
# after a build, and the Vite dev server is used instead.
#
# Registered last: FastAPI/Starlette matches routes in registration order,
# so every API route above still wins over this catch-all for its own path.
_WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"
if _WEB_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_WEB_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        return FileResponse(_WEB_DIST / "index.html")
