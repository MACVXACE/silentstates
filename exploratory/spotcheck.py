"""Human spot check of the timeline extractor (eval/ADDENDUM_TIMELINE.md). Text-only: no PDF needed.

    python -m exploratory.spotcheck draw    # writes exploratory/timeline_spotcheck.csv (40 items, blank human columns)
    python -m exploratory.spotcheck score   # reads the filled sheet -> precision with Wilson 95% CIs, pass/fail

The draw excludes every row from the 25 SPLIT bulletins and the golden pages, so the K1/K3 holdout stays untouched.
"""
import csv
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = 20261213
N = 40
SHEET = ROOT / "exploratory" / "timeline_spotcheck.csv"
HUMAN = ["date_correct", "type_correct", "correct_type_if_wrong", "checker", "notes"]
PASS_DATE, PASS_TYPE = 0.95, 0.80


def excluded_pdfs():
    names = set(re.findall(r"[0-9A-Za-z_-]{12,}\.pdf", (ROOT / "ground_truth" / "SPLIT.md").read_text()))
    golden = (ROOT / "tests" / "golden" / "README.md")
    if golden.exists():
        names |= set(re.findall(r"[0-9A-Za-z_-]{12,}\.pdf", golden.read_text()))
    return names


def draw():
    if SHEET.exists():
        sys.exit(f"{SHEET} exists; not overwritten (the draw is fixed once).")
    ex = excluded_pdfs()
    ms = [m for m in csv.DictReader(open(ROOT / "outputs" / "timeline_evidence.csv", encoding="utf-8"))
          if m["in_window"] == "true" and m["page_anchor"].split("#")[0].rsplit("/", 1)[-1] not in ex]
    ms.sort(key=lambda m: (m["row_id"], int(m["quote_start"]), m["date_text"]))
    pick = random.Random(SEED).sample(ms, N)
    cols = ["item", "row_id", "date_text", "extracted_date", "extracted_type", "quote", "page_anchor"] + HUMAN
    with open(SHEET, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for i, m in enumerate(pick, 1):
            w.writerow({"item": i, "row_id": m["row_id"], "date_text": m["date_text"], "extracted_date": m["date"],
                        "extracted_type": m["event_type"], "quote": m["quote"], "page_anchor": m["page_anchor"],
                        **{h: "" for h in HUMAN}})
    digest = hashlib.sha256(SHEET.read_bytes()).hexdigest()
    print(f"drew {N} of {len(ms)} eligible mentions (seed {SEED}); sheet sha256 {digest}")


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


def score(numbers=ROOT / "outputs" / "numbers.json"):
    rows = list(csv.DictReader(open(SHEET, encoding="utf-8")))
    done = [r for r in rows if r["date_correct"] in ("0", "1") and r["type_correct"] in ("0", "1")]
    if len(done) < len(rows):
        print(f"spot check: {len(done)}/{len(rows)} items checked; not scored until complete")
        return 1
    kd = sum(r["date_correct"] == "1" for r in done)
    kt = sum(r["type_correct"] == "1" for r in done)
    n = len(done)
    out = {"tl_spot_n": n, "tl_spot_date_precision": round(kd / n, 3), "tl_spot_date_ci": wilson(kd, n),
           "tl_spot_type_precision": round(kt / n, 3), "tl_spot_type_ci": wilson(kt, n),
           "tl_spot_pass": kd / n >= PASS_DATE and kt / n >= PASS_TYPE}
    nums = json.loads(Path(numbers).read_text())
    nums.update(out)
    Path(numbers).write_text(json.dumps(nums, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit(draw() if cmd == "draw" else score() if cmd == "score" else print(__doc__) or 2)
