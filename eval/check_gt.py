"""Ground-truth integrity checker (Lane B, PLAYBOOK B1/B4).

    python eval/check_gt.py                     # structure + completeness of IRR and held-out K1 labels (strict)
    python eval/check_gt.py --k3                # also the held-out K3 action labels (105 decisions)
    python eval/check_gt.py --allow-pending     # structure only; unlabelled cells are reported, not errors
    python eval/check_gt.py --write-templates   # create missing blank label files with coordinates from SPLIT.md

Blinding: this script NEVER prints a label value. Messages name a file, a coordinate (bulletin/page/k) and a field.
It cannot prove that two annotators worked independently; it only checks what files can show.

Files (column contracts):
- ground_truth/varun_irr.csv, ground_truth/zainab_irr.csv : COORD + 8 K1 fields + 7 ERA (0/1)  — 10 IRR rows
- ground_truth/k1_rows.csv                               : COORD + 8 K1 fields                   — 15 holdout rows
- ground_truth/k3_actions.csv                            : COORD + uid + 7 ERA (0/1)             — 15 holdout rows
COORD = pdf_sha256, file, page, k, n_human.

Checks: SPLIT.md hash; coordinates == the SPLIT set (no extra, missing or duplicated rows; IRR and holdout disjoint;
no golden/excluded PDF); pdf_sha256 + file agree with data/manifest.csv; value formats (ISO dates, non-negative
integer counts, canonical jurisdiction names from schema.json, ERA in {0,1}); n_human wrap rule (n_human < k).
Exit 0 when there are no errors (and, unless --allow-pending, every required cell is filled).
"""
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
K1_COLUMNS = C.COORD_COLS + C.K1_FIELDS
K3_COLUMNS = C.COORD_COLS + ["uid"] + C.ERA_IDS
# Excluded from the draw by scripts/draw_split.py (golden pages + Kurnool fixture), listed in SPLIT.md.
EXCLUDED_FILES = {
    "34745966901755506823.pdf", "805895871763230500.pdf", "86962910081768972316.pdf",
    "84687716011771571627.pdf", "24052485791772688905.pdf", "97147592791774331421.pdf",
}
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
INT_RE = re.compile(r"^\d+$")

FILES = {
    "varun_irr": ("varun_irr.csv", "irr", C.LABEL_COLUMNS),
    "zainab_irr": ("zainab_irr.csv", "irr", C.LABEL_COLUMNS),
    "k1_rows": ("k1_rows.csv", "holdout", K1_COLUMNS),
    "k3_actions": ("k3_actions.csv", "holdout", K3_COLUMNS),
}


def jurisdictions(schema_path):
    s = json.loads(Path(schema_path).read_text())
    return set(s["$defs"]["jurisdiction"]["enum"])


def manifest_index(path):
    if not Path(path).exists():
        return None
    _, rows = C.read_csv(path)
    return {r["sha256"]: r["file"] for r in rows}


def check_value(field, v, juris):
    """-> None if OK, 'pending' if blank and required, or an error code (never the value)."""
    v = v.strip()
    if field in C.ERA_IDS:
        return None if v in ("0", "1") else ("pending" if v == "" else "era_not_0_or_1")
    if field in C.DATE_FIELDS:
        if v == "":
            # Blank is legitimate: the late-reported table has no Date of Reporting column, and a source cell can be
            # empty. It is therefore not 'pending'; the annotation guide requires a blank only where the PDF is blank.
            return None
        if not ISO_RE.match(v):
            return "date_not_iso"
        try:
            date.fromisoformat(v)
        except ValueError:
            return "date_invalid"
        return None
    if field in C.INT_FIELDS:
        if v == "":
            return None  # blank in the source; see guide
        return None if INT_RE.match(v) else "count_not_integer_warning"
    if field == "state":
        if v == "":
            return "pending"
        return None if v in juris else "state_not_canonical"
    if field == "uid":
        if v == "":
            return "pending"
        return "uid_contains_whitespace" if re.search(r"\s", v) else None
    if field in ("district", "disease_raw"):
        return "pending" if v == "" else None
    return None


def check_file(name, gt_dir, split, juris, manifest):
    """-> dict(status, rows, complete, errors[list of str], warnings[list], pending int)."""
    fname, want_set, columns = FILES[name]
    path = Path(gt_dir) / fname
    res = {"file": fname, "status": "missing", "rows": 0, "complete": 0, "errors": [], "warnings": [], "pending": 0}
    if not path.exists():
        return res
    header, rows = C.read_csv(path)
    res["status"] = "present"
    res["rows"] = len(rows)
    if header != columns:
        res["errors"].append(f"{fname}: header differs from the column contract ({len(header)} vs {len(columns)} columns)")
        return res
    expected = {C.coord_key(r): r for r in split if r["set"] == want_set}
    other = {C.coord_key(r) for r in split if r["set"] != want_set}
    seen = set()
    for i, r in enumerate(rows, 2):
        try:
            key = C.coord_key(r)
        except (ValueError, KeyError):
            res["errors"].append(f"{fname}:{i}: unreadable coordinate")
            continue
        where = f"{fname}:{i} (page {key[1]}, k {key[2]})"
        if key in other:
            res["errors"].append(f"{where}: coordinate belongs to the other split set (leakage)")
            continue
        if key not in expected:
            res["errors"].append(f"{where}: coordinate not in SPLIT.md {want_set} set")
            continue
        if key in seen:
            res["errors"].append(f"{where}: duplicated coordinate")
            continue
        seen.add(key)
        base = Path(r["file"].strip()).name  # varun_irr.csv stores data/raw/<file>; compare the file name
        if base != expected[key]["file"]:
            res["errors"].append(f"{where}: file name disagrees with SPLIT.md")
        if base in EXCLUDED_FILES:
            res["errors"].append(f"{where}: golden/excluded PDF")
        if manifest is not None and manifest.get(key[0]) != base:
            res["errors"].append(f"{where}: pdf_sha256/file pair not in data/manifest.csv")
        nh = r["n_human"].strip()
        if nh:
            if not INT_RE.match(nh) or int(nh) < 1:
                res["errors"].append(f"{where}: n_human not a positive integer")
            elif int(nh) >= key[2]:
                res["errors"].append(f"{where}: n_human set although the page has >= k rows (SPLIT wrap rule)")
        row_pending = 0
        for f in columns[len(C.COORD_COLS):]:
            code = check_value(f, r[f], juris)
            if code == "pending":
                row_pending += 1
            elif code and code.endswith("_warning"):
                res["warnings"].append(f"{where}: {f} {code}")
            elif code:
                res["errors"].append(f"{where}: {f} {code}")
        res["pending"] += row_pending
        res["complete"] += row_pending == 0
    for key in expected.keys() - seen:
        res["errors"].append(f"{fname}: missing SPLIT coordinate page {key[1]}, k {key[2]}")
    return res


def cross_check_uids(gt_dir, out):
    """k3_actions.csv must name the same UID as k1_rows.csv at each coordinate (both filled). Prints no value."""
    p1, p3 = Path(gt_dir) / "k1_rows.csv", Path(gt_dir) / "k3_actions.csv"
    if not (p1.exists() and p3.exists()):
        return 0
    _, r1 = C.read_csv(p1)
    _, r3 = C.read_csv(p3)
    try:
        u1 = {C.coord_key(r): C.norm_uid(r["uid"]) for r in r1}
        bad = [C.coord_key(r) for r in r3 if C.norm_uid(r["uid"]) and u1.get(C.coord_key(r))
               and C.norm_uid(r["uid"]) != u1[C.coord_key(r)]]
    except (KeyError, ValueError):
        return 0  # structural problems are already reported per file
    for k in bad:
        out(f"    k3_actions.csv (page {k[1]}, k {k[2]}): uid differs from k1_rows.csv at the same coordinate")
    return len(bad)


def write_templates(gt_dir, split):
    """Create blank label files (coordinates only) for those that do not exist. Never overwrites."""
    made = []
    for name, (fname, want_set, columns) in FILES.items():
        path = Path(gt_dir) / fname
        if path.exists() or name == "varun_irr":
            continue
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
            w.writeheader()
            for r in split:
                if r["set"] == want_set:
                    w.writerow({"pdf_sha256": r["pdf_sha256"], "file": r["file"], "page": r["page"], "k": r["k"]})
        made.append(fname)
    return made


def run(gt_dir, split_path, schema_path, manifest_path, want_k3, allow_pending, templates=False, out=print):
    errors = 0
    try:
        split = C.load_split(split_path)
    except C.SplitError as e:
        out(f"FAIL {e}")
        return 1
    n_irr = sum(r["set"] == "irr" for r in split)
    n_hold = sum(r["set"] == "holdout" for r in split)
    bad = [r for r in split if r["file"] in EXCLUDED_FILES]
    pdfs = [r["pdf_sha256"] for r in split]
    out(f"split: SPLIT.md hash OK; {n_irr} irr + {n_hold} holdout; distinct PDFs {len(set(pdfs))}/{len(pdfs)}; "
        f"excluded PDFs drawn {len(bad)}")
    if bad or len(set(pdfs)) != len(pdfs):
        errors += 1
    if templates:
        made = write_templates(gt_dir, split)
        out(f"templates: created {', '.join(made) if made else 'none (all exist)'}")
    juris = jurisdictions(schema_path)
    manifest = manifest_index(manifest_path)
    if manifest is None:
        out("WARN data/manifest.csv not found; pdf_sha256/file pairs not cross-checked")
    names = ["varun_irr", "zainab_irr", "k1_rows"] + (["k3_actions"] if want_k3 else [])
    for name in names:
        res = check_file(name, gt_dir, split, juris, manifest)
        want = n_irr if FILES[name][1] == "irr" else n_hold
        if res["status"] == "missing":
            tag = "PENDING" if allow_pending else "FAIL"
            out(f"{tag} {res['file']}: missing")
            errors += 0 if allow_pending else 1
            continue
        incomplete = res["complete"] < want
        tag = "FAIL" if res["errors"] or (incomplete and not allow_pending) else ("PENDING" if incomplete else "OK")
        out(f"{tag:7} {res['file']}: {res['rows']} rows, {res['complete']}/{want} fully labelled, "
            f"{res['pending']} blank required cells, {len(res['errors'])} errors, {len(res['warnings'])} warnings")
        for m in res["errors"] + res["warnings"]:
            out(f"    {m}")
        errors += len(res["errors"]) + (1 if incomplete and not allow_pending else 0)
    errors += cross_check_uids(gt_dir, out) if want_k3 else 0
    out(f"check_gt: {'OK' if errors == 0 else f'{errors} problem(s)'}")
    return 0 if errors == 0 else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gt", default=str(ROOT / "ground_truth"))
    ap.add_argument("--split", default=str(ROOT / "ground_truth" / "SPLIT.md"))
    ap.add_argument("--schema", default=str(ROOT / "schema.json"))
    ap.add_argument("--manifest", default=str(ROOT / "data" / "manifest.csv"))
    ap.add_argument("--k3", action="store_true", help="also check ground_truth/k3_actions.csv")
    ap.add_argument("--allow-pending", action="store_true")
    ap.add_argument("--write-templates", action="store_true")
    a = ap.parse_args(argv)
    return run(a.gt, a.split, a.schema, a.manifest, a.k3, a.allow_pending, a.write_templates)


if __name__ == "__main__":
    sys.exit(main())
