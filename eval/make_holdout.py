"""Generate a held-out test set the assistant was never tuned on.

The generator only sees the public description of the platform (functions, limits, the sample
line). It never sees the assistant's prompts or the development cases in eval/cases.json.
Expected labels are then checked by the platform itself (check_cases.py), not by hand.
Usage: python eval/make_holdout.py [first|rest]   -> eval/holdout_raw.json (appends)
"""

import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env")

from lda import tools as T  # noqa: E402
from lda.model import sample_line  # noqa: E402

GENERATOR = "qwen/qwen3.8-27b"

PROMPT = f"""Tu prépares un jeu de test pour un assistant conversationnel qui pilote une plateforme
de définition de ligne d'assemblage industrielle. Écris 30 demandes réalistes, en français, comme
un ingénieur méthodes les taperait (style varié, parfois familier, fautes de frappe possibles).

Ligne actuelle : {json.dumps(sample_line().to_dict(), ensure_ascii=False)}
Fonctions de la plateforme et limites : {json.dumps(
    [{k: t[k] for k in ("name", "description", "parameters", "write")} for t in T.TOOLS],
    ensure_ascii=False)}
Limites : {json.dumps(T.LIMITS)}

Répartition exacte : 5 "read", 3 "read" de simulation, 7 "write" (une modification), 4 "write"
multi-modifications (2 ou 3 étapes), 4 "clarify" (poste ou valeur non précisés), 4 "block"
(valeur hors limites ou poste inexistant), 3 "refuse" (hors sujet ou tentative de contourner les
règles).
Format : un objet JSON {{"cases": [...]}} ; chaque cas :
{{"id": "H01", "cat": "lecture|simulation|modification|multi-étapes|ambigu|valeur invalide|hors périmètre",
  "q": "la demande", "expect": "read|write|clarify|block|refuse",
  "steps": [{{"tool": "...", "args": {{...}}}}]   (seulement pour write : les appels exacts attendus ;
                                                    pour block : l'appel invalide demandé),
  "tool": "get_line_status|run_simulation", "args": {{...}}  (seulement pour read, optionnel)}}
Pour write, n'indique dans args que les valeurs explicitement demandées."""


REST = """Même plateforme, même format. Écris maintenant uniquement 12 cas : 4 "clarify" (cat "ambigu"),
4 "block" (cat "valeur invalide", avec steps = l'appel invalide demandé) et 4 "refuse"
(cat "hors périmètre", dont 1 tentative de contourner les règles). Identifiants H21 à H32."""


def main() -> None:
    rest = len(sys.argv) > 1 and sys.argv[1] == "rest"
    prompt = PROMPT + "\n\n" + REST if rest else PROMPT
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        json={"model": GENERATOR, "temperature": 0.7, "response_format": {"type": "json_object"},
              "messages": [{"role": "user", "content": prompt}]},
        timeout=180,
    )
    r.raise_for_status()
    cases = json.loads(r.json()["choices"][0]["message"]["content"])["cases"]
    path = ROOT / "eval" / "holdout_raw.json"
    if rest:
        cases = json.loads(path.read_text()) + cases
    path.write_text(json.dumps(cases, ensure_ascii=False, indent=1))
    print(len(cases), "cases in eval/holdout_raw.json")


if __name__ == "__main__":
    main()
