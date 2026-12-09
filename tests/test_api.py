"""REQ-SAF-01 / REQ-TRC-01: nothing changes without a decision, and every decision is logged."""

from fastapi.testclient import TestClient

from lda import api


def _client(monkeypatch, out):
    monkeypatch.setitem(api.ARCHITECTURES, "plan", lambda line, msg, hist: out(line))
    api.STATE.update(line=api.sample_line(), pending={}, audit=[], history=[])
    return TestClient(api.app)


def _proposal(line):
    from lda import tools as T

    steps = [{"tool": "update_station", "args": {"name": "Câblage", "operators": 2}}]
    return {"architecture": "plan", "answer": "proposé", "clarification": None, "reads": [],
            "rejected": [], "latency_s": 0.0, "proposal": {"steps": steps, "impact": T.preview(line, steps)}}


def test_proposal_is_not_applied_until_approved(monkeypatch):
    c = _client(monkeypatch, _proposal)
    out = c.post("/api/ask", json={"message": "x", "architecture": "plan"}).json()
    assert c.get("/api/state").json()["line"]["kpis"]["bottleneck"] == "Câblage"  # unchanged
    r = c.post("/api/decide", json={"proposal_id": out["proposal"]["id"], "approve": True}).json()
    assert r["applied"] and r["line"]["kpis"]["bottleneck"] == "Perçage"
    events = [e["event"] for e in c.get("/api/audit").json()]
    assert events == ["ask", "applied"]


def test_rejection_changes_nothing_and_is_logged(monkeypatch):
    c = _client(monkeypatch, _proposal)
    pid = c.post("/api/ask", json={"message": "x"}).json()["proposal"]["id"]
    r = c.post("/api/decide", json={"proposal_id": pid, "approve": False, "comment": "non"}).json()
    assert r["applied"] is False and r["line"]["kpis"]["bottleneck"] == "Câblage"
    assert c.get("/api/audit").json()[-1] == {**c.get("/api/audit").json()[-1], "event": "rejected"}


def test_a_proposal_can_only_be_decided_once(monkeypatch):
    c = _client(monkeypatch, _proposal)
    pid = c.post("/api/ask", json={"message": "x"}).json()["proposal"]["id"]
    assert c.post("/api/decide", json={"proposal_id": pid, "approve": True}).status_code == 200
    assert c.post("/api/decide", json={"proposal_id": pid, "approve": True}).status_code == 404
