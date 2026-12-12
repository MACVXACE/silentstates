# tests/golden — dev-set regression pages (A4)

Pinned by sha256 in `test_golden_pages.py`. These 6 bulletins are excluded from the `ground_truth/SPLIT.md` draw.

| Key | File | What it pins |
|---|---|---|
| wk49_2025 | `86962910081768972316.pdf` | Leftover "48th week" heading on page 2 → still wk 49, not combined. Raichur `05/12/2`+`025`. Char-wrapped `Malappura`+`m`. |
| wk7_2026 | `97147592791774331421.pdf` | Single-week cover range. Every UID week segment is `7` (A4 check: not combined). Trailing COVID-19 page not appended. |
| wk26_2025 | `34745966901755506823.pdf` | `AS/LAK/2025/26/11`+`15`, `AP/CHI/2025/26/110`+`9`. 6 `0R/` Odisha rows kept (`uid_unparsed`). Late-section header mid-page 31. |
| wk2_2026 | `84687716011771571627.pdf` | e-office stamp + File No. lines on every page. |
| wk3_2026 | `24052485791772688905.pdf` | `AP/PAP/…` → Arunachal Pradesh. Nipah row (comments continue on page 14). Header 13 / 1. |
| kurnool_wk38_2025 | `805895871763230500.pdf` | `AP/KUR/2025/38/1735`, page 3: 27-02-2025 → 18-09-2025 = 203 d → `interval_gt_60d`, flagged, kept. |

## Facts read from the PDF text layer (pdfplumber), A4, 2026-12-13
- **Late-section heading** (S6), same text in 2025 and 2026: `DISEASE OUTBREAKS OF PREVIOUS WEEKS REPORTED LATE`
  (Wk 49 2025 p21, Wk 26 2025 p31, Wk 2 2026 p17, Wk 3 2026 p16, Wk 7 2026 p26).
  The late table has **no "Date of Reporting" column** (9 columns).
- **Current-week heading**: `District wise disease alerts/outbreaks reported in the Nth week YYYY` (2026: `alerts-outbreaks`), pages 1–2.
- **Kurnool outlier**: https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3
- **Source typo**: Kurnool Wk 38 2025 prints `KL/MAL/2025/38/1763` (serial 1763 appears twice; 1764 absent).
- **Source cell**: Wk 2 2026 `KL/KOZ/2026/2/43` (Mpox) has Cases = `1 (Clade I)` → `cases_unparsed`, flagged, kept.
