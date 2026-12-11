"""pll_release: the Release tab read for the app, the plan for writing it into the Ranked tab, and the in-memory overlay."""
import json
import os

import pandas as pd

import pll_release as R
import pll_testloop as TL

HERE = os.path.dirname(__file__)
REL = json.load(open(os.path.join(HERE, "fixtures", "release_tab.json"), encoding="utf-8"))
RANKED_HEAD = ["Map", "Priority", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Pits", "4 Lap tires", "6 Lap tires", "8 Lap tires", "10 Lap tires",
               "4 Lap tires/w fuel", "6 Lap tires/w fuel", "8 Lap tires/w fuel", "10 Lap tires/w fuel", "Notes, Comments, Future Testing"]
ALBERT = ["Albert Park", "Handling", "7", "7", "1", "1", "10", "5", "1", "1", "1", "5", "6/4/1/1", "H(Balanced)", "H(Conserve)", "", "", "S/S(Push)", "", "", "", "Own note about tyres"]


def parsed():
    return R.parse(REL)


def test_map_key():
    assert R.map_key("Albert Park Circuit") == R.map_key("Albert Park") == "albert park"
    assert R.map_key("Autódromo Hermanos Rodríguez") == R.map_key("Hermanos Rodriguez")
    assert R.map_key("") == ""


def test_parse_reads_the_header_and_the_update_time():
    p = parsed()
    assert p["updated"] == "2026-12-11 08:28"
    assert [r["Map"] for r in p["rows"]] == ["Albert Park Circuit", "Autódromo Hermanos Rodríguez", "Bahrain International Circuit", "Circuit de Monaco", "Silverstone Circuit"]
    assert all(R.has_build(r) for r in p["rows"])
    assert R.parse([])["rows"] == [] and R.parse([["nothing"]])["rows"] == []


def test_summary_and_plan_text():
    mex = parsed()["rows"][1]
    assert R.summary(mex) == "Release 1: 4 runs, -1.36 s vs the other car"
    assert R.plan_text(mex) == "Balanced strategy, Balanced pace, defend Off"
    assert R.plan_text(parsed()["rows"][0]) == ""   # Albert Park's release carries no plan


def test_plan_sync_adds_new_maps_and_only_touches_numbers_on_an_own_row():
    steps = R.plan_sync([RANKED_HEAD, ALBERT], parsed()["rows"], laps=6)
    by = {s["name"]: s for s in steps}
    assert set(by) == {"Albert Park Circuit", "Autódromo Hermanos Rodríguez", "Bahrain International Circuit", "Circuit de Monaco", "Silverstone Circuit"}
    own = by["Albert Park Circuit"]
    assert own["kind"] == "own row" and own["row"] == 2
    assert own["fields"] == {"Nerve": "6"}   # only the number that differs; the tyre plans and the note stay
    mex = by["Autódromo Hermanos Rodríguez"]
    assert mex["kind"] == "new" and mex["row"] is None and mex["new_row"] == 3
    f = mex["fields"]
    assert f["Map"] == "Autódromo Hermanos Rodríguez" and f["Engine"] == "7" and f["Handling"] == "5" and f["Aero"] == "3" and f["Nerve"] == "10"
    assert f["Pits"] == "6/4/1/1" and f["6 Lap tires"] == "H(Balanced)"
    assert f["Notes, Comments, Future Testing"].startswith("Auto: release 1, 4 runs, median -1.357s")
    assert [s["new_row"] for s in steps if s["kind"] == "new"] == [3, 4, 5, 6]


def test_plan_sync_is_quiet_when_the_tab_already_matches():
    steps = R.plan_sync([RANKED_HEAD, ALBERT], parsed()["rows"], laps=6)
    rows = [RANKED_HEAD, ALBERT]
    for s in steps:   # apply them to an in-memory copy
        cur = dict(zip(RANKED_HEAD, ALBERT)) if s["row"] else {}
        cur.update(s["fields"])
        row = [cur.get(h, "") for h in RANKED_HEAD]
        if s["row"]:
            rows[s["row"] - 1] = row
        else:
            rows.append(row)
    assert R.plan_sync(rows, parsed()["rows"], laps=6) == []


def test_a_person_s_notes_and_priority_stay_on_an_exact_row():
    head = RANKED_HEAD
    row = ["Circuit de Monaco", "Aero", "1", "1", "1", "1", "1", "1", "1", "1", "1", "1", "1/1/1/1", "", "M(Push)", "", "", "", "", "", "", "my note | Auto: old"]
    step = [s for s in R.plan_sync([head, row], parsed()["rows"]) if s["name"] == "Circuit de Monaco"][0]
    assert step["kind"] == "update" and step["row"] == 2
    assert "Priority" not in step["fields"]
    assert step["fields"]["Notes, Comments, Future Testing"].startswith("my note | Auto: release 1")
    assert step["fields"]["6 Lap tires"] == "H(Balanced)" and step["fields"]["Engine"] == "5"


def test_maps_without_a_build_get_a_placeholder_only_when_they_have_no_row():
    rows = [["Map", "Status", "Setup key"], ["Monza", "Not tested yet", ""]]
    head = RANKED_HEAD
    assert R.plan_sync([head], R.parse([["Map", "Status", "Setup key"], ["Monza", "Not tested yet", ""]])["rows"]) == [
        {"name": "Monza", "row": None, "fields": {"Map": "Monza", "Notes, Comments, Future Testing": "Auto: not tested yet"}, "kind": "placeholder", "new_row": 2}]
    assert R.plan_sync([head, ["monza"] + [""] * 21], R.parse([["Map"], ["Monza"]])["rows"]) == []
    assert rows  # keep the sample readable


def test_only_limits_the_plan_to_one_map():
    steps = R.plan_sync([RANKED_HEAD, ALBERT], parsed()["rows"], only="Silverstone")
    assert [s["name"] for s in steps] == ["Silverstone Circuit"]


def test_overlay_does_not_touch_its_input_and_adds_the_release_columns():
    df = pd.DataFrame([ALBERT], columns=RANKED_HEAD, index=[7])
    before = df.copy()
    out = R.overlay(df, parsed()["rows"])
    assert df.equals(before)
    assert list(out["Map"]) == ["Albert Park", "Autódromo Hermanos Rodríguez", "Bahrain International Circuit", "Circuit de Monaco", "Silverstone Circuit"]
    assert out.loc[0, "Nerve"] == "6" and out.loc[0, "6 Lap tires"] == "H(Conserve)" and out.loc[0, "Notes, Comments, Future Testing"] == "Own note about tyres"
    assert out.loc[0, "Release"].startswith("Release 1: 5 runs")
    assert out.loc[1, "Release"] == "Release 1: 4 runs, -1.36 s vs the other car" and out.loc[1, "Race plan"].startswith("Balanced strategy")
    assert R.overlay(df, [])["Release"].tolist() == [""]
    assert list(R.overlay(pd.DataFrame(columns=RANKED_HEAD), parsed()["rows"])["Map"])[0] == "Albert Park Circuit"


def test_publish_fields_keeps_its_old_note_unless_given_one():
    key = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Push|Off"
    old = TL.publish_fields(key, {"n": 4, "median": -1.0, "delta": True}, RANKED_HEAD, {}, 6, 9)
    assert old["Notes, Comments, Future Testing"] == "Auto: best build of 4 runs (of 9 on this map), median -1.000s vs the other car"
    new = TL.publish_fields(key, {"n": 4, "median": -1.0, "delta": True}, RANKED_HEAD, {}, 6, 9, note="Auto: x")
    assert new["Notes, Comments, Future Testing"] == "Auto: x"


def test_ranked_cards_show_the_release_line():
    import pll_ranked as RK
    df = R.overlay(pd.DataFrame([ALBERT], columns=RANKED_HEAD), parsed()["rows"])
    html = RK.map_cards_html(df)
    assert "Release 1: 4 runs, -1.36 s vs the other car" in html and "Balanced strategy, Balanced pace, defend Off" in html
    assert RK.strategy_html(df).count("Release 1:") == 5
    plain = pd.DataFrame([ALBERT], columns=RANKED_HEAD)   # no Release columns: the cards are as before
    assert "Release" not in RK.map_cards_html(plain) and "Release" not in RK.strategy_html(plain)
