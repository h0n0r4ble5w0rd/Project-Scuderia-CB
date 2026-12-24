"""Walks the how-it-works pop-up the way a person would, without Streamlit: the guide functions are cut out of streamlit_app.py and run against a small stand-in for `st`.
Checks that a new login is shown the guide, cannot skip a step, can hide it, is not shown it again, and that a manual open can be closed."""
import ast
import datetime as dt
import os
import types

import pll_guide as GD

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NAMES = ["_guide_open", "_guide_mark_seen", "_guide_close", "_guide_go", "_guide_answer", "_guide_body", "first_login_guide"]


class Rerun(Exception):
    pass


class FakeSt:
    def __init__(self, user="alice"):
        self.session_state = {"user": user}
        self.buttons = {}          # key -> dict(label, disabled, on_click, args)
        self.pressed = set()
        self.dialogs = []          # (title, kwargs) of each dialog shown
        self.text = []
        self.supports_dismissible = True

    # layout
    def markdown(self, t, **k): self.text.append(t)
    def write(self, t, **k): self.text.append(t)
    def caption(self, t, **k): self.text.append(t)
    def success(self, t, **k): self.text.append("OK:" + t)
    def warning(self, t, **k): self.text.append("WARN:" + t)
    def error(self, t, **k): self.text.append("ERR:" + t)
    def progress(self, v, **k): self.text.append(f"progress {v:.2f}")
    def rerun(self): raise Rerun()

    def columns(self, n):
        return [self for _ in range(n)]

    def button(self, label, key=None, disabled=False, on_click=None, args=(), **k):
        self.buttons[key] = dict(label=label, disabled=disabled, on_click=on_click, args=args)
        if key in self.pressed and not disabled:
            self.pressed.discard(key)
            return True
        return False

    def dialog(self, title, **kw):
        if "dismissible" in kw and not self.supports_dismissible:
            raise TypeError("dialog() got an unexpected keyword argument 'dismissible'")
        self.dialogs.append((title, kw))
        return lambda fn: fn


def build(st, rows=None, appended=None):
    src = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
    assert {n.name for n in keep} == set(NAMES)
    mod = ast.Module(body=keep, type_ignores=[])
    ns = {"st": st, "GD": GD, "dt": dt}
    tab = types.SimpleNamespace(append_row=lambda r, **k: (appended if appended is not None else []).append(r))
    ns["_tab"] = lambda *a, **k: tab
    state = {"rows": rows}
    rr = lambda: state["rows"]
    rr.clear = lambda: None
    ns["_guide_rows"] = rr
    exec(compile(ast.fix_missing_locations(mod), "guide", "exec"), ns)
    return ns, state


def render(ns, st):
    st.buttons = {}
    try:
        ns["first_login_guide"]()
        return True
    except Rerun:
        return False


def tap(ns, st, key):
    """A tap: the button's callback runs first (as Streamlit does), then the page runs again."""
    b = st.buttons[key]
    assert not b["disabled"], f"{key} is disabled"
    if b["on_click"]:
        b["on_click"](*b["args"])
    else:
        st.pressed.add(key)
    for _ in range(3):
        if render(ns, st):
            return
    return


def right_tap(ns, st, i):
    a = GD.steps()[i]["ask"]["answer"]
    tap(ns, st, f"guide_opt_{i}_{a}")


def test_a_new_login_gets_a_pop_up_that_cannot_be_dismissed():
    st = FakeSt()
    ns, _ = build(st, rows=[GD.HEADER])
    render(ns, st)
    assert st.dialogs and st.dialogs[-1][1].get("dismissible") is False
    assert "guide_start" in st.buttons and "guide_hide_btn" in st.buttons
    assert "guide_close" not in st.buttons                           # no way out except finishing or hiding


def test_nothing_is_shown_to_a_login_that_has_already_seen_it_or_to_nobody():
    for user, rows in (("alice", [GD.HEADER, ["Alice", "2026-12-19"]]), ("", [GD.HEADER]), (None, [GD.HEADER]), ("alice", None)):
        st = FakeSt(user)
        ns, _ = build(st, rows=rows)
        render(ns, st)
        assert not st.dialogs, (user, rows)


def test_steps_cannot_be_skipped_and_wrong_answers_do_not_open_next():
    st = FakeSt()
    ns, _ = build(st, rows=[GD.HEADER])
    render(ns, st)
    tap(ns, st, "guide_start")
    assert st.session_state["guide_i"] == 0
    assert st.buttons["guide_next"]["disabled"]
    n = len(GD.steps()[0]["ask"]["options"])
    wrong = [k for k in range(n) if k != GD.steps()[0]["ask"]["answer"]][0]
    tap(ns, st, f"guide_opt_0_{wrong}")
    assert st.buttons["guide_next"]["disabled"] and any(t.startswith("WARN:") for t in st.text)
    right_tap(ns, st, 0)
    assert not st.buttons["guide_next"]["disabled"] and st.session_state["guide_ok"] == [0]
    tap(ns, st, "guide_next")
    assert st.session_state["guide_i"] == 1 and st.buttons["guide_next"]["disabled"]


def test_finishing_every_step_records_the_login_once_and_closes():
    st = FakeSt()
    appended = []
    ns, state = build(st, rows=[GD.HEADER], appended=appended)
    render(ns, st)
    tap(ns, st, "guide_start")
    S = GD.steps()
    for i in range(len(S)):
        assert st.session_state["guide_i"] == i
        if i == len(S) - 1:
            assert "guide_finish" in st.buttons and st.buttons["guide_finish"]["disabled"]
        right_tap(ns, st, i)
        if i < len(S) - 1:
            tap(ns, st, "guide_next")
    tap(ns, st, "guide_finish")
    assert len(appended) == 1 and appended[0][0] == "alice" and appended[0][1] == str(dt.date.today())
    assert "guide_i" not in st.session_state and "guide_ok" not in st.session_state
    st.dialogs.clear()
    render(ns, st)
    assert not st.dialogs                                            # not shown again this session, even before the sheet is re-read


def test_back_works_and_keeps_answers():
    st = FakeSt()
    ns, _ = build(st, rows=[GD.HEADER])
    render(ns, st)
    tap(ns, st, "guide_start")
    right_tap(ns, st, 0)
    tap(ns, st, "guide_next")
    tap(ns, st, "guide_back")
    assert st.session_state["guide_i"] == 0 and st.session_state["guide_ok"] == [0]
    assert st.buttons["guide_opt_0_0"]["disabled"] and not st.buttons["guide_next"]["disabled"]


def test_hide_for_experienced_players_records_and_closes():
    st = FakeSt()
    appended = []
    ns, _ = build(st, rows=[GD.HEADER], appended=appended)
    render(ns, st)
    tap(ns, st, "guide_hide_btn")
    assert appended and appended[0][0] == "alice"
    st.dialogs.clear()
    render(ns, st)
    assert not st.dialogs


def test_opening_it_again_from_the_menu_can_be_closed_and_does_not_record_again():
    st = FakeSt()
    appended = []
    ns, _ = build(st, rows=[GD.HEADER, ["Alice", "2026-12-19"]], appended=appended)
    ns["_guide_open"]()
    render(ns, st)
    assert st.dialogs and st.dialogs[-1][1].get("dismissible") is True
    assert "guide_close" in st.buttons and "guide_hide_btn" not in st.buttons
    tap(ns, st, "guide_close")
    assert not appended and "guide_i" not in st.session_state
    st.dialogs.clear()
    render(ns, st)
    assert not st.dialogs


def test_an_older_streamlit_without_dismissible_still_shows_the_guide():
    st = FakeSt()
    st.supports_dismissible = False
    ns, _ = build(st, rows=[GD.HEADER])
    render(ns, st)
    assert st.dialogs and "guide_start" in st.buttons


def test_a_failed_save_never_blocks_the_person():
    st = FakeSt()
    ns, _ = build(st, rows=[GD.HEADER])
    ns["_tab"] = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sheet down"))
    render(ns, st)
    tap(ns, st, "guide_hide_btn")
    st.dialogs.clear()
    render(ns, st)
    assert not st.dialogs and st.session_state["guide_done"] == "alice"


def test_an_unreadable_guide_tab_does_not_nag():
    st = FakeSt()
    ns, _ = build(st, rows=None)
    render(ns, st)
    assert not st.dialogs
