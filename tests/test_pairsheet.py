"""The alliance pairs sheet and its admin button. Made-up names and numbers only."""
import ast
import io
import os
import sys
import types

import pandas as pd
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import pll_pairsheet as PS  # noqa: E402
import pll_ranksheet as RS  # noqa: E402

SRC = open(os.path.join(ROOT, "streamlit_app.py"), encoding="utf-8").read()


def pairs():
    rows = [("Edge", "A1", "A2", 0.26, "88%"), ("Snow", "S1", "S2", 0.52, "Not tested"), ("BMW", "B1", "B2", 0.9, "98%"), ("Carbon", "C1", "C2", 1.77, ""),
            ("Edge", "A3", "A4", 0.79, "91%"), ("Carbon", "C3", "C4", float("nan"), "Not tested"), ("BMW", "B3", "(unpaired)", 1.0, ""), ("Ferrari", "F1", "F2", 0.4, "50%")]
    return pd.DataFrame([{"Team": t, "Driver A": a, "Driver B": b, "Avg composite": c, "Known synergy": s} for t, a, b, c, s in rows])


def ovr():
    comps = {"A1": .18, "A2": .33, "S1": .48, "S2": .56, "B1": .69, "B2": 1.11, "C1": 1.28, "C2": 2.27, "A3": .58, "A4": 1.0, "C4": 5.0}
    return pd.DataFrame([{"Driver": n, "Composite": c} for n, c in comps.items()])


def test_pairs_come_best_average_first_and_unscored_ones_last():
    rows = PS.build_rows(pairs(), ovr(), {"Ferrari"})
    assert [(r["a"], r["pos"]) for r in rows] == [("A1", 1), ("S1", 2), ("A3", 3), ("B1", 4), ("C1", 5), ("C3", 6)]
    assert rows[-1]["avg"] is None and rows[-1]["a_comp"] is None and rows[-1]["b_comp"] == 5.0
    assert rows[0]["a_comp"] == 0.18 and rows[0]["b_comp"] == 0.33 and rows[0]["synergy"] == "88%"


def test_hidden_teams_unpaired_drivers_and_empty_input_are_left_out():
    rows = PS.build_rows(pairs(), ovr(), {"Ferrari"})
    assert "Ferrari" not in {r["team"] for r in rows} and "B3" not in {r["a"] for r in rows}
    assert PS.build_rows(None, None) == [] and PS.build_rows(pd.DataFrame(), ovr()) == []


def test_there_is_no_team_column_and_the_rows_are_painted_by_team():
    assert not any(c[1] == "TEAM" for c in PS.COLUMNS)
    rows = PS.build_rows(pairs(), ovr(), {"Ferrari"})
    img = Image.open(io.BytesIO(PS.render_png(rows))).convert("RGB")
    for i, r in enumerate(rows):
        left, right = RS.row_ends(r["team"])
        y = RS.TOP + i * RS.PITCH + RS.ROW_H - 6
        want_l, want_r = (tuple(int(c.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4)) for c in (left, right))
        assert all(abs(a - b) <= 12 for a, b in zip(img.getpixel((RS.MARGIN + 30, y)), want_l)), r["team"]
        assert all(abs(a - b) <= 12 for a, b in zip(img.getpixel((RS.WIDTH - RS.MARGIN - 20, y)), want_r)), r["team"]


def test_the_page_grows_with_the_list_and_an_empty_list_still_makes_a_page():
    a = Image.open(io.BytesIO(PS.render_png(PS.build_rows(pairs(), ovr(), {"Ferrari"})[:2])))
    b = Image.open(io.BytesIO(PS.render_png(PS.build_rows(pairs(), ovr(), {"Ferrari"}))))
    assert a.size[0] == b.size[0] == RS.WIDTH and b.size[1] - a.size[1] == 4 * RS.PITCH
    assert Image.open(io.BytesIO(PS.render_png([]))).size[0] == RS.WIDTH
    p = pairs()
    p.loc[0, "Driver A"] = "a_very_long_driver_name_that_would_run_into_the_next_column_if_it_were_not_cut"
    assert Image.open(io.BytesIO(PS.render_png(PS.build_rows(p, ovr())))).size[1] > 600


def test_numbers_text_and_notes():
    assert PS._fmt("avg", 0.256) == "0.26" and PS._fmt("a_comp", None) == "\u2014" and PS._fmt("synergy", "88%") == "88%" and PS._fmt("synergy", "") == "\u2014"
    rows = PS.build_rows(pairs(), ovr(), {"Ferrari"})
    meta = PS.default_meta(rows)
    assert meta["count"] == "6 PAIRS / 4 TEAMS" and "synergy known for 3 of 6 pairs" in meta["snapshot"] and meta["title"] == "ALLIANCE PAIRS"
    assert meta["teams"] == ["Edge", "BMW", "Carbon", "Snow"] and PS.file_stem().startswith("SCB Alliance Pairs ") and not set(PS.file_stem()) & set("&#'\"/\\")
    assert PS.to_pdf(PS.render_png(rows))[:5] == b"%PDF-"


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


def panel_env(press):
    log, state = [], {}
    st = types.SimpleNamespace(expander=lambda label, *a, **k: (log.append(("expander", label)), Ctx())[1], button=lambda *a, **k: press, session_state=state,
                               columns=lambda n: [Col(log), Col(log)], image=lambda data, **k: log.append(("image", k.get("width"))), error=lambda msg: log.append(("error", msg)))
    names = ("_sheet_panel", "pairs_sheet_panel")
    nodes = [n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = {"st": st, "RSH": RS, "PSH": PS, "HIDDEN_TEAMS": {"Ferrari"}, "why": lambda e, n=0: str(e), "is_admin": lambda: True}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "streamlit_app.py", "exec"), ns)
    return ns["pairs_sheet_panel"], log, state


def test_the_button_makes_the_pairs_sheet_and_offers_both_downloads():
    panel, log, state = panel_env(True)
    panel({"ovr": ovr()}, pairs())
    assert ("expander", "Alliance pairs sheet") in log and set(state["ps_sheet"]) == {"png", "pdf", "stem"} and state["ps_sheet"]["stem"].startswith("SCB Alliance Pairs ")
    kinds = [x for x in log if x[0] == "download"]
    assert [k[3] for k in kinds] == ["image/png", "application/pdf"] and kinds[0][2].endswith(".png") and kinds[1][2].endswith(".pdf")
    panel, log, state = panel_env(False)
    panel({"ovr": ovr()}, pairs())
    assert state == {} and not [x for x in log if x[0] != "expander"]


def test_only_the_admin_sees_the_pairs_button():
    fn = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == "tab_standings")
    body = ast.get_source_segment(SRC, fn)
    assert 'standings_pairs(pairs, admin, role)\n        if admin:\n            pairs_sheet_panel(d, pairs)' in body
