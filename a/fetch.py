"""NETWORK. Build/verify the IDSP 2024-2026 weekly-outbreak corpus and fetch the 7-1-7 Assessment Tool template.

If data/manifest.csv exists it is the frozen corpus: only the files it lists are fetched, and any sha256 mismatch
fails the run (--verify). If it does not exist (or --refresh is given), the IDSP index is scraped and new links are
added; rows already in the manifest are never changed.

Week metadata comes from the cover-page date range "(1st December 2025 to 7th December 2025)". IDSP weeks run
Monday-Sunday, i.e. ISO weeks, so a range spanning two ISO weeks is a combined bulletin (epi_week_first < last).
If no range is found, the index label is used and week_source says so.
"""
import argparse
import csv
import datetime as dt
import hashlib
import html
import re
import sys
import time
import zipfile
from pathlib import Path

import pymupdf
import requests
from dateutil import parser as dateparser

INDEX_URL = "https://idsp.mohfw.gov.in/index4.php?lang=1&level=0&linkid=406&lid=3689"
YEARS = (2024, 2025, 2026)
TEMPLATE_URL = "https://717alliance.org/wp-content/uploads/2024/03/717_Assessment-Tool.docx"
TEMPLATE_NAME = "717_assessment_tool_v2.docx"
USER_AGENT = "SilentStates-corpus-fetcher/1.0 (public-health research; polite, cached)"
DELAY_S = 1.5
RETRIES = 3
TIMEOUT_S = 60
FIELDS = ["bulletin_year", "epi_week_first", "epi_week_last", "week_source", "index_year", "index_week",
          "cover_range", "host", "url", "file", "sha256", "bytes", "pages"]


# ---------- pure functions (unit-tested) ----------

def _text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).replace("\xa0", " ").strip()


def ordinal_week(label):
    return int(re.match(r"\s*(\d{1,2})", label.replace("\xa0", " ")).group(1))


def parse_index(page_html):
    """Links per (year row, week label). The year comes from the table row, never from the link title."""
    links = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page_html, flags=re.S | re.I):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.S | re.I)
        if len(cells) < 2 or not _text(cells[0]).isdigit() or int(_text(cells[0])) not in YEARS:
            continue
        year = int(_text(cells[0]))
        for attrs, label in re.findall(r"<a\b([^>]*)>(.*?)</a>", cells[1], flags=re.S | re.I):
            href = re.search(r'href="([^"]+)"', attrs)
            if href and _text(label):
                links.append({"index_year": year, "index_week": ordinal_week(_text(label)), "url": html.unescape(href.group(1))})
    return links


def cover_range(text):
    m = re.search(r"\(\s*(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+,?\s+\d{4})\s+to\s+(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+,?\s+\d{4})\s*\)", text)
    if not m:
        return None
    return tuple(dateparser.parse(re.sub(r"(\d)(st|nd|rd|th)", r"\1", s)).date() for s in m.groups())


def weeks_from_range(start, end):
    (y1, w1, _), (y2, w2, _) = start.isocalendar(), end.isocalendar()
    if y1 != y2:
        raise ValueError(f"cover range {start}..{end} spans ISO years")
    return y2, w1, w2


def drive_id(url):
    m = re.search(r"drive\.google\.com/file/d/([\w-]+)", url)
    return m.group(1) if m else None


def local_name(url):
    gid = drive_id(url)
    return f"gdrive_{gid}.pdf" if gid else url.rstrip("/").rsplit("/", 1)[-1]


# ---------- network ----------

def _get(session, url):
    last = None
    for attempt in range(RETRIES):
        try:
            r = session.get(url, timeout=TIMEOUT_S)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            time.sleep(DELAY_S * 2 ** (attempt + 1))
    raise last


def _download(session, url, dest):
    gid = drive_id(url)
    src = f"https://drive.usercontent.google.com/download?id={gid}&export=download&confirm=t" if gid else url
    r = _get(session, src)
    time.sleep(DELAY_S)
    if not r.content.startswith(b"%PDF"):
        raise ValueError(f"not a PDF ({r.headers.get('content-type')}, {len(r.content)} bytes)")
    part = dest.with_suffix(".part")
    part.write_bytes(r.content)
    part.rename(dest)


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _describe(path, link):
    doc = pymupdf.open(path)
    rng = cover_range(" ".join(doc[i].get_text(sort=True) for i in range(min(2, doc.page_count))))
    row = {"index_year": link["index_year"], "index_week": link["index_week"], "url": link["url"],
           "host": "gdrive" if drive_id(link["url"]) else "idsp", "file": path.name,
           "sha256": _sha256(path), "bytes": path.stat().st_size, "pages": doc.page_count}
    if rng:
        year, first, last = weeks_from_range(*rng)
        row.update(bulletin_year=year, epi_week_first=first, epi_week_last=last, week_source="cover_range",
                   cover_range=f"{rng[0]}/{rng[1]}")
        if (year, first) != (link["index_year"], link["index_week"]) and (year, last) != (link["index_year"], link["index_week"]):
            print(f"  WARN {path.name}: cover range {rng[0]}..{rng[1]} = {year} wk{first}-{last}, "
                  f"index says {link['index_year']} wk{link['index_week']}; using cover")
    else:
        row.update(bulletin_year=link["index_year"], epi_week_first=link["index_week"],
                   epi_week_last=link["index_week"], week_source="index_label", cover_range="")
    return row


def fetch_template(session, out_dir):
    dest = out_dir / TEMPLATE_NAME
    try:
        if not dest.exists():
            r = _get(session, TEMPLATE_URL)
            if not r.content.startswith(b"PK"):
                raise ValueError(f"got {r.headers.get('content-type')} instead of a .docx (Cloudflare/HTML redirect?)")
            dest.write_bytes(r.content)
        with zipfile.ZipFile(dest) as z:
            body = z.read("word/document.xml").decode("utf8", "ignore")
            footers = " ".join(z.read(n).decode("utf8", "ignore") for n in z.namelist() if n.startswith("word/footer"))
        if "7-1-7 Assessment Tool" not in re.sub(r"<[^>]+>", "", body) or "v.2" not in re.sub(r"<[^>]+>", "", footers):
            raise ValueError("structure check failed (title or 'v.2' footer missing)")
        print(f"template: {dest} OK (v.2) sha256={_sha256(dest)} bytes={dest.stat().st_size}")
    except Exception as e:  # never fail `make fetch` on the template; a/fill_717.py falls back to the labelled replica
        print(f"WARNING template: could not fetch/validate {TEMPLATE_URL}: {e}. "
              f"Place the official file at {dest} by hand, or a/fill_717.py uses the labelled v2 replica.")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--verify", action="store_true", help="fail on any sha256 mismatch against the manifest")
    ap.add_argument("--refresh", action="store_true", help="scrape the index and add links missing from the manifest")
    args = ap.parse_args(argv)

    manifest_path, out_dir = Path(args.manifest), Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    pinned = {}
    if manifest_path.exists():
        with open(manifest_path, newline="") as f:
            pinned = {r["url"]: r for r in csv.DictReader(f)}
    links = [{"index_year": int(r["index_year"]), "index_week": int(r["index_week"]), "url": u} for u, r in pinned.items()]
    if not pinned or args.refresh:
        index_links = parse_index(_get(session, INDEX_URL).text)
        print(f"index: {len(index_links)} links for {YEARS[0]}-{YEARS[-1]}")
        links += [l for l in index_links if l["url"] not in pinned]

    rows, failures, mismatches, cached = [], [], [], 0
    for i, link in enumerate(links, 1):
        dest = out_dir / local_name(link["url"])
        try:
            if dest.exists() and dest.read_bytes()[:4] == b"%PDF":
                cached += 1
            else:
                _download(session, link["url"], dest)
            old = pinned.get(link["url"])
            if old:
                sha = _sha256(dest)
                if sha != old["sha256"]:
                    mismatches.append(f"{dest.name}: manifest {old['sha256']} != file {sha}")
                rows.append(old)
            else:
                rows.append(_describe(dest, link))
        except Exception as e:
            failures.append(f"{link['index_year']} wk{link['index_week']} {link['url']}: {e}")
        if i % 25 == 0:
            print(f"  ... {i}/{len(links)}")

    shas = [r["sha256"] for r in rows]
    for dup in sorted({s for s in shas if shas.count(s) > 1}):
        print(f"  WARN duplicate content sha256={dup}: " + ", ".join(r["url"] for r in rows if r["sha256"] == dup))
    print(f"pdfs: {len(rows)} ok ({cached} cached), {len(failures)} failed, {len(mismatches)} sha256 mismatches")
    for msg in failures + mismatches:
        print(f"  ERROR {msg}")

    fetch_template(session, out_dir)

    if mismatches and args.verify or failures:
        print("manifest NOT written (fix the errors above and rerun; downloaded files are cached)")
        return 1
    rows.sort(key=lambda r: (int(r["bulletin_year"]), int(r["epi_week_first"]), int(r["epi_week_last"]), r["url"]))
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"manifest: {manifest_path} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
