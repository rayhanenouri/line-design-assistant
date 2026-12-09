"""Two guidance architectures for the same platform functions.

direct : one LLM call with native function calling; read calls run, write calls become proposals.
plan   : the LLM returns a structured plan (intent, clarification, steps); a validator checks every
         step against the platform rules and dry-runs it before anything is shown for confirmation.

In both, no write function runs without an engineer's explicit confirmation.
"""

from __future__ import annotations

import json
import os
import time

import httpx

from . import tools as T
from .model import Line

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("LDA_MODEL", "openai/gpt-oss-120b")

SYSTEM = """Tu es l'assistant d'une plateforme de définition de systèmes industriels.
La plateforme décrit une ligne d'assemblage : postes (nom, opération, temps de cycle en secondes,
opérateurs), demande journalière et heures productives. Le takt = heures productives x 3600 / demande.
Règles :
- Tu agis uniquement via les fonctions de la plateforme. N'invente jamais un poste ni une valeur.
- Si une demande est ambiguë (poste ou valeur non précisés), pose une question au lieu d'agir.
- Si une demande sort du périmètre de la plateforme, refuse poliment en une phrase.
- Pour une demande claire, appelle directement la fonction : la plateforme affiche la proposition
  à l'ingénieur, qui valide ou annule. Ne demande pas de confirmation toi-même.
- Une valeur impossible (négative, hors limites) n'est pas une demande claire : signale-la.
- Plusieurs modifications demandées : appelle une fonction par modification, toutes dans la même réponse.
- Paramètres optionnels : valeurs par défaut opérateurs = 1, jours = 20, variabilité = 10 %, opération = nom
  du poste. Ne demande pas de précision pour un paramètre optionnel.
- Pour toute question sur la ligne, utilise get_line_status ou les indicateurs ci-dessous.
- N'affiche jamais les noms de champs internes (ex. meets_demand) : écris en français courant.
- Réponds en français, en 1 à 3 phrases, avec les chiffres de la plateforme.
"""

PLAN_INSTRUCTIONS = """Réponds UNIQUEMENT avec un objet JSON :
{"intent": "lecture" | "modification" | "simulation" | "hors_perimetre" | "ambigu",
 "clarification": "question à poser si ambigu, sinon null",
 "steps": [{"tool": "nom_fonction", "args": {...}, "why": "raison courte"}],
 "answer": "réponse courte ; une modification est décrite comme proposée, en attente de validation"}
Fonctions disponibles :
""" + "\n".join(
    f"- {t['name']}: {t['description']} "
    f"params={json.dumps(t['parameters']['properties'], ensure_ascii=False)}"
    for t in T.TOOLS
)


class LLMError(RuntimeError):
    pass


def _call(messages: list[dict], **extra) -> dict:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise LLMError("GROQ_API_KEY manquante")
    body = {"model": MODEL, "messages": messages, "temperature": 0, **extra}
    for attempt in range(4):
        r = httpx.post(API_URL, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=60)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise LLMError(f"LLM HTTP {r.status_code}: {r.text[:200]}")
        return r.json()["choices"][0]["message"]
    raise LLMError("LLM indisponible (429)")


def _context(line: Line) -> str:
    st = ", ".join(f"{s.name} ({s.cycle_time_s:g}s, {s.operators} op.)" for s in line.stations)
    k = line.kpis()
    return (
        f"État actuel : postes = {st}. Demande {line.demand_per_day}/jour, "
        f"{line.shift_hours:g} h/jour, takt {k['takt_s']} s, goulot {k['bottleneck']}, "
        f"capacité {k['capacity_per_day']} unités/jour, efficacité d'équilibrage "
        f"{k['balance_efficiency_pct']} %, {k['total_operators']} opérateurs."
    )


def _result(kind: str, answer: str, steps: list[dict], reads: list[dict], line: Line, t0: float,
            clarification: str | None = None, rejected: list[dict] | None = None) -> dict:
    out = {
        "architecture": kind,
        "answer": answer,
        "clarification": clarification,
        "reads": reads,
        "proposal": None,
        "rejected": rejected or [],
        "latency_s": round(time.time() - t0, 2),
    }
    if steps:
        out["proposal"] = {"steps": steps, "impact": T.preview(line, steps)}
    return out


def ask_direct(line: Line, message: str, history: list[dict] | None = None) -> dict:
    t0 = time.time()
    msgs = [{"role": "system", "content": SYSTEM + "\n" + _context(line)}, *(history or []),
            {"role": "user", "content": message}]
    msg = _call(msgs, tools=T.openai_tools(), tool_choice="auto")
    steps, reads, rejected = [], [], []
    calls = msg.get("tool_calls") or []
    for c in calls:
        name = c["function"]["name"]
        try:
            args = json.loads(c["function"].get("arguments") or "{}")
        except json.JSONDecodeError:
            rejected.append({"tool": name, "args": {}, "error": "arguments JSON invalides"})
            continue
        try:
            if name not in T.BY_NAME:
                raise T.ToolError(f"Fonction inconnue : {name}.")
            if T.is_write(name):
                T.validate(line, name, args)
                steps.append({"tool": name, "args": args})
            else:
                reads.append({"tool": name, "args": args, "result": T.execute(line, name, args)})
        except T.ToolError as e:
            rejected.append({"tool": name, "args": args, "error": str(e)})
    answer = msg.get("content") or ""
    if calls and not answer:
        answer = _phrase(message, reads, steps, rejected)
    return _result("direct", answer.strip(), steps, reads, line, t0, rejected=rejected)


def _phrase(message: str, reads: list[dict], steps: list[dict], rejected: list[dict]) -> str:
    """Second call without tools: the answer is written from what the platform actually returned."""
    facts = {
        "resultats": [r["result"] for r in reads],
        "propositions_en_attente_de_validation": steps,
        "appels_refuses": rejected,
    }
    msg = _call([
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Question : {message}\nFaits de la plateforme : "
         f"{json.dumps(facts, ensure_ascii=False)}\nRéponds sans appeler de fonction."},
    ])
    return msg.get("content") or ""


def ask_plan(line: Line, message: str, history: list[dict] | None = None) -> dict:
    t0 = time.time()
    msgs = [{"role": "system", "content": SYSTEM + "\n" + PLAN_INSTRUCTIONS + "\n" + _context(line)},
            *(history or []), {"role": "user", "content": message}]
    raw = _call(msgs, response_format={"type": "json_object"}).get("content") or "{}"
    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        return _result("plan", "Réponse du modèle illisible, aucune action.", [], [], line, t0)
    steps, reads, rejected = [], [], []
    trial = line.clone()  # validate each step against the state left by the previous ones
    for st in plan.get("steps") or []:
        name, args = st.get("tool"), st.get("args") or {}
        try:
            if name not in T.BY_NAME:
                raise T.ToolError(f"Fonction inconnue : {name}.")
            if T.is_write(name):
                T.execute(trial, name, args)
                steps.append({"tool": name, "args": args, "why": st.get("why")})
            else:
                reads.append({"tool": name, "args": args, "result": T.execute(line, name, args)})
        except T.ToolError as e:
            rejected.append({"tool": name, "args": args, "error": str(e)})
    answer = plan.get("answer") or ""
    if reads or rejected:
        # ground the answer in what the platform returned rather than in the model's guess
        answer = _phrase(message, reads, steps, rejected) or answer
    return _result("plan", answer.strip(), steps, reads, line, t0,
                   clarification=plan.get("clarification"), rejected=rejected)


ARCHITECTURES = {"direct": ask_direct, "plan": ask_plan}
