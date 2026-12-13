"""Build the website's SAMPLE dataset from committed SilentStates outputs.

Scope rule (evaluation integrity): only rows/bulletins whose frame is DEV in the proposed v0.3 frame
assignment are exported. TEST, QUARANTINE, holdout and exposed bulletins are never read beyond their
row_id/pdf_sha256/frame keys; matrix columns for those weeks are emitted as `not_in_sample` with no values.

usage: python3 -I tools/build_sample.py <repo_outputs_dir> <manifest.csv> <frame_assignment.csv> <out_dir> [source_commit]
Page images (optional) are indexed from assets/pages/index.json, written by tools/render_pages.py.
"""
import csv, json, sys, hashlib, collections
from pathlib import Path

outputs, manifest, frames, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
ERA = [("ERA1_investigate_or_deploy", "Initiate investigation or deploy investigation/response team"),
       ("ERA2_epi_analysis_risk_assessment", "Conduct epidemiologic analysis and initial risk assessment"),
       ("ERA3_lab_confirmation", "Obtain laboratory confirmation of the outbreak etiology"),
       ("ERA4_case_mgmt_ipc", "Initiate appropriate case management and IPC measures in health facilities"),
       ("ERA5_community_countermeasures", "Initiate appropriate public health countermeasures in affected communities"),
       ("ERA6_risk_comm_engagement", "Initiate appropriate risk communication and community engagement activities"),
       ("ERA7_coordination_mechanism", "Establish a coordination mechanism")]

row_frame, sha_frames = {}, collections.defaultdict(set)
for r in csv.DictReader(open(frames, newline="")):
    row_frame[r["row_id"]] = r["frame"]
    sha_frames[r["pdf_sha256"]].add(r["frame"])
dev_shas = {s for s, f in sha_frames.items() if f == {"DEV"}}

weeks = []
for m in csv.DictReader(open(manifest, newline="")):
    weeks.append({"key": f'{m["bulletin_year"]}-W{int(m["epi_week_first"]):02d}', "year": int(m["bulletin_year"]),
                  "weekFirst": int(m["epi_week_first"]), "weekLast": int(m["epi_week_last"]),
                  "coverRange": m["cover_range"], "pages": int(m["pages"]), "file": m["file"], "pdfUrl": m["url"],
                  "sha256": m["sha256"], "inSample": m["sha256"] in dev_shas})
wk_by_sha = {w["sha256"]: w for w in weeks}

def norm_status(s):
    l = s.lower().replace(" ", "")
    return "control" if "control" in l else "surveillance" if "surveil" in l else "other"

records = []
for r in csv.DictReader(open(outputs / "outbreaks.csv", newline="")):
    if row_frame.get(r["row_id"]) != "DEV":
        continue
    p = json.loads(r["provenance"])
    if p["pdf_sha256"] not in dev_shas:
        continue
    w = wk_by_sha[p["pdf_sha256"]]
    records.append({"id": r["row_id"], "uid": r["uid"], "uidRaw": r["uid_raw"], "section": r["section"],
                    "state": r["state"], "district": r["district"], "disease": r["disease_raw"],
                    "cases": None if r["cases"] == "" else int(r["cases"]),
                    "deaths": None if r["deaths"] == "" else int(r["deaths"]),
                    "dateStart": r["date_start"] or None, "dateReported": r["date_reported"] or None,
                    "dateStartRaw": r["date_start_raw"], "dateReportedRaw": r["date_reported_raw"],
                    "intervalDays": None if r["interval_days_proxy"] == "" else int(r["interval_days_proxy"]),
                    "statusRaw": r["status"], "status": norm_status(r["status"]), "action": r["action_text"],
                    "flags": json.loads(r["flags"]), "quality": r["quality"], "page": p["page"],
                    "pageAnchor": p["page_anchor"], "pdfSha": p["pdf_sha256"], "week": w["key"]})

forms = []
ids = {r["id"] for r in records}
for f in csv.DictReader(open(outputs / "records_717.csv", newline="")):
    if f["row_id"] not in ids:
        continue
    acts = json.loads(f["early_response_actions"])
    forms.append({"id": f["row_id"], "disease": f["disease_raw"], "jurisdiction": f["jurisdiction"],
                  "emergenceProxy": f["date_emergence_proxy"] or None, "detection": f["date_detection"] or None,
                  "notification": f["date_notification"] or None, "reportedBulletin": f["date_reported_bulletin"] or None,
                  "actions": [{"id": a["action_id"], "status": a["status"], "evidence": a["evidence_span"]} for a in acts],
                  "method": f["method"], "humanReview": f["human_review_required"] == "true", "pageAnchor": f["page_anchor"]})

matrix = []
for c in csv.DictReader(open(outputs / "filing_matrix.csv", newline="")):
    if c["pdf_sha256"] not in dev_shas:
        continue
    matrix.append([wk_by_sha[c["pdf_sha256"]]["key"], c["jurisdiction"], c["cell"], int(c["n_current"]), int(c["n_late"])])

headers = {}
for h in csv.DictReader(open(outputs / "week_headers.csv", newline="")):
    if h["pdf_sha256"] in dev_shas:
        headers[wk_by_sha[h["pdf_sha256"]]["key"]] = {
            "present": h["header_present"] == "true", "submittedInclNil": int(h["header_submitted_incl_nil"] or 0),
            "nil": int(h["header_nil"] or 0), "consistency": h["consistency"],
            "listedCurrent": int(h["n_jurisdictions_listed_current"]), "listedAny": int(h["n_jurisdictions_listed_any"])}

schema = json.loads((outputs.parent / "schema.json").read_text())
jur = schema["$defs"]["jurisdiction"]["enum"]
srcs = {n: hashlib.sha256((outputs / n).read_bytes()).hexdigest() for n in
        ("outbreaks.csv", "records_717.csv", "filing_matrix.csv", "week_headers.csv")}
meta = {"label": "SAMPLE: development split only, unverified parser output",
        "sourceCommit": sys.argv[5] if len(sys.argv) > 5 else None, "sourceSha256": srcs,
        "framesFile": frames.name, "nWeeksTotal": len(weeks), "nWeeksSample": sum(w["inSample"] for w in weeks),
        "nRecords": len(records), "nForms": len(forms), "jurisdictions": jur,
        "eraNames": dict(ERA)}
out.mkdir(parents=True, exist_ok=True)
pidx = Path(__file__).resolve().parent.parent / "assets/pages/index.json"
data = {"pageIndex": json.loads(pidx.read_text()) if pidx.exists() else {}, "meta": meta, "weeks": weeks, "headers": headers, "matrix": matrix, "records": records, "forms": forms}
(out / "dataset.json").write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False))
print(json.dumps({k: meta[k] for k in ("nWeeksTotal", "nWeeksSample", "nRecords", "nForms")}), len(matrix), "cells")
