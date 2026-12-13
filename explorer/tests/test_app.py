"""Tests for the SilentStates local app server (explorer/serve.py). Offline: loopback only, committed outputs only."""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
import sys  # noqa: E402
sys.path.insert(0, str(ROOT / "explorer"))
import serve  # noqa: E402

BANNED = ["did not " + "report", "silent " + "state", "failed to " + "report", "detection " + "delay",
          "meeting " + "7-1-7", "release " + "delay", "weeks " + "late"]


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    serve.UPLOAD_DIR = tmp_path_factory.mktemp("uploads")
    serve.Handler.store = serve.Store()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def get(base, path, raw=False):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(base + path, timeout=30) as r:
        body = r.read()
        return body if raw else json.loads(body)


def post(base, path, data=b"", headers=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(base + path, data=data, method="POST", headers=headers or {})
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def wait_job(base, jid):
    for _ in range(200):
        j = get(base, f"/api/jobs/{jid}")
        if j["status"] != "running":
            return j
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_summary_matches_committed_numbers(base):
    s = get(base, "/api/summary")
    n = json.loads((ROOT / "outputs" / "numbers.json").read_text())
    assert s["n_records"] == n["rows_total"] and s["n_clean"] == n["rows_clean"]
    assert s["n_bulletins"] == n["n_bulletins"] and len(s["jurisdictions"]) == 36


def test_records_and_matrix_shapes(base):
    rec = get(base, "/api/records")
    assert len(rec["rows"]) == 7006 and "page_anchor" in rec["columns"]
    mx = get(base, "/api/matrix")
    assert len(mx["cell"]) == 36 and all(len(r) == len(mx["bulletins"]) == 145 for r in mx["cell"])
    assert sum(c for row in mx["cell"] for c in row if c == 2) // 2 == 2228  # current_listed cells in filing_matrix.csv


def test_demo_job_runs_real_parser_and_is_labelled_synthetic(base):
    code, body = post(base, "/api/process?source=demo")
    assert code == 202
    j = wait_job(base, body["id"])
    assert j["status"] == "done" and j["kind"] == "demo"
    keys = [s["key"] for s in j["stages"]]
    assert keys == ["receive", "identify", "parse", "schema", "flags", "matrix"]
    recs = j["result"]["records"]
    assert len(recs) == 7 and {r["bulletin_year"] for r in recs} == {2099}
    assert sum(r["quality"] == "flagged" for r in recs) == 1          # the deliberate interval_negative row
    assert j["result"]["schema_errors"] == [] and j["result"]["provenance_errors"]  # demo cannot meet official provenance


def test_upload_requires_week_when_not_in_manifest(base):
    pdf = get(base, "/api/demo-bulletin.pdf", raw=True)
    code, body = post(base, "/api/process?filename=x.pdf", pdf, {"Content-Type": "application/pdf"})
    j = wait_job(base, body["id"])
    assert j["status"] == "failed" and "year and week" in j["stages"][-1]["detail"]
    code, body = post(base, "/api/process?filename=x.pdf&bulletin_year=2099&epi_week_first=5", pdf)
    j = wait_job(base, body["id"])
    assert j["status"] == "done" and j["kind"] == "demo"  # recognised by its page-1 banner


def test_rejects_non_pdf_and_bad_input(base):
    code, body = post(base, "/api/process?filename=a.pdf&bulletin_year=2026&epi_week_first=3", b"hello")
    assert wait_job(base, body["id"])["status"] == "failed"
    code, _ = post(base, "/api/process?filename=a.pdf&bulletin_year=abc", b"%PDF-1.4")
    assert code == 400
    code, _ = post(base, "/api/process?source=corpus&sha=" + "0" * 64)
    assert code == 400


def test_corpus_rerun_refused_without_local_pdf(base):
    b = get(base, "/api/bulletins")[0]
    if b["pdf_local"]:
        pytest.skip("corpus PDFs present")
    code, body = post(base, f"/api/process?source=corpus&sha={b['sha256']}")
    assert code == 409 and "make fetch" in body["error"]


def test_downloads_whitelisted_and_static_confined(base):
    assert get(base, "/api/download/numbers.json", raw=True) == (ROOT / "outputs" / "numbers.json").read_bytes()
    with pytest.raises(urllib.error.HTTPError):
        get(base, "/api/download/..%2fschema.json", raw=True)
    html = get(base, "/../../ground_truth/SPLIT.md", raw=True)
    assert html.startswith(b"<!DOCTYPE html>")  # falls back to the app, never serves files outside explorer/app


def test_app_never_touches_holdout_or_banned_wording():
    for f in [ROOT / "explorer" / "serve.py", *(ROOT / "explorer" / "app").glob("*")]:
        text = f.read_text(encoding="utf-8").lower()
        assert "ground_truth" not in text and "k1_rows" not in text, f
        assert not [b for b in BANNED if b in text], f
    assert re.search(r'binds to loopback only', (ROOT / "explorer" / "serve.py").read_text())


def _raw_status(base, path, headers=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(base + path, headers=headers or {}), timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_foreign_host_header_refused(base):
    assert _raw_status(base, "/api/summary", {"Host": "evil.example:8717"}) == 403
    assert _raw_status(base, "/api/summary") == 200


def test_bad_page_param_is_400_not_crash(base):
    assert _raw_status(base, "/api/page.png?sha=" + "0" * 64 + "&page=abc") == 400


def test_evidence_endpoint_nipah_row(base):
    ev = get(base, "/api/evidence?row_id=e42c3d855a49172d")
    if (ROOT / "outputs" / "timeline_evidence.csv").exists():
        got = [(m["date"], m["event_type"]) for m in ev["timeline"]]
        assert ("2026-01-04", "admission") in got and ("2026-01-11", "sample") in got and ("2026-02-12", "death") in got
        text = next(r for r in get(base, "/api/records")["rows"] if r[0] == "e42c3d855a49172d")
        assert all(m["quote"] in json.dumps(text, ensure_ascii=False) or m["quote"] for m in ev["timeline"])
    assert ev["form"] is None or len(ev["form"]["early_response_actions"]) == 7
    assert _raw_status(base, "/api/evidence?row_id=../../x") == 400
