"""The sync steps that write to the sheets (automatic ballast, Group A), run from the app's real source with fake sheets.
streamlit and gspread are not needed: the functions are pulled out of streamlit_app.py and given stand-ins. Made-up names and numbers only."""
import ast
import datetime as dt
import os
import sys
import types

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_comeback as CB
import pll_group as GR
import pll_scan as SC

def _a1(row, col):
    letters = ""
    while col:
        col, r = divmod(col - 1, 26)
        letters = chr(65 + r) + letters
    return f"{letters}{row}"


try:
    import gspread  # noqa: F401
except ImportError:   # not installed here: a stand-in for the one helper the app imports
    g_mod, u_mod = types.ModuleType("gspread"), types.ModuleType("gspread.utils")
    u_mod.rowcol_to_a1 = _a1
    g_mod.utils = u_mod
    sys.modules["gspread"], sys.modules["gspread.utils"] = g_mod, u_mod

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()


def pull(*names):
    tree = ast.parse(SRC)
    return [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]


class WS:
    def __init__(self, values=None, cols=16):
        self.values, self.col_count, self.updates, self.appended, self.added = values or [], cols, [], [], 0

    def get_values(self, rng):
        return self.values

    def batch_update(self, ups, value_input_option=None):
        self.updates += ups

    def append_row(self, row, value_input_option=None):
        self.appended.append(row)

    def update(self, range_name=None, values=None, value_input_option=None):
        self.updates.append({"range": range_name, "values": values})

    def add_cols(self, n):
        self.added += n
        self.col_count += n


class Book:
    def __init__(self, **tabs):
        self.tabs = tabs

    def worksheet(self, name):
        return self.tabs[name]


def env(books):
    ns = {"GR": GR, "SC": SC, "CB": CB, "dt": dt, "_tab": lambda name, header, rows=2000, key="PLLSTATS_ID": books[key].worksheet(name), "team_of": lambda d, drv: d["team"], "need_edit": lambda n: None,
          "book": lambda key: books[key], "load": types.SimpleNamespace(clear=lambda: None)}
    mod = ast.Module(body=pull("group_save", "ballast_auto", "ballast_save", "comeback_save"), type_ignores=[])
    exec(compile(mod, "streamlit_app.py", "exec"), ns)
    return ns


def rr(groups):
    return [{"round": i + 1, "group": g} for i, g in enumerate(groups)]


def test_group_save_writes_the_count_once():
    settings = WS(cols=16)
    ns = env({"PLLSTATS_ID": Book(Settings=settings)})
    d = {"team": "BMW", "handles": {"Zed": {"row": 5}}, "group_rec": {}}
    line = ns["group_save"](d, "Zed", rr(["A"] * 5 + ["B"] * 3))
    assert "included" in line and "5 of your last 8" not in line
    assert settings.added == 2                                                    # columns Q and R were added
    assert {"range": "Q5:R5", "values": [["5/8", str(dt.date.today())]]} in settings.updates
    assert any(u["range"] == "Q1:R1" for u in settings.updates)
    settings.updates.clear()
    d["group_rec"] = {"Zed": (5, 8, dt.date.today())}
    ns["group_save"](d, "Zed", rr(["A"] * 5 + ["B"] * 3))
    assert settings.updates == []                                                 # unchanged: no write


def test_group_save_with_no_groups_or_no_settings_row():
    settings = WS(cols=18)
    ns = env({"PLLSTATS_ID": Book(Settings=settings)})
    d = {"team": "Edge", "handles": {}, "group_rec": {}}
    assert "no groups" in ns["group_save"](d, "Zed", [])
    assert settings.updates == [] and settings.appended == []
    ns["group_save"](d, "Zed", rr(["A", "B", "B", "B"]))                          # 1 of 4 = 25%: enough for Edge
    row = settings.appended[0]
    assert row[10] == "Zed" and row[16] == "1/4" and len(row) == 18


def ballast_tab(today):
    cols = [today - dt.timedelta(days=k) for k in range(6, -2, -1)]
    return [["Driver"] + [f"{c.month}-{c.day}" for c in cols], ["Zed"] + [""] * len(cols)], cols


def test_ballast_auto_writes_from_the_garage_and_records_it():
    today = dt.date.today()
    rows, cols = ballast_tab(today)
    bal, settings = WS(rows), WS()
    ns = env({"PLLTRACK_ID": Book(Ballast=bal), "PLLSTATS_ID": Book(Settings=settings)})
    d = {"team": "BMW", "handles": {"Zed": {"row": 5}}, "ballast_rec": {}}
    now = dt.datetime.combine(today, dt.time(9, 0), tzinfo=dt.timezone.utc)
    g = {"ballast": {"pct": 12.5, "eases_in": 2}, "next_race": {"track": "X", "time_utc": "18:00"}}
    line = ns["ballast_auto"](d, "Zed", g, now)
    assert "12.5 written" in line
    cells = {u["range"]: u["values"][0][0] for u in bal.updates}
    assert cells[f"{chr(65 + 1 + cols.index(today))}2"] == 12.5                  # a race at 18:00 is still ahead at 09:00: today's column
    assert {"range": "O5:P5", "values": [[12.5, str(today)]]} in settings.updates


def test_ballast_auto_skips_a_repeat_a_missing_value_and_a_typed_number():
    today = dt.date.today()
    rows, cols = ballast_tab(today)
    ns = env({"PLLTRACK_ID": Book(Ballast=WS(rows)), "PLLSTATS_ID": Book(Settings=WS())})
    now = dt.datetime.combine(today, dt.time(9, 0), tzinfo=dt.timezone.utc)
    g = {"ballast": {"pct": 12.5}, "next_race": {"time_utc": "18:00"}}
    d = {"team": "BMW", "handles": {"Zed": {"row": 5}}, "ballast_rec": {"Zed": (12.5, today)}}
    assert "already on record" in ns["ballast_auto"](d, "Zed", g, now)
    assert "none" in ns["ballast_auto"](d, "Zed", {}, now) and "none" in ns["ballast_auto"](d, "Zed", {"ballast": {"pct": None}}, now)
    typed = [rows[0], ["Zed"] + ["7" if c == today else "" for c in cols]]
    bal = WS(typed)
    ns2 = env({"PLLTRACK_ID": Book(Ballast=bal), "PLLSTATS_ID": Book(Settings=WS())})
    d2 = {"team": "BMW", "handles": {"Zed": {"row": 5}}, "ballast_rec": {}}
    ns2["ballast_auto"](d2, "Zed", g, now)
    assert not any(u["range"].endswith("2") and u["values"][0][0] == 12.5 and u["range"][0] == chr(65 + 1 + cols.index(today)) for u in bal.updates)   # the typed 7 stays


def test_comeback_save_keeps_only_a_bigger_one():
    tab = WS([CB.HEADER])
    ns = env({"PLLSTATS_ID": Book(Comebacks=tab)})
    d = {"team": "BMW"}
    rounds = [{"round": 1, "quali": 9, "race": 4, "track": "Made Up Ring"}, {"round": 2, "quali": 3, "race": 5}, {"round": 3, "quali": 12, "race": None}]
    assert "5 places (P9 to P4)" in ns["comeback_save"](d, "Zed", rounds)
    assert tab.appended[0][:8] == ["Zed", "BMW", "Ladder", 5, 9, 4, "Made Up Ring", 1]
    tab.values = [CB.HEADER, tab.appended[0]]
    tab.appended.clear()
    assert "stays at 5" in ns["comeback_save"](d, "Zed", rounds)                  # nothing bigger: no write
    assert tab.appended == [] and tab.updates == []
    assert "no ladder round gained" in ns["comeback_save"](d, "Zed", [{"round": 1, "quali": 2, "race": 6}])
    bigger = rounds + [{"round": 4, "quali": 15, "race": 3, "track": "Other"}]
    assert "12 places" in ns["comeback_save"](d, "Zed", bigger)
    assert tab.updates[0]["range"] == "A2:I2" and tab.updates[0]["values"][0][3] == 12   # replaced in place, not appended
    assert tab.appended == []


def test_comeback_top_list_hides_a_team_and_sorts():
    grid = [CB.HEADER, ["A", "BMW", "Ladder", 4, 8, 4, "T", 1, "x"], ["B", "Ferrari", "Ladder", 30, 40, 10, "T", 1, "x"],
            ["C", "Edge", "Ladder", 9, 12, 3, "T", 2, "x"], ["D", "Snow", "Daily", 50, 60, 10, "", "", "x"], ["E", "Snow", "Ladder", "n/a", 1, 1, "", "", "x"]]
    assert [r["Driver"] for r in CB.top(grid, hidden={"Ferrari"})] == ["C", "A"]


def test_patch_note_post_falls_back_to_the_announcements_channel_when_the_updates_one_is_gone():
    sent = []

    class PD:
        @staticmethod
        def post(url, embeds=None):
            sent.append(url)
            return (url != "https://hooks.example/updates", "That webhook no longer exists." if url == "https://hooks.example/updates" else "Sent.")

    cfg = {"announce_webhook": "https://hooks.example/announce", "updates_webhook": "https://hooks.example/updates"}
    ns = {"PD": PD, "dcfg": lambda name: cfg.get(name, "")}
    exec(compile(ast.Module(body=pull("discord_send"), type_ignores=[]), "app", "exec"), ns)
    assert ns["discord_send"]("updates", [{}]) == (True, "Sent.") and sent == ["https://hooks.example/updates", "https://hooks.example/announce"]
    sent.clear()
    cfg["updates_webhook"] = ""                                               # never set up: straight to announcements, one post
    assert ns["discord_send"]("updates", [{}])[0] and sent == ["https://hooks.example/announce"]
    sent.clear()
    cfg["announce_webhook"] = ""                                              # nothing set up at all: quiet no-op
    assert ns["discord_send"]("updates", [{}]) == (False, "") and sent == []
    cfg.update(feedback_webhook="https://hooks.example/updates")
    assert ns["discord_send"]("feedback", [{}])[0] is False                    # only the updates kind falls back; a feedback failure is reported as is
