"""The house look for the tabs the app creates in the PLL sheets: grey bold header row, frozen top row, tab colour by kind, sensible column widths.
Pure functions that return sheet requests (dicts); no streamlit, no gspread, no sheet ids. Applied once, when a tab is first made, and never to a tab that exists."""

HEAD_FILL = {"red": 0.843, "green": 0.843, "blue": 0.843}    # #d7d7d7, the grey the Apps Script sheets use
HEAD_TEXT = {"red": 0.13, "green": 0.13, "blue": 0.13}       # dark text; the table styles would otherwise draw white on this grey
BAND_WHITE = {"red": 1, "green": 1, "blue": 1}
BAND_GREY = {"red": 0.965, "green": 0.969, "blue": 0.973}

# tab colour by what the tab is: data that comes in, computed results, guide text, system bookkeeping
TAB_COLOURS = {"input": {"red": 0.945, "green": 0.6, "blue": 0.2},      # #f19933
               "computed": {"red": 0.2, "green": 0.6, "blue": 0.4},     # #339966
               "guide": {"red": 0.294, "green": 0.294, "blue": 0.294},  # #4b4b4b
               "system": {"red": 0.4, "green": 0.4, "blue": 0.4}}       # #666666

TAB_KIND = {"Comebacks": "input", "Announcements": "input", "PLL Inventory": "input", "PLL Telemetry": "input", "PLL Cards": "input",
            "Feedback": "input", "Team Handles": "input", "Team Perks": "input", "Loadout Log": "input",
            "Scan Log": "system", "Changes": "system", "PLL Guide": "system", "Catalog snapshot": "system"}

WIDE = ("message", "note", "effect", "detail", "json", "what")           # free-text columns
TIMES = ("time", "date", "saved", "updated")
NAMES = ("name", "driver", "card", "owner", "handle")


def _rgb(c):
    return {"rgbColor": dict(c)}


def width_for(title):
    """Pixels for a column, from what its header says. Only a handful of widths are used so the sheets look alike."""
    t = str(title or "").strip().lower()
    if any(k in t for k in WIDE):
        return 320
    if any(k in t for k in TIMES):
        return 130
    if any(k in t for k in NAMES):
        return 130
    if len(t) <= 3:
        return 64
    if len(t) <= 7:
        return 80
    return 100


def header_format(sheet_id, ncols, row=0):
    """The grey, bold, dark-text, wrapped header on one row."""
    return {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": row, "endRowIndex": row + 1, "startColumnIndex": 0, "endColumnIndex": ncols},
                           "cell": {"userEnteredFormat": {"backgroundColor": dict(HEAD_FILL), "wrapStrategy": "WRAP", "verticalAlignment": "MIDDLE",
                                                          "textFormat": {"bold": True, "foregroundColor": dict(HEAD_TEXT)}}},
                           "fields": "userEnteredFormat.backgroundColor,userEnteredFormat.wrapStrategy,userEnteredFormat.verticalAlignment,"
                                     "userEnteredFormat.textFormat.bold,userEnteredFormat.textFormat.foregroundColor"}}


def width_requests(sheet_id, header):
    """Column widths for a header list, with neighbouring columns of equal width merged into one request."""
    reqs, start = [], 0
    widths = [width_for(h) for h in header]
    for i in range(1, len(widths) + 1):
        if i == len(widths) or widths[i] != widths[start]:
            reqs.append({"updateDimensionProperties": {"range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": start, "endIndex": i},
                                                       "properties": {"pixelSize": widths[start]}, "fields": "pixelSize"}})
            start = i
    return reqs


def new_tab_requests(sheet_id, name, header):
    """Requests for a tab that was just made with `header` as its first row: header look, frozen row, tab colour (when the tab's kind is known), widths."""
    header = list(header or [])
    if not header:
        return []
    props = {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}}
    fields = "gridProperties.frozenRowCount"
    kind = TAB_KIND.get(str(name))
    if kind:
        props["tabColorStyle"] = _rgb(TAB_COLOURS[kind])
        fields += ",tabColorStyle"
    return [header_format(sheet_id, len(header)), {"updateSheetProperties": {"properties": props, "fields": fields}}] + width_requests(sheet_id, header)


def banding_request(sheet_id, first_col, end_col, end_row):
    """Light row banding with the grey header colour, over rows 1..end_row of the columns [first_col, end_col)."""
    return {"addBanding": {"bandedRange": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": end_row, "startColumnIndex": first_col, "endColumnIndex": end_col},
                                           "rowProperties": {"headerColorStyle": _rgb(HEAD_FILL), "firstBandColorStyle": _rgb(BAND_WHITE), "secondBandColorStyle": _rgb(BAND_GREY)}}}}


def number_format_request(sheet_id, first_row, end_row, first_col, end_col, pattern="#,##0"):
    return {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": first_row, "endRowIndex": end_row, "startColumnIndex": first_col, "endColumnIndex": end_col},
                           "cell": {"userEnteredFormat": {"numberFormat": {"type": "NUMBER", "pattern": pattern}}}, "fields": "userEnteredFormat.numberFormat"}}
