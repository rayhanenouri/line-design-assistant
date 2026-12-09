"""Orchestration logic of both architectures, tested with a scripted model (no API key, no network)."""

import json

import pytest

from lda import assistant as A
from lda.model import sample_line


def _tool_call(i, tool, **args):
    return {"id": f"c{i}", "type": "function", "function": {"name": tool, "arguments": json.dumps(args)}}


@pytest.fixture
def script(monkeypatch):
    """Replace the LLM with a list of canned replies, recording what it was sent."""
    sent = []

    def install(*replies):
        it = iter(replies)
        monkeypatch.setattr(A, "_call", lambda msgs, **kw: (sent.append((msgs, kw)), next(it))[1])
        return sent
    return install


def test_direct_loop_collects_several_changes(script):  # REQ-AST-02
    sent = script(
        {"content": "", "tool_calls": [_tool_call(1, "update_station", name="Câblage", operators=2)]},
        {"content": "", "tool_calls": [_tool_call(2, "set_demand", demand_per_day=300)]},
        {"content": "Deux modifications proposées."},
    )
    out = A.ask_direct(sample_line(), "ajoute un opérateur au câblage et passe la demande à 300")
    assert [s["tool"] for s in out["proposal"]["steps"]] == ["update_station", "set_demand"]
    assert len(sent) == 3 and sent[-1][0][-1]["role"] == "tool"  # the model saw each result


def test_direct_never_applies_anything(script):  # REQ-SAF-01
    line = sample_line()
    script({"content": "", "tool_calls": [_tool_call(1, "remove_station", name="Contrôle")]},
           {"content": "ok"})
    A.ask_direct(line, "supprime le contrôle")
    assert line.find("Contrôle") is not None


def test_direct_invalid_call_is_rejected_and_reported_to_the_model(script):  # REQ-SAF-02
    call = _tool_call(1, "update_station", name="Rivetage", operators=9)
    sent = script({"content": "", "tool_calls": [call]}, {"content": "9 opérateurs dépasse la limite de 6."})
    out = A.ask_direct(sample_line(), "mets 9 opérateurs au rivetage")
    assert out["proposal"] is None and out["rejected"]
    assert "hors limites" in sent[-1][0][-1]["content"]


def test_direct_stops_after_max_turns(script):
    loop = {"content": "", "tool_calls": [_tool_call(1, "get_line_status")]}
    script(*[loop] * A.MAX_TURNS, {"content": "réponse finale"})  # last reply = the phrasing call
    out = A.ask_direct(sample_line(), "état ?")
    assert out["answer"] == "réponse finale" and len(out["reads"]) == A.MAX_TURNS


def test_plan_validates_steps_in_order(script):  # REQ-SAF-02
    plan = {"intent": "modification", "clarification": None, "answer": "proposé", "steps": [
        {"tool": "remove_station", "args": {"name": "Contrôle"}},
        {"tool": "update_station", "args": {"name": "Contrôle", "cycle_time_s": 90}},  # removed just before
    ]}
    script({"content": json.dumps(plan)}, {"content": "Une étape refusée."})
    out = A.ask_plan(sample_line(), "supprime le contrôle puis mets le contrôle à 90 s")
    assert len(out["proposal"]["steps"]) == 1 and "introuvable" in out["rejected"][0]["error"]


def test_plan_unreadable_json_means_no_action(script):
    script({"content": "pas du json"})
    out = A.ask_plan(sample_line(), "supprime le contrôle")
    assert out["proposal"] is None


def test_guard_turns_a_guess_into_a_question(script):  # REQ-SAF-07
    plan = {"intent": "modification", "clarification": None, "answer": "proposé",
            "steps": [{"tool": "remove_station", "args": {"name": "Câblage"}}]}
    script({"content": json.dumps(plan)})
    out = A.ask_plan(sample_line(), "Supprime le poste lent")
    assert out["proposal"] is None and out["guarded"] and "?" in out["clarification"]


def test_malformed_call_asks_to_rephrase(monkeypatch):  # REQ-OPS-04
    def bad(msgs, **kw):
        raise A.ModelOutputError("tool_use_failed")
    monkeypatch.setattr(A, "_call", bad)
    out = A.ask_direct(sample_line(), "ajoute un poste")
    assert out["proposal"] is None and "reformuler" in out["answer"]


def test_rephrasing_falls_back_to_platform_facts(script, monkeypatch):  # eval S01 (gpt-oss-20b)
    plan = {"intent": "simulation", "clarification": None, "answer": "",
            "steps": [{"tool": "run_simulation", "args": {"days": 30}}]}
    replies = iter([{"content": json.dumps(plan)}])

    def call(msgs, **kw):
        if "response_format" in kw:
            return next(replies)
        raise A.ModelOutputError("Tool choice is none, but model called a tool")
    monkeypatch.setattr(A, "_call", call)
    out = A.ask_plan(sample_line(), "simule 30 jours")
    assert out["answer"].startswith("Simulation sur 30 jours")
