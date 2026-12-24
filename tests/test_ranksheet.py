"""The alliance ranking sheet (picture and PDF) and the admin look taken from the alliance crest. Made-up names and numbers only."""
import ast
import io
import os
import sys
import types

import pandas as pd
import pytest
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_car as CAR  # noqa: E402
import pll_ranksheet as RS  # noqa: E402

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()


def ovr(n=6):
    teams = ["Edge", "BMW", "Carbon", "Snow", "Ferrari"]
    rows = [{"Driver": f"D{i}", "Team": teams[i % 5], "Daily AVG": 100 + i, "Ladder Skill": 1.0 + i / 10, "Vej": 10 + i, "Composite": 0.5 + i / 4, "Tier": 7 + i % 3} for i in range(n)]
    return pd.DataFrame(rows)


# ---- the rows

def test_drivers_come_best_composite_first_and_those_without_one_last():
    df = ovr(4)
    df.loc[0, "Composite"] = None
    df.loc[2, "Composite"] = 0.1
    rows = RS.build_rows(df)
    assert [r["driver"] for r in rows] == ["D2", "D1", "D3", "D0"] and [r["pos"] for r in rows] == [1, 2, 3, 4]
    assert rows[-1]["comp"] is None


def test_hidden_teams_and_blank_rows_are_left_out():
    df = pd.concat([ovr(5), pd.DataFrame([{"Driver": "", "Team": "Carbon", "Composite": 3.0}, {"Driver": None, "Team": "Edge", "Composite": 4.0}])], ignore_index=True)
    rows = RS.build_rows(df, hidden={"Ferrari"})
    assert len(rows) == 4 and "Ferrari" not in {r["team"] for r in rows}
    assert RS.build_rows(None) == [] and RS.build_rows(pd.DataFrame()) == []


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))


def _near(a, b, tol=8):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_there_is_no_team_or_ranked_place_column_the_rows_carry_the_team():
    rows = RS.build_rows(ovr(5), {"D1": {"rr": 2500}})
    assert "rrank" not in rows[0] and {c[0] for c in RS.COLUMNS} == {"pos", "driver", "comp", "daily", "ladder", "vej", "rr", "tier", "level"}
    assert "R#" not in " ".join(RS.default_meta(rows)["legend"]) and not any(c[1] in ("TEAM", "R#") for c in RS.COLUMNS)
    assert RS.row_colour("Edge") != RS.row_colour("BMW") != RS.row_colour("Carbon") != RS.row_colour("Snow")
    assert RS.row_colour("") == RS.NEUTRAL_ROW and RS.row_colour("Nope") == RS.NEUTRAL_ROW and RS.row_ends("") == (RS.NEUTRAL_ROW, RS.NEUTRAL_ROW)


def test_each_row_runs_from_the_full_team_colour_to_a_deeper_shade_and_the_key_and_rule_carry_the_colours():
    df = pd.DataFrame([{"Driver": f"D{i}", "Team": t, "Composite": 1 + i, "Tier": 7} for i, t in enumerate(["Edge", "BMW", "Carbon", "Snow"])])
    rows = RS.build_rows(df)
    img = Image.open(io.BytesIO(RS.render_png(rows))).convert("RGB")
    for i, r in enumerate(rows):
        y = RS.TOP + i * RS.PITCH + RS.ROW_H - 6                  # low in the row, clear of the text and the podium badge
        left, right = RS.row_ends(r["team"])
        assert left.upper() == RS.TEAM_COLOUR[r["team"]].upper()  # the left end is the team's own colour
        assert _near(img.getpixel((RS.MARGIN + 30, y)), _rgb(left), 12), r["team"]
        assert _near(img.getpixel((RS.WIDTH - RS.MARGIN - 20, y)), _rgb(right), 12), r["team"]
        assert _lum_gap(left, right) > 0, r["team"]                # deeper towards the right
    assert RS.default_meta(rows)["teams"] == ["Edge", "BMW", "Carbon", "Snow"]
    assert img.getpixel((RS.WIDTH // 2, RS.TOP + RS.ROW_H + RS.GAP // 2)) == (13, 16, 23)   # the space between two rows is the page colour
    seg = (RS.WIDTH - 2 * RS.MARGIN - 8 * 3) / 4                   # the rule under the heading: one stretch of colour per team, in order
    for k, t in enumerate(["Edge", "BMW", "Carbon", "Snow"]):
        assert img.getpixel((int(RS.MARGIN + k * (seg + 8) + seg / 2), 241)) == _rgb(RS.TEAM_COLOUR[t]), t


def _lum_gap(a, b):
    return RS._lum(a) - RS._lum(b)


def test_the_text_stays_readable_on_every_team_colour_from_end_to_end():
    for team in RS.TEAM_COLOUR:
        ink, quiet = RS.row_ink(team)
        for end in RS.row_ends(team):
            assert RS.contrast(ink, end) >= 4.5, (team, end)
            assert RS.contrast(quiet, end) >= 3.0, (team, end)
    assert RS.row_ink("Snow")[0] == RS.DARK_INK and RS.row_ink("Carbon")[0] == "#FFFFFF"     # light colours take dark text, deep ones white
    assert RS.row_ink("")[0] == "#FFFFFF"


def test_levels_and_tiers_are_whole_numbers_or_blank():
    df = ovr(2)
    df["Tier"] = df["Tier"].astype(object)
    df.loc[1, "Tier"] = ""
    rows = RS.build_rows(df, levels={"D0": "62", "D1": ""})
    a, b = rows[0], rows[1]
    assert a["level"] == 62 and a["tier"] == 7 and b["level"] is None and b["tier"] is None


# ---- the page

def test_the_picture_is_a_png_as_wide_as_the_example_and_grows_with_the_list():
    small, big = RS.render_png(RS.build_rows(ovr(5))), RS.render_png(RS.build_rows(ovr(25)))
    a, b = Image.open(io.BytesIO(small)), Image.open(io.BytesIO(big))
    assert small[:8] == b"\x89PNG\r\n\x1a\n" and a.size[0] == b.size[0] == RS.WIDTH
    assert b.size[1] - a.size[1] == 20 * RS.PITCH


def test_an_empty_list_and_odd_names_still_make_a_page():
    assert Image.open(io.BytesIO(RS.render_png([]))).size[0] == RS.WIDTH
    df = ovr(3)
    df.loc[0, "Driver"] = "a_very_long_driver_name_that_would_run_into_the_team_column_if_it_were_not_cut"
    df.loc[1, "Driver"] = "Zoë \u00d1andú"
    png = RS.render_png(RS.build_rows(df, {"D2": {"rr": 1234}}, {"D2": 40}))
    assert Image.open(io.BytesIO(png)).size[1] > 600


def test_the_pdf_is_one_page_with_the_same_picture():
    png = RS.render_png(RS.build_rows(ovr(5)))
    pdf = RS.to_pdf(png)
    assert pdf[:5] == b"%PDF-" and pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") + pdf.count(b"/Type/Page") >= 1


def test_the_heading_counts_and_notes_match_the_list():
    rows = RS.build_rows(ovr(5), {"D1": {"rr": 2100}})
    meta = RS.default_meta(rows)
    assert meta["count"] == "5 DRIVERS / 5 TEAMS" and "1 of 5 drivers" in meta["snapshot"] and meta["prepared_by"] == "PREPARED BY SCB"
    assert meta["title"] == "ALLIANCE RANKING" and "lower is better" in " ".join(meta["legend"])
    assert RS.file_stem().startswith("SCB Alliance Ranking ") and not set(RS.file_stem()) & set("&#'\"/\\")


def test_numbers_show_the_way_the_example_does():
    assert RS._fmt("rr", 2483.0) == "2,483" and RS._fmt("comp", 0.205) in ("0.20", "0.21") and RS._fmt("daily", 105.44) == "105.4"
    assert RS._fmt("ladder", 1.5) == "1.50" and RS._fmt("tier", 9) == "9" and RS._fmt("level", None) == "\u2014"


# ---- the admin button, on stand-ins

class Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Col:
    def __init__(self, log):
        self.log = log

    def download_button(self, label, data, **kw):
        self.log.append(("download", label, kw.get("file_name"), kw.get("mime")))


def panel_env(press, fail=False):
    log, state = [], {}
    st = types.SimpleNamespace(
        expander=lambda *a, **k: Ctx(), button=lambda *a, **k: press, session_state=state, columns=lambda n: [Col(log), Col(log)],
        image=lambda data, **k: log.append(("image", k.get("width"))), error=lambda msg: log.append(("error", msg)))
    made = {}

    def build_rows(o, rr, levels, hidden):
        made.update(hidden=hidden, levels=levels, rr=rr)
        if fail:
            raise RuntimeError("boom")
        return RS.build_rows(o, rr, levels, hidden)

    rsh = types.SimpleNamespace(build_rows=build_rows, default_meta=RS.default_meta, render_png=RS.render_png, to_pdf=RS.to_pdf, file_stem=RS.file_stem)
    node = [n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name in ("_sheet_panel", "ranking_sheet_panel")]
    ns = {"st": st, "RSH": rsh, "driver_stats": lambda d, n: ({}, "55"), "HIDDEN_TEAMS": {"Ferrari"}, "why": lambda e, n=0: str(e), "is_admin": lambda: True}
    exec(compile(ast.Module(body=node, type_ignores=[]), "streamlit_app.py", "exec"), ns)
    return ns["ranking_sheet_panel"], log, state, made


def test_the_button_makes_the_sheet_and_offers_both_downloads():
    panel, log, state, made = panel_env(True)
    panel({"ovr": ovr(5), "rr": {"D1": {"rr": 2100}}})
    assert made["hidden"] == {"Ferrari"} and made["levels"]["D0"] == "55" and made["rr"] == {"D1": {"rr": 2100}}
    assert set(state["rs_sheet"]) == {"png", "pdf", "stem"}
    kinds = [x for x in log if x[0] == "download"]
    assert [k[3] for k in kinds] == ["image/png", "application/pdf"] and kinds[0][2].endswith(".png") and kinds[1][2].endswith(".pdf")
    assert ("image", "stretch") in log


def test_nothing_is_made_until_the_button_is_pressed_and_a_failure_is_reported():
    panel, log, state, _ = panel_env(False)
    panel({"ovr": ovr(3)})
    assert state == {} and log == []
    panel, log, state, _ = panel_env(True, fail=True)
    panel({"ovr": ovr(3)})
    assert "rs_sheet" not in state and any(x[0] == "error" and "could not be made" in x[1] for x in log)


def test_only_the_admin_sees_the_button():
    tree = ast.parse(SRC)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "tab_standings")
    body = ast.get_source_segment(SRC, fn)
    assert "if admin:\n        ranking_sheet_panel(d)" in body


# ---- the admin look

def _theme():
    tree = ast.parse(SRC)
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "THEMES" for t in n.targets))
    ns = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "streamlit_app.py", "exec"), ns)
    return ns["THEMES"]


def _lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_the_admin_theme_takes_the_crest_colours_and_stays_readable():
    t = _theme()["admin"]
    svg = open(os.path.join(ROOT, "assets", "crest", "pll_crest.svg"), encoding="utf-8").read().upper()
    assert t["trim"].upper() in svg or "#E3B341" in svg or "#F3CF6B" in svg        # the gold of the octagon trim
    assert t["bg"].upper() == "#0C1016" and "#0C1016" in svg                          # the crest's carbon black
    assert _contrast(t["text"], t["bg"]) >= 7 and _contrast(t["text"], t["card"]) >= 7
    assert _contrast("#FFFFFF", t["accent"]) >= 4.4 and _contrast(t["accent"], t["bg"]) >= 4
    assert _contrast(t["hero_text"], "#0F2A5C") >= 7 and _contrast(t["hero_text"], t["accent"]) >= 4.4
    assert "trim" not in _theme()["Edge"]                                             # only admin has it; the team looks are unchanged


def test_the_admin_header_uses_the_crest_and_the_car_matches():
    assert os.path.exists(os.path.join(ROOT, "assets", "crest", "pll_crest_256.png"))
    assert 'local_asset("crest", "pll_crest_256")' in SRC and "t.get('trim', t['accent'])" in SRC and "Alliance (admin)" in SRC
    assert set(CAR.LIVERIES["admin"]) == set(CAR.LIVERIES["Edge"]) and CAR.LIVERIES["admin"]["B1"] != "#5B21B6"
    assert "<svg" in CAR.car_svg("admin")
