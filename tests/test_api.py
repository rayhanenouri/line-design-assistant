"""REQ-SAF-01/04, REQ-TRC-01, REQ-OPS-*: decisions, sessions, persistence and input limits."""

import pytest
from fastapi.testclient import TestClient

from lda import api
from lda import tools as T
from lda.store import Store

A = {"X-Session-Id": "session-aaaa"}
B = {"X-Session-Id": "session-bbbb"}


def _proposal(line, msg, hist):
    steps = [{"tool": "update_station", "args": {"name": "Câblage", "operators": 2}}]
    return {"architecture": "plan", "answer": "proposé", "clarification": None, "reads": [],
            "rejected": [], "guarded": [], "latency_s": 0.0,
            "proposal": {"steps": steps, "impact": T.preview(line, steps)}}


@pytest.fixture
def c(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "store", Store(tmp_path / "t.db"))
    monkeypatch.setitem(api.ARCHITECTURES, "plan", _proposal)
    api._asks.clear()
    return TestClient(api.app)


def _bottleneck(c, h=A):
    return c.get("/api/state", headers=h).json()["line"]["kpis"]["bottleneck"]


def test_proposal_is_not_applied_until_approved(c):  # REQ-SAF-01, REQ-TRC-01
    pid = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    assert _bottleneck(c) == "Câblage"
    r = c.post("/api/decide", json={"proposal_id": pid, "approve": True}, headers=A).json()
    assert r["applied"] and _bottleneck(c) == "Perçage"
    assert [e["event"] for e in c.get("/api/audit", headers=A).json()] == ["ask", "applied"]


def test_rejection_changes_nothing_and_is_logged(c):  # REQ-SAF-01, REQ-TRC-01
    pid = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    r = c.post("/api/decide", json={"proposal_id": pid, "approve": False, "comment": "non"}, headers=A)
    assert r.json()["applied"] is False and _bottleneck(c) == "Câblage"
    last = c.get("/api/audit", headers=A).json()[-1]
    assert last["event"] == "rejected" and last["comment"] == "non"


def test_a_proposal_can_only_be_decided_once(c):  # REQ-SAF-04
    pid = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    assert c.post("/api/decide", json={"proposal_id": pid, "approve": True}, headers=A).status_code == 200
    assert c.post("/api/decide", json={"proposal_id": pid, "approve": True}, headers=A).status_code == 404


def test_stale_proposal_is_refused(c):  # REQ-SAF-04
    p1 = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    p2 = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    assert c.post("/api/decide", json={"proposal_id": p1, "approve": True}, headers=A).status_code == 200
    assert c.post("/api/decide", json={"proposal_id": p2, "approve": True}, headers=A).status_code == 409


def test_sessions_are_isolated(c):  # REQ-OPS-01
    pid = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    assert c.post("/api/decide", json={"proposal_id": pid, "approve": True}, headers=B).status_code == 404
    c.post("/api/decide", json={"proposal_id": pid, "approve": True}, headers=A)
    assert _bottleneck(c, A) == "Perçage" and _bottleneck(c, B) == "Câblage"
    assert c.get("/api/audit", headers=B).json() == []


def test_state_survives_a_restart(c, tmp_path):  # REQ-OPS-02
    pid = c.post("/api/ask", json={"message": "x"}, headers=A).json()["proposal"]["id"]
    c.post("/api/decide", json={"proposal_id": pid, "approve": True}, headers=A)
    line, history, version = Store(tmp_path / "t.db").load("session-aaaa")  # a fresh connection
    assert line.kpis()["bottleneck"] == "Perçage" and version == 1 and len(history) == 2


@pytest.mark.parametrize("headers,body,code", [
    ({}, {"message": "x"}, 422),  # no session
    ({"X-Session-Id": "bad id!"}, {"message": "x"}, 400),
    (A, {"message": ""}, 422),
    (A, {"message": "x" * 501}, 422),
    (A, {"message": "x", "architecture": "autre"}, 400),
])
def test_inputs_are_bounded(c, headers, body, code):  # REQ-OPS-03
    assert c.post("/api/ask", json=body, headers=headers).status_code == code


def test_rate_limit_per_session(c):  # REQ-OPS-03
    codes = [c.post("/api/ask", json={"message": "x"}, headers=A).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    assert c.post("/api/ask", json={"message": "x"}, headers=B).status_code == 200


def test_llm_outage_is_a_clean_503(c, monkeypatch):  # REQ-OPS-04
    def down(*a):
        raise api.LLMError("LLM indisponible (429)")
    monkeypatch.setitem(api.ARCHITECTURES, "plan", down)
    r = c.post("/api/ask", json={"message": "x"}, headers=A)
    assert r.status_code == 503 and c.get("/api/audit", headers=A).json()[-1]["event"] == "llm_error"


def test_health(c):  # REQ-OPS-04
    assert c.get("/api/health").json()["db"] is True
