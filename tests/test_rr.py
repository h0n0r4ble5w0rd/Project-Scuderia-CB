"""Ranked rating (RR): reading it, keeping it on the RR tab, and how the composite uses it. Made-up names and numbers only.
The app functions are pulled out of streamlit_app.py and given stand-ins, because streamlit and gspread are not needed to run them."""
import ast
import datetime as dt
import os
import sys
import types

import pandas as pd
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_garage as PLG  # noqa: E402
import pll_link as PLK  # noqa: E402
import pll_offload as OFF  # noqa: E402
import pll_rr as RR  # noqa: E402
import pll_scan as SC  # noqa: E402

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()
NOW = dt.datetime(2026, 12, 24, 9, 30, tzinfo=dt.timezone.utc)


def pull(*names):
    tree = ast.parse(SRC)
    return [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]


# ---- reading it

def test_the_profile_line_gives_the_rating_and_the_tier():
    assert RR.parse_text("Edge · Gold 2110 RR · TIER 9") == {"rr": 2110, "tier": "Gold"}
    assert RR.parse_text("Platinum 2483 RR") == {"rr": 2483, "tier": "Platinum"}
    assert RR.parse_text("1692 RR") == {"rr": 1692, "tier": ""}
    assert RR.parse_text("Ranked RR: 1850") == {"rr": 1850, "tier": ""}
    for none in ("", None, "no rating here", "Gold RR", "12 RR", "TIER 9", "RR"):
        assert RR.parse_text(none) is None


def test_only_a_believable_rating_counts():
    assert RR.valid("2110") == 2110 and RR.valid(2110.4) == 2110 and RR.valid("2,5") == 2
    for bad in (None, "", "abc", 0, -5, 100000):
        assert RR.valid(bad) is None
    assert RR.clean_tier("gold") == "Gold" and RR.clean_tier("nonsense") == "" and RR.clean_tier(None) == ""
    assert RR.label({"rr": 2110, "tier": "Gold"}) == "Gold 2110" and RR.label({"rr": 2110, "tier": ""}) == "2110" and RR.label(None) == ""


def test_the_profile_scanner_hands_on_the_rating():
    html = "<html><body><p>Zed</p><p>Edge · Gold 2110 RR · TIER 9</p></body></html>"
    p = SC.parse_profile(html)
    assert p["rr"] == {"rr": 2110, "tier": "Gold"}
    assert SC.parse_profile("<html><body><p>Zed</p></body></html>")["rr"] is None


def test_the_garage_page_data_gives_the_rating_only_where_it_is_plain():
    assert PLG.rr_from_text('{"ranked":{"rating":1850,"tier":"gold"}}') == {"rr": 1850, "tier": "Gold"}
    assert PLG.rr_from_text('{"rankedStats":{"rr":2200}}') == {"rr": 2200, "tier": ""}
    assert PLG.rr_from_text('{"x":1,"rr":2300,"y":2}') == {"rr": 2300, "tier": ""}
    assert PLG.rr_from_text('{"ranked":{"rating":"high"}}') is None            # never guessed
    assert PLG.rr_from_text('{"ranked":null,"other":{"rating":1500}}') is None
    assert PLG.rr_from_text("") is None
    prof = PLG.to_profile({"races": [], "rr": {"rr": 1850, "tier": "Gold"}})
    assert prof["ranked"] == "Gold 1850" and prof["rr"] == {"rr": 1850, "tier": "Gold"}
    assert PLG.to_profile({"races": []})["ranked"] == ""


def test_the_link_reads_the_profile_page_for_the_rating(monkeypatch):
    seen = []

    def page(path, cookies, base=None):
        seen.append(path)
        return 200, "<html><body><p>Silver 1500 RR</p></body></html>"

    monkeypatch.setattr(PLK, "get_page", page)
    assert PLK.get_rr({}, "@zed") == {"rr": 1500, "tier": "Silver"} and seen == ["/racers/zed"]
    assert PLK.get_rr({}, "../etc") is None and PLK.get_rr({}, "") is None and seen == ["/racers/zed"]   # a bad handle never reaches the site
    monkeypatch.setattr(PLK, "get_page", lambda *a, **k: (404, ""))
    assert PLK.get_rr({}, "zed") is None


def test_the_garage_falls_back_to_the_profile_page_for_the_rating(monkeypatch):
    import pll_identity
    garage = {"handle": "zed"}
    monkeypatch.setattr(PLG, "parse_garage", lambda html: dict(garage))
    monkeypatch.setattr(pll_identity, "parse_header", lambda html: {"slug": ""})
    monkeypatch.setattr(pll_identity, "read", lambda *a: {})
    pages = {"/garage": "garage", "/racers/zed": "<html><body><p>Gold 2100 RR</p></body></html>"}
    monkeypatch.setattr(PLK, "get_page", lambda path, cookies, base=None: (200, pages.get(path, "")))
    assert PLK.get_garage({})["rr"] == {"rr": 2100, "tier": "Gold"}
    garage["rr"] = {"rr": 1900, "tier": ""}                                          # the garage page carried it: no second page is read
    pages["/racers/zed"] = "<html><body><p>Gold 2100 RR</p></body></html>"
    assert PLK.get_garage({})["rr"]["rr"] == 1900
    garage.pop("rr")
    monkeypatch.setattr(PLK, "get_page", lambda path, cookies, base=None: (200, "g") if path == "/garage" else (500, ""))
    assert PLK.get_garage({})["rr"] is None                                           # the profile page failed: the sync goes on without it


# ---- keeping it

def tab(*rows):
    return [RR.HEADER] + [list(r) for r in rows]


def test_a_new_reading_updates_the_row_and_logs_it():
    rows = tab(["Zed", "Edge", 2000, "2026-12-01", "sync", ""], ["Amy", "BMW", "", "", "", ""])
    p = RR.plan(rows, "Zed", 2100, "gold", "Edge", "sync", NOW)
    assert p["update"] == {"row": 2, "values": [2100, "2026-12-24", "sync", "Gold"]} and p["append"] is None
    assert p["log"] == ["2026-12-24 09:30", "Zed", 2100, "Gold", "sync"] and "2100" in p["note"]
    p = RR.plan(rows, "amy", 1500, "", "BMW", "profile", NOW)                         # a roster row with no rating yet is filled in, whatever the case of the name
    assert p["update"]["row"] == 3 and p["update"]["values"][:3] == [1500, "2026-12-24", "profile"]


def test_the_same_reading_writes_nothing():
    p = RR.plan(tab(["Zed", "Edge", 2000, "2026-12-01", "sync", ""]), "Zed", "2000", "", "Edge", "sync", NOW)
    assert p["update"] is None and p["append"] is None and p["log"] is None and "already on record" in p["note"]


def test_a_driver_not_on_the_tab_is_added_and_a_bad_reading_is_refused():
    p = RR.plan(tab(["Zed", "Edge", 2000, "", "", ""]), "Bob", 1700, "", "Snow", "sync", NOW)
    assert p["append"] == ["Bob", "Snow", 1700, "2026-12-24", "sync", ""] and p["log"][1:3] == ["Bob", 1700]
    for bad in (None, "", 0, "x"):
        p = RR.plan(tab(), "Bob", bad, "", "Snow", "sync", NOW)
        assert p["update"] is None and p["append"] is None and p["log"] is None and "No ranked rating" in p["note"]


def test_the_tab_is_read_back_by_driver():
    got = RR.read(tab(["Zed", "Edge", 2000, "2026-12-01", "sync", "Gold"], ["Amy", "BMW", "", "", "", ""], ["Bob", "Snow", "junk", "", "", ""], ["", "", 5, "", "", ""], ["Cy", "Snow", "1800"]))
    assert set(got) == {"Zed", "Cy"} and got["Zed"] == {"rr": 2000, "date": "2026-12-01", "source": "sync", "tier": "Gold", "row": 2} and got["Cy"]["rr"] == 1800
    assert RR.read(None) == {} and RR.read([]) == {}


# ---- using it

def test_more_rr_lowers_the_composite_which_is_better():
    low, mid, high = (RR.adjust(1.0, r) for r in (1500, RR.NEUTRAL, 2800))
    assert high < mid < low and mid == pytest.approx(1.0)
    assert RR.adjust(1.0, 2400) == pytest.approx((RR.NEUTRAL / 2400) ** RR.WEIGHT)
    assert RR.factor(RR.NEUTRAL) == 1.0 and RR.factor(2800) < 1 < RR.factor(1500)


def test_each_driver_is_judged_on_their_own_rating_alone():
    # the answer for one RR is the same whoever else has one: there is nothing to compare with
    assert RR.adjust(1.0, 2400) == RR.adjust(1.0, 2400)
    assert "median" not in RR.adjust.__code__.co_varnames and not hasattr(RR, "median")
    assert RR.adjust(0.5, 2400, neutral=1000, weight=1) == pytest.approx(0.5 * 1000 / 2400)


def test_the_composite_is_left_alone_when_there_is_nothing_to_add():
    assert RR.adjust(1.2, None) == 1.2 and RR.adjust(1.2, "") == 1.2 and RR.adjust(1.2, "x") == 1.2          # no rating
    assert RR.adjust(None, 2400) is None and RR.adjust("", 2400) == ""                                        # no composite
    assert RR.adjust(1.2, 2400, weight=0) == 1.2                                                              # weight off
    assert RR.factor(None) == 1.0 and RR.factor(2400, neutral=0) == 1.0


def test_the_numbers_match_the_ovr_sheet():
    # the drivers who had a macro rating: the sheet (weight 0.5, neutral point 2000) gave these factors in column Q
    assert RR.NEUTRAL / 2483 == pytest.approx(0.8055, abs=1e-4) and RR.NEUTRAL / 2416 == pytest.approx(0.8278, abs=1e-4) and RR.NEUTRAL / 2789 == pytest.approx(0.7171, abs=1e-4)
    assert RR.adjust(0.20595, 2483) == pytest.approx(0.1848, abs=1e-4)                                        # the sheet's composite for the same driver
    assert RR.adjust(1.24937, 2416) == pytest.approx(1.1367, abs=1e-4)


# ---- hiding a team

def test_a_hidden_teams_ratings_leave_with_it():
    d = {"drivers": pd.DataFrame({"Driver": ["A", "B"], "Team": ["Edge", "Ferrari"]}), "rr": {"A": {"rr": 2000}, "B": {"rr": 2400}}}
    out = OFF.strip(d, {"Ferrari"})
    assert set(out["rr"]) == {"A"} and set(d["rr"]) == {"A", "B"}


# ---- the app writers, on fake sheets

class WS:
    def __init__(self, values=None):
        self.values, self.updates, self.appended = values or [], [], []

    def get_values(self, rng):
        return self.values

    def update(self, range_name=None, values=None, value_input_option=None):
        self.updates.append((range_name, values))

    def append_row(self, row, value_input_option=None):
        self.appended.append(row)


class Book:
    def __init__(self, **tabs):
        self.tabs = tabs

    def worksheet(self, name):
        return self.tabs[name]


def env(book, edits=None):
    ns = {"RR": RR, "team_of": lambda d, drv: d["team"], "need_edit": lambda n: (edits.append(n) if edits is not None else None), "book": lambda key: book}
    exec(compile(ast.Module(body=pull("rr_apply", "rr_auto"), type_ignores=[]), "streamlit_app.py", "exec"), ns)
    return ns


def test_the_sync_writes_the_rating_and_its_history():
    rr_tab, log = WS(tab(["Zed", "Edge", "", "", "", ""])), WS()
    edits = []
    ns = env(Book(**{RR.TAB: rr_tab, RR.LOG_TAB: log}), edits)
    d = {"team": "Edge"}
    line = ns["rr_auto"](d, "Zed", {"rr": {"rr": 2100, "tier": "Gold"}})
    assert "2100" in line and edits == ["Zed"]
    assert rr_tab.updates and rr_tab.updates[0][0] == "C2:F2" and rr_tab.updates[0][1][0][0] == 2100 and rr_tab.updates[0][1][0][2:] == ["sync", "Gold"]
    assert len(log.appended) == 1 and log.appended[0][1:3] == ["Zed", 2100]
    rr_tab.updates.clear()
    log.appended.clear()
    rr_tab.values = tab(["Zed", "Edge", 2100, "2026-12-24", "sync", "Gold"])
    assert "already on record" in ns["rr_auto"](d, "Zed", {"rr": {"rr": 2100}})                  # the same reading again: nothing written
    assert rr_tab.updates == [] and rr_tab.appended == [] and log.appended == []
    assert "none" in ns["rr_auto"](d, "Zed", {}) and "none" in ns["rr_auto"](d, "Zed", {"rr": None})


def test_a_driver_missing_from_the_tab_is_added_by_the_sync():
    rr_tab, log = WS(tab(["Zed", "Edge", 2000, "", "", ""])), WS()
    ns = env(Book(**{RR.TAB: rr_tab, RR.LOG_TAB: log}))
    ns["rr_auto"]({"team": "Snow"}, "Bob", {"rr": {"rr": 1700, "tier": ""}})
    assert rr_tab.appended and rr_tab.appended[0][:3] == ["Bob", "Snow", 1700] and len(log.appended) == 1


def test_a_batch_of_readings_does_not_write_the_same_driver_twice():
    rr_tab, log = WS(tab(["Zed", "Edge", "", "", "", ""])), WS()
    ns = env(Book(**{RR.TAB: rr_tab, RR.LOG_TAB: log}))
    rows = rr_tab.get_values("A1:F400")
    ns["rr_apply"](Book(**{RR.TAB: rr_tab, RR.LOG_TAB: log}), rows, {"team": "Edge"}, "Bob", 1700, "", "profile")
    ns["rr_apply"](Book(**{RR.TAB: rr_tab, RR.LOG_TAB: log}), rows, {"team": "Edge"}, "Bob", 1700, "", "profile")
    assert len(rr_tab.appended) == 1 and len(log.appended) == 1                    # the second reading saw the first


def test_the_sync_report_has_a_ranked_line_and_a_failure_does_not_stop_it():
    base = {"why": lambda e, n=0: str(e)[:n], "load": types.SimpleNamespace(clear=lambda: None), "append_row": lambda *a, **k: None}
    mod = ast.Module(body=pull("apply_sync"), type_ignores=[])
    ok = dict(base, rr_auto=lambda d, drv, g: "Ranked RR 2100 saved.")
    exec(compile(mod, "streamlit_app.py", "exec"), ok)
    assert "Ranked RR 2100 saved." in ok["apply_sync"]({}, "Zed", {}, {}, [], [], [])

    def boom(d, drv, g):
        raise RuntimeError("tab missing")

    bad = dict(base, rr_auto=boom)
    exec(compile(mod, "streamlit_app.py", "exec"), bad)
    out = bad["apply_sync"]({}, "Zed", {}, {}, [], [], [])
    assert any(x.startswith("Ranked RR not written: tab missing") for x in out)


def test_the_loader_and_the_pages_know_about_the_rating():
    # the loader reads the tab (and copes with it missing), and the player pages show it
    assert "RR.TAB" in SRC and "RR.read" in SRC
    tree = ast.parse(SRC)
    sp = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "scan_profiles")
    assert "rr_apply" in ast.get_source_segment(SRC, sp)
