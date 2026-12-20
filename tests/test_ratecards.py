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
    legacy = SRC.split('if admin:\n        names += [')[1].split("\n")[0]
    assert '"Rate cards"' in legacy and SRC.count('with tabs["Rate cards"]:') == 1
    assert SRC.split('with tabs["Rate cards"]:')[0].rstrip().split("\n")[-3:][0].strip() in ("if admin:", "page_scans(d)") or "if admin:" in SRC.split('with tabs["Rate cards"]:')[0][-400:]
    import pll_art
    assert "Rate cards" in pll_art.ICONS


# ---- the page itself, run against a stand-in for Streamlit (what is on screen, what a click does)
import pandas as pd


class Stop(Exception):
    """st.rerun(): the script run ends here."""


class FakeSt:
    """Just enough of Streamlit to run page_rate_cards. `choices` sets radio/multiselect/text answers by key, `typed` = {card row index in the shown table: text},
    `pressed` = button keys clicked in this run, `ticked` = checkbox keys."""

    def __init__(self, state, choices=None, typed=None, pressed=(), ticked=()):
        self.session_state, self.choices, self.typed, self.pressed, self.ticked = state, choices or {}, typed or {}, set(pressed), set(ticked)
        self.out, self.editor_keys, self.shown_rows = [], [], None
        self.column_config = types.SimpleNamespace(NumberColumn=lambda *a, **k: ("num", a, k), TextColumn=lambda *a, **k: ("text", a, k))

    def _say(self, kind, *a, **k):
        self.out.append((kind, a, k))

    def __getattr__(self, name):
        if name in ("error", "success", "info", "warning", "markdown", "caption", "dataframe", "metric"):
            return lambda *a, **k: self._say(name, *a, **k)
        raise AttributeError(name)

    class _Box:
        def __init__(s, st):
            s.st = st

        def __enter__(s):
            return s

        def __exit__(s, *a):
            return False

    def expander(self, *a, **k):
        return self._Box(self)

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

    def button(self, label, key=None, disabled=False, **k):
        self._say("button", label, key, disabled)
        return key in self.pressed and not disabled

    def data_editor(self, df, key=None, **k):
        self.editor_keys.append(key)
        out = df.copy()
        for i, text in self.typed.items():
            out.loc[i, "Your rating"] = text
        self.shown_rows = df
        return out

    def rerun(self):
        raise Stop()


def run_page(state, d, sheets_=None, **fake_kw):
    st = FakeSt(state, **fake_kw)
    log = {}
    ns, log = app_namespace(state.get("role", "admin"), user=state.get("user"), sheets=sheets_ if sheets_ is not None else sheets())
    ns.update(st=st, pd=pd, hashlib=__import__("hashlib"), L=L, CS=CS, RARITY_ICON={"Gold": "G", "Diamond": "D"}, save_error=lambda e: st._say("save_error", str(e)))
    ns["write_ratings"].__globals__["st"] = st
    exec(compile(ast.fix_missing_locations(ast.Module([func("page_rate_cards")], [])), "streamlit_app.py", "exec"), ns)
    stopped = False
    try:
        ns["page_rate_cards"](d)
    except Stop:
        stopped = True
    return st, log, stopped


def data():
    sk, sp = [dict(r) for r in SKILLS[:3]], [dict(r) for r in SPONSORS]
    return {"skills": pd.DataFrame(sk), "sponsors": pd.DataFrame(sp), "scores": CS.score_cards(sk, sp)}


def texts(st, kind):
    return [a[0] for k, a, _ in st.out if k == kind]


def test_the_page_refuses_everyone_but_an_admin():
    for role in ("Edge", "BMW", None):
        st, log, _ = run_page({"role": role}, data())
        assert texts(st, "error") == ["This page is for admins only."] and st.editor_keys == [] and log["books"] == 0


def test_typing_a_rating_shows_a_preview_and_nothing_is_written_until_save():
    st, log, _ = run_page({"role": "admin"}, data(), typed={0: "7/10"})
    # default filter is Not rated yet: Boost Diamond, Grip Gold, Acme Gold, in sheet order
    assert list(st.shown_rows["Card"]) == ["Boost", "Grip", "Acme"]
    assert any("Ready to save (1)" in t for t in texts(st, "markdown"))
    assert ("button", ("Save 1 rating(s)", "rate_save", False), {}) in st.out
    assert log["books"] == 0 and not [c for c in log["calls"] if c[0] != "read"]


def test_an_unreadable_entry_blocks_nothing_else_but_is_never_saved():
    state = {"role": "admin"}
    st, log, stopped = run_page(state, data(), typed={0: "7/10", 1: "great"}, pressed={"rate_save"})
    assert any("cannot be read" in t for t in texts(st, "error")) and stopped
    writes = [c for c in log["calls"] if c[0] == "batch_update"]
    assert len(writes) == 1 and writes[0][2][0]["values"] == [["7/10"]] and "great" not in str(log["calls"])
    assert state["rate_pending"] == {RC.key_of("Skill", "Grip", "Gold"): "great"}       # the unreadable one stays for the admin to fix
    assert state["rate_epoch"] == 1 and state["rate_msg"]["head"] == "Saved 1 rating(s)." and state["rate_msg"]["ok"]


def test_edits_survive_a_filter_change_and_discard_throws_them_away():
    state = {"role": "admin"}
    run_page(state, data(), typed={0: "3"})                                       # Boost Diamond
    st, _, _ = run_page(state, data(), choices={"rate_show": "Rated"})              # a filter that hides that row
    assert list(st.shown_rows["Card"]) == ["Boost"] and state["rate_pending"] == {RC.key_of("Skill", "Boost", "Diamond"): "3"}
    st, _, _ = run_page(state, data())                                             # back: the typed value is seeded into the editor again
    assert list(st.shown_rows["Your rating"])[0] == "3"
    st, _, stopped = run_page(state, data(), pressed={"rate_discard"})
    assert stopped and state["rate_pending"] == {} and state["rate_epoch"] == 1


def test_a_changed_filter_gets_a_fresh_editor_but_the_same_filter_keeps_its_own():
    state = {"role": "admin"}
    a, _, _ = run_page(state, data())
    b, _, _ = run_page(state, data())
    c, _, _ = run_page(state, data(), choices={"rate_show": "All"})
    assert a.editor_keys == b.editor_keys and a.editor_keys != c.editor_keys


def test_removing_a_rating_needs_the_tick_box():
    d = data()
    state = {"role": "admin"}
    st, log, _ = run_page(state, d, choices={"rate_show": "Rated"}, typed={0: ""}, pressed={"rate_save"})
    assert any("Emptied (1)" in t for t in texts(st, "markdown")) and ("button", ("Save 0 rating(s)", "rate_save", True), {}) in st.out
    assert not [c for c in log["calls"] if c[0] == "batch_update"]
    st, log, stopped = run_page(state, d, choices={"rate_show": "Rated"}, typed={0: ""}, pressed={"rate_save"}, ticked={"rate_allow_clear"})
    assert stopped and [c[2] for c in log["calls"] if c[0] == "batch_update"] == [[{"range": "E2", "values": [[""]]}]]


def test_a_sheet_that_changed_meanwhile_is_reported_not_overwritten():
    d = data()
    sh = sheets()
    sh["Skills"][1][4] = "2"                                                       # someone edited Boost Gold in the sheet after the page loaded (it says 4 here)
    state = {"role": "admin"}
    st, log, stopped = run_page(state, d, sh, choices={"rate_show": "Rated"}, typed={0: "5"}, pressed={"rate_save"})
    assert stopped and not [c for c in log["calls"] if c[0] == "batch_update"]
    assert state["rate_msg"]["head"] == "Nothing was saved." and not state["rate_msg"]["ok"] and "it now says 2" in state["rate_msg"]["lines"][0]
    assert state["rate_pending"] == {RC.key_of("Skill", "Boost", "Gold"): "5"}      # still there to look at
    st, _, _ = run_page(state, d)                                                  # the next run shows the message once
    assert texts(st, "info")[0] == "Nothing was saved." and "rate_msg" not in state


def test_the_page_copes_with_an_empty_sheet():
    st, _, _ = run_page({"role": "admin"}, {"skills": pd.DataFrame(columns=["Name", "Rarity"]), "sponsors": pd.DataFrame(columns=["Name", "Rarity"]), "scores": {}})
    assert texts(st, "info") == ["No cards in the sheet yet."]


def test_number_columns_stay_numbers_when_no_card_has_a_value():
    d = {"skills": pd.DataFrame([{"Name": "Blank", "Rarity": "Gold", "Rating": ""}]), "sponsors": pd.DataFrame(columns=["Name", "Rarity"]), "scores": {}}
    st, _, _ = run_page({"role": "admin"}, d)
    assert str(st.shown_rows["Auto"].dtype) == "float64" and str(st.shown_rows["Counts as"].dtype) == "float64"
