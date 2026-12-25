"""Team perks read from the game's team page, and copied onto the Team Perks tab. Made-up numbers only."""
import ast
import json
import os
import sys
import types

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_perks as PK  # noqa: E402
import pll_teamsheet as TSH  # noqa: E402

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()


def perk(key, lane, level, mx, now=None, nxt=None, cost=None):
    return {"key": key, "lane": lane, "level": level, "maxLevel": mx, "unlocksAtTeamLevel": 1, "nextCost": cost, "nowParams": now, "nextParams": nxt, "xpToUnlock": 0}


PERKS = [perk("name-plate", "cosmetic", 1, 1, {}), perk("chat-emotes", "cosmetic", 0, 1, None, {}, 1500),
         perk("sponsorship", "economy", 2, 5, {"pct": 4}, {"pct": 6}, 5000), perk("race-engineers", "performance", 1, 3, {"pct": 2}, {"pct": 4}, 5000),
         perk("aero-department", "performance", 3, 3, {"pct": 3, "tow": "2.4"}), perk("mystery-perk", "performance", 1, 2, {"x": 1})]


def page(perks=PERKS, split=False):
    """A team page the way the game ships it: the data is a JS string with escaped quotes, sometimes cut into chunks."""
    body = json.dumps({"synergyLive": True, "perks": {"enabled": True, "perks": perks, "coins": 1234, "ledger": [{"kind": "contribution", "handle": "someone"}]}}, separators=(",", ":"))
    esc = body.replace("\\", "\\\\").replace('"', '\\"')
    if split:
        cut = esc.index("race-engineers") + 5
        esc = esc[:cut] + '"])</script><script>self.__next_f.push([1,"' + esc[cut:]
    return '<html><body><h1 class="tm-name">Some Team [TAG]</h1><script>self.__next_f.push([1,"' + esc + '"])</script></body></html>'


def test_reads_the_perk_list_with_names_levels_and_effects():
    got = PK.parse_team_perks(page())
    assert got["coins"] == 1234
    by = {p["name"]: p for p in got["perks"]}
    assert [p["key"] for p in got["perks"]][:3] == ["name-plate", "chat-emotes", "sponsorship"]          # the game's order
    assert by["Sponsorship deal"]["level"] == 2 and by["Sponsorship deal"]["max"] == 5 and by["Sponsorship deal"]["effect"] == "Race coins +4%"
    assert by["Aero department"]["effect"] == "Dirty-air loss -3%, tow grip +2.4%"
    assert by["Race engineers"]["effect"] == "Race-day form swing -2%"
    assert by["Name plate"]["effect"] == "Team tag in the race overlay"
    assert by["Emote pack"]["level"] == 0 and by["Emote pack"]["effect"] == ""                         # not bought: no effect yet
    assert by["Mystery perk"]["level"] == 1 and by["Mystery perk"]["effect"] == ""                      # a perk the code does not know still lists


def test_a_page_cut_into_chunks_reads_the_same():
    assert PK.parse_team_perks(page(split=True)) == PK.parse_team_perks(page())


def test_guest_view_or_changed_page_reads_as_none():
    assert PK.parse_team_perks("<html>You're viewing this team as a guest</html>") is None
    assert PK.parse_team_perks("") is None and PK.parse_team_perks(None) is None
    assert PK.parse_team_perks(page()[:300] + "garbage") is None
    off = page().replace('\\"enabled\\":true', '\\"enabled\\":false')
    assert PK.parse_team_perks(off) is None


def test_only_bought_perks_are_planned_and_levels_read_out_of_the_top_level():
    perks = PK.parse_team_perks(page())["perks"]
    assert [p["name"] for p in PK.bought(perks)] == ["Name plate", "Sponsorship deal", "Race engineers", "Aero department", "Mystery perk"]
    ups, adds = PK.plan_rows([PK.HEADER], "Edge", perks)
    assert ups == {} and [r[:3] for r in adds] == [["Edge", "Name plate", "1/1"], ["Edge", "Sponsorship deal", "2/5"], ["Edge", "Race engineers", "1/3"],
                                                   ["Edge", "Aero department", "3/3"], ["Edge", "Mystery perk", "1/2"]]


def test_existing_rows_are_updated_in_place_and_others_left_alone():
    perks = PK.parse_team_perks(page())["perks"]
    sheet = [PK.HEADER, ["BMW", "Sponsorship deal", "5/5", "Race coins +10%"], ["edge", "sponsorship DEAL", "1/5", "Race coins +2%"],
             ["Edge", "Name plate", "1/1", "Team tag in the race overlay"], ["Edge", "Pit wall", "3/3", "Crew +3 on every pit stop"]]
    ups, adds = PK.plan_rows(sheet, "Edge", perks)
    assert ups == {3: ["Edge", "Sponsorship deal", "2/5", "Race coins +4%"]}      # row 3, matched whatever the capitals; BMW's row and the unchanged row are not touched
    assert [r[1] for r in adds] == ["Race engineers", "Aero department", "Mystery perk"]
    assert PK.plan_rows(sheet + [r for r in adds], "Edge", perks) == ({3: ["Edge", "Sponsorship deal", "2/5", "Race coins +4%"]}, [])   # a perk not on the page (Pit wall) is never removed
    again = [sheet[0], sheet[1], ["Edge", "Sponsorship deal", "2/5", "Race coins +4%"]] + sheet[3:] + adds
    assert PK.plan_rows(again, "Edge", perks) == ({}, [])                        # nothing changed: nothing to write


def test_signature_moves_only_when_a_bought_perk_or_level_moves():
    a = PK.parse_team_perks(page())["perks"]
    assert PK.signature(a) == PK.signature(PK.parse_team_perks(page())["perks"])
    b = [dict(p, level=p["level"] + 1) if p["key"] == "sponsorship" else p for p in a]
    assert PK.signature(a) != PK.signature(b)
    assert PK.signature([dict(p, next_cost=1) for p in a]) == PK.signature(a)


def test_teams_sheet_shows_the_level_out_of_the_top_level():
    assert TSH._perk_text({"perk": "Pit wall", "level": "3/5", "effect": ""}) == ("Pit wall", "Lv 3/5")
    assert TSH._perk_text({"perk": "Pit wall", "level": "3", "effect": ""}) == ("Pit wall", "Lv 3")
    assert TSH._perk_text({"perk": "Pit wall", "level": "Max", "effect": ""}) == ("Pit wall", "Max")


# ---- the app step, from the app's real source with fake sheets

class WS:
    def __init__(self, rows):
        self.rows, self.updates, self.appended = rows, [], []

    def get_values(self, rng):
        return self.rows

    def batch_update(self, ups, value_input_option=None):
        self.updates += ups

    def append_rows(self, rows, value_input_option=None):
        self.appended += rows


def make_step(rows, hidden=()):
    tree = ast.parse(SRC)
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "save_team_perks"]
    ws = WS(rows)
    cleared = []
    ns = {"PRK": PK, "HIDDEN_TEAMS": set(hidden), "_PERK_LAST": {}, "_tab": lambda name, header, **k: ws, "team_extras": types.SimpleNamespace(clear=lambda: cleared.append(1))}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), "app", "exec"), ns)
    return ns["save_team_perks"], ws, cleared, ns


def test_sync_step_writes_new_perks_once_and_then_stays_quiet():
    step, ws, cleared, ns = make_step([PK.HEADER])
    g = {"team_perks": PK.parse_team_perks(page())}
    assert step({"league_team": "Edge"}, g) == "Team perks saved for Edge."
    assert len(ws.appended) == 5 and ws.updates == [] and cleared == [1]
    assert step({"league_team": "Edge"}, g) == "" and len(ws.appended) == 5            # same list again: the sheet is not read or written
    assert ns["_PERK_LAST"]["Edge"] == PK.signature(g["team_perks"]["perks"])


def test_sync_step_updates_a_changed_level_and_skips_outsiders_guests_and_hidden_teams():
    rows = [PK.HEADER, ["Edge", "Sponsorship deal", "1/5", "Race coins +2%"]]
    step, ws, _, _ = make_step(rows)
    assert step({"league_team": "Edge"}, {"team_perks": PK.parse_team_perks(page())})
    assert ws.updates == [{"range": "A2:D2", "values": [["Edge", "Sponsorship deal", "2/5", "Race coins +4%"]]}] and len(ws.appended) == 4
    step, ws, _, _ = make_step([PK.HEADER])
    good = {"team_perks": PK.parse_team_perks(page())}
    assert step({"league_team": ""}, good) == ""                                      # a player on another team
    assert step({"league_team": "Edge"}, {"team_perks": None}) == ""                  # a guest view
    assert step({}, good) == "" and step(None, None) == ""
    hid, ws2, _, _ = make_step([PK.HEADER], hidden=["Ferrari"])
    assert hid({"league_team": "Ferrari"}, good) == "" and ws2.appended == []         # an offloaded team is never written
    assert ws.appended == [] and ws.updates == []


def test_link_and_sync_carry_the_perks():
    link = open(os.path.join(ROOT, "pll_link.py"), encoding="utf-8").read()
    assert 'g["team_perks"] = pll_perks.parse_team_perks(t_html)' in link
    assert "pnote = save_team_perks(ident, g)" in SRC and "Team perks not written" in SRC
