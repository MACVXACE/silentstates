"""Run the Lane A parser (a/parse.py, unmodified) on ONE bulletin PDF and print JSON to stdout.

Used by explorer/serve.py in a subprocess under the offline guard, so a slow or crashing parse never takes the
server down and no network call is possible. Read-only with respect to the repository.

    python explorer/run_parse.py <pdf> '<manifest-row JSON>'
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    pdf, mrow = sys.argv[1], json.loads(sys.argv[2])
    t0 = time.monotonic()
    from a import parse as P  # noqa: E402  (Lane A engine, imported read-only)
    t1 = time.monotonic()
    rows, header, stats = P.parse_pdf(pdf, mrow)
    t2 = time.monotonic()
    import pdfplumber
    with pdfplumber.open(pdf) as doc:  # the synthetic demo bulletin announces itself on page 1
        first = doc.pages[0].extract_text() or "" if doc.pages else ""
    synthetic = "SYNTHETIC DEMO BULLETIN" in first
    json.dump({"synthetic": synthetic, "rows": rows, "header": header, "stats": dict(stats),
               "seconds": {"import": round(t1 - t0, 3), "parse": round(t2 - t1, 3)}}, sys.stdout, default=str)


if __name__ == "__main__":
    main()
