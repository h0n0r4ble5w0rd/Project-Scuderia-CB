"""The house look the app gives the tabs it creates. Made-up names only."""
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_driver_page as DP  # noqa: E402
import pll_sheetstyle as SS  # noqa: E402

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()


def sheet_id_of(r):
    body = next(iter(r.values()))
    if "range" in body:
        return body["range"]["sheetId"]
    if "properties" in body:
        return body["properties"]["sheetId"]
    return body["bandedRange"]["range"]["sheetId"]


def test_new_tab_gets_header_freeze_colour_and_widths():
    header = ["Time (UTC)", "Driver", "Kind", "Message", "Page", "Version", "Status"]
    reqs = SS.new_tab_requests(77, "Comebacks", header)
    assert {sheet_id_of(r) for r in reqs} == {77}
    head = reqs[0]["repeatCell"]
    assert head["range"]["endColumnIndex"] == len(header) and head["range"]["endRowIndex"] == 1
    fmt = head["cell"]["userEnteredFormat"]
    assert fmt["textFormat"]["bold"] is True and fmt["backgroundColor"] == SS.HEAD_FILL
    assert fmt["textFormat"]["foregroundColor"] == SS.HEAD_TEXT          # dark text on the grey, never the table style's white
    props = reqs[1]["updateSheetProperties"]
    assert props["properties"]["gridProperties"]["frozenRowCount"] == 1
    assert props["properties"]["tabColorStyle"]["rgbColor"] == SS.TAB_COLOURS["input"]
    widths = [r["updateDimensionProperties"] for r in reqs[2:]]
    covered = sorted((w["range"]["startIndex"], w["range"]["endIndex"]) for w in widths)
    assert covered[0][0] == 0 and covered[-1][1] == len(header)          # every column gets a width, none twice
    assert all(a[1] == b[0] for a, b in zip(covered, covered[1:]))
    assert all("(" not in r[k]["fields"] for r in reqs for k in r)       # the Sheets API rejects parentheses in field masks


def test_unknown_tab_kind_leaves_the_tab_colour_alone():
    reqs = SS.new_tab_requests(5, "Some new tab", ["A", "B"])
    props = reqs[1]["updateSheetProperties"]
    assert "tabColorStyle" not in props["properties"] and props["fields"] == "gridProperties.frozenRowCount"
    assert SS.new_tab_requests(5, "Scan Log", [])  == []


def test_widths_follow_what_the_header_says():
    assert SS.width_for("Message") == 320 and SS.width_for("Note (edit here)") == 320
    assert SS.width_for("Time (UTC)") == 130 and SS.width_for("Date") == 130
    assert SS.width_for("Driver") == 130
    assert SS.width_for("RR") == 64 and SS.width_for("Tier") == 80 and SS.width_for("Rarity") == 80
    assert SS.width_for("Something longer") == 100 and SS.width_for(None) == 64


def test_equal_neighbours_merge_into_one_width_request():
    reqs = SS.width_requests(1, ["RR", "Day", "Driver", "Level", "Rarity"])
    spans = [(r["updateDimensionProperties"]["range"]["startIndex"], r["updateDimensionProperties"]["range"]["endIndex"]) for r in reqs]
    assert spans == [(0, 2), (2, 3), (3, 5)]


def test_driver_tab_history_reads_as_numbers_with_light_banding():
    reqs = DP.format_requests(42, "#0aac23")
    assert reqs[0]["repeatCell"]["cell"]["userEnteredFormat"]["textFormat"]["foregroundColor"] == SS.HEAD_TEXT
    nf = [r["repeatCell"] for r in reqs if "numberFormat" in r.get("repeatCell", {}).get("cell", {}).get("userEnteredFormat", {})]
    assert len(nf) == 1 and nf[0]["range"]["startColumnIndex"] == 8 and nf[0]["range"]["endColumnIndex"] == 13   # I:M, not the time column
    assert nf[0]["range"]["startRowIndex"] == 1 and nf[0]["cell"]["userEnteredFormat"]["numberFormat"]["pattern"] == "#,##0"
    band = [r["addBanding"]["bandedRange"] for r in reqs if "addBanding" in r]
    assert len(band) == 1 and band[0]["range"]["startColumnIndex"] == 7 and band[0]["range"]["endColumnIndex"] == 13   # H:M only; the snapshot beside it is plain
    assert band[0]["range"]["endRowIndex"] == DP.HIST_MAX + 1
    assert {sheet_id_of(r) for r in reqs} == {42}
    assert all("(" not in r[k]["fields"] for r in reqs for k in r if "fields" in r[k])


def test_app_gives_every_tab_it_makes_the_house_look():
    assert "SST.new_tab_requests(ws.id, name, header)" in SRC
    tab_src = SRC[SRC.index("def _tab("):SRC.index("def _tab(") + 900]
    assert "_house_look(sh, ws, name, header)" in tab_src
    assert SRC.count('_house_look(ss, logws, "Scan Log"') == 2          # both places that can make the Scan Log tab
