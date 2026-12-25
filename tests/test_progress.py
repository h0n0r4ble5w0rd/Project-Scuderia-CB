"""Balance history -> income estimate, and Group A from ladder rounds. Made-up data only."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pll_group as GR
import pll_income as INC


def rows(owner, series, start=dt.date(2026, 12, 1)):
    """series = [(day offset, coins)] -> PLL Inventory style rows."""
    return [[f"{start + dt.timedelta(days=d):%Y-%m-%d} 09:00", owner, c, 0] for d, c in series]


def test_readings_keep_last_of_day_and_one_owner():
    r = rows("o1", [(0, 100)]) + [["2026-12-01 20:00", "o1", 130, 0], ["2026-12-01 10:00", "o2", 999, 0]]
    assert INC.readings(r, "o1") == [(dt.date(2026, 12, 1), 130)]


def test_readings_skip_bad_rows():
    r = [["nonsense", "o1", 5], ["2026-12-01 09:00", "o1", "abc"], ["2026-12-01 09:00", "o1"], ["2026-12-02 09:00", "o1", "1,250"]]
    assert INC.readings(r, "o1") == [(dt.date(2026, 12, 2), 1250)]


def test_clean_rates_drop_spending_and_spikes():
    pts = [(dt.date(2026, 12, 1), 1000), (dt.date(2026, 12, 2), 1200), (dt.date(2026, 12, 3), 600),    # +200 ok, then a purchase
           (dt.date(2026, 12, 4), 1400), (dt.date(2026, 12, 6), 1700)]                                 # +800 in a day (chest), then +150/day
    assert INC.clean_rates(pts) == [(200.0, 1), (150.0, 2)]


def test_a_change_over_500_in_a_day_is_excluded_exactly_at_the_limit():
    p = [(dt.date(2026, 12, 1), 0), (dt.date(2026, 12, 2), 500), (dt.date(2026, 12, 3), 1001)]
    assert INC.clean_rates(p) == [(500.0, 1)]   # 500 counts, 501 does not


def test_no_estimate_until_there_is_enough_clean_history():
    short = INC.readings(rows("o", [(0, 0), (1, 100), (2, 200), (3, 300)]), "o")
    assert INC.income(short) is None   # 3 clean stretches
    ok = INC.readings(rows("o", [(0, 0), (1, 100), (2, 200), (3, 300), (4, 400)]), "o")
    e = INC.income(ok)
    assert e and e["n"] == 4 and e["days"] == 4 and e["per_day"] == 100


def test_income_range_comes_from_the_middle_half():
    s = [(0, 0)]
    for i, step in enumerate([100, 120, 80, 100, 400, 100], start=1):
        s.append((i, s[-1][1] + step))
    e = INC.income(INC.readings(rows("o", s), "o"))
    assert e["low"] <= e["per_day"] <= e["high"] and e["per_day"] == 100
    assert e["n"] == 6


def test_days_to_afford_range_and_now():
    e = {"per_day": 100, "low": 50, "high": 200, "n": 6, "days": 6}
    assert INC.days_to_afford(1000, 0, e) == (5, 20)
    assert INC.days_to_afford(1000, 1000, e) == (0, 0)
    assert INC.days_to_afford(1000, 0, None) is None
    slow = {"per_day": 30, "low": 0, "high": 60, "n": 6, "days": 6}
    assert INC.days_to_afford(600, 0, slow) == (10, None)
    dead = {"per_day": 0, "low": 0, "high": 0, "n": 6, "days": 6}
    assert INC.days_to_afford(600, 0, dead) is None


def test_phrase():
    assert INC.phrase((0, 0)) == "you can buy it now"
    assert INC.phrase((5, 20)) == "in about 5 to 20 days"
    assert INC.phrase((4, 4)) == "in about 4 day(s)"
    assert "longer" in INC.phrase((10, None))
    assert INC.phrase(None) == ""


def test_group_letter_formats():
    for t in ("A", "a", "Group A", "GROUP A", "Grp. A", "Group-A", "A1"):
        assert GR.letter(t) == "A", t
    for t in ("B", "Group B"):
        assert GR.letter(t) == "B"
    for t in ("", None, "Group", "ABC", "12"):
        assert GR.letter(t) == "", t


def rr(groups):
    return [{"round": i + 1, "group": g} for i, g in enumerate(groups)]


def test_assess_consistent_and_not():
    yes = GR.assess(rr(["A"] * 5 + ["B"] * 3))
    assert yes["a"] == 5 and yes["known"] == 8 and yes["qualifies"] is True
    no = GR.assess(rr(["B"] * 6 + ["A"] * 2))
    assert no["qualifies"] is False   # 2/8 = 25%, under 50%


def test_assess_uses_only_the_latest_window():
    res = GR.assess(rr(["A"] * 10 + ["B"] * 8))
    assert res["known"] == 8 and res["a"] == 0 and res["qualifies"] is False


def test_assess_edge_is_more_lenient():
    g = rr(["B"] * 6 + ["A"] * 2)   # 25%
    assert GR.assess(g, "BMW")["qualifies"] is False
    assert GR.assess(g, "Edge")["qualifies"] is True
    assert GR.assess(rr(["B"] * 7 + ["A"]), "Edge")["qualifies"] is False   # 12.5%


def test_assess_needs_enough_rounds_and_ignores_unknown_groups():
    assert GR.assess(rr(["A", "A"]))["qualifies"] is None
    assert GR.assess([])["qualifies"] is None
    mixed = GR.assess(rr(["A", "", "A", None, "A"]))
    assert mixed["known"] == 3 and mixed["qualifies"] is True


def test_stored_round_trip():
    assert GR.stored("5/8") == (5, 8)
    assert GR.stored(" 0 / 3 ") == (0, 3)
    for bad in ("", "9/8", "x", "5-8", None):
        assert GR.stored(bad) is None
    assert GR.from_stored(2, 8, "Edge")["qualifies"] is True
    assert GR.from_stored(2, 8, "BMW")["qualifies"] is False
    assert GR.from_stored(2, 2)["qualifies"] is None


def test_sentence_gives_the_advice_and_not_the_counts():
    yes = GR.sentence(GR.assess(rr(["A"] * 5 + ["B"] * 3)))
    assert "included" in yes and not any(ch.isdigit() for ch in yes)
    assert "Not enough" in GR.sentence(GR.assess([]))
    no = GR.sentence(GR.assess(rr(["B"] * 8)))
    assert "left out" in no and not any(ch.isdigit() for ch in no)


# ---- first-login guide ----
import pll_guide as GD


def test_guide_has_seen():
    rows = [["Username", "Guide seen"], ["Alice", "2026-12-19"], ["  bob  ", "2026-12-20"], []]
    assert GD.has_seen(rows, "alice") and GD.has_seen(rows, "BOB")
    assert not GD.has_seen(rows, "carol")
    assert not GD.has_seen(rows, "") and not GD.has_seen(None, "alice") and not GD.has_seen([], "alice")
    assert not GD.has_seen([["Username", "Guide seen"]], "username")   # the header is not a login


def test_guide_steps_only_explain_how_the_app_works():
    s = GD.steps()
    titles = [x["title"] for x in s]
    assert len(s) >= 5 and len(set(titles)) == len(titles)
    for gone in ("Welcome", "Link your game account fully", "Three house rules", "Upgrade in this order", "What your garage runs"):
        assert gone not in titles                                      # action and rules steps, and the upgrade-order and garage steps, are not part of the tour any more
    assert titles == ["Build is your garage", "Cards", "Sync keeps it current", "Ranked strategies", "Ballast"]
    assert all(x["title"] and len(x["body"]) > 40 for x in s)
    assert "My garage" in s[0]["body"]


def test_guide_every_step_ends_with_one_check_that_has_one_right_answer():
    for i, x in enumerate(GD.steps()):
        a = x["ask"]
        assert a["q"].endswith("?") and a["why"]
        assert 2 <= len(a["options"]) <= 4 and len(set(a["options"])) == len(a["options"])
        assert isinstance(a["answer"], int) and 0 <= a["answer"] < len(a["options"])
        assert GD.is_right(i, a["answer"])
        assert not any(GD.is_right(i, n) for n in range(len(a["options"])) if n != a["answer"])


def test_guide_checks_do_not_always_have_the_same_right_position():
    answers = [x["ask"]["answer"] for x in GD.steps()]
    assert len(set(answers)) >= 3                                      # the right answer is not always the first or last option


def test_guide_is_right_rejects_junk():
    for bad in (None, "1", -1, 99, 1.0, True and None, []):
        assert not GD.is_right(0, bad)
    assert not GD.is_right(-1, 0) and not GD.is_right(99, 0)


def test_guide_next_only_opens_after_the_step_is_answered():
    assert not GD.can_go_next(0, []) and not GD.can_go_next(0, None) and not GD.can_go_next(0, {1, 2})
    assert GD.can_go_next(0, [0]) and GD.can_go_next(2, {0, 1, 2})


def test_guide_is_finished_only_when_every_step_is_answered():
    n = len(GD.steps())
    assert not GD.finished([]) and not GD.finished(None) and not GD.finished(range(n - 1))
    assert GD.finished(range(n)) and GD.finished(list(range(n)) + [99])


def test_guide_keeps_the_hide_option_for_experienced_players():
    assert "already know" in GD.HIDE_LABEL.lower() and "hide" in GD.HIDE_LABEL.lower()
    assert GD.START_LABEL and GD.INTRO_TITLE and GD.INTRO_BODY


def test_guide_has_no_secrets_or_links():
    text = " ".join(x["title"] + " " + x["body"] + " " + x["ask"]["q"] + " " + x["ask"]["why"] + " " + " ".join(x["ask"]["options"]) for x in GD.steps())
    text += " " + GD.INTRO_BODY + " " + GD.HIDE_NOTE
    for bad in ("http", "docs.google", "?s=", "@", "password:"):
        assert bad not in text


def test_guide_says_alliance_not_league():
    text = " ".join(x["title"] + " " + x["body"] + " " + x["ask"]["q"] + " " + x["ask"]["why"] for x in GD.steps()) + GD.INTRO_BODY
    assert "league" not in text.lower()


# ---- ballast read from the garage page ----
import pll_scan as SC


def _tab(cells=None, today=dt.date(2026, 12, 19), days=8):
    """A Ballast tab: header of m-d columns ending tomorrow, one driver row (made-up name)."""
    cols = [today - dt.timedelta(days=k) for k in range(days - 2, -2, -1)]
    head = ["Driver"] + [f"{c.month}-{c.day}" for c in cols]
    row = ["Zed"] + [""] * len(cols)
    for (m, d_), v in (cells or {}).items():
        row[1 + [(c.month, c.day) for c in cols].index((m, d_))] = v
    return [head, row], cols


def test_ballast_applies_uses_the_next_race_time():
    now = dt.datetime(2026, 12, 19, 15, 0)
    assert SC.ballast_applies({"time_utc": "18:00"}, now) == dt.date(2026, 12, 19)    # the race is still ahead: counts for today
    assert SC.ballast_applies({"time_utc": "14:59"}, now) == dt.date(2026, 12, 20)    # it has gone: counts for tomorrow
    assert SC.ballast_applies({"time_utc": "15:00"}, now) == dt.date(2026, 12, 20)    # the very minute counts as gone
    for bad in (None, {}, {"time_utc": ""}, {"time_utc": "soon"}, {"time_utc": "25:99"}):
        assert SC.ballast_applies(bad, now) == dt.date(2026, 12, 20)


def test_auto_ballast_fills_a_blank_day_and_eases_the_rest():
    rows, cols = _tab()
    w, notes = SC.plan_ballast(rows, "Zed", dt.date(2026, 12, 19), new=(10.0, dt.date(2026, 12, 19)), auto=True)
    got = {(x["col"]): x["value"] for x in w}
    assert got[2 + cols.index(dt.date(2026, 12, 19))] == 10.0
    assert got[2 + cols.index(dt.date(2026, 12, 20))] == 8.0     # tomorrow: eased one step of five


def test_auto_ballast_keeps_a_number_typed_by_hand():
    rows, cols = _tab({(12, 19): "7"})
    w, notes = SC.plan_ballast(rows, "Zed", dt.date(2026, 12, 19), new=(10.0, dt.date(2026, 12, 19)), auto=True)
    assert not any(x["col"] == 2 + cols.index(dt.date(2026, 12, 19)) for x in w)
    assert any("typed in" in n for n in notes)
    manual, _ = SC.plan_ballast(rows, "Zed", dt.date(2026, 12, 19), new=(10.0, dt.date(2026, 12, 19)))   # a hand-typed reading still replaces it, as before
    assert any(x["col"] == 2 + cols.index(dt.date(2026, 12, 19)) and x["value"] == 10.0 for x in manual)


def test_auto_ballast_replaces_the_old_easing_chain_and_skips_an_equal_cell():
    old = (10.0, dt.date(2026, 12, 17))
    rows, cols = _tab({(12, 18): SC.ease(10.0, 1), (12, 19): SC.ease(10.0, 2)})
    w, _ = SC.plan_ballast(rows, "Zed", dt.date(2026, 12, 19), new=(20.0, dt.date(2026, 12, 19)), old=old, auto=True)
    assert any(x["col"] == 2 + cols.index(dt.date(2026, 12, 19)) and x["value"] == 20.0 for x in w)   # the chain value is replaced
    rows2, cols2 = _tab({(12, 19): "10"})
    w2, _ = SC.plan_ballast(rows2, "Zed", dt.date(2026, 12, 19), new=(10.0, dt.date(2026, 12, 19)), auto=True)
    assert not any(x["col"] == 2 + cols2.index(dt.date(2026, 12, 19)) for x in w2)                      # already the same: no write


def test_non_auto_ballast_behaves_as_before():
    rows, cols = _tab({(12, 19): "7"})
    w, notes = SC.plan_ballast(rows, "Zed", dt.date(2026, 12, 19), new=(7.0, dt.date(2026, 12, 19)))
    assert any(x["col"] == 2 + cols.index(dt.date(2026, 12, 19)) and x["value"] == 7.0 for x in w)    # a manual save always writes the cell


# ---- what to work on next, and when ----
import pll_upgrade as UPG


def inv(owner, tracked, series, start=dt.date(2026, 12, 1)):
    out = []
    for d_, c in series:
        r = [f"{start + dt.timedelta(days=d_):%Y-%m-%d} 09:00", owner, c, 0] + [""] * 13 + [tracked]
        out.append(r)
    return out


def test_for_driver_uses_the_tracked_column_and_the_busiest_account():
    rows = inv("a", "Zed", [(0, 10), (1, 20)]) + inv("b", "Zed", [(0, 5)]) + inv("c", "Other", [(0, 999)]) + [["short"]]
    pts, last = INC.for_driver(rows, "zed")
    assert pts == [(dt.date(2026, 12, 1), 10), (dt.date(2026, 12, 2), 20)] and last == (dt.date(2026, 12, 2), 20)
    assert INC.for_driver(rows, "nobody") == ([], None) and INC.for_driver(rows, "") == ([], None) and INC.for_driver(None, "Zed") == ([], None)


def test_focus_goes_one_category_at_a_time_in_order():
    stats = {"Pace": 10, "Focus": 3, "Control": 4, "Craft": 1, "Intel": 2, "Nerve": 7}
    f = UPG.focus(stats, UPG.DRIVER_ORDER)
    assert f == {"name": "Nerve", "level": 7, "left": 3, "next": "Intel"}
    assert UPG.focus({**stats, "Nerve": 10}, UPG.DRIVER_ORDER)["name"] == "Intel"
    assert UPG.focus({k: 10 for k in stats}, UPG.DRIVER_ORDER) is None
    assert UPG.focus({"Pace": 10, "Nerve": 10, "Intel": 10, "Focus": 10, "Control": 10, "Craft": 9}, UPG.DRIVER_ORDER) == {"name": "Craft", "level": 9, "left": 1, "next": None}


def test_focus_for_the_main_parts_and_odd_input():
    levels = {"Engine": "10", "Handling": 10, "Aero": 4, "Reliability": 2}
    assert UPG.focus(levels, UPG.MAIN_ORDER)["name"] == "Aero"
    assert UPG.focus({"handling": 5}, UPG.MAIN_ORDER)["name"] == "Handling"        # names match whatever the case
    assert UPG.focus({}, UPG.MAIN_ORDER) is None and UPG.focus({"Handling": "x"}, UPG.MAIN_ORDER) is None


def test_eta_rows_use_the_running_total():
    steps = [{"Upgrade": f"p{i}", "Coins": 100, "Running total": 100 * (i + 1)} for i in range(8)]
    est = {"per_day": 100, "low": 50, "high": 100, "n": 6, "days": 6}
    rows = UPG.eta_rows(steps, 150, est, n=3)
    assert [r["Upgrade"] for r in rows] == ["p0", "p1", "p2"]
    assert rows[0]["Days"] == (0, 0) and rows[0]["When"] == "you can buy it now"
    assert rows[1]["Days"] == (1, 1) and rows[2]["Days"] == (2, 3)
    assert UPG.eta_rows(steps, 0, None, n=2)[0]["Days"] is None and UPG.eta_rows(None, 0, est) == []


def test_driver_path_lists_the_next_categories_in_order():
    got = UPG.path({"Pace": 10, "Nerve": 6, "Intel": 3, "Focus": 10, "Control": 1, "Craft": 10}, UPG.DRIVER_ORDER)
    assert [(x["name"], x["level"], x["left"]) for x in got] == [("Nerve", 6, 4), ("Intel", 3, 7), ("Control", 1, 9)]
    assert got[0]["name"] == UPG.focus({"Pace": 10, "Nerve": 6, "Intel": 3, "Control": 1}, UPG.DRIVER_ORDER)["name"]
    assert UPG.path({"Pace": 10}, UPG.DRIVER_ORDER) == [] and UPG.path({}, UPG.DRIVER_ORDER) == [] and len(UPG.path({k: 1 for k in UPG.DRIVER_ORDER}, UPG.DRIVER_ORDER, n=2)) == 2
