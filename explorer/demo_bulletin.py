"""Build a SYNTHETIC demo bulletin PDF so the upload -> parse workflow can be exercised without the real corpus.

Everything in it is invented: the year 2099, the districts ("Demo District …"), the counts and the comments.
Every page carries the banner "SYNTHETIC DEMO BULLETIN — INVENTED DATA — NOT AN IDSP PUBLICATION".
Its layout imitates the IDSP table (ruled rows, the Wk 49 2025 header geometry used by tests/unit/test_parse_a4.py)
so that the real parser, a/parse.py, can read it. Nothing produced from it is a real outbreak record.

    python explorer/demo_bulletin.py --out /tmp/silentstates_demo_2099_w05.pdf
"""
import argparse
from pathlib import Path

BANNER = "SYNTHETIC DEMO BULLETIN - INVENTED DATA - NOT AN IDSP PUBLICATION"
DEMO_META = {"bulletin_year": "2099", "epi_week_first": "5", "epi_week_last": "5",
             "cover_range": "2099-02-02/2099-02-08", "url": "demo://synthetic-bulletin-2099-w05"}

# (uid, state, district, disease, cases, deaths, start, reporting, status, comment)
ROWS = [
    ("KL/DMA/2099/05/101", "Kerala", "Demo District A", "Acute Diarrhoea", "14", "0", "31-01-2099",
     "03-02-2099", "Under Control", "Demo text. RRT investigated. Water samples sent to lab. Health education given."),
    ("MH/DMB/2099/05/102", "Maharashtra", "Demo District B", "Dengue", "9", "0", "30-01-2099", "04-02-2099",
     "Under Surveillance", "Demo text. Fogging and source reduction done. Blood samples tested positive."),
    ("AS/DMC/2099/05/103", "Assam", "Demo District C", "Food Poisoning", "22", "1", "01-02-2099", "02-02-2099",
     "Under Control", "Demo text. Cases treated at CHC. Food samples sent. Awareness meeting held."),
    ("RJ/DMD/2099/05/104", "Rajasthan", "Demo District D", "Measles", "6", "0", "25-01-2099", "05-02-2099",
     "Under Surveillance", "Demo text. Active case search. Vaccination of contacts. Coordination with ICDS."),
    ("OR/DME/2099/05/105", "Odisha", "Demo District E", "Cholera", "11", "0", "02-02-2099", "06-02-2099",
     "Under Surveillance", "Demo text. Chlorination of wells. Stool samples sent to lab. IEC done."),
    # Deliberately inconsistent: start date after the reporting date, so the parser must flag it.
    ("GJ/DMG/2099/05/106", "Gujarat", "Demo District G", "Hepatitis A", "5", "0", "07-02-2099", "05-02-2099",
     "Under Surveillance", "Demo text. Flag example: start date is after the reporting date."),
]
LATE_ROWS = [
    ("TN/DMF/2099/03/090", "Tamil Nadu", "Demo District F", "Chikungunya", "7", "0", "15-01-2099", None,
     "Under Control", "Demo text. Late listing example. Vector control measures."),
]
# x-ranges of the ten columns (pt), from the header geometry in tests/unit/test_parse_a4.py
COLS = [(52, 196), (198, 272), (274, 332), (334, 406), (408, 440), (442, 482), (484, 530), (532, 580),
        (582, 655), (657, 800)]
HEADER = [["Unique", "ID."], ["State-UT", ""], ["District", ""], ["Disease-", "Illness"], ["No. of", "Cases"],
          ["No. of", "Deaths"], ["Date of", "Start of", "Outbreak"], ["Date of", "Reporting"],
          ["Current", "Status"], ["Comments-", "Action", "Taken"]]


def _table(page, top, rows, fitz, with_reporting=True):
    """Draw one ruled table. The late-reported table has no Date of Reporting column (as in the real bulletins)."""
    fs = 6.5
    keep = [i for i in range(10) if with_reporting or i != 7]
    cols = [COLS[i] for i in range(9)] + [COLS[9]] if with_reporting else \
        [COLS[0], COLS[1], COLS[2], COLS[3], COLS[4], COLS[5], COLS[6], COLS[7], (582, 800)]
    header = [HEADER[i] for i in keep]
    rows = [[r[i] for i in keep] for r in rows]
    y = top
    for i, col in enumerate(header):
        for j, word in enumerate(col):
            if word:
                page.insert_text((cols[i][0] + 1, y + 8 + 7 * j), word, fontsize=fs)
    y_head_bottom = y + 30
    page.draw_line((50, y), (802, y))
    page.draw_line((50, y_head_bottom), (802, y_head_bottom))
    y = y_head_bottom
    for r in rows:
        comment = r[-1]
        words, lines, cur = comment.split(), [], ""
        for w in words:
            if len(cur) + len(w) + 1 > 34:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        h = max(18, 8 * len(lines) + 6)
        for i, val in enumerate(r[:-1]):
            page.insert_text((cols[i][0] + 1, y + 9), val if len(val) < 26 else val[:25], fontsize=fs)
        for j, ln in enumerate(lines):
            page.insert_text((cols[-1][0] + 1, y + 9 + 8 * j), ln, fontsize=fs)
        y += h
        page.draw_line((50, y), (802, y))
    for x in [50] + [c[1] + 1 for c in cols]:
        page.draw_line((x, top), (x, y))
    return y


def build(out):
    import pymupdf as fitz
    doc = fitz.open()
    p1 = doc.new_page(width=842, height=595)
    p1.insert_text((50, 40), BANNER, fontsize=12, color=(0.8, 0, 0))
    p1.insert_text((50, 70), "Weekly outbreak bulletin (demo) 5th week 2099 (02 February 2099 to 08 February 2099)", fontsize=10)
    p1.insert_text((50, 100), "Reporting Status of States/UT's", fontsize=10)
    p1.insert_text((50, 120), "No. of States/UT's Submitted outbreak report (including NIL report) 21", fontsize=9)
    p1.insert_text((50, 136), "No. of States/UT's Submitted 'NIL' outbreak report 9", fontsize=9)
    p2 = doc.new_page(width=842, height=595)
    p2.insert_text((50, 14), BANNER, fontsize=7, color=(0.8, 0, 0))
    p2.insert_text((50, 34), "Disease outbreaks reported in the 5th week 2099 (02 February 2099 to 08 February 2099) - synthetic demo", fontsize=10)
    _table(p2, 62, ROWS, fitz)
    p3 = doc.new_page(width=842, height=595)
    p3.insert_text((50, 14), BANNER, fontsize=7, color=(0.8, 0, 0))
    p3.insert_text((50, 34), "Disease outbreaks of previous weeks reported late", fontsize=10)
    _table(p3, 62, LATE_ROWS, fitz, with_reporting=False)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    doc.set_metadata({"title": "SYNTHETIC DEMO BULLETIN (invented data)", "creationDate": "D:20990208000000", "modDate": "D:20990208000000"})
    doc.save(out, no_new_id=True, garbage=3, deflate=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/silentstates_demo_2099_w05.pdf")
    print(build(ap.parse_args().out))
