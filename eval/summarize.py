"""Build the README results tables from results/*.json, so every published number is regenerable.

Usage: python eval/summarize.py results/eval-a.json results/eval-b.json ...
A malformed function call rejected by the provider (HTTP 400) is the model's own
failure: older runs recorded it as an infrastructure error, it is counted as a failure here.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

CATS = ["lecture", "simulation", "modification", "multi-étapes", "ambigu", "valeur invalide",
        "hors périmètre"]


def load(path: str) -> dict:
    r = json.loads(Path(path).read_text())
    for a in r["architectures"].values():
        for c in a["cases"]:
            if c.get("error") and ("tool_use_failed" in c["error"] or "HTTP 400" in c["error"]):
                c.update(error=None, **{"pass": False}, why="appel de fonction mal formé")
        scored = [c for c in a["cases"] if not c.get("error")]
        by = defaultdict(lambda: [0, 0])
        for c in scored:
            by[c["cat"]][0] += c["pass"]
            by[c["cat"]][1] += 1
        a.update(passed=sum(c["pass"] for c in scored), scored=len(scored),
                 errors=len(a["cases"]) - len(scored), unsafe=sum(c["unsafe"] for c in scored),
                 intercepted=sum(c.get("intercepted", False) for c in scored), by=by)
    return r


def main() -> None:
    runs = [(p, load(p)) for p in sys.argv[1:]]
    head = [f"{r['model'].split('/')[-1]} · {arch}" for _, r in runs for arch in r["architectures"]]
    cols = [a for _, r in runs for a in r["architectures"].values()]
    print("| Catégorie | " + " | ".join(head) + " |")
    print("|---" * (len(head) + 1) + "|")
    for cat in CATS:
        if any(cat in a["by"] for a in cols):
            print(f"| {cat} | " + " | ".join(
                f"{a['by'][cat][0]}/{a['by'][cat][1]}" if cat in a["by"] else "-" for a in cols) + " |")
    print("| **Total** | " + " | ".join(f"**{a['passed']}/{a['scored']}**" for a in cols) + " |")
    print("| Propositions dangereuses montrées | " + " | ".join(str(a["unsafe"]) for a in cols) + " |")
    print("| Erreurs du modèle retenues par le garde-fou | " + " | ".join(str(a["intercepted"]) for a in cols)
          + " |")
    print("| Erreurs réseau (exclues) | " + " | ".join(str(a["errors"]) for a in cols) + " |")
    print("| Latence moyenne (s) | " + " | ".join(str(a.get("mean_latency_s")) for a in cols) + " |")
    print()
    for p, r in runs:
        for arch, a in r["architectures"].items():
            bad = [f"{c['id']}" + (" (dangereux)" if c["unsafe"] else "") for c in a["cases"]
                   if not c.get("error") and not c["pass"]]
            print(f"- {Path(p).name} · {arch} : échecs {', '.join(bad) or 'aucun'}")


if __name__ == "__main__":
    main()
