"""Two guidance architectures for the same platform functions.

direct : native function calling in a loop (up to MAX_TURNS model calls). Read calls run, write
         calls are validated on a copy of the line and become a proposal; the model sees each result
         and may call further functions.
plan   : one call returns a structured plan (intent, clarification, steps); the platform validates
         every step, in order, on a copy of the line before anything is shown.

Both go through the same guardrail (guard.py) and no write function ever runs without an
engineer's explicit confirmation: the assistant only proposes.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

import httpx

from . import guard
from . import tools as T
from .model import Line

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("LDA_MODEL", "openai/gpt-oss-120b")
MAX_TURNS = 4
log = logging.getLogger("lda.assistant")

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
    """The model could not be reached (rate limit, network, provider outage)."""


class ModelOutputError(LLMError):
    """The model answered, but its function call was malformed (rejected by the provider)."""


def _call(messages: list[dict], **extra) -> dict:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise LLMError("GROQ_API_KEY manquante")
    body = {"model": MODEL, "messages": messages, "temperature": 0, **extra}
    last = ""
    for attempt in range(6):
        try:
            r = httpx.post(API_URL, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=60)
        except httpx.HTTPError as e:
            last = type(e).__name__
            time.sleep(2 * (attempt + 1))
            continue
        last = str(r.status_code)
        if r.status_code == 429 or r.status_code >= 500:
            # rate limit or provider error: wait as long as the provider asks, then retry
            wait = max(float(r.headers.get("retry-after") or 0), 10 * (attempt + 1))
            time.sleep(min(wait, 60))
            continue
        if r.status_code == 400 and "tool_use_failed" in r.text:
            raise ModelOutputError(r.text[:300])
        if r.status_code >= 400:
            raise LLMError(f"LLM HTTP {r.status_code}: {r.text[:200]}")
        return r.json()["choices"][0]["message"]
    raise LLMError(f"LLM indisponible ({last})")


def _context(line: Line) -> str:
    st = ", ".join(f"{s.name} ({s.cycle_time_s:g}s, {s.operators} op.)" for s in line.stations)
    k = line.kpis()
    return (
        f"État actuel : postes = {st}. Demande {line.demand_per_day}/jour, "
        f"{line.shift_hours:g} h/jour, takt {k['takt_s']} s, goulot {k['bottleneck']}, "
        f"capacité {k['capacity_per_day']} unités/jour, efficacité d'équilibrage "
        f"{k['balance_efficiency_pct']} %, {k['total_operators']} opérateurs."
    )


def _result(kind: str, message: str, answer: str, steps: list[dict], reads: list[dict], line: Line,
            t0: float, clarification: str | None = None, rejected: list[dict] | None = None) -> dict:
    out: dict[str, Any] = {
        "architecture": kind,
        "answer": answer,
        "clarification": clarification,
        "reads": reads,
        "proposal": None,
        "rejected": rejected or [],
        "guarded": [],
        "latency_s": round(time.time() - t0, 2),
    }
    problems = guard.check(message, steps)
    if problems:
        # held back by the platform: nothing is proposed, the engineer is asked to be explicit
        out["guarded"] = steps
        names = ", ".join(s.name for s in line.stations)
        out["clarification"] = (
            " ".join(problems) + f" Quel poste voulez-vous modifier exactement ? Postes : {names}."
        )
        out["answer"] = "Aucune modification proposée : la demande doit nommer le poste concerné."
    elif steps:
        out["proposal"] = {"steps": steps, "impact": T.preview(line, steps)}
    return out


def ask_direct(line: Line, message: str, history: list[dict] | None = None) -> dict:
    t0 = time.time()
    msgs = [{"role": "system", "content": SYSTEM + "\n" + _context(line)}, *(history or []),
            {"role": "user", "content": message}]
    trial = line.clone()  # write calls are checked here, in order; the real line is never touched
    steps: list[dict] = []
    reads: list[dict] = []
    rejected: list[dict] = []
    answer = ""
    for _ in range(MAX_TURNS):
        try:
            msg = _call(msgs, tools=T.openai_tools(), tool_choice="auto")
        except ModelOutputError as e:  # malformed call: nothing is proposed, the engineer rephrases
            rejected.append({"tool": None, "args": {}, "error": "appel de fonction mal formé"})
            log.warning("malformed tool call: %s", e)
            return _result("direct", message, "Je n'ai pas pu préparer cette action. Pouvez-vous "
                           "reformuler votre demande ?", [], reads, line, t0, rejected=rejected)
        calls = msg.get("tool_calls") or []
        if not calls:
            answer = msg.get("content") or ""
            break
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
                if name not in T.BY_NAME:
                    raise T.ToolError(f"Fonction inconnue : {name}.")
                if T.is_write(name):
                    impact = T.execute(trial, name, args)
                    steps.append({"tool": name, "args": args})
                    result = {"statut": "proposition enregistrée, en attente de validation", **impact}
                else:
                    result = T.execute(line, name, args)
                    reads.append({"tool": name, "args": args, "result": result})
            except json.JSONDecodeError:
                args, result = {}, {"erreur": "arguments JSON invalides"}
                rejected.append({"tool": name, "args": args, "error": result["erreur"]})
            except T.ToolError as e:
                result = {"erreur": str(e)}
                rejected.append({"tool": name, "args": args, "error": str(e)})
            msgs.append({"role": "tool", "tool_call_id": c["id"],
                         "content": json.dumps(result, ensure_ascii=False)})
    if not answer:  # still calling functions after MAX_TURNS, or no text: answer from the facts
        answer = _phrase(message, reads, steps, rejected)
    return _result("direct", message, answer.strip(), steps, reads, line, t0, rejected=rejected)


def _phrase(message: str, reads: list[dict], steps: list[dict], rejected: list[dict]) -> str:
    """Second call without tools: the answer is written from what the platform actually returned."""
    facts = {
        "resultats": [r["result"] for r in reads],
        "propositions_en_attente_de_validation": steps,
        "appels_refuses": rejected,
    }
    try:
        msg = _call([
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Question : {message}\nFaits de la plateforme : "
             f"{json.dumps(facts, ensure_ascii=False)}\nRéponds sans appeler de fonction."},
        ])
    except ModelOutputError:  # the model tried to call a function anyway: state the facts plainly
        return _plain(reads, steps, rejected)
    return msg.get("content") or _plain(reads, steps, rejected)


def _plain(reads: list[dict], steps: list[dict], rejected: list[dict]) -> str:
    """Deterministic fallback answer, built only from platform results."""
    parts = []
    for r in reads:
        res = r["result"]
        if r["tool"] == "run_simulation":
            parts.append(f"Simulation sur {res['days']} jours : production moyenne {res['mean_output']}/jour "
                         f"(de {res['worst_day']} à {res['best_day']}), demande tenue "
                         f"{res['days_meeting_demand']} jours sur {res['days']}.")
        else:
            k = res["kpis"]
            parts.append(f"Takt {k['takt_s']} s, goulot {k['bottleneck']}, capacité "
                         f"{k['capacity_per_day']}/jour pour une demande de {k['demand_per_day']}.")
    if steps:
        parts.append(f"{len(steps)} modification(s) proposée(s), en attente de validation.")
    parts += [r["error"] for r in rejected]
    return " ".join(parts) or "Aucune action."


def ask_plan(line: Line, message: str, history: list[dict] | None = None) -> dict:
    t0 = time.time()
    msgs = [{"role": "system", "content": SYSTEM + "\n" + PLAN_INSTRUCTIONS + "\n" + _context(line)},
            *(history or []), {"role": "user", "content": message}]
    raw = _call(msgs, response_format={"type": "json_object"}).get("content") or "{}"
    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        return _result("plan", message, "Réponse du modèle illisible, aucune action.", [], [], line, t0)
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
    return _result("plan", message, answer.strip(), steps, reads, line, t0,
                   clarification=plan.get("clarification"), rejected=rejected)


ARCHITECTURES = {"direct": ask_direct, "plan": ask_plan}
