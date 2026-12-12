"""Pure functions of a/fetch.py: index scraping, week labels, cover date ranges, Drive ids. No network."""
import datetime as dt

from a.fetch import cover_range, drive_id, local_name, ordinal_week, parse_index, weeks_from_range

INDEX_HTML = """
<table><tbody>
<tr><td><div><strong>YEAR</strong></div></td><td><strong>&nbsp;WEEKS</strong></td></tr>
<tr><td><div><span><strong>2026</strong></span></div></td><td><p><span>&nbsp;
<a title="3rd Week of 2026" href="https://idsp.mohfw.gov.in/WriteReadData/l892s/24052485791772688905.pdf" target="_blank">3rd</a>&nbsp;
<a title="4th week of 2025" href="https://idsp.mohfw.gov.in/WriteReadData/l892s/62327898311773118282.pdf" target="_blank">4th</a>&nbsp;
<a href="https://idsp.mohfw.gov.in/WriteReadData/l892s/97194154481779188517.pdf" target="_blank">15th&nbsp;</a>
</span></p></td></tr>
<tr><td><div><strong>2024</strong></div></td><td><p>
<a href="https://drive.google.com/file/d/1SsmjJf-wrTtau9DM5YK3qthByCrmK7JE/view?usp=sharing">1st</a> |
<a href="https://idsp.mohfw.gov.in/WriteReadData/l892s/1111.pdf">4th</a>
</p></td></tr>
<tr><td><div><strong>2023</strong></div></td><td><a href="https://idsp.mohfw.gov.in/old.pdf">1st</a></td></tr>
</tbody></table>
"""


def test_parse_index_takes_year_from_row_not_title():
    links = parse_index(INDEX_HTML)
    assert [(l["index_year"], l["index_week"]) for l in links] == [(2026, 3), (2026, 4), (2026, 15), (2024, 1), (2024, 4)]
    assert links[3]["url"] == "https://drive.google.com/file/d/1SsmjJf-wrTtau9DM5YK3qthByCrmK7JE/view?usp=sharing"
    assert all(l["index_year"] != 2023 for l in links)


def test_ordinal_week():
    assert ordinal_week("1st") == 1
    assert ordinal_week("15th\xa0") == 15
    assert ordinal_week("52nd") == 52


def test_cover_range_single_week():
    text = "1 | Page  WEEKLY OUTBREAK REPORT\n49th Week   (1st December 2025 to 7th December 2025)  \n49th Week Map"
    assert cover_range(text) == (dt.date(2025, 12, 1), dt.date(2025, 12, 7))


def test_weeks_from_range_single_and_combined_and_year_boundary():
    assert weeks_from_range(dt.date(2025, 12, 1), dt.date(2025, 12, 7)) == (2025, 49, 49)
    assert weeks_from_range(dt.date(2025, 11, 24), dt.date(2025, 12, 7)) == (2025, 48, 49)  # combined bulletin
    assert weeks_from_range(dt.date(2026, 2, 2), dt.date(2026, 2, 15)) == (2026, 6, 7)      # combined bulletin
    assert weeks_from_range(dt.date(2025, 12, 29), dt.date(2026, 1, 4)) == (2026, 1, 1)     # ISO week 1 of 2026


def test_cover_range_absent():
    assert cover_range("scanned page with no text") is None


def test_drive_id_and_local_name():
    url = "https://drive.google.com/file/d/1LJdSIdb0D3WTdVSw_HkwVKJKaFU1gIA-/view?usp=sharing"
    assert drive_id(url) == "1LJdSIdb0D3WTdVSw_HkwVKJKaFU1gIA-"
    assert local_name(url) == "gdrive_1LJdSIdb0D3WTdVSw_HkwVKJKaFU1gIA-.pdf"
    assert local_name("https://idsp.mohfw.gov.in/WriteReadData/l892s/1111.pdf") == "1111.pdf"
    assert drive_id("https://idsp.mohfw.gov.in/WriteReadData/l892s/1111.pdf") is None
