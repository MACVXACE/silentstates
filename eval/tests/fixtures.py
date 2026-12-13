"""Synthetic evaluation fixtures (not real bulletin data). Every value is invented for testing the scorer.

Expected values are hand-computed in the comments and in EXPECTED; eval/eval.py --selftest and
eval/tests/test_eval.py both assert them.
"""
import csv
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PDF_A = "a" * 64
PDF_B = "b" * 64
PDF_C = "c" * 64  # IRR row
SECRET = "ZZSECRETDISTRICT"  # appears only in held-out labels; must never be printed by --all / check_gt

DRAW = [("irr", PDF_C, 2025, 1, 4, 1, "c.pdf"), ("holdout", PDF_A, 2025, 10, 3, 1, "a.pdf"),
        ("holdout", PDF_B, 2025, 11, 5, 2, "b.pdf")]

K1_HDR = ["pdf_sha256", "file", "page", "k", "n_human", "uid", "state", "district", "disease_raw", "cases", "deaths",
          "date_start", "date_reported"]
ERA = ["ERA1_investigate_or_deploy", "ERA2_epi_analysis_risk_assessment", "ERA3_lab_confirmation",
       "ERA4_case_mgmt_ipc", "ERA5_community_countermeasures", "ERA6_risk_comm_engagement",
       "ERA7_coordination_mechanism"]

# Held-out labels.
L1 = dict(pdf_sha256=PDF_A, file="a.pdf", page=3, k=1, n_human="", uid="KL/TSR/2025/10/5", state="Kerala",
          district="Thrissur", disease_raw="Acute Diarrhoeal Disease", cases="12", deaths="0",
          date_start="2025-03-01", date_reported="2025-03-04")
L2 = dict(pdf_sha256=PDF_B, file="b.pdf", page=5, k=2, n_human="", uid="MH/PUN/2025/11/9", state="Maharashtra",
          district=SECRET, disease_raw="Dengue", cases="3", deaths="", date_start="2025-03-10", date_reported="")
G1 = {**{a: "0" for a in ERA}, "ERA1_investigate_or_deploy": "1", "ERA3_lab_confirmation": "1"}
G2 = {**{a: "0" for a in ERA}, "ERA1_investigate_or_deploy": "1"}


def prov(pdf, page):
    return json.dumps({"pdf_sha256": pdf, "pdf_url": "https://idsp.mohfw.gov.in/x.pdf", "page": page,
                       "page_anchor": f"https://idsp.mohfw.gov.in/x.pdf#page={page}", "bulletin_year": 2025,
                       "epi_week_first": 10, "epi_week_last": 10})


# ours: L1 8/8 (district has extra whitespace: still exact after collapse); L2 7/8: `uid` is null (unparsed) but
# uid_raw holds the printed UID, which is scored for every arm (eval.pred_value); the disease is wrong. -> 15/16
OURS = [
    dict(row_id="r1", uid="KL/TSR/2025/10/5", uid_raw="KL/TSR/2025/10/5", state="Kerala", district="Thrissur  ",
         disease_raw="Acute Diarrhoeal Disease", cases="12", deaths="0", date_start="2025-03-01",
         date_reported="2025-03-04", provenance=prov(PDF_A, 3)),
    dict(row_id="r2", uid="", uid_raw="MH/PUN/2025/11/ 9", state="Maharashtra", district=SECRET,
         disease_raw="Dengue Fever", cases="3", deaths="", date_start="2025-03-10", date_reported="",
         provenance=prov(PDF_B, 5)),
    dict(row_id="r3", uid="KL/TSR/2025/10/6", uid_raw="KL/TSR/2025/10/6", state="Kerala", district="X",
         disease_raw="Y", cases="1", deaths="0", date_start="2025-03-01", date_reported="2025-03-02",
         provenance=prov(PDF_A, 3)),
]
BASE_HDR = ["pdf_sha256", "page", "uid_raw", "uid", "state", "district", "disease_raw", "cases", "deaths",
            "date_start", "date_reported"]
# naive_default: L1 8/8 (raw d-m-yyyy / d-m-yy dates normalise; state casefolds), L2 unmatched 0/8 -> 8/16 = 0.5
NAIVE_DEFAULT = [dict(pdf_sha256=PDF_A, page=3, uid_raw="KL/TSR/2025/10/5", uid="KL/TSR/2025/10/5", state="KERALA",
                      district="Thrissur", disease_raw="Acute Diarrhoeal Disease", cases="12", deaths="0",
                      date_start="01-03-2025", date_reported="04-03-25")]
# naive_tuned: L1 7/8 (start date "01-03-2O25" has a letter O: not repaired); L2 8/8 (a line-split date
# "10/03/20 25" IS normalised for every arm) -> 15/16 = 0.9375
NAIVE_TUNED = [dict(NAIVE_DEFAULT[0], date_start="01-03-2O25"),
               dict(pdf_sha256=PDF_B, page=5, uid_raw="MH/PUN/2025/11/9", uid="MH/PUN/2025/11/9", state="Maharashtra",
                    district=SECRET, disease_raw="dengue", cases="3", deaths="", date_start="10/03/20 25",
                    date_reported="")]
# rules: r1 misses ERA3 (6/7), r2 7/7 -> 13/14 = 0.9286. llm: only r1 predicted -> 1 missing row.
RULES = [("r1", {**{a: 0 for a in ERA}, "ERA1_investigate_or_deploy": 1}),
         ("r2", {**{a: 0 for a in ERA}, "ERA1_investigate_or_deploy": 1})]
LLM = [("r1", {**{a: 0 for a in ERA}, "ERA1_investigate_or_deploy": 1, "ERA3_lab_confirmation": 1})]

EXPECTED = {"k1_ours": 0.9375, "k1_naive_default": 0.5, "k1_naive_tuned": 0.9375, "k3_rules_acc": 0.9286,
            "k3_llm_missing": 1}


def split_md(draw):
    lines = "set,pdf_sha256,bulletin_year,epi_week,page,k\n" + "".join(
        f"{s},{p},{y},{w},{pg},{k}\n" for s, p, y, w, pg, k, _ in draw)
    h = hashlib.sha256(lines.encode()).hexdigest()
    look = "\n".join(f"| {s} | {y} wk{w} | {pg} | {k} | `{f}` |" for s, p, y, w, pg, k, f in draw)
    return (f"# SPLIT (fixture)\n\n```csv\n{lines}```\n\n**sha256(draw list) = `{h}`**\n\n"
            f"| set | bulletin | page | k | file |\n|---|---|---|---|---|\n{look}\n")


def _write(path, header, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def forms(rows, method):
    return [{"row_id": rid, "method": method, "early_response_actions": json.dumps(
        [{"action_id": a, "status": "evidenced_in_text" if v[a] else "not_evidenced"} for a in ERA])}
        for rid, v in rows]


def build(tmp):
    tmp = Path(tmp)
    gt, out = tmp / "ground_truth", tmp / "outputs"
    gt.mkdir()
    out.mkdir()
    (tmp / "eval").mkdir()
    shutil.copy(ROOT / "schema.json", tmp / "schema.json")
    (gt / "SPLIT.md").write_text(split_md(DRAW))
    (tmp / "data").mkdir()
    _write(tmp / "data" / "manifest.csv", ["sha256", "file"],
           [{"sha256": p, "file": f} for _, p, *_r, f in DRAW])
    _write(gt / "k1_rows.csv", K1_HDR, [L1, L2])
    _write(gt / "k3_actions.csv", K1_HDR[:5] + ["uid"] + ERA,
           [{**{k: L1[k] for k in K1_HDR[:6]}, **G1}, {**{k: L2[k] for k in K1_HDR[:6]}, **G2}])
    irr = dict(pdf_sha256=PDF_C, file="c.pdf", page=4, k=1, n_human="", uid="GJ/AMD/2025/1/1", state="Gujarat",
               district="Ahmedabad", disease_raw="Cholera", cases="2", deaths="0", date_start="2025-01-01",
               date_reported="2025-01-03", **{a: "0" for a in ERA})
    _write(gt / "varun_irr.csv", K1_HDR + ERA, [irr])
    _write(out / "outbreaks.csv", list(OURS[0]), OURS)
    _write(out / "naive_default.csv", BASE_HDR, NAIVE_DEFAULT)
    _write(out / "naive_tuned.csv", BASE_HDR, NAIVE_TUNED)
    _write(out / "records_717.csv", ["row_id", "method", "early_response_actions"], forms(RULES, "rules"))
    _write(out / "llm_717.csv", ["row_id", "method", "early_response_actions"], forms(LLM, "llm"))
    (out / "ablation.json").write_text(json.dumps({"cost_usd": 0.01}))
    _write(out / "week_headers.csv", ["pdf_sha256", "header_submitted_incl_nil", "header_nil"], [])
    (out / "numbers.json").write_text(json.dumps({"rows_total": 3, "k1_ours": None}))
    return {"root": tmp, "gt": gt, "outputs": out}
