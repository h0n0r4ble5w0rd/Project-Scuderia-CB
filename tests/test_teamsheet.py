"""The alliance teams sheet (ranking table, leadership, scoring leader, a card per team with perks) and its admin button. Made-up names and numbers only."""
import ast
import io
import os
import sys
import types

import pandas as pd
from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_ranksheet as RS  # noqa: E402
import pll_teamsheet as TS  # noqa: E402

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()
HEAD = ["Our team", "In-game team", "Team page", "Handle", "Team role", "Level", "Roster driver", "Handle status"]


def hand(team, role, driver, handle="secret_handle_1"):
    return [team, "In-game " + team, "/teams/x", handle, role, "50", driver, "Saved"]


def tr():
    rows = [("Edge", 0.6, 121.1, "E2", 70.9, 5), ("Snow", 1.02, 152.0, "S1", 82.0, 2), ("BMW", 1.6, 188.3, "B1", 113.3, 2), ("Carbon", None, None, "", None, None), ("", 9, 9, "", 9, 9)]
    return pd.DataFrame([{"#": str(i + 1), "Team": t, "Median composite": c, "Median Daily average": d, "Best driver (Daily)": b, "Best Daily average": bd, "Drivers in composite top 10": n}
                         for i, (t, c, d, b, bd, n) in enumerate(rows)])


def ovr():
    rows = [("E1", "Edge", .18), ("E2", "Edge", .46), ("E3", "Edge", None), ("S1", "Snow", .48), ("S2", "Snow", .56), ("B1", "BMW", .69), ("B2", "BMW", .31), ("C1", "Carbon", None)]
    return pd.DataFrame([{"Driver": n, "Team": t, "Composite": c} for n, t, c in rows])


def lead():
    return TS.parse_leadership([HEAD, hand("Edge", "Principal", "E1"), hand("Edge", "Engineer", "E2"), hand("Edge", "Engineer", "E3"), hand("Edge", "Driver", "Z9"),
                                hand("Snow", "Principal", "S1"), hand("Snow", "Engineer", "S2"), hand("BMW", "Engineer", "S1"), hand("BMW", "Principal", "")])


# ---- reading the tabs

def test_leadership_keeps_only_principals_and_engineers_by_roster_name_and_never_a_game_handle():
    got = lead()
    assert got["Edge"] == {"principal": ["E1"], "engineers": ["E2", "E3"]} and got["Snow"]["principal"] == ["S1"]
    assert "secret_handle_1" not in repr(got) and TS.parse_leadership(None) == {} and TS.parse_leadership([HEAD]) == {}
    assert TS.parse_leadership([hand("Edge", "principal", "E1"), hand("Edge", "Principal", "E1")])["Edge"]["principal"] == ["E1"]       # any case, no repeats


def test_perks_come_from_the_perks_tab_and_a_missing_tab_is_just_empty():
    got = TS.parse_perks([["Team", "Perk", "Level", "Effect"], ["Edge", "Pit Crew", "3", ""], ["Edge", "Lab", "", "x"], ["Snow", "", "1", ""], ["", "Orphan", "1", ""], ["BMW", "Aero"]])
    assert [p["perk"] for p in got["Edge"]] == ["Pit Crew", "Lab"] and got["Edge"][0]["level"] == "3" and got["BMW"][0]["level"] == "" and "Snow" not in got
    assert TS.parse_perks(None) == {} and TS.parse_perks([]) == {}


# ---- the teams

def test_teams_keep_the_ranking_order_and_get_their_leaders_and_scoring_leader():
    teams = TS.build_teams(tr(), ovr(), lead(), {"Edge": [{"perk": "Pit Crew", "level": "3", "effect": ""}]}, {"Ferrari"})
    assert [t["team"] for t in teams] == ["Edge", "Snow", "BMW", "Carbon"] and [t["pos"] for t in teams] == [1, 2, 3, 4]
    e, s, b, c = teams
    assert e["principal"] == "E1" and e["engineers"] == ["E2", "E3"] and e["leader"] == "E1" and e["leader_comp"] == 0.18 and e["drivers"] == 3 and e["top10"] == 5
    assert b["leader"] == "B2" and b["leader_comp"] == 0.31 and s["engineers"] == ["S2"] and [p["perk"] for p in e["perks"]] == ["Pit Crew"] and s["perks"] == []
    assert c["leader"] == "" and c["comp"] is None and c["top10"] is None and c["principal"] == "" and c["engineers"] == []


def test_a_leader_only_counts_for_the_team_the_roster_puts_them_in():
    b = next(t for t in TS.build_teams(tr(), ovr(), lead()) if t["team"] == "BMW")
    assert b["engineers"] == [] and b["principal"] == ""           # S1 is a Snow driver, so a BMW row naming S1 does not count; a blank roster driver is skipped


def test_hidden_teams_and_empty_input_are_left_out():
    assert "Edge" not in [t["team"] for t in TS.build_teams(tr(), ovr(), hidden={"edge"})]
    assert TS.build_teams(None, ovr()) == [] and TS.build_teams(pd.DataFrame(), None) == []


# ---- the page

def sample():
    perks = {"Snow": [{"perk": f"Perk number {i}", "level": str(i), "effect": ""} for i in range(1, 9)], "Edge": [{"perk": "Pit Crew", "level": "3", "effect": ""}]}
    return TS.build_teams(tr(), ovr(), lead(), perks)


def _rgb(h):
    return tuple(int(h.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4))


def _near(a, b, tol=12):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_the_table_rows_and_the_card_bands_are_in_each_teams_colour():
    teams = sample()
    img = Image.open(io.BytesIO(TS.render_png(teams))).convert("RGB")
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    y = RS.TOP + len(teams) * TS.TABLE_PITCH + 60
    for i, t in enumerate(teams):
        left, right = RS.row_ends(t["team"])
        ty = RS.TOP + i * TS.TABLE_PITCH + TS.TABLE_H - 6
        assert _near(img.getpixel((RS.MARGIN + 30, ty)), _rgb(left)) and _near(img.getpixel((RS.WIDTH - RS.MARGIN - 20, ty)), _rgb(right)), t["team"]
        by = y + 56                                              # low in the card's band, clear of the text
        assert _near(img.getpixel((RS.MARGIN + 30, by)), _rgb(left)), t["team"]
        y += TS.card_height(probe, t) + TS.CARD_GAP
    assert not any(c[1] in ("TEAM COMP.", "R#") and c[0] == "rrank" for c in TS.COLUMNS)


def test_the_heading_rule_has_one_stretch_per_team_in_ranking_order_and_there_is_no_team_key():
    teams = sample()
    meta = TS.default_meta(teams)
    assert meta["teams"] == ["Edge", "Snow", "BMW", "Carbon"] and meta["no_key"] and meta["count"] == "4 TEAMS / 8 DRIVERS"
    img = Image.open(io.BytesIO(TS.render_png(teams))).convert("RGB")
    seg = (RS.WIDTH - 2 * RS.MARGIN - 8 * 3) / 4
    for k, name in enumerate(meta["teams"]):
        assert img.getpixel((int(RS.MARGIN + k * (seg + 8) + seg / 2), 241)) == _rgb(RS.TEAM_COLOUR[name]), name
    with_key = RS.tail_height({**meta, "no_key": False}) - RS.tail_height(meta)
    assert with_key == 70


def test_perks_wrap_onto_more_rows_and_an_empty_card_says_so():
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    inner = RS.WIDTH - 2 * RS.MARGIN - 56
    many = [{"perk": f"Perk number {i}", "level": str(i), "effect": ""} for i in range(1, 9)]
    rows = TS._perk_rows(probe, many, inner)
    assert len(rows) >= 2 and sum(len(r) for r in rows) == 8 and all(x + w <= inner for r in rows for x, w, *_ in r)
    assert TS._perk_rows(probe, [], inner) == [[]]
    teams = sample()
    snow = next(t for t in teams if t["team"] == "Snow")
    bmw = next(t for t in teams if t["team"] == "BMW")
    assert TS.card_height(probe, snow) - TS.card_height(probe, bmw) == (len(rows) - 1) * 54
    assert TS._perk_text({"perk": "Lab", "level": "3"}) == ("Lab", "Lv 3") and TS._perk_text({"perk": "Lab", "level": "Gold"}) == ("Lab", "Gold") and TS._perk_text({"perk": "Lab", "level": ""}) == ("Lab", "")


def test_four_engineers_wrap_and_long_names_are_cut_and_an_empty_sheet_still_renders():
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f = RS.font(25)
    lines = TS._wrap(probe, ["Exo", "Nathan", "Zie", "Bari"], f, 320)
    assert lines == ["Exo, Nathan, Zie, Bari"] and TS._wrap(probe, [], f, 320) == []
    many = TS._wrap(probe, [f"Driver{i}" for i in range(10)], f, 320)
    assert len(many) == 2 and many[-1].endswith("\u2026") and all(probe.textlength(x, font=f) <= 320 for x in many)
    teams = sample()
    teams[0]["engineers"] = [f"Driver{i}" for i in range(10)]
    teams[1]["principal"] = "a_very_long_principal_name_that_would_run_into_the_engineers"
    teams[2]["perks"] = [{"perk": "A perk with a really long name that goes on and on and on and on", "level": "12", "effect": ""}]
    assert Image.open(io.BytesIO(TS.render_png(teams))).size[0] == RS.WIDTH
    assert Image.open(io.BytesIO(TS.render_png([]))).size[0] == RS.WIDTH


def test_the_page_grows_with_each_team_and_the_pdf_is_one_page():
    teams = sample()
    a = Image.open(io.BytesIO(TS.render_png(teams[:2]))).size[1]
    b = Image.open(io.BytesIO(TS.render_png(teams[:3]))).size[1]
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    assert b - a == TS.TABLE_PITCH + TS.card_height(probe, teams[2]) + TS.CARD_GAP
    pdf = TS.to_pdf(TS.render_png(teams))
    assert pdf[:5] == b"%PDF-" and TS.file_stem().startswith("SCB Team Ranking ") and not set(TS.file_stem()) & set("&#'\"/\\")


def test_the_text_stays_readable_on_the_cards_in_every_team_colour():
    for team, base in RS.TEAM_COLOUR.items():
        for share, label, need in ((0.16, "body", 7), (0.30, "tile", 7), (0.38, "pill", 6)):
            fill = RS._blend(base, RS.BG, share)
            assert RS.contrast(RS.TEXT, fill) >= need, (team, label)
            assert RS.contrast(TS.PILL_LABEL if label == "pill" else TS.LABEL, fill) >= 4.5, (team, label)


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


def panel_env(press, extras_fail=False):
    log, state = [], {}
    st = types.SimpleNamespace(expander=lambda label, *a, **k: (log.append(("expander", label)), Ctx())[1], button=lambda *a, **k: press, session_state=state,
                               columns=lambda n: [Col(log), Col(log)], image=lambda data, **k: log.append(("image", k.get("width"))), error=lambda msg: log.append(("error", msg)))
    names = ("_sheet_panel", "team_sheet_panel")
    nodes = [n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name in names]
    seen = {}

    def team_extras():
        if extras_fail:
            raise RuntimeError("boom")
        return lead(), {}

    def team_ranking(t):
        seen["teams"] = t
        return tr()

    ns = {"st": st, "RSH": RS, "TSH": TS, "HIDDEN_TEAMS": {"Ferrari"}, "why": lambda e, n=0: str(e), "is_admin": lambda: True, "team_extras": team_extras, "team_ranking": team_ranking}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "streamlit_app.py", "exec"), ns)
    return ns["team_sheet_panel"], log, state, seen


def test_the_button_makes_the_teams_sheet_from_the_ranking_and_the_two_tabs():
    panel, log, state, seen = panel_env(True)
    panel({"teams": "raw teams", "ovr": ovr()})
    assert seen["teams"] == "raw teams" and ("expander", "Team ranking sheet") in log
    assert set(state["ts_sheet"]) == {"png", "pdf", "stem"} and state["ts_sheet"]["stem"].startswith("SCB Team Ranking ")
    assert [x[3] for x in log if x[0] == "download"] == ["image/png", "application/pdf"] and ("image", "stretch") in log
    panel, log, state, _ = panel_env(False)
    panel({"teams": "raw teams", "ovr": ovr()})
    assert state == {}
    panel, log, state, _ = panel_env(True, extras_fail=True)
    panel({"teams": "raw teams", "ovr": ovr()})
    assert "ts_sheet" not in state and any(x[0] == "error" and "could not be made" in x[1] for x in log)


def test_only_the_admin_sees_the_teams_button_and_the_tabs_are_read_tolerantly():
    fn = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == "tab_teams")
    assert "show_table(summary)\n    if admin:\n        team_sheet_panel(d)" in ast.get_source_segment(SRC, fn)
    ex = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == "team_extras")
    body = ast.get_source_segment(SRC, ex)
    assert "'Team Handles'" in body and "'Team Perks'" in body and "except Exception" in body and "PLLSTATS_ID" in body
