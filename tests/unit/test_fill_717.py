"""A9: a/fill_717.py (7-1-7 Assessment Tool pre-fills) + a/era_rules.py. Synthetic rows and a synthetic template."""
import csv
import json

import docx
from jsonschema import Draft202012Validator

from a import era_rules as R
from a import fill_717 as F
from a.parse import OUTBREAK_FIELDS, SCHEMA, write_csv
from tests.unit.test_matrix import row

NIPAH_TEXT = ("Cases were reported from Village X, District North 24 Parganas. District RRT investigated the outbreak. "
              "Samples were sent to NIV Pune and 2 were positive for Nipah virus by RT-PCR. Cases were admitted and "
              "treated in isolation. Contact tracing was done. Community awareness and health education given.")
SHA_N = "c" * 64
URL_N = "https://idsp.mohfw.gov.in/WriteReadData/l892s/n.pdf"


def nipah(**kw):
    prov = {"pdf_sha256": SHA_N, "pdf_url": URL_N, "page": 13, "page_anchor": f"{URL_N}#page=13",
            "bulletin_year": 2026, "epi_week_first": 3, "epi_week_last": 3}
    fields = dict(disease_raw="Nipah Virus", deaths=1, date_start="2026-01-13", date_reported="2026-01-14",
                  action_text=NIPAH_TEXT, provenance=prov, row_id="nipahrow00000001")
    fields.update(kw)
    return row("West Bengal", uid="WB/PAR/2026/3/76", interval=1, **fields)


def template(path, broken=False):
    """A docx with the official v.2 layout that fill_717 relies on (page-1 fields + milestone table)."""
    d = docx.Document()
    d.add_paragraph("7-1-7 Assessment Tool")
    d.add_paragraph("Event name (with disease type): ______")
    d.add_paragraph("Event location(s): ______")
    t = d.add_table(rows=13, cols=4)
    labels = {0: "7-1-7 milestone dates", 1: "Date of emergence\nFor non-endemic diseases", 2: "Date of detection\nx",
              3: "Date of notification\nx", 4: "7-1-7 early response action dates", 12: "Date of early response "
              "action completion"}
    for i, lab in labels.items():
        t.cell(i, 0).text = lab
    for i, name in enumerate(R.ERA_NAMES):
        t.cell(5 + i, 1).text = "broken" if broken else name
    d.save(path)
    return path


# ---------------- rules ----------------

def test_rules_seven_actions_verbatim_spans():
    out = R.classify_rules(NIPAH_TEXT)
    assert [a["action_id"] for a in out] == R.ERA_IDS
    status = {a["action_id"]: a["status"] for a in out}
    assert status == {"ERA1_investigate_or_deploy": "evidenced_in_text", "ERA2_epi_analysis_risk_assessment":
                      "not_evidenced", "ERA3_lab_confirmation": "evidenced_in_text", "ERA4_case_mgmt_ipc":
                      "evidenced_in_text", "ERA5_community_countermeasures": "not_evidenced",
                      "ERA6_risk_comm_engagement": "evidenced_in_text", "ERA7_coordination_mechanism": "not_evidenced"}
    for a in out:
        if a["evidence_span"] is not None:
            assert a["evidence_span"] in NIPAH_TEXT and len(a["evidence_span"]) <= 200
        else:
            assert a["status"] == "not_evidenced"


def test_rules_deterministic_and_long_sentence_span_capped():
    long = "Background " + "word " * 80 + "then chlorination of wells was done " + "more " * 80 + "end."
    a, b = R.classify_rules(long), R.classify_rules(long)
    assert a == b
    span = next(x["evidence_span"] for x in a if x["action_id"] == "ERA5_community_countermeasures")
    assert "chlorination" in span and len(span) <= 200 and span in long
    assert all(x["status"] == "not_evidenced" for x in R.classify_rules(""))


def test_health_education_on_vector_control_is_not_a_countermeasure():
    out = {a["action_id"]: a["status"] for a in R.classify_rules(
        "Community awareness and health education given on vector control measures, hygiene and sanitation.")}
    assert out["ERA5_community_countermeasures"] == "not_evidenced"
    assert out["ERA6_risk_comm_engagement"] == "evidenced_in_text"
    q = {a["action_id"]: a["status"] for a in R.classify_rules("Symptomatic contacts were quarantined at home.")}
    assert q["ERA5_community_countermeasures"] == "evidenced_in_text"
    g = {a["action_id"]: a["status"] for a in R.classify_rules(
        "House to house survey was done. 3 stool samples were collected. A line list was analysed. "
        "A joint team with the veterinary department visited. Community meetings were held.")}
    assert all(g[e] == "evidenced_in_text" for e in ("ERA1_investigate_or_deploy", "ERA2_epi_analysis_risk_assessment",
               "ERA3_lab_confirmation", "ERA6_risk_comm_engagement", "ERA7_coordination_mechanism"))
    assert g["ERA4_case_mgmt_ipc"] == "not_evidenced" and g["ERA5_community_countermeasures"] == "not_evidenced"
    lab = {a["action_id"]: a["status"] for a in R.classify_rules("E. coli was isolated on culture.")}
    assert lab["ERA3_lab_confirmation"] == "evidenced_in_text" and lab["ERA4_case_mgmt_ipc"] == "not_evidenced"


# ---------------- selection, records, queue ----------------

def test_selection_is_clean_and_priority_or_fatal():
    assert F.selected(nipah())
    assert F.selected(row("Kerala", deaths=2))
    assert not F.selected(row("Kerala", deaths=0))                                      # measles, no death
    assert not F.selected(row("Kerala", deaths=2, quality="flagged", flags=["interval_negative"]))
    assert F.signals(nipah()) == {"priority": True, "fatal": True, "delayed": False}
    assert F.signals(row("Goa", interval=12))["delayed"]
    assert F.signals(row("Goa", "late_reported"))["delayed"]


def test_record_is_schema_valid_with_detection_and_notification_blank():
    rec = F.record(nipah())
    v = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/form_717"})
    assert [e.message for e in v.iter_errors(rec)] == []
    assert rec["date_detection"] is None and rec["date_notification"] is None
    assert rec["date_emergence_proxy"] == "2026-01-13" and rec["date_reported_bulletin"] == "2026-01-14"
    assert rec["method"] == "rules" and rec["human_review_required"] is True
    assert rec["page_anchor"].endswith("#page=13")


def test_queue_ranks_by_signals_then_recency_and_skips_holdout():
    old = row("Kerala", deaths=3, uid="KL/A/2024/30/1", row_id="old")
    held = nipah(row_id="held")
    held["provenance"] = dict(held["provenance"], pdf_sha256="d" * 64)
    q = F.review_queue([old, nipah(), held, row("Goa", deaths=0, row_id="none")], n=5, exclude_shas={"d" * 64})
    assert [r["row_id"] for r in q] == ["nipahrow00000001", "old"]


# ---------------- docx ----------------

def _all_text(d):
    parts = [p.text for p in d.paragraphs]
    parts += [c.text for t in d.tables for r in t.rows for c in r.cells]
    return "\n".join(parts)


def test_official_template_filled(tmp_path):
    tpl = template(tmp_path / "t.docx")
    assert F.template_ok(docx.Document(tpl))
    d = F.fill_official(tpl.read_bytes(), nipah(), F.record(nipah()))
    assert d.paragraphs[0].text == F.STAMP
    text = _all_text(d)
    assert SHA_N in text and f"{URL_N}#page=13" in text and "WB/PAR/2026/3/76" in text
    t = d.tables[0]
    assert t.cell(1, 2).text == "13/01/26"
    assert t.cell(2, 2).text.strip() == "" and t.cell(3, 2).text.strip() == ""       # detection, notification blank
    assert "human review required" in t.cell(2, 3).text and "human review required" in t.cell(3, 3).text
    assert "positive for Nipah" in t.cell(7, 3).text                                 # ERA3 evidence quoted
    assert "Date not in bulletin" not in text and "never read from the Comments column" in t.cell(7, 3).text
    assert "Event name (with disease type): Nipah Virus" in text


def test_broken_template_falls_back_to_labelled_replica(tmp_path):
    tpl = template(tmp_path / "t.docx", broken=True)
    assert not F.template_ok(docx.Document(tpl))
    d = F.build_replica(nipah(), F.record(nipah()))
    assert d.paragraphs[0].text == F.REPLICA_LABEL and d.paragraphs[1].text == F.STAMP
    assert SHA_N in _all_text(d)


def test_main_writes_csv_and_docx(tmp_path):
    out = tmp_path / "outputs"
    out.mkdir()
    rows = [nipah(), row("Kerala", deaths=0, row_id="skipme")]
    write_csv(out / "outbreaks.csv", rows, OUTBREAK_FIELDS)
    tpl = template(tmp_path / "t.docx")
    assert F.main(["--in", str(out / "outbreaks.csv"), "--template", str(tpl), "--out", str(out)]) == 0
    recs = list(csv.DictReader(open(out / "records_717.csv")))
    assert [r["row_id"] for r in recs] == ["nipahrow00000001"]
    assert json.loads(recs[0]["early_response_actions"])[0]["action_id"] == "ERA1_investigate_or_deploy"
    files = list((out / "records_717").glob("*.docx"))
    assert [f.name for f in files] == [F.docx_name(nipah())]
    assert docx.Document(files[0]).paragraphs[0].text == F.STAMP
    # missing template -> replica, still one docx per record
    assert F.main(["--in", str(out / "outbreaks.csv"), "--template", str(tmp_path / "nope.docx"),
                   "--out", str(out)]) == 0
    assert docx.Document(next((out / "records_717").glob("*.docx"))).paragraphs[0].text == F.REPLICA_LABEL
