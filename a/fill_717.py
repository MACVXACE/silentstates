"""7-1-7 Assessment Tool pre-fills (A9).

    python -m a.fill_717 --in outputs/outbreaks.csv --template data/raw/717_assessment_tool_v2.docx --out outputs

Selection: rows with quality == clean (headline rule) AND (deaths >= 1 OR disease on TRIAGE_DISEASES).
records_717.csv and outputs/records_717/*.docx map 1:1, one form per selected row, so n_forms counts real forms.

Per form:
- Official template if it is present and its structure validates (page-1 Event name/location lines, milestone
  table with the 7 ERA rows as printed in v.2). Otherwise a replica whose page 1 is labelled REPLICA_LABEL.
- Page 1 is stamped STAMP and carries the row's page_anchor and pdf_sha256 (pdf_sha256 lives only in the .docx:
  schema form_717 has no such field and is frozen).
- Date of emergence = the bulletin's date of start (a proxy). Detection and notification are left blank
  (detection_separable = false) with "human review required". Action dates are left blank (dates are never read
  from the Comments column); the narrative column quotes the rules arm's verbatim evidence span or says the action
  is not mentioned in the bulletin text.

Module level is standard library only (a/demo.py reuses the selection/queue helpers); python-docx is imported in
the functions that write documents.
"""
import argparse
import io
import re
import sys
import time
from pathlib import Path

from a.era_rules import ERA_IDS, ERA_NAMES, classify_rules

STAMP = "SilentStates machine pre-fill — human review required"
REPLICA_LABEL = "SilentStates replica of 7-1-7 Assessment Tool v.2 — not the official file"
FORM_FIELDS = ["row_id", "disease_raw", "jurisdiction", "date_emergence_proxy", "date_detection", "date_notification",
               "date_reported_bulletin", "early_response_actions", "method", "human_review_required", "page_anchor"]
# SilentStates triage list of rare / high-consequence diseases (our choice, NOT an official priority list).
TRIAGE_DISEASES = ("nipah", "anthrax", "mpox", "monkey pox", "monkeypox", "crimean", "kyasanur", "diphtheria", "zika",
                   "chandipura", "west nile", "japanese encephalitis", "meningococcal", "plague", "avian influenza",
                   "h5n1", "ebola", "marburg", "yellow fever")
DELAY_DAYS = 7
BLANK_NOTE = "Not separable from the IDSP bulletin; left blank: human review required."
EMERGENCE_NOTE = ("Proxy: the bulletin's 'Date of start of outbreak' as printed (source page above). Not a verified "
                  "emergence date: human review required.")


# ---------------- selection (stdlib) ----------------

def signals(r):
    iv = r["interval_days_proxy"]
    return {"priority": any(d in r["disease_raw"].lower() for d in TRIAGE_DISEASES),
            "fatal": (r["deaths"] or 0) >= 1,
            "delayed": r["section"] == "late_reported" or (iv is not None and iv > DELAY_DAYS)}


def selected(r):
    s = signals(r)
    return r["quality"] == "clean" and r["state"] is not None and (s["priority"] or s["fatal"])


def review_queue(rows, n=5, exclude_shas=()):
    """Top-n selected rows: most signals (priority, fatal, delayed) first, then most recent bulletin, most deaths."""
    pool = [r for r in rows if selected(r) and r["provenance"]["pdf_sha256"] not in exclude_shas]
    pool.sort(key=lambda r: (-sum(signals(r).values()), -r["provenance"]["bulletin_year"],
                             -r["provenance"]["epi_week_last"], -(r["deaths"] or 0), r["uid_raw"]))
    return pool[:n]


def holdout_shas(split_md):
    """pdf_sha256 of the held-out bulletins listed in ground_truth/SPLIT.md (empty set if the file is absent)."""
    p = Path(split_md)
    return set(re.findall(r"^holdout,([a-f0-9]{64}),", p.read_text(), re.M)) if p.exists() else set()


def docx_name(r):
    return f"{re.sub(r'[^A-Za-z0-9]+', '-', r['uid_raw']).strip('-')}_{r['row_id']}.docx"


def record(r):
    return {"row_id": r["row_id"], "disease_raw": r["disease_raw"], "jurisdiction": r["state"],
            "date_emergence_proxy": r["date_start"] or None, "date_detection": None, "date_notification": None,
            "date_reported_bulletin": r["date_reported"] or None,
            "early_response_actions": classify_rules(r["action_text"]), "method": "rules",
            "human_review_required": True, "page_anchor": r["provenance"]["page_anchor"]}


# ---------------- documents ----------------

def ddmmyy(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[2:4]}" if iso else ""


def provenance_lines(r, rec):
    p = r["provenance"]
    rep = ddmmyy(rec["date_reported_bulletin"]) or "not printed (late-reported section)"
    return [f"IDSP UID {r['uid_raw']} | row_id {r['row_id']} | bulletin {p['bulletin_year']} Wk {p['epi_week_last']} "
            f"| section {r['section']}",
            f"Source page: {p['page_anchor']}",
            f"pdf_sha256: {p['pdf_sha256']}",
            f"Date of reporting in the IDSP bulletin: {rep}. Date of emergence below is the bulletin's date of start "
            "(a proxy). Detection and notification dates are not separable in the bulletin and are left blank.",
            f"Early response actions: {rec['method']} pre-fill from the bulletin's action text only. 'Not mentioned' "
            "does not mean the action was not taken."]


def event_name(r):
    return f"{r['disease_raw']} (IDSP UID {r['uid_raw']})"


def event_location(r):
    return f"{r['district']}, {r['state']}, India"


def era_note(a):
    if a["status"] == "evidenced_in_text":
        return (f"Mentioned in bulletin action text: “{a['evidence_span']}” Action date left blank (dates are never "
                "read from the Comments column): human review required.")
    return "Not mentioned in bulletin action text: human review required."


def _norm(s):
    return " ".join(s.split())


def template_ok(d):
    """True iff the document has the v.2 page-1 fields and milestone table this module fills."""
    try:
        t = d.tables[0]
        heads = [t.cell(i, 0).text for i in (1, 2, 3)]
        eras = [_norm(t.cell(5 + i, 1).text) for i in range(7)]
        t.cell(12, 3)
    except IndexError:
        return False
    texts = [p.text for p in d.paragraphs]
    return (heads[0].startswith("Date of emergence") and heads[1].startswith("Date of detection")
            and heads[2].startswith("Date of notification") and eras == ERA_NAMES
            and any(x.startswith("Event name") for x in texts) and any(x.startswith("Event location") for x in texts))


def _stamp(par):
    from docx.shared import RGBColor
    for run in par.runs:
        run.bold = True
        run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)


def fill_official(template_bytes, r, rec):
    import docx
    d = docx.Document(io.BytesIO(template_bytes))
    first = d.paragraphs[0]
    _stamp(first.insert_paragraph_before(STAMP))
    for line in provenance_lines(r, rec):
        first.insert_paragraph_before(line)
    for p in d.paragraphs:
        if p.text.startswith("Event name"):
            p.text = f"Event name (with disease type): {event_name(r)}"
        elif p.text.startswith("Event location"):
            p.text = f"Event location(s): {event_location(r)}"
    t = d.tables[0]
    t.cell(1, 2).text = ddmmyy(rec["date_emergence_proxy"])
    t.cell(1, 3).text = EMERGENCE_NOTE
    for i in (2, 3):
        t.cell(i, 2).text = ""
        t.cell(i, 3).text = BLANK_NOTE
    for i, a in enumerate(rec["early_response_actions"]):
        t.cell(5 + i, 3).text = era_note(a)
    return d


def build_replica(r, rec):
    import docx
    d = docx.Document()
    d.add_paragraph(REPLICA_LABEL)
    _stamp(d.add_paragraph(STAMP))
    for line in provenance_lines(r, rec):
        d.add_paragraph(line)
    d.add_paragraph("7-1-7 Assessment Tool (replica layout)")
    d.add_paragraph(f"Event name (with disease type): {event_name(r)}")
    d.add_paragraph(f"Event location(s): {event_location(r)}")
    rows = [("7-1-7 milestone dates", "Date DD/MM/YY", "Narrative"),
            ("Date of emergence", ddmmyy(rec["date_emergence_proxy"]), EMERGENCE_NOTE),
            ("Date of detection", "", BLANK_NOTE), ("Date of notification", "", BLANK_NOTE)]
    rows += [(name, "", era_note(a)) for name, a in zip(ERA_NAMES, rec["early_response_actions"])]
    t = d.add_table(rows=len(rows), cols=3)
    for i, vals in enumerate(rows):
        for j, v in enumerate(vals):
            t.cell(i, j).text = v
    return d


# ---------------- CLI ----------------

def main(argv=None):
    import docx
    from a.matrix import load_rows
    from a.parse import write_csv

    t0 = time.perf_counter()
    ap = argparse.ArgumentParser(description="7-1-7 Assessment Tool pre-fills -> records_717.csv + .docx")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    out = Path(args.out)
    docx_dir = out / "records_717"
    docx_dir.mkdir(parents=True, exist_ok=True)
    for old in docx_dir.glob("*.docx"):
        old.unlink()

    tpl = Path(args.template)
    tpl_bytes = tpl.read_bytes() if tpl.exists() else None
    official = tpl_bytes is not None and template_ok(docx.Document(io.BytesIO(tpl_bytes)))
    if not official:
        print(f"WARNING: template {tpl} {'missing' if tpl_bytes is None else 'failed structure check'}; "
              f"writing replicas labelled '{REPLICA_LABEL}'")

    rows = [r for r in load_rows(args.inp) if selected(r)]
    recs = []
    for r in rows:
        rec = record(r)
        recs.append(rec)
        d = fill_official(tpl_bytes, r, rec) if official else build_replica(r, rec)
        d.save(docx_dir / docx_name(r))
    write_csv(out / "records_717.csv", recs, FORM_FIELDS)

    n_ev = {e: sum(a["action_id"] == e and a["status"] == "evidenced_in_text"
                   for rec in recs for a in rec["early_response_actions"]) for e in ERA_IDS}
    sig = [signals(r) for r in rows]
    print(f"forms: {len(recs)} records (method=rules) -> {out / 'records_717.csv'}; {len(recs)} .docx -> {docx_dir}/ "
          f"({'official v.2 template' if official else 'replica'})")
    print(f"selection: clean rows with deaths>=1 or triage disease: fatal={sum(s['fatal'] for s in sig)}, "
          f"triage={sum(s['priority'] for s in sig)}, both={sum(s['fatal'] and s['priority'] for s in sig)}")
    print("rules evidenced per action: " + ", ".join(f"{e.split('_')[0]}={n}" for e, n in n_ev.items()))
    print(f"forms: done in {time.perf_counter() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
