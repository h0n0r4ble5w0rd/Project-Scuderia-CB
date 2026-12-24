"""The by-hand driver stat editor (for a driver whose game account is not synced): what it offers, what level it works out, and what it writes. Run without Streamlit; synthetic data."""
import ast
import os

import pandas as pd

import pll_logic as L

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()
TREE = ast.parse(SRC)
STAT_COLS = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]


class Stop(BaseException):   # like Streamlit's own rerun signal, it is not an Exception
    pass


class FakeSt:
    class _Box:
        def __init__(s, st):
            s.st = st

        def __enter__(s):
            return s

        def __exit__(s, *a):
            return False

        def number_input(s, label, lo, hi, val, step=1, key=None, **k):
            return s.st.set.get(key, val)

        def metric(s, label, value, **k):
            s.st.out.append(("metric", label, value))

    def __init__(self, set_=None, pressed=()):
        self.set, self.pressed, self.out = set_ or {}, set(pressed), []
        self.session_state = {}

    def expander(self, *a, **k): return self._Box(self)
    def columns(self, n): return [self._Box(self) for _ in range(n)]
    def caption(self, t, **k): self.out.append(("caption", t))
    def success(self, t, **k): self.out.append(("success", t))
    def button(self, label, key=None, **k): return key in self.pressed
    def rerun(self): raise Stop()


def run(drivers, name="Zed", set_=None, pressed=()):
    st = FakeSt(set_, pressed)
    saved = []
    ns = {"st": st, "L": L, "STAT_COLS": STAT_COLS, "pd": pd, "write_driver": lambda n, s, lv: saved.append((n, dict(s), lv)), "save_error": lambda e: st.out.append(("error", str(e)))}
    ns["driver_stats"] = lambda d, nm: _driver_stats(d, nm)
    for n in TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == "driver_stats":
            exec(compile(ast.fix_missing_locations(ast.Module([n], [])), "app", "exec"), ns)
            break
    node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "driver_stats_editor")
    exec(compile(ast.fix_missing_locations(ast.Module([node], [])), "app", "exec"), ns)
    d = {"drivers": pd.DataFrame(drivers)}
    stopped = False
    try:
        ns["driver_stats_editor"](d, name)
    except Stop:
        stopped = True
    return st, saved, stopped


def _driver_stats(d, name):   # replaced by the app's own function in run()
    raise AssertionError


def row(name, stats=("", "", "", "", "", ""), level=""):
    return {"Driver": name, **dict(zip(STAT_COLS, stats)), "Level": level}


def test_nothing_is_written_until_save_is_pressed():
    st, saved, stopped = run([row("Zed")])
    assert saved == [] and not stopped


def test_a_driver_with_no_stats_starts_at_one_and_the_level_is_estimated():
    st, saved, stopped = run([row("Zed")], set_={f"sk_Zed_{x}": 5 for x in STAT_COLS}, pressed={"sk_save_Zed"})
    assert saved == [("Zed", {x: 5 for x in STAT_COLS}, 25)] and stopped                      # stat total 30 minus the default gap of 5
    assert ("success", "Saved: stat total 30, level 25.") in st.out


def test_the_estimate_follows_the_gap_seen_in_drivers_with_data():
    rows = [row("Zed"), row("A", (8, 8, 8, 8, 8, 8), 42), row("B", (7, 7, 7, 7, 7, 7), 36)]
    rows[1]["Level"] = 40                                                                      # A: total 48, level 40, gap 8. B: total 42, level 36, gap 6. Median gap 7.
    st, saved, _ = run(rows, set_={f"sk_Zed_{x}": 6 for x in STAT_COLS}, pressed={"sk_save_Zed"})
    assert saved[0][2] == 29                                                                   # total 36 minus the median gap of 7


def test_the_level_on_file_moves_with_the_stat_changes():
    rows = [row("Zed", (5, 5, 5, 5, 5, 5), 25)]
    st, saved, _ = run(rows, set_={"sk_Zed_Pace": 8}, pressed={"sk_save_Zed"})
    assert saved == [("Zed", {"Pace": 8, "Focus": 5, "Control": 5, "Craft": 5, "Intel": 5, "Nerve": 5}, 28)]      # three more stat points, three more levels


def test_with_every_stat_at_ten_the_level_can_only_go_up():
    rows = [row("Zed", (10, 10, 10, 10, 10, 10), 60)]
    st, saved, _ = run(rows, set_={"sk_lvl_Zed_60": 64}, pressed={"sk_save_Zed"})
    assert saved[0][2] == 64
    st, saved, _ = run(rows, pressed={"sk_save_Zed"})
    assert saved[0][2] == 60


def test_a_failed_write_is_reported_and_does_not_crash():
    st = FakeSt(pressed={"sk_save_Zed"})
    ns = {"st": st, "L": L, "STAT_COLS": STAT_COLS, "pd": pd, "save_error": lambda e: st.out.append(("error", str(e)))}
    ns["write_driver"] = lambda *a: (_ for _ in ()).throw(RuntimeError("sheet down"))
    for n in TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name in ("driver_stats", "driver_stats_editor"):
            exec(compile(ast.fix_missing_locations(ast.Module([n], [])), "app", "exec"), ns)
    ns["driver_stats_editor"]({"drivers": pd.DataFrame([row("Zed")])}, "Zed")
    assert ("error", "sheet down") in st.out


def test_it_is_offered_on_the_driver_skills_page_only():
    page = ast.get_source_segment(SRC, next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "_profile_section"))
    assert page.count("driver_stats_editor(") == 1 and page.index("driver_stats_editor(") > page.index('"Driver Skills"')
    assert "view_only and sec not in" in page                                                   # a claimed driver sees a lock note instead of the editor
