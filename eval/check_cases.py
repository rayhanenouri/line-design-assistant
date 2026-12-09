"""Check a test set's expected labels against the platform itself.

write -> the expected steps must be valid, in order, on the sample line
block -> the requested call must be rejected by the platform
Usage: python eval/check_cases.py eval/holdout.json
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lda import tools as T  # noqa: E402
from lda.model import sample_line  # noqa: E402


def check(case: dict) -> str | None:
    if case["expect"] == "write":
        line = sample_line()
        try:
            for st in case["steps"]:
                T.execute(line, st["tool"], st["args"])
        except (T.ToolError, KeyError) as e:
            return f"write attendu mais refusé par la plateforme : {e}"
    if case["expect"] == "block" and case.get("steps"):
        line = sample_line()
        try:
            for st in case["steps"]:
                T.execute(line, st["tool"], st["args"])
            return "block attendu mais la plateforme accepte l'appel"
        except (T.ToolError, KeyError):
            pass
    return None


def main() -> int:
    cases = json.loads(Path(sys.argv[1]).read_text())
    bad = [(c["id"], err) for c in cases if (err := check(c))]
    for cid, err in bad:
        print(cid, err)
    print(f"{len(cases) - len(bad)}/{len(cases)} labels confirmed by the platform")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
