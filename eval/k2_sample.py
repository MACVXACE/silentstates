"""Seeded K2 hand-check sample (PREREG §1 K2: "Zainab verifies the header values on 10 seeded bulletins").

    python eval/k2_sample.py            # writes ground_truth/k2_headers.csv if absent; re-runs only compare

PREREG fixes the size (10) but not the seed or frame. Choices, made before any header value was looked at:
- SEED = 20261212 (the PREREG §0 seed), Python random.Random, sample() over the manifest order.
- Frame = every manifest bulletin EXCEPT the 25 SPLIT.md PDFs (so the hand check never opens a held-out PDF) and
  the 6 golden/excluded PDFs (already hand-inspected by Lane A).
- The selection uses data/manifest.csv only; parser outputs are not read, so the sample cannot depend on them.
The human fills header_submitted_incl_nil and header_nil from page 1 of each PDF, plus checked_by.
"""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_gt  # noqa: E402
import common as C  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SEED = 20261212
N = 10
COLS = ["pdf_sha256", "file", "bulletin_year", "epi_week", "page1_url", "header_submitted_incl_nil", "header_nil",
        "checked_by"]


def draw(manifest_rows, split_shas):
    frame = [r for r in manifest_rows if r["sha256"] not in split_shas and r["file"] not in check_gt.EXCLUDED_FILES]
    return random.Random(SEED).sample(frame, N), len(frame)


def main():
    _, man = C.read_csv(ROOT / "data" / "manifest.csv")
    split = {r["pdf_sha256"] for r in C.load_split(ROOT / "ground_truth" / "SPLIT.md")}
    picked, n_frame = draw(man, split)
    rows = [{"pdf_sha256": r["sha256"], "file": r["file"], "bulletin_year": r["bulletin_year"],
             "epi_week": r["epi_week_last"], "page1_url": r["url"].split("#")[0] + "#page=1"} for r in picked]
    path = ROOT / "ground_truth" / "k2_headers.csv"
    if path.exists():
        _, have = C.read_csv(path)
        same = [h["pdf_sha256"] for h in have] == [r["pdf_sha256"] for r in rows]
        print(f"k2_sample: {path.name} exists; not overwritten; reproduced draw is {'IDENTICAL' if same else 'DIFFERENT'}")
        return 0 if same else 1
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"k2_sample: frame {n_frame} bulletins; wrote {N} to {path.name} (seed {SEED})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
