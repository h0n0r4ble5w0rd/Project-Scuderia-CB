"""The card layouts that replaced plain tables: the helpers and the small functions that shape a row into a card, run without Streamlit. Synthetic data only."""
import ast
import os
import re

import pandas as pd

import pll_logic as L

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()
TREE = ast.parse(SRC)
FUNCS = ["md_text", "num_text", "card_grid", "step_list", "level_bars", "_stash_card", "_loadout_card", "rarity_cards"]


class FakeSt:
    class _Box:
        def __enter__(s):
            return s

        def __exit__(s, *a):
            return False

    def __init__(self):
        self.out = []

    def columns(self, n):
        self.out.append(("columns", n))
        return [self._Box() for _ in range(n)]

    def container(self, **k):
        return self._Box()

    def markdown(self, t, **k): self.out.append(("md", t))
    def caption(self, t, **k): self.out.append(("cap", t))
    def progress(self, v, text=None, **k): self.out.append(("bar", round(v, 3), text))


def ns():
    st = FakeSt()
    keep = [n for n in TREE.body if (isinstance(n, ast.FunctionDef) and n.name in FUNCS) or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "_MD_SPECIAL" for t in n.targets))]
    g = {"st": st, "re": re, "L": L, "pd": pd}
    exec(compile(ast.fix_missing_locations(ast.Module(keep, [])), "app", "exec"), g)
    return g, st


def test_text_from_people_cannot_make_markdown():
    g, _ = ns()
    out = g["md_text"]("Boost *gold* [click](http://x) # big")
    assert "*gold*" not in out.replace("\\*", "") and "](" not in out.replace("\\]\\(", "") and out.startswith("Boost \\*gold\\*")
    assert g["md_text"](None) == "" and g["md_text"](5) == "5"


def test_numbers_for_cards():
    g, _ = ns()
    f = g["num_text"]
    assert f(12345) == "12,345" and f("1200.4") == "1,200" and f(3.14159, 2) == "3.14" and f(None) == "-" and f("") == "-" and f(float("nan")) == "-" and f("abc", dash="n/a") == "n/a"


def test_card_grid_lays_cards_out_in_rows_and_shows_every_part():
    g, st = ns()
    g["card_grid"]([{"title": "A", "tag": "Gold", "lines": ["one", "two"], "note": "why"}, {"title": "B", "bar": (3, 10, "3 of 10")}, None, {"title": "C"}], per_row=2)
    assert [o for o in st.out if o[0] == "columns"] == [("columns", 2), ("columns", 2)]           # three cards in rows of two (the empty entry is skipped)
    assert ("md", "**A**  ·  Gold") in st.out and ("md", "one") in st.out and ("cap", "why") in st.out and ("bar", 0.3, "3 of 10") in st.out


def test_card_grid_copes_with_nothing_and_bad_bars():
    g, st = ns()
    g["card_grid"]([], per_row=3)
    g["card_grid"](None)
    assert st.out == []
    g["card_grid"]([{"title": "x", "bar": (99, 10, "t")}, {"title": "y", "bar": (-4, 10, "t")}, {"title": "z", "bar": (1, 0, "t")}], per_row=1)
    assert [o[1] for o in st.out if o[0] == "bar"] == [1.0, 0.0, 0.0]


def test_steps_are_numbered_in_the_title_and_stack_one_per_row():
    g, st = ns()
    g["step_list"]([{"n": 1, "title": "Handling 3 to 4", "tag": "Main", "lines": ["Costs 500 coins."]}, {"n": 2, "title": "Engine 3 to 4"}])
    assert [o for o in st.out if o[0] == "columns"] == [("columns", 1), ("columns", 1)]
    assert ("md", "**1\\. Handling 3 to 4**  ·  Main") in st.out


def test_level_bars_show_level_out_of_the_top():
    g, st = ns()
    g["level_bars"]([("Engine", 12), ("Aero", None), ("Handling", "7"), ("Reliability", float("nan"))], 20)
    assert [o[1:] for o in st.out] == [(0.6, "Engine  12 / 20"), (0.0, "Aero  0 / 20"), (0.35, "Handling  7 / 20"), (0.0, "Reliability  0 / 20")]


def test_a_stash_card_says_what_to_do_and_what_the_advice_rests_on():
    g, _ = ns()
    sell = {"Card": "Boost skill", "Rarity": "G Gold", "Rating": "3 stars", "Score": 41.0, "Rank": 12, "Sell": "3 cards", "Coins": 900, "Why": "Under the line."}
    c = g["_stash_card"](sell, "Sell")
    assert c == {"title": "Boost skill", "tag": "G Gold", "lines": ["Sell 3 cards for about 900 coins", "Score 41 · Rank 12 · Rating 3 stars"], "note": "Under the line."}
    keep = {"Card": "Grip skill", "Rarity": "D Diamond", "Rating": "", "Score": None, "Rank": None, "Keep": "2 cards", "Why": "Strong."}
    c = g["_stash_card"](keep, "Keep")
    assert c["lines"] == ["Keep 2 cards"] and c["note"] == "Strong."
    c = g["_stash_card"]({**sell, "Coins": None, "Sell": "4 uses"}, "Sell")
    assert c["lines"][0] == "Sell 4 uses"


def test_a_loadout_card_names_the_pair():
    g, _ = ns()
    x = {"Skill": "Boost", "Skill rarity": "Gold", "Sponsor": "Acme", "Sponsor rarity": "Silver", "Why": "Fits your build.", "Logged avg placement": 3.2, "_nodata": False}
    assert g["_loadout_card"](x) == {"title": "Boost Gold", "tag": "with Acme Silver", "lines": ["Your team's logged average placement: 3.2"], "note": "Fits your build."}
    assert g["_loadout_card"]({**x, "Logged avg placement": ""})["lines"] == []


def test_one_card_view_makes_one_card_per_rarity_with_effects_as_lines():
    g, _ = ns()
    shown = pd.DataFrame([
        {"Rarity": "S Silver", "Score": 35.0, "Rank": 20, "Sell value": 50, "Uses per stack": "4", "Top Speed": "5%", "Mistake rate": "", "Advice": "Sell"},
        {"Rarity": "D Diamond", "Score": 88.0, "Rank": 2, "Sell value": None, "Uses per stack": "", "Top Speed": "20%", "Mistake rate": "*0.9", "Advice": "Keep"},
    ])
    a, b = g["rarity_cards"](shown)
    assert a == {"title": "S Silver", "tag": "Sell", "lines": ["Top Speed: 5%"], "note": "Score 35 · Rank 20 · Sells for 50 · 4 uses per stack"}
    assert b["lines"] == ["Top Speed: 20%", "Mistake rate: *0.9"] and b["note"] == "Score 88 · Rank 2" and b["tag"] == "Keep"
    none = pd.DataFrame([{"Rarity": "B Bronze", "Score": None, "Rank": None, "Advice": ""}])
    assert g["rarity_cards"](none) == [{"title": "B Bronze", "tag": None, "lines": ["No effect values yet."], "note": ""}]


def test_the_driver_pages_use_cards_for_lists_and_keep_tables_for_comparisons():
    def body(name):
        node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)
        return ast.get_source_segment(SRC, node)
    for name in ("stats_block", "upgrade_eta_block", "reco_stash", "reco_loadout", "tab_planner", "reco_skills", "page_feedback", "profile_overview", "tab_cards"):
        assert "st.dataframe(pd.DataFrame(sell_rows" not in body(name) and "st.dataframe(pd.DataFrame(steps" not in body(name)
    assert "level_bars(" in body("stats_block") and "step_list(" in body("upgrade_eta_block") and "card_grid(" in body("reco_stash") and "card_grid(" in body("page_feedback")
    for name in ("tab_standings", "tab_prices", "tab_telemetry"):
        assert "show_table(" in body(name) or "st.dataframe(" in body(name)       # leaderboards, price lists and telemetry stay tables
