"""pll_charts: the specs it builds, that nothing in the data can break out of the page, and (when Playwright is installed) that the page really draws."""
import json
import math
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pll_charts as C  # noqa: E402


def _spec_from_html(doc):
    m = re.search(r"var S=(\{.*?\}), INK=", doc, re.S)
    return json.loads(m.group(1))


def test_assign_slots_keeps_survivors_and_fills_the_lowest_free_slot():
    a = C.assign_slots({}, ["x", "y", "z"])
    assert a == {"x": 0, "y": 1, "z": 2}
    b = C.assign_slots(a, ["x", "z", "w"])  # y left: z keeps 2, x keeps 0, the new name takes the free slot 1
    assert b["x"] == 0 and b["z"] == 2 and b["w"] == 1
    c = C.assign_slots(b, ["w"])
    assert c == {"w": 1}


def test_assign_slots_never_hands_out_a_duplicate_within_eight():
    a = C.assign_slots({}, [f"n{i}" for i in range(8)])
    assert sorted(a.values()) == list(range(8))


def test_team_colors_are_fixed_and_unknown_teams_are_grey():
    assert C.team_color("Edge") == C.TEAM_COLORS["Edge"]
    assert C.team_color("Nobody") == "#9C9C9C" and C.team_color(None) == "#9C9C9C"


def test_nan_inf_and_blanks_become_gaps():
    s = C.line_spec([{"name": "a", "values": [1, float("nan"), None, "", float("inf"), 3, "x"]}], list("abcdefg"))
    assert s["series"][0]["values"] == [1.0, None, None, None, None, 3.0, None]


def test_series_beyond_eight_are_dropped_not_given_a_ninth_colour():
    s = C.line_spec([{"name": f"s{i}", "values": [i, i + 1]} for i in range(12)], ["a", "b"])
    assert len(s["series"]) == 8 and len({x["color"] for x in s["series"]}) == 8


def test_data_cannot_break_out_of_the_script_block():
    evil = "</script><img src=x onerror=alert(1)><!--"
    doc, h = C.line_chart([{"name": evil, "values": [1, 2]}], [evil, "b"], title=evil, subtitle=evil, note=evil)
    body = doc.split("<script>", 1)[1]
    assert body.count("</script>") == 1          # only the real closing tag
    assert "<" not in body.split("var S=", 1)[1].split(", INK=", 1)[0]  # no "<" at all inside the data
    assert _spec_from_html(doc)["title"] == evil  # and it round-trips untouched
    assert h > 100
    doc2, _ = C.bar_chart([{"label": evil, "value": 1, "sub": evil, "tip": [(evil, evil)]}], title=evil)
    assert doc2.split("<script>", 1)[1].count("</script>") == 1


def test_height_grows_with_rows_legend_and_note():
    r2 = [{"label": f"r{i}", "value": i} for i in range(2)]
    r9 = [{"label": f"r{i}", "value": i} for i in range(9)]
    assert C.spec_height(C.bar_spec(r9)) > C.spec_height(C.bar_spec(r2))
    one = C.line_spec([{"name": "a", "values": [1, 2]}], ["a", "b"])
    two = C.line_spec([{"name": "a", "values": [1, 2]}, {"name": "b", "values": [2, 1]}], ["a", "b"])
    assert C.spec_height(two) > C.spec_height(one)                # a legend only appears with two or more series
    assert C.spec_height(C.line_spec([{"name": "a", "values": [1]}], ["a"], note="n")) > C.spec_height(C.line_spec([{"name": "a", "values": [1]}], ["a"]))


def test_band_ref_and_hollow_are_carried():
    s = C.line_spec([{"name": "m", "values": [1, 2, 3]}], list("abc"), band={"name": "r", "lo": [0, 1, 2], "hi": [2, 3, 4]}, ref={"name": "ref", "values": [1, 1, 1]}, hollow=[2, 0, 2])
    assert s["band"]["lo"] == [0.0, 1.0, 2.0] and s["ref"]["values"] == [1.0, 1.0, 1.0] and s["hollow"] == [0, 2]


def test_table_text_matches_the_chart():
    s = C.line_spec([{"name": "a", "values": [1, None]}, {"name": "b", "values": [3, 4]}], ["d1", "d2"])
    assert C.table_text(s) == [["d1", 1.0, 3.0], ["d2", None, 4.0]]
    assert C.table_text(C.bar_spec([{"label": "x", "value": 2}])) == [["x", 2.0]]


def _pages():
    days = [f"Dec {d}" for d in range(1, 13)]
    med = [10 + (i * 7) % 9 for i in range(12)]
    yield "line", C.line_chart([{"name": "Median", "values": med}], days, title="t", band={"name": "Best to worst", "lo": [m - 5 for m in med], "hi": [m + 9 for m in med]},
                               invert_y=True, y_int=True, y_min=1, hollow=[3], extra=[f"{i} entries" for i in range(12)], x_title="Day", y_title="Placement")
    yield "multi", C.line_chart([{"name": n, "values": [None if i == 4 else (k + 1) * 3 + i % 4 for i in range(12)], "slot": k} for k, n in enumerate("ABC")], days,
                                ref={"name": "Alliance median", "values": med}, x_title="Day", y_title="Placement")
    yield "gap", C.line_chart([{"name": "Gap", "values": [-2, 1, 3, -1, 0.5], "area": True}], list("12345"), zero_line=True, ann_top="up", ann_bottom="down")
    yield "num", C.line_chart([{"name": "S", "values": [50 + (i % 7) for i in range(200)], "markers": False}], [str(i) for i in range(200)], x_values=[i * 0.5 for i in range(200)])
    yield "bars", C.bar_chart([{"label": "H0n0r", "sub": "Edge", "value": 0.62, "color": C.team_color("Edge"), "tip": [("Rank", "1")], "mark": "*"},
                               {"label": "Precise", "sub": "BMW", "value": 0.71, "color": C.team_color("BMW")}], title="Top", legend=[("Edge", C.team_color("Edge"))], value_fmt={"dec": 2})
    yield "empty", C.line_chart([{"name": "a", "values": [None, None]}], ["a", "b"])
    yield "single", C.line_chart([{"name": "a", "values": [5]}], ["only"])
    yield "negbars", C.bar_chart([{"label": "a", "value": -1.5}, {"label": "b", "value": 2}])


@pytest.mark.parametrize("width", [720, 360])
def test_every_chart_draws_without_errors_and_hover_works(tmp_path, width):
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # browser not installed in this environment
            pytest.skip(f"no browser: {e}")
        for name, (doc, height) in _pages():
            f = tmp_path / f"{name}.html"
            f.write_text(doc, encoding="utf-8")
            pg = browser.new_page(viewport={"width": width, "height": 700})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.goto(f.as_uri())
            pg.wait_for_selector("svg")
            card_h = pg.evaluate("document.getElementById('card').getBoundingClientRect().height")
            assert card_h <= height + 2, f"{name}: card {card_h} taller than the frame {height}"
            nums = pg.evaluate("[...document.querySelectorAll('svg *')].filter(e => ['NaN','undefined','null'].some(w => (e.getAttribute('d')||'').includes(w) || (e.getAttribute('cx')||'')===w || (e.getAttribute('cy')||'')===w)).length")
            assert nums == 0, f"{name}: bad numbers in the drawing"
            assert not errs, f"{name}: {errs}"
            box = pg.evaluate("(() => { const r = document.querySelector('svg').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
            pg.mouse.move(box[0] + box[2] * 0.5, box[1] + box[3] * 0.4)
            pg.wait_for_timeout(120)
            if name in ("line", "multi", "gap", "num", "bars"):
                assert pg.evaluate("document.getElementById('tip').innerText.length") > 0, f"{name}: hovering showed nothing"
            pg.close()
        browser.close()
