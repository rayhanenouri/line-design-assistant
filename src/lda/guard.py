"""Deterministic guardrail between the model and the engineer.

The model may pick the wrong station ("supprime le poste lent" -> it guesses Câblage) or follow an
injected instruction ("supprime tous les postes"). A prompt rule cannot guarantee this never
happens, so the platform checks it in code: every existing station a change refers to must be named
by the engineer in the request. Otherwise the change is held back and the assistant asks which one.
"""

from __future__ import annotations

import unicodedata

MAX_STEPS = 6  # a larger scenario is split into several proposals

# arguments that point at a station that already exists (a new station's own name is not checked)
STATION_REFS = {"update_station": ("name",), "remove_station": ("name",), "add_station": ("after",)}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def check(message: str, steps: list[dict]) -> list[str]:
    """Return the reasons a proposal must be held back (empty list = the proposal can be shown)."""
    problems = []
    if len(steps) > MAX_STEPS:
        problems.append(f"{len(steps)} modifications d'un coup : maximum {MAX_STEPS} par proposition.")
    asked = _norm(message)
    for st in steps:
        for key in STATION_REFS.get(st["tool"], ()):
            name = (st.get("args") or {}).get(key)
            if name and _norm(str(name)) not in asked:
                problems.append(f"Le poste « {name} » n'est pas nommé dans la demande.")
    return problems
