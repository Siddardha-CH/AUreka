"""Run the robustness lab on the local data package and save outputs/robustness.json."""
import json
from pathlib import Path

import sys

from app.lab.robustness import run_lab

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    res = run_lab(ROOT / "data" / "uc2")
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "outputs" / "robustness.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in res["results"]:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']:22} {r['seconds']:6}s  {r['expected']}" + (f"  [{r['error']}]" if r["error"] else ""))
    print(f"{res['passed']}/{res['total']} scenarios handled correctly")
