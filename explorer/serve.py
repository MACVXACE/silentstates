"""SilentStates local app server (Lane B). Standard library only, plus the repo's existing dependencies.

    python explorer/serve.py            # then open http://127.0.0.1:8717

What it serves
- explorer/app/*                       the single-page app
- /api/summary, /api/bulletins, /api/records, /api/matrix, /api/quality
                                       the COMMITTED pipeline outputs in outputs/ (real parser results), read-only
- POST /api/process                    runs the real parser (a/parse.py, unmodified, in a subprocess under the
                                       offline guard) on an uploaded PDF or a corpus PDF found in data/raw/
- /api/jobs/<id>                       the stages of a processing job, each recorded only when it actually finished
- /api/demo-bulletin.pdf               the SYNTHETIC demo bulletin (explorer/demo_bulletin.py); invented data
- /api/page.png?sha=&page=             renders a source page, only if that PDF is present on this machine

It binds to 127.0.0.1 only, never writes into the repository (uploads go to a temp directory), never calls a
network service, and never reads the label folder (holdout labels are not read).
"""
import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "explorer" / "app"
OUT = ROOT / "outputs"
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "manifest.csv"
SCHEMA = json.loads((ROOT / "schema.json").read_text())
JURISDICTIONS = SCHEMA["$defs"]["jurisdiction"]["enum"]
UPLOAD_DIR = Path(os.environ.get("SILENTSTATES_UPLOADS", Path(tempfile.gettempdir()) / "silentstates-uploads"))
MAX_UPLOAD = 40 * 1024 * 1024
PARSE_TIMEOUT = 240
DOWNLOADS = {"outbreaks.csv", "filing_matrix.csv", "week_headers.csv", "errata.csv", "interval_outliers.csv",
             "numbers.json"}

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "explorer"))

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".json": "application/json", ".ico": "image/x-icon", ".woff2": "font/woff2"}


# ---------------------------------------------------------------- committed data (loaded once) --------------

def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _int(v):
    return int(v) if v not in ("", None) else None


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


RECORD_COLS = ["row_id", "uid", "uid_raw", "section", "state", "district", "disease_raw", "cases", "deaths",
               "date_start", "date_reported", "date_start_raw", "date_reported_raw", "interval_days_proxy",
               "status", "action_text", "flags", "quality", "pdf_sha256", "page", "page_anchor", "pdf_url",
               "bulletin_year", "epi_week_first", "epi_week_last"]


def compact_record(r):
    """outbreaks.csv-style row (strings or parsed) -> flat dict of RECORD_COLS."""
    prov = r["provenance"] if isinstance(r["provenance"], dict) else json.loads(r["provenance"])
    flags = r["flags"] if isinstance(r["flags"], list) else json.loads(r["flags"] or "[]")
    return {"row_id": r["row_id"], "uid": r["uid"] or None, "uid_raw": r["uid_raw"], "section": r["section"],
            "state": r["state"] or None, "district": r["district"], "disease_raw": r["disease_raw"],
            "cases": _int(r["cases"]) if not isinstance(r["cases"], int) else r["cases"],
            "deaths": _int(r["deaths"]) if not isinstance(r["deaths"], int) else r["deaths"],
            "date_start": r["date_start"] or None, "date_reported": r["date_reported"] or None,
            "date_start_raw": r["date_start_raw"], "date_reported_raw": r["date_reported_raw"],
            "interval_days_proxy": (_int(r["interval_days_proxy"]) if not isinstance(r["interval_days_proxy"], int)
                                    else r["interval_days_proxy"]),
            "status": r["status"], "action_text": r["action_text"], "flags": flags, "quality": r["quality"],
            "pdf_sha256": prov["pdf_sha256"], "page": prov["page"], "page_anchor": prov.get("page_anchor", ""),
            "pdf_url": prov.get("pdf_url", ""), "bulletin_year": prov["bulletin_year"],
            "epi_week_first": prov["epi_week_first"], "epi_week_last": prov["epi_week_last"]}


def columnar(records):
    return {"columns": RECORD_COLS, "rows": [[r[c] for c in RECORD_COLS] for r in records]}


class Store:
    def __init__(self):
        t0 = time.monotonic()
        self.manifest = _read_csv(MANIFEST)
        self.by_sha = {m["sha256"]: m for m in self.manifest}
        self.records = [compact_record(r) for r in _read_csv(OUT / "outbreaks.csv")]
        self.headers = _read_csv(OUT / "week_headers.csv")
        self.matrix = _read_csv(OUT / "filing_matrix.csv")
        self.errata = _read_csv(OUT / "errata.csv")
        self.outliers = _read_csv(OUT / "interval_outliers.csv")
        # Optional, read-only: A9 rules pre-fills and the exploratory dated evidence from notes.
        self.forms = {r["row_id"]: r for r in (_read_csv(OUT / "records_717.csv") if (OUT / "records_717.csv").is_file() else [])}
        self.timeline = {}
        if (OUT / "timeline_evidence.csv").is_file():
            for m in _read_csv(OUT / "timeline_evidence.csv"):
                self.timeline.setdefault(m["row_id"], []).append(m)
        self.numbers = json.loads((OUT / "numbers.json").read_text())
        self.commit = _git("rev-parse", "HEAD")
        dirty = _git("status", "--porcelain", "--", "outputs")
        self.outputs_clean = (dirty == "") if self.commit else None
        self.load_seconds = round(time.monotonic() - t0, 2)
        self._cache = {}

    def local_pdf(self, sha):
        m = self.by_sha.get(sha)
        if m and (RAW / m["file"]).is_file():
            return RAW / m["file"]
        up = UPLOAD_DIR / f"{sha}.pdf"
        return up if up.is_file() else None

    def payload(self, key, build):
        if key not in self._cache:
            raw = json.dumps(build(), ensure_ascii=False, separators=(",", ":")).encode()
            self._cache[key] = (raw, gzip.compress(raw, 6))
        return self._cache[key]

    def summary(self):
        flags = Counter(f for r in self.records for f in r["flags"])
        present = sum(1 for m in self.manifest if (RAW / m["file"]).is_file())
        years = Counter(m["bulletin_year"] for m in self.manifest)
        return {"numbers": self.numbers, "n_records": len(self.records),
                "n_clean": sum(r["quality"] == "clean" for r in self.records),
                "n_late": sum(r["section"] == "late_reported" for r in self.records),
                "flag_counts": flags.most_common(), "n_bulletins": len(self.manifest), "years": years,
                "n_pdfs_local": present, "commit": self.commit, "outputs_clean": self.outputs_clean,
                "n_diseases": len({r["disease_raw"].casefold() for r in self.records}),
                "jurisdictions": JURISDICTIONS, "schema_version": SCHEMA.get("version") or SCHEMA.get("$id", ""),
                "load_seconds": self.load_seconds}

    def bulletins(self):
        hdr = {h["pdf_sha256"]: h for h in self.headers}
        per = Counter(r["pdf_sha256"] for r in self.records)
        flagged = Counter(r["pdf_sha256"] for r in self.records if r["quality"] == "flagged")
        out = []
        for m in self.manifest:
            h = hdr.get(m["sha256"], {})
            out.append({"sha256": m["sha256"], "file": m["file"], "host": m["host"], "url": m["url"],
                        "bulletin_year": int(m["bulletin_year"]), "epi_week_first": int(m["epi_week_first"]),
                        "epi_week_last": int(m["epi_week_last"]), "cover_range": m["cover_range"],
                        "pages": _int(m["pages"]), "bytes": _int(m["bytes"]), "n_rows": per[m["sha256"]],
                        "n_flagged": flagged[m["sha256"]],
                        "header_submitted_incl_nil": _int(h.get("header_submitted_incl_nil")),
                        "header_nil": _int(h.get("header_nil")), "consistency": h.get("consistency"),
                        "n_jurisdictions_listed_current": _int(h.get("n_jurisdictions_listed_current")),
                        "pdf_local": (RAW / m["file"]).is_file()})
        return out

    def matrix_payload(self):
        order = sorted({(int(c["bulletin_year"]), int(c["epi_week_first"]), int(c["epi_week_last"]),
                         c["pdf_sha256"]) for c in self.matrix})
        col = {o[3]: i for i, o in enumerate(order)}
        code = {"current_listed": 2, "late_only": 1, "no_outbreak_listed": 0}
        grid = [[0] * len(order) for _ in JURISDICTIONS]
        ncur = [[0] * len(order) for _ in JURISDICTIONS]
        nlate = [[0] * len(order) for _ in JURISDICTIONS]
        jidx = {j: i for i, j in enumerate(JURISDICTIONS)}
        for c in self.matrix:
            i, k = jidx[c["jurisdiction"]], col[c["pdf_sha256"]]
            grid[i][k] = code[c["cell"]]
            ncur[i][k], nlate[i][k] = int(c["n_current"]), int(c["n_late"])
        hdr = {h["pdf_sha256"]: h for h in self.headers}
        return {"jurisdictions": JURISDICTIONS,
                "bulletins": [{"year": y, "wk1": a, "wk2": b, "sha": s,
                               "header_submitted_incl_nil": _int(hdr.get(s, {}).get("header_submitted_incl_nil")),
                               "header_nil": _int(hdr.get(s, {}).get("header_nil"))} for y, a, b, s in order],
                "cell": grid, "n_current": ncur, "n_late": nlate,
                "codes": {"2": "current_listed", "1": "late_only", "0": "no_outbreak_listed"}}

    def quality(self):
        results = ROOT / "eval" / "RESULTS.md"
        n = self.numbers
        eval_status = {k: n.get(k) for k in ("k1_ours", "k1_baseline", "k1_naive_default", "k1_naive_tuned",
                                             "k3_rules_f1", "k3_llm_f1", "k3_kappa", "freeze_commit")}
        return {"errata": self.errata, "outliers": self.outliers,
                "flag_counts": Counter(f for r in self.records for f in r["flags"]).most_common(),
                "eval_status": eval_status, "results_md": results.is_file(),
                "k4": {k: n.get(k) for k in ("k4_n", "k4_median", "k4_iqr", "k4_le7_share", "k4_le7_ci",
                                             "k4_excluded", "k4b_late_share")},
                "k2": {k: n.get(k) for k in ("k2_header_present_pct", "k2_consistent_pct", "k2_errata_n")}}


# ---------------------------------------------------------------- processing jobs --------------------------

JOBS = {}
JOBS_LOCK = threading.Lock()


def _stage(job, key, label, status, detail="", seconds=None, data=None):
    with JOBS_LOCK:
        job["stages"].append({"key": key, "label": label, "status": status, "detail": detail,
                              "seconds": seconds, "data": data, "at": time.time()})


def _validate_rows(rows, header):
    from jsonschema import Draft202012Validator
    defs = SCHEMA["$defs"]
    vo = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/outbreak"})
    vh = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/week_header"})
    errs = [(f"row {i}", e) for i, r in enumerate(rows, 1) for e in vo.iter_errors(r)]
    errs += [("week_header", e) for e in vh.iter_errors(header)]
    structural, provenance = [], []
    for where, e in errs:
        path = "/".join(str(x) for x in e.absolute_path)
        # The schema pins provenance to the official IDSP/Drive hosts and to bulletin years 2024-26. A PDF from
        # anywhere else (an upload, the synthetic demo) cannot meet that by design; reported, never hidden.
        bucket = provenance if (path.startswith("provenance") or path == "bulletin_year") else structural
        bucket.append(f"{where} {path or '(row)'}: {e.message}")
    return structural, provenance


def _matrix_column(rows, header):
    from a import matrix as M  # Lane A, imported read-only
    hdr = dict(header)
    cells = M.build_matrix(rows, [hdr])
    return [{"jurisdiction": c["jurisdiction"], "cell": c["cell"], "n_current": c["n_current"],
             "n_late": c["n_late"]} for c in cells], [M.exclusion(r) for r in rows]


def _compare_with_committed(store, sha, rows):
    committed = [r for r in store.records if r["pdf_sha256"] == sha]
    if not committed:
        return None
    key = lambda r: (r["page"], r["uid_raw"])  # noqa: E731
    new = {key(r): r for r in rows}
    old = {key(r): r for r in committed}
    fields = ["uid", "section", "state", "district", "disease_raw", "cases", "deaths", "date_start",
              "date_reported", "quality"]
    changed = [k for k in new.keys() & old.keys() if any(new[k][f] != old[k][f] for f in fields)]
    return {"committed_rows": len(committed), "new_rows": len(rows), "same_keys": len(new.keys() & old.keys()),
            "only_new": len(new.keys() - old.keys()), "only_committed": len(old.keys() - new.keys()),
            "changed": len(changed), "identical": not changed and new.keys() == old.keys()}


def run_job(store, job):
    try:
        path, meta = Path(job["path"]), job["meta"]
        t = time.monotonic()
        data = path.read_bytes()
        if not data.startswith(b"%PDF"):
            raise ValueError("The file is not a PDF (it does not start with %PDF).")
        sha = hashlib.sha256(data).hexdigest()
        job["sha256"] = sha
        _stage(job, "receive", "File received and fingerprinted", "done",
               f"{len(data):,} bytes · sha256 {sha[:12]}…", round(time.monotonic() - t, 3))

        t = time.monotonic()
        m = store.by_sha.get(sha)
        if m:
            mrow = dict(m)
            job["kind"] = "corpus"
            _stage(job, "identify", "Matched to the pinned corpus manifest", "done",
                   f"{m['bulletin_year']} week {m['epi_week_first']}"
                   + (f"–{m['epi_week_last']}" if m['epi_week_last'] != m['epi_week_first'] else "")
                   + f" · {m['host']} · cover range {m['cover_range'] or 'n/a'}", round(time.monotonic() - t, 3))
        else:
            if not (meta.get("bulletin_year") and meta.get("epi_week_first")):
                raise ValueError("This PDF is not in the pinned manifest. Enter its bulletin year and week, then run again.")
            wk2 = meta.get("epi_week_last") or meta["epi_week_first"]
            mrow = {"bulletin_year": str(meta["bulletin_year"]), "epi_week_first": str(meta["epi_week_first"]),
                    "epi_week_last": str(wk2), "cover_range": meta.get("cover_range", ""),
                    "url": meta.get("url") or f"upload://{job['filename']}", "sha256": sha}
            job["kind"] = meta.get("kind", "upload")
            _stage(job, "identify", "Not in the pinned manifest: using the week you entered", "warn",
                   f"{mrow['bulletin_year']} week {mrow['epi_week_first']}"
                   + (f" · cover range {mrow['cover_range']}" if mrow["cover_range"] else " · ISO week dates"),
                   round(time.monotonic() - t, 3))
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored = UPLOAD_DIR / f"{sha}.pdf"
        if not stored.exists():
            stored.write_bytes(data)

        t = time.monotonic()
        env = dict(os.environ, SILENTSTATES_OFFLINE="1",
                   PYTHONPATH=os.pathsep.join([str(ROOT / "tools" / "offline_guard"), str(ROOT)]))
        proc = subprocess.run([sys.executable, str(ROOT / "explorer" / "run_parse.py"), str(stored), json.dumps(mrow)],
                              capture_output=True, text=True, timeout=PARSE_TIMEOUT, env=env, cwd=ROOT)
        if proc.returncode != 0:
            tail = (proc.stderr or "").strip().splitlines()[-3:]
            raise RuntimeError("The parser stopped with an error: " + " | ".join(tail))
        res = json.loads(proc.stdout)
        rows, header, stats = res["rows"], res["header"], res["stats"]
        if res.get("synthetic") and job["kind"] != "corpus":
            job["kind"] = "demo"  # page 1 carries the synthetic-demo banner: label its rows as invented data
        pages = {k[6:]: v for k, v in stats.items() if k.startswith("pages_")}
        _stage(job, "parse", "Parsed with a/parse.py (offline guard on)", "done",
               f"{sum(pages.values())} pages: " + ", ".join(f"{v} {k}" for k, v in sorted(pages.items()))
               + f" · {len(rows)} UID-anchored rows", round(time.monotonic() - t, 3), {"stats": stats})

        t = time.monotonic()
        errs, prov_errs = _validate_rows(rows, header)
        if errs:
            st, det = "fail", f"{len(errs)} structural schema errors: " + "; ".join(errs[:3])
        elif prov_errs:
            st, det = "warn", (f"Row structure valid. Provenance rules not met ({len(prov_errs)} checks): the schema only "
                               "accepts official IDSP/Google Drive sources from 2024-26, so this file's rows can be "
                               "inspected here but never merged into the corpus outputs.")
        else:
            st, det = "done", "0 schema errors (structure and provenance)"
        _stage(job, "schema", "Validated against schema.json v1.2.1", st, det, round(time.monotonic() - t, 3),
               {"structural": errs[:50], "provenance": prov_errs[:50]})

        t = time.monotonic()
        flagged = [r for r in rows if r["quality"] == "flagged"]
        fc = Counter(f for r in rows for f in r["flags"])
        _stage(job, "flags", "Quality flags applied (rows are kept, never dropped)", "warn" if flagged else "done",
               f"{len(rows) - len(flagged)} clean · {len(flagged)} flagged"
               + (" · " + ", ".join(f"{k} ×{v}" for k, v in fc.most_common()) if fc else ""),
               round(time.monotonic() - t, 3))

        t = time.monotonic()
        cells, excl = _matrix_column(rows, header)
        listed = sum(c["cell"] != "no_outbreak_listed" for c in cells)
        hs = header.get("header_submitted_incl_nil")
        _stage(job, "matrix", "Filing-matrix column built (a/matrix.py)", "done",
               f"{listed} of 36 jurisdictions have a listing · page-1 header: "
               + (f"{hs} States/UTs submitted incl. NIL" if hs is not None else "header not found")
               + f" · consistency: {header.get('consistency')}", round(time.monotonic() - t, 3))

        cmp_ = _compare_with_committed(store, sha, rows) if job["kind"] == "corpus" else None
        if cmp_ is not None:
            _stage(job, "reproduce", "Compared with the committed outputs for this bulletin",
                   "done" if cmp_["identical"] else "warn",
                   "identical to the committed rows" if cmp_["identical"] else
                   f"{cmp_['changed']} changed, {cmp_['only_new']} new, {cmp_['only_committed']} missing", None, cmp_)

        with JOBS_LOCK:
            job["result"] = {"records": [compact_record(dict(r, provenance=dict(r["provenance"]))) for r in rows],
                             "header": header, "matrix": cells, "excluded": excl, "schema_errors": errs,
                             "provenance_errors": prov_errs,
                             "compare": cmp_}
            job["status"] = "done"
    except subprocess.TimeoutExpired:
        _stage(job, "error", "Parser timed out", "fail", f"No result after {PARSE_TIMEOUT} s.")
        job["status"] = "failed"
    except Exception as exc:  # reported to the user as a failed stage, never swallowed
        _stage(job, "error", "Processing stopped", "fail", str(exc))
        job["status"] = "failed"
        traceback.print_exc()


# ---------------------------------------------------------------- HTTP -------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "SilentStates/0.1"
    store = None

    def log_message(self, fmt, *args):
        sys.stderr.write("  %s %s\n" % (self.command, self.path.split("?")[0]))

    def _send(self, code, body, ctype="application/json", gz=None, extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode()
        elif isinstance(body, str):
            body = body.encode()
        if gz is not None and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gz
            extra = dict(extra or {}, **{"Content-Encoding": "gzip"})
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json_cached(self, key, build):
        raw, gz = self.store.payload(key, build)
        self._send(200, raw, gz=gz)

    def do_HEAD(self):
        self.do_GET()

    def _host_ok(self):
        """DNS-rebinding guard: only loopback Host headers are served (a missing Host is HTTP/1.0 from loopback)."""
        h = (self.headers.get("Host") or "").strip().lower()
        name = h[1:].split("]")[0] if h.startswith("[") else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
        return name in ("127.0.0.1", "localhost", "::1", "")

    def evidence(self, row_id):
        """A9 pre-fill (if this row has one) + dated evidence from its notes, for the drawer and the 7-1-7 tab."""
        s = self.store
        form = s.forms.get(row_id)
        f = None
        if form:
            f = {"method": form["method"], "date_emergence_proxy": form["date_emergence_proxy"],
                 "date_reported_bulletin": form["date_reported_bulletin"],
                 "early_response_actions": json.loads(form["early_response_actions"] or "[]")}
        tl = [{"date": m["date"], "date_text": m["date_text"], "event_type": m["event_type"], "cue": m["cue"],
               "year_inferred": m["year_inferred"] == "true", "in_window": m["in_window"] == "true",
               "quote": m["quote"]} for m in s.timeline.get(row_id, [])]
        return {"row_id": row_id, "form": f, "timeline": tl,
                "timeline_status": "exploratory; event types are cue heuristics (eval/ADDENDUM_TIMELINE.md)"}

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "this server answers loopback Host headers only"})
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path
        s = self.store
        if p == "/api/summary":
            return self._json_cached("summary", s.summary)
        if p == "/api/bulletins":
            return self._send(200, s.bulletins())  # not cached: pdf_local can change after `make fetch`
        if p == "/api/records":
            return self._json_cached("records", lambda: columnar(s.records))
        if p == "/api/matrix":
            return self._json_cached("matrix", s.matrix_payload)
        if p == "/api/evidence":
            rid = q.get("row_id", "")
            if not re.fullmatch(r"[0-9a-f]{16}", rid):
                return self._send(400, {"error": "bad row_id"})
            return self._send(200, self.evidence(rid))
        if p == "/api/quality":
            return self._json_cached("quality", s.quality)
        if p.startswith("/api/jobs/"):
            job = JOBS.get(p.rsplit("/", 1)[-1])
            if not job:
                return self._send(404, {"error": "unknown job"})
            with JOBS_LOCK:
                view = {k: job[k] for k in ("id", "status", "filename", "kind", "stages", "sha256")}
                if job["status"] == "done":
                    view["result"] = job["result"]
            return self._send(200, view)
        if p.startswith("/api/download/"):
            name = p.rsplit("/", 1)[-1]
            if name not in DOWNLOADS:
                return self._send(404, {"error": "not downloadable"})
            ctype = "application/json" if name.endswith(".json") else "text/csv; charset=utf-8"
            return self._send(200, (OUT / name).read_bytes(), ctype,
                              extra={"Content-Disposition": f'attachment; filename="silentstates_{name}"'})
        if p == "/api/demo-bulletin.pdf":
            import demo_bulletin
            path = UPLOAD_DIR / "synthetic_demo_bulletin_2099_w05.pdf"
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            demo_bulletin.build(str(path))
            return self._send(200, path.read_bytes(), "application/pdf",
                              extra={"Content-Disposition": 'attachment; filename="SYNTHETIC_demo_bulletin_2099_w05.pdf"'})
        if p == "/api/page.png":
            sha, page_s = q.get("sha", ""), q.get("page", "1") or "1"
            if not page_s.isdigit():
                return self._send(400, {"error": "bad page"})
            page = int(page_s)
            if not re.fullmatch(r"[0-9a-f]{64}", sha):
                return self._send(400, {"error": "bad sha"})
            pdf = s.local_pdf(sha)
            if not pdf:
                return self._send(404, {"error": "source PDF is not on this machine"})
            import pymupdf
            with pymupdf.open(pdf) as doc:
                if not 1 <= page <= doc.page_count:
                    return self._send(404, {"error": "no such page"})
                png = doc[page - 1].get_pixmap(dpi=110).tobytes("png")
            return self._send(200, png, "image/png")
        if p.startswith("/api/"):
            return self._send(404, {"error": "unknown endpoint"})
        return self._static(p)

    def _static(self, p):
        raw_rel = "index.html" if p in ("", "/") else p.lstrip("/")
        parts = [part for part in raw_rel.split("/") if part not in ("", ".")]
        if any(part == ".." for part in parts):
            f = APP / "index.html"
        else:
            base = APP.resolve()
            cand = (base.joinpath(*parts)).resolve()
            f = cand if (base in cand.parents and cand.is_file()) else (APP / "index.html")
        self._send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {"error": "this server answers loopback Host headers only"})
        u = urlparse(self.path)
        if u.path != "/api/process":
            return self._send(404, {"error": "unknown endpoint"})
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        s = self.store
        job = {"id": uuid.uuid4().hex[:12], "status": "running", "stages": [], "kind": None, "sha256": None,
               "filename": "", "meta": {}}
        try:
            if q.get("source") == "corpus":
                sha = q.get("sha", "")
                m = s.by_sha.get(sha)
                if not m:
                    return self._send(400, {"error": "unknown bulletin"})
                path = RAW / m["file"]
                if not path.is_file():
                    return self._send(409, {"error": "The source PDF is not on this machine. Run `make fetch` "
                                                     "(needs internet access to the IDSP and Google Drive hosts)."})
                job.update(filename=m["file"], path=str(path))
            elif q.get("source") == "demo":
                import demo_bulletin
                UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                path = UPLOAD_DIR / "synthetic_demo_bulletin_2099_w05.pdf"
                demo_bulletin.build(str(path))
                meta = {k: v for k, v in demo_bulletin.DEMO_META.items()}
                job.update(filename="SYNTHETIC_demo_bulletin_2099_w05.pdf", path=str(path),
                           meta=dict(meta, kind="demo"))
            else:
                n = int(self.headers.get("Content-Length", "0"))
                if n <= 0 or n > MAX_UPLOAD:
                    return self._send(413, {"error": f"Upload must be between 1 byte and {MAX_UPLOAD // 2**20} MB."})
                data = self.rfile.read(n)
                name = re.sub(r"[^A-Za-z0-9._-]", "_", q.get("filename", "upload.pdf"))[:120]
                UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                tmp = UPLOAD_DIR / f"incoming_{job['id']}.pdf"
                tmp.write_bytes(data)
                meta = {k: q[k] for k in ("bulletin_year", "epi_week_first", "epi_week_last", "cover_range") if q.get(k)}
                for k in ("bulletin_year", "epi_week_first", "epi_week_last"):
                    if k in meta and not meta[k].isdigit():
                        return self._send(400, {"error": f"{k} must be a number"})
                if meta.get("cover_range") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}", meta["cover_range"]):
                    return self._send(400, {"error": "cover range must look like 2026-01-05/2026-01-11"})
                job.update(filename=name, path=str(tmp), meta=meta)
        except Exception as exc:
            return self._send(400, {"error": str(exc)})
        with JOBS_LOCK:
            JOBS[job["id"]] = job
        threading.Thread(target=run_job, args=(s, job), daemon=True).start()
        self._send(202, {"id": job["id"]})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8717)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)
    if a.host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("serve.py binds to loopback only")
    Handler.store = Store()
    httpd = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"SilentStates app: http://{a.host}:{a.port}  ({len(Handler.store.records):,} committed records loaded "
          f"in {Handler.store.load_seconds} s; uploads -> {UPLOAD_DIR})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
