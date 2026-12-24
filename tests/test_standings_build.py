"""The reworked Standings page (short views, few columns) and the Build page (a hub that links to each page instead of repeating them). Run without Streamlit; synthetic data."""
import ast
import os
from types import SimpleNamespace

import pandas as pd

import pll_upgrade as UPG

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()
TREE = ast.parse(SRC)


def fn_src(name):
    node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(SRC, node)


def load(names, **ns):
    g = {"pd": pd, "STAND_MEDAL": {1: "🥇", 2: "🥈", 3: "🥉"}, **ns}
    for n in TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            exec(compile(ast.fix_missing_locations(ast.Module([n], [])), "app", "exec"), g)
    return g


def ovr_frame():
    rows = [("Aa", "Edge", 0.2, 1), ("Bb", "Edge", 0.5, 3), ("Cc", "BMW", 0.4, 2), ("Dd", "BMW", 0.9, 5), ("Ee", "Edge", 0.7, 4), ("Ff", "BMW", None, None)]
    return pd.DataFrame({"Driver": [r[0] for r in rows], "Team": [r[1] for r in rows], "Composite": [r[2] for r in rows], "Rank": [r[3] for r in rows],
                         "Partner": ["Bb", "Aa", "", "", "", ""], "Daily AVG": [1] * 6})


# ---------------------------------------------------------------- standings
def test_places_get_medals_for_the_top_three_and_ties_share_a_place():
    g = load(["place_labels"])
    assert g["place_labels"]([1, 2, 3, 4]) == ["🥇", "🥈", "🥉", "4"]
    assert g["place_labels"]([0.1, 0.5, 0.3, 0.9]) == ["🥇", "🥉", "🥈", "4"]       # the value, not the position, decides the place
    assert g["place_labels"]([2, 2, 5, 7]) == ["🥇", "🥇", "🥉", "4"]               # a tie shares a place and the next one skips it
    assert g["place_labels"]([None, 1]) == ["", "🥇"]


def test_the_alliance_board_has_four_columns_and_leaves_out_the_data_columns():
    g = load(["place_labels", "standings_frame"])
    frame, cols, waiting = g["standings_frame"](ovr_frame(), {"Cc"}, None)
    assert cols == ["#", "Driver", "Team", "Composite", "Partner"]
    assert list(frame["Driver"]) == ["Aa", "Cc ⭐", "Bb", "Ee", "Dd"]               # the sheet's rank order, the starred driver marked
    assert list(frame["#"])[:3] == ["🥇", "🥈", "🥉"]
    assert waiting == ["Ff"]                                                           # no composite yet: listed as waiting, not ranked
    assert not {"Daily AVG", "Ballast", "Inputs", "Tier", "Ladder Skill", "Vej"} & set(cols)


def test_a_team_board_ranks_inside_the_team_and_keeps_the_alliance_rank_beside_it():
    g = load(["place_labels", "standings_frame"])
    frame, cols, waiting = g["standings_frame"](ovr_frame(), set(), "BMW")
    assert cols == ["#", "Driver", "Composite", "Alliance rank", "Partner"]
    assert list(frame["Driver"]) == ["Cc", "Dd"] and list(frame["#"]) == ["🥇", "🥈"]
    assert list(frame["Alliance rank"]) == [2, 5]
    assert waiting == ["Ff"]


def test_the_podium_still_gets_the_columns_it_needs():
    g = load(["place_labels", "standings_frame"])
    for team in (None, "Edge"):
        frame, _, _ = g["standings_frame"](ovr_frame(), set(), team)
        assert {"Rank", "Driver", "Team", "Composite"} <= set(frame.columns)
        assert frame["Rank"].tolist() == sorted(frame["Rank"].tolist())


def test_the_team_summary_names_each_teams_best_driver_by_composite():
    g = load(["team_summary"])
    tr = pd.DataFrame({"#": ["🥇", "🥈"], "Team": ["Edge", "BMW"], "Median composite": [0.5, 0.9], "Drivers in composite top 10": ["3", "1"], "Median Daily average": [9, 9]})
    out = g["team_summary"](ovr_frame(), tr)
    assert list(out.columns) == ["#", "Team", "Team composite", "Best driver", "In the top 10"]
    assert out["Best driver"].tolist() == ["Aa", "Cc"] and out["In the top 10"].tolist() == [3, 1]
    assert g["team_summary"](ovr_frame(), None).empty


def test_the_standings_page_is_three_short_views_and_no_chart():
    body = fn_src("tab_standings")
    assert 'views = ["Alliance", "Pairs"] if admin else ["My team", "Alliance", "Pairs"]' in body
    assert "composite_chart" not in SRC and "Alliance leaderboard (all teams)" not in SRC
    assert "Median Daily average" not in body and "Ballast" not in body                 # data-only columns are gone from the page
    pairs = fn_src("standings_pairs")
    assert "Spread" in pairs and pairs.index("if admin:") > pairs.index("Known synergy")   # the extra pair numbers sit behind an admin-only expander
    assert 'if admin:\n        with st.expander("Pairing details")' in pairs


def test_the_teams_page_is_one_table_and_the_team_ranking_is_not_repeated_on_standings():
    assert "team_ranking(" in fn_src("tab_teams") and "show_table(summary)" in fn_src("tab_teams")
    assert "**Team ranking**" not in fn_src("tab_standings")


# ---------------------------------------------------------------- build
class FakeSt:
    class _Box:
        def __init__(s, st):
            s.st = st

        def __enter__(s):
            return s

        def __exit__(s, *a):
            return False

        def container(s, border=False):
            return s

    def __init__(self):
        self.session_state, self.buttons, self.out = {}, [], []

    def caption(self, t, **k): self.out.append(("caption", t))
    def markdown(self, t, **k): self.out.append(("markdown", t))
    def columns(self, n): return [self._Box(self) for _ in range(n)]
    def button(self, label, key=None, on_click=None, args=(), disabled=False, **k):
        self.buttons.append((label, key, on_click, args, disabled))
        return False


def run_hub(cur, stats, view_only=False):
    st = FakeSt()
    ns = {"st": st, "UPG": UPG, "car_levels": lambda d, n: cur, "driver_stats": lambda d, n: (stats, "")}
    g = load(["go_to_build", "my_garage"], **ns)
    g["my_garage"]({}, "Zed", None, ["Zed"], view_only)
    return st, g


def test_the_hub_points_to_each_page_and_does_not_hold_their_content():
    st, g = run_hub({"Engine": 10, "Handling": 4, "Aerodynamics": 3, "Reliability": 2}, {"Pace": 10, "Focus": 6, "Control": 1, "Craft": 1, "Intel": 1, "Nerve": 1})
    assert [b[0] for b in st.buttons] == ["Open Car Planner", "Open Driver Skills", "Open Loadout", "Open Stash"]
    assert [b[3] for b in st.buttons] == [("Car Planner",), ("Driver Skills",), ("Loadout",), ("Stash",)]
    text = " ".join(t for _, t in st.out)
    assert "Raise Handling next" in text and "Work on Nerve next" in text
    body = fn_src("my_garage")
    assert "_profile_section(" not in body and "ballast" not in body.lower().replace("ballast and the daily live under profile, account", "")
    st.buttons[1][2](*st.buttons[1][3])                                                 # a click sets the menu's own key
    assert st.session_state["nav_s_Build"] == "Driver Skills"


def test_a_claimed_driver_cannot_open_the_edit_pages_from_the_hub():
    st, _ = run_hub({"Engine": 3}, {"Pace": 2}, view_only=True)
    disabled = {b[0]: b[4] for b in st.buttons}
    assert disabled == {"Open Car Planner": True, "Open Driver Skills": True, "Open Loadout": False, "Open Stash": False}


def test_the_hub_copes_with_no_data():
    st, _ = run_hub({}, {})
    text = " ".join(t for _, t in st.out)
    assert "No car data yet" in text and "No driver stats yet" in text


def test_nothing_on_build_repeats_another_page_or_holds_ballast():
    assert "GARAGE_STEPS" not in SRC and "garage_strip" not in SRC and "garage_step_" not in SRC
    planner = fn_src("tab_planner")
    assert "stats_block(" not in planner and "upgrade_eta_block" not in SRC and "later = steps[1:shown]" in planner   # driver bars live on Driver Skills; the list starts after the Buy next card
    assert "reco_loadouts(" not in fn_src("reco_stash")                                  # the Loadout page owns loadout advice
    sec = fn_src("_profile_section")
    assert "ballast_panel" not in sec and "ballast_panel" not in fn_src("my_garage")


def test_the_affordability_times_ride_on_the_one_list():
    steps = [{"Order": 1, "Upgrade": "Engine to 5", "Coins": 100, "Running total": 100}, {"Order": 2, "Upgrade": "Handling to 5", "Coins": 300, "Running total": 400}]
    inc = SimpleNamespace(for_driver=lambda rows, name: ([1], (pd.Timestamp("2026-12-20"), 150)), income=lambda pts: {"per_day": 100, "low": 80, "high": 120, "n": 5, "days": 6},
                          days_to_afford=lambda total, bal, est: (0, 0) if total <= bal else (3, 4), phrase=lambda sp: "you can buy it now" if sp == (0, 0) else "in about 3 to 4 days")
    upg = SimpleNamespace(eta_rows=lambda st, bal, est, n: [{"When": inc.phrase(inc.days_to_afford(x["Running total"], bal, est))} for x in st[:n]])
    g = load(["upgrade_eta"], INC=inc, UPG=upg, _inv_rows=lambda: [])
    assert g["upgrade_eta"]({}, "Zed", steps) == {1: "you can buy it now", 2: "in about 3 to 4 days"}
    inc2 = SimpleNamespace(for_driver=lambda rows, name: ([], None), income=lambda pts: None)
    g2 = load(["upgrade_eta"], INC=inc2, UPG=upg, _inv_rows=lambda: [])
    assert g2["upgrade_eta"]({}, "Zed", steps) == {} and g2["upgrade_eta"]({}, "Zed", []) == {}


def test_the_player_pages_give_guidance_without_explaining_how_it_is_worked_out():
    src = open(os.path.join(os.path.dirname(__file__), "..", "streamlit_app.py"), encoding="utf-8").read()
    gone = ["The composite combines", "How cards are scored", "Known synergy is what the sheet", "Worked out from your last sync",
            "Unlock combos first", "Costs are from level 0 using the sheet", "Link to results:", "It refreshes by itself every 5 minutes",
            "Stash size", "Only these real league rounds go into the Ladder tab",
            "Edit Current to match your car", "Where you stand and what to do next", "Best pair first", "Lower composite is better",
            "More RR is better", "Pick up to", "give more for the coins", "The ring on a pin", "light it up on the car",
            "Your team's logged average placement", "Combos in the game:", "chest(s) waiting", "Edit any target", "Saving creates a new plan",
            "rank correlation with lap time", "Positive means you are ahead", "Speed is in the game's own unit", "Levels above 10 are dev levels"]
    assert [g for g in gone if g in src] == []
