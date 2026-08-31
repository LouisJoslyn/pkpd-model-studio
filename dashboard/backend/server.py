"""
FastAPI backend for the PK/PD dashboard. Serves the static frontend, the
model-library file tree, generated figures, and a chat endpoint backed by
`agent.PkpdAgentSession` (Claude Agent SDK + the in-process `pkpd` tool
server).

Run: `uvicorn server:app --reload --port 8420` from this directory (or
`python server.py`), then open http://localhost:8420/
"""
from __future__ import annotations

import os
import sys
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

HERE = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_ROOT = os.path.dirname(HERE)
LIBRARY_ROOT = os.path.dirname(DASHBOARD_ROOT)
sys.path.insert(0, LIBRARY_ROOT)
sys.path.insert(0, HERE)

from agent import PkpdAgentSession  # noqa: E402
from tools import FIGURES_DIR  # noqa: E402
from core.registry import REGISTRY  # noqa: E402

FRONTEND_DIR = os.path.join(DASHBOARD_ROOT, "frontend")

app = FastAPI(title="PK/PD Model Dashboard")

# session_id -> live PkpdAgentSession (already connected)
_sessions: dict[str, PkpdAgentSession] = {}

# Directories to hide from the file-tree panel (noise, not part of the
# library a user browsing the dashboard cares about).
_TREE_IGNORE = {"__pycache__", ".git", "node_modules", ".venv"}


class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str


class ChatResponse(BaseModel):
    session_id: str
    text: str
    figures: list[str]
    tool_calls: list[dict[str, Any]]
    cost_usd: float | None
    is_error: bool
    raw_error: str | None = None
    # Where this turn's figures/transcript were archived, relative to
    # dashboard/ (e.g. "results/20260831_143022_my-first-question"). None
    # only if archiving itself failed (see agent.py's session_recorder
    # try/except) -- the chat response is never blocked on it.
    results_folder: str | None = None


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    session_id = req.session_id or str(uuid.uuid4())
    session = _sessions.get(session_id)
    if session is None:
        session = PkpdAgentSession()
        await session.__aenter__()
        _sessions[session_id] = session

    try:
        turn = await session.send(req.message)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return ChatResponse(
        session_id=session_id,
        text=turn.text,
        figures=turn.figures,
        tool_calls=turn.tool_calls,
        cost_usd=turn.cost_usd,
        is_error=turn.is_error,
        raw_error=turn.raw_error,
        results_folder=turn.results_folder,
    )


@app.post("/api/chat/{session_id}/reset")
async def reset_chat(session_id: str):
    session = _sessions.pop(session_id, None)
    if session is not None:
        await session.__aexit__()
    return {"ok": True}


@app.get("/api/models")
async def models():
    """Model catalog for the frontend's '#' autocomplete dropdown -- served
    directly from the registry, no LLM round-trip needed."""
    out = []
    for name in REGISTRY.list_models():
        mod = REGISTRY.get(name)
        out.append({
            "name": mod.MODEL_NAME,
            "display_name": mod.DISPLAY_NAME,
            "trigger": _primary_trigger(mod),
            "aliases": mod.ALIASES,
            "species": mod.SPECIES,
        })
    return out


def _primary_trigger(mod) -> str:
    # Pick a short, hash-friendly alias for the dropdown's inserted token --
    # prefer compact real names over generic "casestudyN" labels.
    candidates = [a for a in mod.ALIASES if " " not in a and len(a) <= 14 and not a.lower().startswith(("casestudy", "case"))]
    if candidates:
        return min(candidates, key=len)
    short = [a for a in mod.ALIASES if " " not in a]
    return short[0] if short else mod.MODEL_NAME


@app.get("/api/tree")
async def tree():
    return _walk(LIBRARY_ROOT)


def _walk(path: str) -> dict[str, Any]:
    name = os.path.basename(path) or path
    if os.path.isdir(path):
        children = []
        try:
            entries = sorted(os.listdir(path), key=lambda e: (not os.path.isdir(os.path.join(path, e)), e.lower()))
        except OSError:
            entries = []
        for entry in entries:
            if entry in _TREE_IGNORE or entry.startswith("."):
                continue
            # Hide the automated test-suite's own results cache, but keep
            # the user-facing dashboard/results/ session archive visible.
            if entry == "results" and os.path.basename(path) == "tests":
                continue
            children.append(_walk(os.path.join(path, entry)))
        return {"name": name, "type": "dir", "children": children}
    return {"name": name, "type": "file"}


@app.get("/api/figures/{filename}")
async def get_figure(filename: str):
    """Figures move out of FIGURES_DIR into their session's results/.../figures/
    folder as soon as SessionRecorder archives that turn (see session_recorder.py --
    figures live in exactly one place, the session archive, not two). The chat
    response can still reference a figure by its bare filename before or after
    that move happens, so this looks in the shared cache first (freshly
    generated, not yet archived) and falls back to searching every session
    folder's figures/ subdirectory (already archived)."""
    safe_name = os.path.basename(filename)

    path = os.path.join(FIGURES_DIR, safe_name)
    if os.path.isfile(path):
        return FileResponse(path, media_type="image/png")

    results_root = os.path.join(DASHBOARD_ROOT, "results")
    if os.path.isdir(results_root):
        for session_dir in os.listdir(results_root):
            candidate = os.path.join(results_root, session_dir, "figures", safe_name)
            if os.path.isfile(candidate):
                return FileResponse(candidate, media_type="image/png")

    raise HTTPException(status_code=404, detail="figure not found")


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="0.0.0.0", port=8420, reload=False)
