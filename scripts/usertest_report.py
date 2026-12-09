"""Summarise user-test sessions stored by the app into a markdown table.

Usage: python scripts/usertest_report.py [lda.db]  -> paste into docs/03-test-utilisateurs.md
"""

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lda.store import Store  # noqa: E402


def main() -> None:
    runs = Store(sys.argv[1] if len(sys.argv) > 1 else "lda.db").usertests()
    if not runs:
        print("Aucune séance enregistrée.")
        return
    print(f"{len(runs)} participants\n")
    print("| Tâche | Mode | Réussite | Temps médian (s) | Messages (moy.) |")
    print("|---|---|---|---|---|")
    groups = defaultdict(list)
    for r in runs:
        for t in r["tasks"]:
            groups[(t["id"], t["mode"])].append(t)
    for (tid, mode), ts in sorted(groups.items()):
        secs = sorted(t["seconds"] for t in ts)
        print(f"| {tid} | {mode} | {sum(t['success'] for t in ts)}/{len(ts)} | {secs[len(secs) // 2]} | "
              f"{sum(t['messages'] for t in ts) / len(ts):.1f} |")
    print("\n| Question | Moyenne (1-5) |\n|---|---|")
    labels = {"q1": "Impact compris avant validation", "q2": "Confiance", "q3": "Mode guidé utile"}
    for q, label in labels.items():
        vals = [r["answers"].get(q) for r in runs if r["answers"].get(q)]
        print(f"| {label} | {sum(vals) / len(vals):.1f} (n={len(vals)}) |" if vals else f"| {label} | - |")
    print("\nCommentaires :")
    for r in runs:
        if r["answers"].get("q4"):
            print(f"- {r['participant']} : {r['answers']['q4']}")


if __name__ == "__main__":
    main()
