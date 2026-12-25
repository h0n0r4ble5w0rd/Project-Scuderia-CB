"""Tests for pll_offload: teams that are hidden from the app (python3 -m pytest tests/test_offload.py)."""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pll_offload as OFF  # noqa: E402


def _data():
    drivers = pd.DataFrame({"Driver": ["A", "B", "C", "D"], "Team": ["Edge", "Ferrari", "Snow", "Ferrari"]})
    ovr = pd.DataFrame({"Driver": ["A", "B", "C", "D"], "Team": ["Edge", "Ferrari", "Snow", "Ferrari"], "Composite": [9, 8, 7, 6]})
    car = pd.DataFrame({"Driver": ["A", "B", "C"], "Engine": [1, 2, 3]})
    log = pd.DataFrame({"Team": ["Edge", "Ferrari"], "Driver": ["A", "B"], "Name": ["x", "y"]})
    stash = pd.DataFrame({"Team": ["Ferrari", "Snow"], "Driver": ["D", "C"], "Name": ["p", "q"]})
    teams = pd.DataFrame({"Team": ["Edge", "Ferrari", "Snow"], "Drivers": [8, 8, 8]})
    syn = pd.DataFrame({"Driver 1": ["A", "B", "C"], "Driver 2": ["C", "D", "A"], "Note": ["ok", "hidden", "ok"]})
    return dict(drivers=drivers, ovr=ovr, car=car, log=log, stash=stash, teams=teams, syn=syn,
                handles={"A": {"handle": "a"}, "B": {"handle": "b"}}, ballast_rec={"B": (1.0, "2026-12-01"), "C": (2.0, "2026-12-01")},
                assign={"A": "E", "D": "H"}, stamp="s", pairs=[["x"]])


def test_parse_hidden():
    assert OFF.parse_hidden(None) == {"Ferrari"}
    assert OFF.parse_hidden("none") == set()
    assert OFF.parse_hidden("") == set()
    assert OFF.parse_hidden("ferrari, snow") == {"Ferrari", "Snow"}
    assert OFF.parse_hidden("Ferrari;Nobody") == {"Ferrari"}


def test_public_teams_keep_order():
    assert OFF.public_teams({"Ferrari"}) == ["Edge", "BMW", "Carbon", "Snow"]
    assert OFF.public_teams(set()) == OFF.TEAMS_ALL


def test_hidden_drivers():
    d = _data()
    assert OFF.hidden_drivers(d["drivers"], {"Ferrari"}) == {"B", "D"}
    assert OFF.hidden_drivers(d["drivers"], set()) == set()


def test_strip_removes_every_trace():
    d = _data()
    out = OFF.strip(d, {"Ferrari"})
    assert list(out["drivers"]["Driver"]) == ["A", "C"]
    assert list(out["ovr"]["Driver"]) == ["A", "C"]
    assert list(out["car"]["Driver"]) == ["A", "C"]  # no Team column: matched by driver name
    assert list(out["log"]["Driver"]) == ["A"]
    assert list(out["stash"]["Driver"]) == ["C"]
    assert list(out["teams"]["Team"]) == ["Edge", "Snow"]
    assert list(out["syn"]["Note"]) == ["ok", "ok"]  # a pair that names a hidden driver on either side is dropped
    assert "B" not in out["handles"] and "A" in out["handles"]
    assert list(out["ballast_rec"]) == ["C"]
    assert list(out["assign"]) == ["A"]
    assert out["stamp"] == "s" and out["pairs"] == [["x"]]


def test_strip_does_not_change_its_input_and_is_a_no_op_when_nothing_is_hidden():
    d = _data()
    OFF.strip(d, {"Ferrari"})
    assert len(d["drivers"]) == 4 and "B" in d["handles"]
    assert OFF.strip(d, set()) is d


def test_strip_survives_missing_pieces():
    out = OFF.strip({"drivers": pd.DataFrame({"Driver": ["A"], "Team": ["Ferrari"]})}, {"Ferrari"})
    assert out["drivers"].empty
    assert OFF.strip({}, {"Ferrari"}) == {}


def test_strip_roster():
    ro = {"A": {"team": "Edge", "handle": ""}, "B": {"team": "Ferrari", "handle": "b"}, "C": {"team": "", "handle": ""}}
    assert set(OFF.strip_roster(ro, {"Ferrari"})) == {"A", "C"}
    assert OFF.strip_roster(ro, set()) is ro


def test_driver_tab_house_format():
    import pll_driver_page as DP
    reqs = DP.format_requests(42, "#0aac23")
    assert all(("repeatCell" in r) or ("updateSheetProperties" in r) or ("updateDimensionProperties" in r) or ("addBanding" in r) for r in reqs)
    sheet_ids = {(r.get("repeatCell", {}).get("range") or r.get("updateDimensionProperties", {}).get("range") or r.get("addBanding", {}).get("bandedRange", {}).get("range")
                  or r["updateSheetProperties"]["properties"])["sheetId"] for r in reqs}
    assert sheet_ids == {42}
    head = reqs[0]["repeatCell"]
    assert head["range"]["endRowIndex"] == 1 and head["cell"]["userEnteredFormat"]["textFormat"]["bold"] is True
    props = reqs[1]["updateSheetProperties"]
    assert props["properties"]["gridProperties"]["frozenRowCount"] == 1
    assert props["properties"]["tabColorStyle"]["rgbColor"] == {"red": 0.039, "green": 0.675, "blue": 0.137}
    assert DP.format_requests(1, "nonsense")[1]["updateSheetProperties"]["properties"]["tabColorStyle"]["rgbColor"]["red"] == 0.612
    # field masks have no parentheses (the Sheets API rejects them)
    assert all("(" not in r[k]["fields"] for r in reqs for k in r if "fields" in r[k])


def test_bot_hides_a_team(monkeypatch):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "discord-bot"))
    import bot_core as B
    grid = [["Driver", "Team", "Rank", "Composite"], ["A", "Edge", 1, 9.0], ["B", "Ferrari", 2, 8.0], ["C", "ferrari ", 3, 7.0], ["D", "Snow", 4, 6.0]]
    monkeypatch.delenv("PLL_HIDDEN_TEAMS", raising=False)
    assert B.hidden_teams() == {"Ferrari"}
    assert [r["Driver"] for r in B.ovr_rows(grid)] == ["A", "D"]
    monkeypatch.setenv("PLL_HIDDEN_TEAMS", "none")
    assert B.hidden_teams() == set() and [r["Driver"] for r in B.ovr_rows(grid)] == ["A", "B", "C", "D"]
    monkeypatch.setenv("PLL_HIDDEN_TEAMS", "snow;ferrari")
    assert [r["Driver"] for r in B.ovr_rows(grid)] == ["A"]

    class Data:
        def ovr(self):
            return grid

        def teams(self):
            return [["Team", "Median composite"], ["Edge", 9], ["Ferrari", 8], ["Snow", 6]]
    monkeypatch.setenv("PLL_HIDDEN_TEAMS", "Ferrari")
    out = B.cmd_standings({}, Data())["data"]["embeds"]
    text = " ".join(e["description"] for e in out)
    assert "Ferrari" not in text and "Edge" in text and "Snow" in text


def test_places_close_up_when_a_team_is_hidden_and_the_top_ten_is_counted_again():

    ovr = pd.DataFrame({"Driver": list("ABCDEFGHIJKLM"), "Team": ["Edge", "Ferrari", "BMW", "Ferrari", "Edge", "BMW", "Ferrari", "Snow", "Edge", "BMW", "Snow", "Carbon", "Carbon"],
                        "Rank": [1, 2, 3, 4, 4, 4, 7, 8, 9, 10, 11, 12, None], "Composite": [9, 8, 7, 6, 6, 5, 4, 3, 2, 1, 0.5, 0.2, None]})
    teams = pd.DataFrame({"Team": ["Edge", "BMW", "Ferrari", "Snow", "Carbon"], "Drivers in composite top 10": [3, 3, 3, 1, 0]})
    out = OFF.strip({"ovr": ovr, "teams": teams, "drivers": ovr[["Driver", "Team"]]}, {"Ferrari"})
    shown = out["ovr"].set_index("Driver")["Rank"]
    assert "B" not in shown and shown["A"] == 1 and shown["C"] == 2
    assert shown["E"] == 3 and shown["F"] == 3 and shown["H"] == 5       # a tie keeps its shared place and the next place skips one, as before
    assert shown["J"] == 7 and shown["L"] == 9 and pd.isna(shown["M"])  # a driver with no rank stays without one
    assert sorted(x for x in shown.dropna()) == [1, 2, 3, 3, 5, 6, 7, 8, 9]
    top = dict(zip(out["teams"]["Team"], out["teams"]["Drivers in composite top 10"]))
    assert top == {"Edge": 3, "BMW": 3, "Snow": 2, "Carbon": 1}      # Ferrari is gone from the table; the others are counted from the ranks that are left
    assert list(ovr["Rank"].iloc[:3]) == [1, 2, 3] and len(teams) == 5  # the input is not changed
    same = OFF.strip({"ovr": ovr, "teams": teams}, set())
    assert same["ovr"] is ovr and same["teams"] is teams


def test_the_bot_closes_the_places_too(monkeypatch):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "discord-bot"))
    import bot_core as B
    grid = [["Driver", "Team", "Rank", "Composite"], ["A", "Edge", 1, 9.0], ["B", "Ferrari", 2, 8.0], ["C", "BMW", 3, 7.0], ["D", "Snow", 3, 7.0], ["E", "Edge", "", ""], ["F", "Snow", 6, 6.0]]
    monkeypatch.delenv("PLL_HIDDEN_TEAMS", raising=False)
    got = {r["Driver"]: r["Rank"] for r in B.ovr_rows(grid)}
    assert got == {"A": 1, "C": 2, "D": 2, "E": "", "F": 4}
    monkeypatch.setenv("PLL_HIDDEN_TEAMS", "none")
    assert {r["Driver"]: r["Rank"] for r in B.ovr_rows(grid)}["C"] == 3   # nothing hidden: the sheet's places are shown as they are
