"""Admin card-rating entry (pll_ratecards): reading typed ratings, keeping edits while filtering, and the exact cells that get written. Synthetic data only."""
import pathlib

import pytest

import pll_cardscore as CS
import pll_logic as L
import pll_ratecards as RC

SKILLS = [
    {"Name": "Boost", "Rarity": "Gold", "Top Speed": "10%", "Acceleration": "5%", "Use Count": "4", "Rating": "4"},
    {"Name": "Boost", "Rarity": "Diamond", "Top Speed": "20%", "Use Count": "6", "Rating": ""},
    {"Name": "Grip", "Rarity": "Gold", "Cornering Grip": "6%", "Use Count": "4", "Rating": ""},
    {"Name": "Grip", "Rarity": "Gold", "Cornering Grip": "7%", "Rating": "2"},          # listed twice
    {"Name": "", "Rarity": "Gold", "Rating": "5"},                                        # no name: not a card
]
SPONSORS = [{"Name": "Acme", "Rarity": "Gold", "Flat Coins": "100", "Use Count": "3", "Rating": ""}]


def rows():
    return RC.table(SKILLS, SPONSORS, CS.score_cards(SKILLS, SPONSORS))


def by(rs, kind, name, rar):
    return next(r for r in rs if r["key"] == RC.key_of(kind, name, rar))


# ---- reading what the admin types
@pytest.mark.parametrize("typed,score,cell", [
    ("4", 80, 4), ("3.5", 70, 3.5), ("3,5", 70, 3.5), (" 5 ", 100, 5), ("7/10", 70, "7/10"), ("4/5", 80, "4/5"), ("85", 85, 85), ("85.5", 85.5, 85.5),
    ("85%", 85, "85%"), ("85/100", 85, "85/100"), ("★★★★", 80, "★★★★"), ("7", 70, 7), ("0.5", 10, 0.5)])
def test_typed_ratings_are_read_like_the_sheet_reads_them(typed, score, cell):
    r = RC.read_rating(typed)
    assert r["state"] == "ok" and r["score"] == score and r["cell"] == cell and type(r["cell"]) is type(cell)
    assert L.parse_rating(str(r["cell"])) == score          # what the sheet will read back from the cell is the same rating


@pytest.mark.parametrize("typed", ["abc", "0", "-3", "101", "6/5", "★★★★★★", "nan", "inf", "4 stars"])
def test_unreadable_ratings_are_refused_with_a_hint(typed):
    r = RC.read_rating(typed)
    assert r["state"] == "bad" and r["cell"] is None and "stars" in r["note"]


def test_nothing_typed_is_empty_and_none_or_nan_are_nothing():
    for v in ("", "  ", None, float("nan")):
        assert RC.read_rating(v)["state"] == "empty"


def test_the_note_says_what_it_means():
    assert RC.read_rating("7/10")["note"] == "70/100, 3.5 stars"
    assert RC.read_rating("5")["note"] == "100/100, 5 stars"
    assert RC.read_rating("2")["note"] == "40/100, 2 stars"
    assert RC.stars_text(20) == "1 star" and RC.stars_text(10) == "0.5 stars" and RC.stars_text(1) == "0.5 stars" and RC.stars_text(66) == "3.5 stars"


def test_same_rating_means_the_same_score():
    assert RC.same_rating("4", "80/100") and RC.same_rating("4", "4") and RC.same_rating("", "") and RC.same_rating(None, "")
    assert not RC.same_rating("4", "5") and not RC.same_rating("", "4") and not RC.same_rating("abc", "4") and RC.same_rating("abc", "abc")


# ---- the table
def test_table_lists_every_card_row_once_with_context():
    rs = rows()
    assert [(r["Type"], r["Card"], r["Rarity"]) for r in rs] == [("Skill", "Boost", "Gold"), ("Skill", "Boost", "Diamond"), ("Skill", "Grip", "Gold"), ("Sponsor", "Acme", "Gold")]
    g = by(rs, "Skill", "Boost", "Gold")
    assert g["Rating"] == "4" and g["Effects"] == "Top Speed 10%; Acceleration 5%" and g["Counts as"] == 80
    assert by(rs, "Skill", "Boost", "Diamond")["Counts as"] == 80       # no rating of its own: the card's first rating covers it
    assert by(rs, "Skill", "Grip", "Gold")["Rating"] == "" and by(rs, "Skill", "Grip", "Gold")["Effects"] == "Cornering Grip 6%"   # the first of two listings
    assert by(rs, "Sponsor", "Acme", "Gold")["Counts as"] is None
    assert all(isinstance(r["Auto"], (int, type(None))) for r in rs)


def test_table_survives_missing_values_and_empty_tabs():
    assert RC.table([], []) == [] and RC.table(None, None) == []
    r = RC.table([{"Name": "X", "Rarity": "Gold", "Rating": float("nan"), "Top Speed": None}], [])
    assert r[0]["Rating"] == "" and r[0]["Effects"] == "" and r[0]["Auto"] is None


def test_long_effect_lists_are_cut_short():
    row = {"Name": "X", "Rarity": "Gold", **{f"E{i}": str(i) for i in range(1, 9)}}
    assert RC.effects_text(row).endswith("(+3 more)") and RC.effects_text(row).count(";") == 4


# ---- keeping edits while the table is filtered
def test_edits_are_kept_for_rows_that_are_not_on_screen_and_dropped_when_reverted():
    rs = rows()
    gold, dia = by(rs, "Skill", "Boost", "Gold"), by(rs, "Skill", "Boost", "Diamond")
    p = RC.merge_edits({}, [dia], {dia["key"]: " 3 "})
    assert p == {dia["key"]: "3"}
    p = RC.merge_edits(p, [gold], {gold["key"]: "5"})                    # another filter: Diamond is off screen now
    assert p == {dia["key"]: "3", gold["key"]: "5"}
    p = RC.merge_edits(p, [gold], {gold["key"]: "4"})                    # typed the sheet's own value back
    assert p == {dia["key"]: "3"}
    p = RC.merge_edits(p, [gold], {gold["key"]: "80/100"})               # same score as the sheet: no change
    assert p == {dia["key"]: "3"}
    p = RC.merge_edits(p, [dia], {dia["key"]: None})                     # emptied a blank row: nothing pending
    assert p == {}
    assert RC.merge_edits({"x": "1"}, [gold], {}) == {"x": "1"}          # a shown row the editor did not report is left alone


# ---- what would be written
def test_plan_splits_sets_clears_and_unreadable_entries():
    rs = rows()
    k = lambda *a: RC.key_of(*a)
    pend = {k("Skill", "Boost", "Diamond"): "7/10", k("Skill", "Boost", "Gold"): "", k("Skill", "Grip", "Gold"): "oops", k("Sponsor", "Acme", "Gold"): "",
            k("Skill", "Gone", "Gold"): "3"}
    p = RC.plan(rs, pend)
    assert [(i["Card"], i["Rarity"], i["cell"], i["Was"]) for i in p["set"]] == [("Boost", "Diamond", "7/10", "")]
    assert [(i["Card"], i["Rarity"], i["note"]) for i in p["clear"]] == [("Boost", "Gold", "rating removed")]   # a rated card emptied
    assert [(i["Card"], i["New"]) for i in p["bad"]] == [("Grip", "oops")]
    assert "Acme" not in str(p)                                          # emptying a blank row is nothing; a card that is gone is ignored


def test_plan_ignores_a_typed_value_equal_to_the_sheet():
    rs = rows()
    assert RC.plan(rs, {RC.key_of("Skill", "Boost", "Gold"): "80"}) == {"set": [], "clear": [], "bad": []}


GRID = [["Name", "Rarity", "Type", "Top Speed", "Rating"],
        ["Boost", "Gold", "Skill", "10%", "4"],
        ["Boost", "Diamond", "Skill", "20%"],                              # a short row: no Rating cell yet
        ["grip", "Gold ", "Skill", "6%", ""],
        ["Twin", "Gold", "Skill", "1%", ""], ["twin", "Gold", "Skill", "2%", ""]]


def item(card, rar, was, new):
    return {"key": RC.key_of("Skill", card, rar), "Type": "Skill", "Card": card, "Rarity": rar, "Was": was, "New": str(new), **{k: v for k, v in RC.read_rating(new).items() if k in ("cell", "score", "note")}}


def test_writes_land_on_the_rating_cell_of_the_right_row():
    ch = [item("Boost", "Diamond", "", "7/10"), item("Grip", "Gold", "", "3.5"), item("Boost", "Gold", "4", "")]
    ch[2]["cell"] = None
    ups, skipped = RC.plan_writes(GRID, ch)
    assert skipped == []
    assert [(r, c, v) for r, c, v, _ in ups] == [(3, 5, "7/10"), (4, 5, 3.5), (2, 5, "")]      # row 3 is a short row; the cell is in column E; a clear writes ''


def test_a_changed_sheet_is_never_overwritten():
    ups, skipped = RC.plan_writes(GRID, [item("Boost", "Gold", "3", "5")])      # the admin saw 3, the sheet says 4 now
    assert ups == [] and "it now says 4" in skipped[0][1]
    ups, skipped = RC.plan_writes(GRID, [item("Boost", "Diamond", "2", "5")])   # saw a rating where the cell is blank now
    assert ups == [] and "nothing" in skipped[0][1]


def test_missing_duplicate_and_repeated_cards_are_skipped_with_a_reason():
    ups, skipped = RC.plan_writes(GRID, [item("Nope", "Gold", "", "3"), item("Twin", "Gold", "", "3"), item("Grip", "Silver", "", "3")])
    assert ups == [] and [s[1] for s in skipped] == ["the card is not in the sheet any more", "the card is listed more than once in the sheet", "the card is not in the sheet any more"]
    ups, skipped = RC.plan_writes(GRID, [item("Grip", "Gold", "", "3"), item("GRIP", "Gold", "", "4")])
    assert len(ups) == 1 and skipped[0][1] == "the same card was in this save twice"


def test_a_tab_without_a_rating_column_writes_nothing():
    ups, skipped = RC.plan_writes([["Name", "Rarity"], ["Boost", "Gold"]], [item("Boost", "Gold", "", "3")])
    assert ups == [] and "Rating column" in skipped[0][1]
    assert RC.plan_writes([], [item("Boost", "Gold", "", "3")])[0] == []


def test_only_the_rating_cell_is_ever_targeted():
    ch = [item("Boost", "Diamond", "", "7/10"), item("Grip", "Gold", "", "3.5")]
    ups, _ = RC.plan_writes(GRID, ch)
    assert {c for _, c, _, _ in ups} == {GRID[0].index("Rating") + 1}


def test_log_rows_match_the_scan_log_columns():
    ups, _ = RC.plan_writes(GRID, [item("Boost", "Diamond", "", "7/10"), item("Boost", "Gold", "4", "")])
    ups[1][3]["cell"] = None
    ups = [(r, c, "" if i["cell"] is None else i["cell"], i) for r, c, _, i in ups]
    log = RC.log_rows(ups, "someone", "2026-12-19")
    assert log[0] == ["2026-12-19", "admin", "someone", "Skill", "Boost", "Diamond", "rating set", "Rating", "7/10"]
    assert log[1] == ["2026-12-19", "admin", "someone", "Skill", "Boost", "Gold", "rating cleared", "Rating", " (was 4)"] and all(len(r) == 9 for r in log)


# ---- the page and the write are admin only
import ast
import datetime as dt
import types

SRC = pathlib.Path(__file__).resolve().parent.parent.joinpath("streamlit_app.py").read_text(encoding="utf-8")
TREE = ast.parse(SRC)


def func(name):
    return next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)


def _a1(row, col):
    letters = ""
    while col:
        col, rem = divmod(col - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row}"


@pytest.fixture(autouse=True)
def fake_gspread(monkeypatch):
    """gspread is not needed to test the write logic: the app only asks it for rowcol_to_a1."""
    import sys
    g, u = types.ModuleType("gspread"), types.ModuleType("gspread.utils")
    u.rowcol_to_a1, g.utils = _a1, u
    monkeypatch.setitem(sys.modules, "gspread", g)
    monkeypatch.setitem(sys.modules, "gspread.utils", u)


def app_namespace(role, user=None, sheets=None):
    """Runs the app's own need_admin / write_ratings / _append_scan_log / _with_retry source against a fake session and fake sheets."""
    log = {"calls": [], "books": 0}
    st = types.SimpleNamespace(session_state={"role": role, **({"user": user} if user else {})})

    class WS:
        def __init__(self, title, grid):
            self.title, self.grid = title, grid

        def get_values(self, rng):
            log["calls"].append(("read", self.title, rng))
            return [list(r) for r in self.grid]

        def batch_update(self, data, value_input_option=None):
            log["calls"].append(("batch_update", self.title, data, value_input_option))

        def append_rows(self, rows, value_input_option=None):
            log["calls"].append(("append_rows", self.title, rows))

        def append_row(self, row, value_input_option=None):
            log["calls"].append(("append_row", self.title, row))

    class Book:
        def worksheet(self, title):
            if title not in sheets:
                raise KeyError(title)
            return WS(title, sheets[title])

        def add_worksheet(self, title, rows, cols):
            sheets[title] = []
            return WS(title, [])

    def book(key):
        log["books"] += 1
        assert key == "PLLSTATS_ID"
        return Book()

    ns = {"st": st, "dt": dt, "RC": RC, "book": book, "load": types.SimpleNamespace(clear=lambda: log.setdefault("cleared", True)), "__builtins__": __builtins__}
    mod = ast.Module([func(n) for n in ("is_admin", "need_admin", "_with_retry", "_append_scan_log", "write_ratings")], [])
    exec(compile(ast.fix_missing_locations(mod), "streamlit_app.py", "exec"), ns)
    return ns, log


def sheets():
    return {"Skills": [["Name", "Rarity", "Type", "Top Speed", "Rating"], ["Boost", "Gold", "Skill", "10%", "4"], ["Boost", "Diamond", "Skill", "20%", ""]],
            "Sponsors": [["Name", "Rarity", "Flat Coins", "Rating"], ["Acme", "Gold", "100", ""]], "Scan Log": [["Date"]]}


def items():
    mk = lambda kind, card, rar, was, new: {"key": RC.key_of(kind, card, rar), "Type": kind, "Card": card, "Rarity": rar, "Was": was, "New": str(new), **{k: v for k, v in RC.read_rating(new).items() if k in ("cell", "score", "note")}}
    return [mk("Skill", "Boost", "Diamond", "", "7/10"), mk("Sponsor", "Acme", "Gold", "", "3.5"), mk("Skill", "Boost", "Gold", "3", "5")]   # the last one is stale (sheet says 4)


@pytest.mark.parametrize("role", ["Edge", "BMW", "Carbon", "Snow", "", None])
def test_a_team_login_cannot_write_ratings_and_never_touches_a_sheet(role):
    ns, log = app_namespace(role, sheets=sheets())
    with pytest.raises(PermissionError):
        ns["write_ratings"](items())
    assert log["books"] == 0 and log["calls"] == [] and "cleared" not in log


def test_an_admin_looking_at_the_app_as_a_team_is_not_an_admin_for_this():
    ns, log = app_namespace("Edge", user=None, sheets=sheets())   # the view-as mode swaps the session role to the team's
    with pytest.raises(PermissionError):
        ns["write_ratings"](items())
    assert log["books"] == 0


def test_an_admin_write_changes_only_rating_cells_as_raw_values_and_logs_each_one():
    ns, log = app_namespace("admin", user="boss", sheets=sheets())
    done, skipped, note = ns["write_ratings"](items())
    assert [i["Card"] for i in done] == ["Boost", "Acme"] and note == ""
    assert [(s[0]["Card"], s[0]["Rarity"]) for s in skipped] == [("Boost", "Gold")] and "it now says 4" in skipped[0][1]
    writes = [c for c in log["calls"] if c[0] == "batch_update"]
    assert [(w[1], w[2], w[3]) for w in writes] == [("Skills", [{"range": "E3", "values": [["7/10"]]}], "RAW"), ("Sponsors", [{"range": "D2", "values": [[3.5]]}], "RAW")]
    reads = [c for c in log["calls"] if c[0] == "read"]
    assert [(r[1], r[2]) for r in reads] == [("Skills", "A1:AN400"), ("Sponsors", "A1:AN200")]       # the same ranges the app loads
    logged = [c for c in log["calls"] if c[0] == "append_rows"]
    assert logged[0][1] == "Scan Log" and [r[3:9] for r in logged[0][2]] == [["Skill", "Boost", "Diamond", "rating set", "Rating", "7/10"], ["Sponsor", "Acme", "Gold", "rating set", "Rating", "3.5"]]
    assert all(r[1] == "admin" and r[2] == "boss" for r in logged[0][2]) and log["cleared"] is True


def test_a_missing_scan_log_tab_is_made_and_a_failed_log_does_not_undo_the_save():
    sh = sheets()
    del sh["Scan Log"]
    ns, log = app_namespace("admin", sheets=sh)
    done, _, note = ns["write_ratings"](items()[:1])
    assert len(done) == 1 and "Scan Log" in sh and ("append_row", "Scan Log", ["Date", "Team", "Driver", "Type", "Name", "Rarity", "Action", "Field", "Value"]) in log["calls"]
    ns, log = app_namespace("admin", sheets=sheets())
    ns["_append_scan_log"] = lambda ss, rows: (_ for _ in ()).throw(RuntimeError("boom"))
    done, _, note = ns["write_ratings"](items()[:1])
    assert len(done) == 1 and "could not be listed" in note


def test_the_page_checks_admin_first_and_is_reached_only_from_the_admin_menu():
    page = ast.get_source_segment(SRC, func("page_rate_cards"))
    first = [ln.strip() for ln in page.splitlines()[2:4]]
    assert first[0] == "if not is_admin():" and first[1].startswith("st.error")
    assert 'elif page == "Rate cards" and admin:' in SRC
    menu = [ln for ln in SRC.splitlines() if "admin_pages = [" in ln][0]
    assert '"Rate cards"' in menu and menu.rstrip().endswith("if admin else []")
    assert SRC.count("page_rate_cards(d)") == 2 and 'tabs["Rate cards"]' not in SRC            # the definition and the one call from the menu; no old tab block
    import pll_art
    assert "Rate cards" in pll_art.ICONS


# ---- the page itself, run against a stand-in for Streamlit (what is on screen, what a tap does)
import hashlib

import pandas as pd


class Stop(Exception):
    """st.rerun(): the script run ends here."""


class FakeSt:
    """Just enough of Streamlit to run page_rate_cards. `choices` sets radio/multiselect/text answers by key, `pressed` = button keys tapped in this run, `ticked` = checkbox keys."""

    def __init__(self, state, choices=None, pressed=(), ticked=(), no_row_layout=False):
        self.session_state, self.choices, self.pressed, self.ticked = state, choices or {}, set(pressed), set(ticked)
        self.out, self.buttons, self.no_row_layout = [], {}, no_row_layout

    def _say(self, kind, *a, **k):
        self.out.append((kind, a, k))

    def __getattr__(self, name):
        if name in ("error", "success", "info", "warning", "markdown", "caption", "write", "metric", "progress", "toast", "dataframe"):
            return lambda *a, **k: self._say(name, *a, **k)
        raise AttributeError(name)

    class _Box:
        def __enter__(s):
            return s

        def __exit__(s, *a):
            return False

    def expander(self, *a, **k):
        return self._Box()

    def container(self, **k):
        if k.get("horizontal") and self.no_row_layout:
            raise TypeError("container() got an unexpected keyword argument 'horizontal'")
        return self._Box()

    def columns(self, n):
        return [self] * (n if isinstance(n, int) else len(n))

    def radio(self, label, options, key=None, **k):
        return self.choices.get(key, options[0])

    def multiselect(self, label, options, default=None, key=None, **k):
        return self.choices.get(key, default)

    def text_input(self, label, key=None, **k):
        return self.choices.get(key, "")

    def checkbox(self, label, key=None, **k):
        return key in self.ticked

    def button(self, label, key=None, disabled=False, on_click=None, args=(), type="secondary", **k):
        self.buttons[key] = {"label": label, "disabled": disabled, "on_click": on_click, "args": args, "type": type}
        return key in self.pressed and not disabled

    def rerun(self):
        raise Stop()


class Session:
    """One browser session of the page: the session state lives on between runs, and a tapped button's callback runs before the next draw, as in Streamlit."""

    def __init__(self, role="admin", d=None, sheets_=None, user="boss"):
        self.state, self.d, self.sheets, self.last = {"role": role, "user": user}, d or data(), sheets_ if sheets_ is not None else sheets(), {}
        self.errors = []

    def run(self, pressed=(), fail_writes=False, **kw):
        st = FakeSt(self.state, pressed=pressed, **kw)
        for k in pressed:
            b = self.last.get(k)
            assert b is None or not b["disabled"], f"{k} is disabled"
            if b and b["on_click"]:
                b["on_click"](*b["args"])
        ns, log = app_namespace(self.state.get("role", "admin"), user=self.state.get("user"), sheets=self.sheets)
        ns.update(st=st, pd=pd, hashlib=hashlib, L=L, CS=CS, RARITY_ICON={"Gold": "G", "Diamond": "D"}, save_error=lambda e: self.errors.append(str(e)))
        if fail_writes:
            ns["write_ratings"] = lambda items: (_ for _ in ()).throw(RuntimeError("sheet down"))
        names = ("_rate_stage", "_rate_move", "_rate_restart", "_rate_discard", "_rate_save", "page_rate_cards")
        exec(compile(ast.fix_missing_locations(ast.Module([func(n) for n in names], [])), "streamlit_app.py", "exec"), ns)
        stopped = False
        try:
            ns["page_rate_cards"](self.d)
        except Stop:
            stopped = True
        self.last = st.buttons
        return st, log, stopped

    def tap(self, value, **kw):
        return self.run(pressed={f"rate_tap_{value}"}, **kw)


def data():
    sk, sp = [dict(r) for r in SKILLS[:3]], [dict(r) for r in SPONSORS]
    return {"skills": pd.DataFrame(sk), "sponsors": pd.DataFrame(sp), "scores": CS.score_cards(sk, sp)}


def texts(st, kind):
    return [a[0] for k, a, _ in st.out if k == kind]


def writes(log):
    return [c for c in log["calls"] if c[0] == "batch_update"]


BOOST_D, GRIP_G, ACME_G, BOOST_G = (RC.key_of("Skill", "Boost", "Diamond"), RC.key_of("Skill", "Grip", "Gold"), RC.key_of("Sponsor", "Acme", "Gold"), RC.key_of("Skill", "Boost", "Gold"))


def test_the_page_refuses_everyone_but_an_admin():
    for role in ("Edge", "BMW", None):
        s = Session(role)
        st, log, _ = s.run()
        assert texts(st, "error") == ["This page is for admins only."] and st.buttons == {} and log["books"] == 0


def test_it_starts_on_the_first_unrated_card_and_shows_one_card_at_a_time():
    st, log, _ = Session().run()
    assert ("Card 1 of 3" in str(st.out)) and "### Boost" in texts(st, "markdown")[-1] + "".join(texts(st, "markdown"))
    assert [k for k in st.buttons if k.startswith("rate_tap_")] == [f"rate_tap_{v}" for v in RC.STAR_VALUES]
    assert st.buttons["rate_back"]["disabled"] and not st.buttons["rate_skip"]["disabled"]
    assert "rate_save" not in st.buttons and log["books"] == 0 and not writes(log)       # nothing waiting, nothing written


def test_a_tap_keeps_the_rating_unsaved_moves_to_the_next_card_and_writes_nothing():
    s = Session()
    s.run()
    st, log, stopped = s.tap("3.5")
    assert s.state["rate_pending"] == {BOOST_D: "3.5"} and s.state["rate_pos"] == 1 and not stopped
    assert "Card 2 of 3" in str(st.out) and "Grip" in "".join(texts(st, "markdown")) and "### Boost" not in "".join(texts(st, "markdown"))
    assert st.buttons["rate_save"]["label"] == "Save now (1)" and not st.buttons["rate_save"]["disabled"]
    assert log["books"] == 0 and not writes(log)


def test_back_shows_the_waiting_rating_marked_and_a_new_tap_replaces_it():
    s = Session()
    s.run()
    s.tap("3.5")
    st, _, _ = s.run(pressed={"rate_back"})
    assert s.state["rate_pos"] == 0 and "Your rating: 70/100, 3.5 stars. Not saved yet." in texts(st, "caption")
    assert st.buttons["rate_tap_3.5"]["type"] == "primary" and st.buttons["rate_tap_4"]["type"] == "secondary"
    s.tap("4.5")
    assert s.state["rate_pending"] == {BOOST_D: "4.5"} and s.state["rate_pos"] == 1


def test_skip_leaves_a_card_alone_and_the_end_of_the_list_can_start_again():
    s = Session()
    s.run()
    for _ in range(3):
        s.run(pressed={"rate_skip"})
    st, _, _ = s.run()
    assert s.state["rate_pending"] == {} and "That was the last card of these 3." in texts(st, "success")
    st, _, _ = s.run(pressed={"rate_again"})
    assert s.state["rate_pos"] == 0 and "Card 1 of 3" in str(st.out)


def test_ratings_save_by_themselves_in_one_batch_per_tab(monkeypatch):
    monkeypatch.setattr(RC, "AUTOSAVE_EVERY", 2)
    s = Session()
    s.run()
    s.tap("3.5")                                                     # Boost Diamond
    s.run(pressed={"rate_skip"})                                     # Grip is not in this made-up sheet
    st, log, stopped = s.tap("2")                                    # Acme: the second waiting rating makes the save due, and it runs while the next card is drawn
    assert stopped and s.state["rate_pending"] == {}
    assert [(c[1], c[2]) for c in writes(log)] == [("Skills", [{"range": "E3", "values": [[3.5]]}]), ("Sponsors", [{"range": "D2", "values": [[2]]}])]
    assert [c[3] for c in writes(log)] == ["RAW", "RAW"] and log["cleared"] is True
    assert s.state["rate_msg"] == {"ok": True, "quiet": True, "head": "Saved 2 rating(s).", "lines": []}
    st, _, _ = s.run()
    assert texts(st, "toast") == ["Saved 2 rating(s)."] and "rate_msg" not in s.state             # a quiet toast, not a banner


def test_a_failed_automatic_save_keeps_the_ratings_and_does_not_retry_every_tap(monkeypatch):
    monkeypatch.setattr(RC, "AUTOSAVE_EVERY", 2)
    s = Session()
    s.run()
    s.tap("3.5")
    s.run(pressed={"rate_skip"})
    st, log, stopped = s.tap("2", fail_writes=True)
    assert not stopped and s.errors == ["sheet down"] and s.state["rate_pending"] == {BOOST_D: "3.5", ACME_G: "2"} and s.state["rate_auto_at"] == 2 + 2
    st, _, _ = s.run(fail_writes=True)
    assert s.errors == ["sheet down"] and st.buttons["rate_save"]["label"] == "Save now (2)"          # the page still works, and it did not try again by itself


def test_save_now_saves_whatever_is_waiting_and_reports_it():
    s = Session()
    s.run()
    s.tap("5")
    st, log, stopped = s.run(pressed={"rate_save"})
    assert stopped and [c[2] for c in writes(log)] == [[{"range": "E3", "values": [[5]]}]]
    assert s.state["rate_msg"] == {"ok": True, "quiet": False, "head": "Saved 1 rating(s).", "lines": []} and s.state["rate_pending"] == {}
    st, _, _ = s.run()
    assert texts(st, "success") == ["Saved 1 rating(s)."]


def test_a_card_missing_from_the_sheet_is_reported_and_the_others_are_saved():
    s = Session()
    s.run()
    s.run(pressed={"rate_skip"})
    s.run(pressed={"rate_back"})
    s.tap("3")                                                       # Boost Diamond
    s.run(pressed={"rate_back"})
    s.run(pressed={"rate_skip"})
    s.tap("4")                                                       # Grip Gold: not in the sheet tab
    st, log, stopped = s.run(pressed={"rate_save"})
    assert stopped and [c[2] for c in writes(log)] == [[{"range": "E3", "values": [[3]]}]]
    assert s.state["rate_pending"] == {GRIP_G: "4"} and "Grip (Gold) was not changed: the card is not in the sheet any more." in s.state["rate_msg"]["lines"]
    st, _, _ = s.run()
    assert texts(st, "success") == ["Saved 1 rating(s)."] and any("not changed" in t for t in texts(st, "warning"))


def test_a_sheet_that_changed_meanwhile_is_reported_not_overwritten():
    sh = sheets()
    sh["Skills"][1][4] = "2"                                         # someone edited Boost Gold in the sheet after the page loaded (it says 4 here)
    s = Session(sheets_=sh)
    s.run(choices={"rate_show": "Rated"})
    s.tap("5", choices={"rate_show": "Rated"})
    st, log, stopped = s.run(pressed={"rate_save"}, choices={"rate_show": "Rated"})
    assert stopped and not writes(log)
    assert s.state["rate_msg"]["head"] == "Nothing was saved." and not s.state["rate_msg"]["ok"] and "it now says 2" in s.state["rate_msg"]["lines"][0]
    assert s.state["rate_pending"] == {BOOST_G: "5"}                  # still there to look at
    st, _, _ = s.run(choices={"rate_show": "Rated"})
    assert texts(st, "info")[0] == "Nothing was saved." and "rate_msg" not in s.state


def test_removing_a_rating_needs_the_tick_box():
    ch = {"rate_show": "Rated"}
    s = Session()
    st, _, _ = s.run(choices=ch)
    assert "Saved rating: 80/100, 4 stars." in texts(st, "caption") and "rate_clear_one" in st.buttons
    st, log, _ = s.run(pressed={"rate_clear_one"}, choices=ch)
    assert s.state["rate_pending"] == {BOOST_G: ""} and any("Removals (1)" in t for t in texts(st, "markdown"))
    assert st.buttons["rate_save"]["label"] == "Save now (0)" and st.buttons["rate_save"]["disabled"]
    st, log, stopped = s.run(choices=ch, ticked={"rate_allow_clear"})
    assert st.buttons["rate_save"]["label"] == "Save now (1)"
    st, log, stopped = s.run(pressed={"rate_save"}, choices=ch, ticked={"rate_allow_clear"})
    assert stopped and [c[2] for c in writes(log)] == [[{"range": "E2", "values": [[""]]}]]


def test_clearing_a_rating_that_was_only_tapped_just_undoes_it():
    s = Session()
    s.run()
    s.tap("3")
    s.run(pressed={"rate_back"})
    st, _, _ = s.run(pressed={"rate_clear_one"})
    assert s.state["rate_pending"] == {BOOST_D: ""}
    st, _, _ = s.run()
    assert "rate_save" not in st.buttons and "Nothing is waiting to be saved." in texts(st, "caption")           # an empty entry on a blank card is no change


def test_a_new_choice_of_cards_starts_again_at_the_first_card_and_keeps_waiting_ratings():
    s = Session()
    s.run()
    s.tap("3")
    st, _, _ = s.run(choices={"rate_kind": "Sponsors"})
    assert s.state["rate_pos"] == 0 and "Card 1 of 1" in str(st.out) and s.state["rate_pending"] == {BOOST_D: "3"}
    st, _, _ = s.run(choices={"rate_kind": "Sponsors", "rate_q": "zzz"})
    assert texts(st, "info") == ["No cards match these choices. Your waiting ratings are still kept."]


def test_discard_throws_the_waiting_ratings_away():
    s = Session()
    s.run()
    s.tap("3")
    st, _, _ = s.run(pressed={"rate_discard"})
    assert s.state["rate_pending"] == {} and "rate_save" not in st.buttons


def test_the_stars_still_work_without_a_row_layout():
    s = Session()
    st, _, _ = s.run(no_row_layout=True)
    assert len([k for k in st.buttons if k.startswith("rate_tap_")]) == 10


def test_the_page_copes_with_an_empty_sheet():
    s = Session(d={"skills": pd.DataFrame(columns=["Name", "Rarity"]), "sponsors": pd.DataFrame(columns=["Name", "Rarity"]), "scores": {}})
    st, _, _ = s.run()
    assert texts(st, "info") == ["No cards in the sheet yet."]


def test_every_tap_is_read_by_the_sheet_the_way_it_reads_stars():
    for v, score in zip(RC.STAR_VALUES, range(10, 101, 10)):
        assert RC.read_rating(v)["score"] == score
    assert [label for _, label in RC.tap_choices()] == ["½", "1", "1½", "2", "2½", "3", "3½", "4", "4½", "5"]


def test_the_deck_follows_the_filters_in_sheet_order():
    rs = rows()
    key = lambda kind, n, r: RC.key_of(kind, n, r)
    assert RC.deck(rs) == [key("Skill", "Boost", "Diamond"), key("Skill", "Grip", "Gold"), key("Sponsor", "Acme", "Gold")]
    assert RC.deck(rs, show="Rated") == [key("Skill", "Boost", "Gold")]
    assert len(RC.deck(rs, show="All")) == 4
    assert RC.deck(rs, kind="Sponsors", show="All") == [key("Sponsor", "Acme", "Gold")]
    assert RC.deck(rs, show="All", rarities=["Diamond"]) == [key("Skill", "Boost", "Diamond")]
    assert RC.deck(rs, show="All", q="  GRI ") == [key("Skill", "Grip", "Gold")]
    assert RC.deck([], show="All") == [] and RC.deck(None) == []


def test_autosave_is_due_at_the_set_count_and_never_below_one():
    assert not RC.autosave_due(4) and RC.autosave_due(5) and RC.autosave_due(9)
    assert not RC.autosave_due(6, 9) and RC.autosave_due(9, 9) and RC.autosave_due(1, -3) and not RC.autosave_due(0, -3) and not RC.autosave_due(None)
    assert not RC.autosave_due(4, 0) and RC.autosave_due(5, 0)                  # an unset count means the default
