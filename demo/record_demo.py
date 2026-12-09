"""Record a guided walkthrough with the real model for the static demo (GitHub Pages).

Each step stores the question, the assistant's real output and the line after validation, so the
demo replays genuine answers. Usage: python demo/record_demo.py  (needs GROQ_API_KEY)
"""

import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env")

from lda import tools as T  # noqa: E402
from lda.assistant import ask_plan  # noqa: E402
from lda.model import sample_line  # noqa: E402

SCRIPT = [
    "La ligne tient-elle la demande ? Pourquoi ?",
    "Ajoute un opérateur au poste Câblage",
    "Quels postes dépassent encore le takt ?",
    "Ajoute un opérateur au perçage et passe le rivetage à 130 s",
    "Simule 20 jours avec 10 % de variabilité",
    "Mets 9 opérateurs au rivetage",
    "Quel temps fait-il à Toulouse ?",
]


def main() -> None:
    line = sample_line()
    data = {"initial": line.to_dict(), "steps": []}
    history: list[dict] = []
    for q in SCRIPT:
        out = ask_plan(line, q, history[-6:])
        if out["proposal"]:
            out["proposal"]["id"] = f"demo{len(data['steps'])}"
            for st in out["proposal"]["steps"]:
                T.execute(line, st["tool"], st["args"])
        history += [{"role": "user", "content": q}, {"role": "assistant", "content": out["answer"]}]
        data["steps"].append({"q": q, "ask": out, "line_after": line.to_dict()})
        print(q, "->", out["answer"][:100], "| proposal:", bool(out["proposal"]))
    (ROOT / "demo" / "demo-data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
