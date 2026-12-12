"""Pure functions of scripts/draw_split.py: UID counting and the seeded draw. No PDFs needed."""
from scripts.draw_split import count_uids, draw, draw_hash


def _frame(n_pdfs=40, pages=3, rows=5):
    return [(f"{i:064x}", 2025, i % 52 + 1, p, rows) for i in range(n_pdfs) for p in range(1, pages + 1)]


def test_count_uids_counts_prefixes_without_returning_text():
    text = "AS/LAK/2025/26/11\n15 x KL/TSR/2024/123 AP/PAP/2026/3/7 2023/12/1 Tel No. 23913148"
    assert count_uids(text) == 3
    assert count_uids("no table here") == 0


def test_draw_is_deterministic_distinct_pdfs_and_k_in_range():
    frame = _frame()
    a, b = draw(frame, seed=20261212), draw(frame, seed=20261212)
    assert a == b and len(a) == 25
    assert [s for s, *_ in a] == ["irr"] * 10 + ["holdout"] * 15
    assert len({sha for _, sha, *_ in a}) == 25
    n_by_page = {(sha, p): n for sha, _, _, p, n in frame}
    assert all(1 <= k <= n_by_page[(sha, p)] for _, sha, _, _, p, k in a)
    assert draw(frame, seed=1) != a


def test_draw_hash_is_sha256_of_canonical_lines():
    d = draw(_frame(), seed=20261212)
    h = draw_hash(d)
    assert len(h) == 64 and h == draw_hash(list(d))
