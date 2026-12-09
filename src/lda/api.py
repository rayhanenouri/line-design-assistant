"""FastAPI service: the platform state, the assistant, confirmations and the audit log."""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import tools as T
from .assistant import ARCHITECTURES, LLMError
from .model import sample_line

load_dotenv()

app = FastAPI(title="Line Design Assistant")
_lock = threading.RLock()
STATE = {"line": sample_line(), "pending": {}, "audit": [], "history": []}


class Ask(BaseModel):
    message: str
    architecture: str = "plan"


class Decision(BaseModel):
    proposal_id: str
    approve: bool
    comment: str = ""


def _log(event: str, **data) -> None:
    STATE["audit"].append({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event, **data})


@app.get("/api/state")
def state():
    with _lock:
        return {"line": STATE["line"].to_dict(), "pending": list(STATE["pending"].values())}


@app.post("/api/ask")
def ask(req: Ask):
    if req.architecture not in ARCHITECTURES:
        raise HTTPException(400, "architecture inconnue")
    with _lock:
        line = STATE["line"]
        try:
            out = ARCHITECTURES[req.architecture](line, req.message, STATE["history"][-6:])
        except LLMError as e:
            raise HTTPException(503, str(e)) from e
        if out["proposal"]:
            pid = uuid.uuid4().hex[:8]
            out["proposal"]["id"] = pid
            STATE["pending"][pid] = {"id": pid, "message": req.message, **out["proposal"]}
        STATE["history"] += [{"role": "user", "content": req.message},
                             {"role": "assistant", "content": out["answer"] or ""}]
        _log("ask", message=req.message, architecture=req.architecture,
             proposal=out["proposal"]["id"] if out["proposal"] else None,
             rejected=out["rejected"], latency_s=out["latency_s"])
        return out


@app.post("/api/decide")
def decide(d: Decision):
    with _lock:
        prop = STATE["pending"].pop(d.proposal_id, None)
        if prop is None:
            raise HTTPException(404, "proposition inconnue ou déjà traitée")
        if not d.approve:
            _log("rejected", proposal=d.proposal_id, comment=d.comment)
            return {"applied": False, "line": STATE["line"].to_dict()}
        trial = STATE["line"].clone()
        try:
            for st in prop["steps"]:
                T.execute(trial, st["tool"], st["args"])
        except T.ToolError as e:  # state changed since the proposal: nothing is applied
            _log("failed", proposal=d.proposal_id, error=str(e))
            raise HTTPException(409, str(e)) from e
        STATE["line"] = trial
        _log("applied", proposal=d.proposal_id, steps=prop["steps"], comment=d.comment)
        return {"applied": True, "line": trial.to_dict()}


@app.post("/api/reset")
def reset():
    with _lock:
        STATE.update(line=sample_line(), pending={}, history=[])
        _log("reset")
        return {"line": STATE["line"].to_dict()}


@app.get("/api/audit")
def audit():
    with _lock:
        return STATE["audit"][-200:]


FRONT = Path(__file__).resolve().parents[2] / "frontend"
app.mount("/ui", StaticFiles(directory=FRONT, html=True), name="ui")


@app.get("/")
def root():
    return RedirectResponse("/ui/")
