"""FastAPI service: one line per engineer session, the assistant, confirmations and the audit log.

Every request carries an `X-Session-Id` header (the browser creates it once). Each session has its
own line, conversation and audit trail, stored in SQLite so a restart loses nothing.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import tools as T
from .assistant import ARCHITECTURES, MODEL, LLMError
from .model import sample_line
from .store import Store

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("lda")

MAX_MESSAGE = 500  # characters
MAX_ASKS_PER_MINUTE = 20  # per session: the LLM is the costly part
HISTORY_TURNS = 6  # messages sent back to the model as context

app = FastAPI(title="Line Design Assistant")
store = Store(os.getenv("LDA_DB", "lda.db"))
_lock = threading.Lock()  # guards read-modify-write of a session; LLM calls run outside it
_asks: dict[str, deque] = defaultdict(deque)


class Ask(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)
    architecture: str = "plan"


class Decision(BaseModel):
    proposal_id: str = Field(max_length=32)
    approve: bool
    comment: str = Field(default="", max_length=300)


class UserTest(BaseModel):
    participant: str = Field(max_length=40)
    tasks: list[dict] = Field(max_length=10)
    answers: dict = Field(default_factory=dict)


def session(x_session_id: str = Header(...)) -> str:
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", x_session_id):
        raise HTTPException(400, "identifiant de session invalide")
    return x_session_id


def _throttle(sid: str) -> None:
    now, q = time.time(), _asks[sid]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= MAX_ASKS_PER_MINUTE:
        raise HTTPException(429, "trop de demandes, réessayez dans une minute")
    q.append(now)


@app.get("/api/health")
def health():
    return {"status": "ok", "model": MODEL, "db": store.ping(), "llm_key": bool(os.getenv("GROQ_API_KEY"))}


@app.get("/api/state")
def state(sid: str = Depends(session)):
    with _lock:
        line, _, version = store.load(sid)
    return {"line": line.to_dict(), "version": version}


@app.post("/api/ask")
def ask(req: Ask, sid: str = Depends(session)):
    if req.architecture not in ARCHITECTURES:
        raise HTTPException(400, "architecture inconnue")
    _throttle(sid)
    with _lock:
        line, history, version = store.load(sid)
    try:
        out = ARCHITECTURES[req.architecture](line, req.message, history[-HISTORY_TURNS:])
    except LLMError as e:
        log.warning("llm error session=%s: %s", sid, e)
        store.log(sid, "llm_error", message=req.message, error=str(e))
        raise HTTPException(503, "assistant momentanément indisponible, réessayez") from e
    with _lock:
        if out["proposal"]:
            pid = uuid.uuid4().hex[:12]
            out["proposal"]["id"] = pid
            store.add_proposal(pid, sid, version, req.message, out["proposal"]["steps"])
        line_now, history, version_now = store.load(sid)
        history += [{"role": "user", "content": req.message},
                    {"role": "assistant", "content": out["clarification"] or out["answer"] or ""}]
        store.save(sid, line_now, history, version_now)
        store.log(sid, "ask", message=req.message, architecture=req.architecture,
                  proposal=out["proposal"]["id"] if out["proposal"] else None,
                  rejected=out["rejected"], guarded=out["guarded"], latency_s=out["latency_s"])
    log.info("ask session=%s arch=%s proposal=%s latency=%ss", sid, req.architecture,
             bool(out["proposal"]), out["latency_s"])
    return out


@app.post("/api/decide")
def decide(d: Decision, sid: str = Depends(session)):
    with _lock:
        prop = store.take_proposal(d.proposal_id, sid, "approved" if d.approve else "rejected")
        if prop is None:
            raise HTTPException(404, "proposition inconnue ou déjà traitée")
        line, history, version = store.load(sid)
        if not d.approve:
            store.log(sid, "rejected", proposal=d.proposal_id, comment=d.comment)
            return {"applied": False, "line": line.to_dict()}
        if prop["version"] != version:  # the line changed after the proposal was computed
            store.log(sid, "stale", proposal=d.proposal_id)
            raise HTTPException(409, "la ligne a changé depuis cette proposition : redemandez")
        trial = line.clone()
        try:
            for st in prop["steps"]:
                T.execute(trial, st["tool"], st["args"])
        except T.ToolError as e:
            store.log(sid, "failed", proposal=d.proposal_id, error=str(e))
            raise HTTPException(409, str(e)) from e
        store.save(sid, trial, history, version + 1)
        store.log(sid, "applied", proposal=d.proposal_id, steps=prop["steps"], comment=d.comment)
    return {"applied": True, "line": trial.to_dict()}


@app.post("/api/reset")
def reset(sid: str = Depends(session)):
    with _lock:
        _, _, version = store.load(sid)
        line = sample_line()
        store.save(sid, line, [], version + 1)  # pending proposals become stale
        store.log(sid, "reset")
    return {"line": line.to_dict()}


@app.get("/api/audit")
def audit(sid: str = Depends(session)):
    return store.audit(sid)


@app.post("/api/usertest")
def save_usertest(t: UserTest, sid: str = Depends(session)):
    store.add_usertest(sid, t.model_dump())
    store.log(sid, "usertest", participant=t.participant)
    return {"saved": True}


FRONT = Path(__file__).resolve().parents[2] / "frontend"
app.mount("/ui", StaticFiles(directory=FRONT, html=True), name="ui")


@app.get("/")
def root():
    return RedirectResponse("/ui/")
