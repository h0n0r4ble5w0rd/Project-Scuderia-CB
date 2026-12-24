"""Run with: python -m pytest tests  (or: python tests/test_core.py). Pure-module checks, no Streamlit and no network."""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pll_build as PB, pll_social as SOC, pll_uploads as UP, pll_telemetry as PTL, pll_session as SS, pll_throttle as PT, pll_accounts as AC, pll_car, combo_visual, pll_discord as D, pll_claim as CL


def test_session_tokens():
    t = SS.make_token("k", "t", "Edge", "fp", now=1000)
    assert SS.parse_token("k", t, now=1001) == ("t", "Edge", "fp")
    assert SS.parse_token("other", t, now=1001) is None            # wrong key
    assert SS.parse_token("k", t, now=1000 + SS.MAX_AGE + 5) is None  # expired
    u = SS.make_token("k", "u", "me", "fp", now=1000, max_age=SS.URL_MAX_AGE)
    assert SS.parse_token("k", u, now=1000 + SS.URL_MAX_AGE - 5) and SS.parse_token("k", u, now=1000 + SS.URL_MAX_AGE + 5) is None
    assert SS.parse_token("k", t[:-2] + "00", now=1001) is None    # tampered


def test_throttle():
    th = PT.Throttle(per_key=3, window=60, global_max=5, global_window=60)
    for i in range(3):
        assert th.wait("Bob", now=i) == 0
        th.fail("Bob", now=i)
    assert th.wait("bob ", now=4) > 0                              # case and spacing do not dodge it
    assert th.wait("alice", now=4) == 0
    assert th.wait("bob", now=70) == 0                             # window passed
    th.ok("bob"); assert th.wait("bob", now=5) == 0
    for i in range(5): th.fail(f"u{i}", now=10)
    assert th.wait("fresh", now=11) > 0                            # global cap


def test_accounts():
    h = AC.hash_password("hunter22!")
    assert AC.verify_password("hunter22!", h) and not AC.verify_password("nope", h)
    assert AC.check_password("short", "short") and not AC.check_password("longenough1", "longenough1")


def test_car_and_combo_page():
    for team in pll_car.LIVERIES:
        assert not re.search(r"__[A-Z0-9]+__", pll_car.car_svg(team))
    parts = [{"n": "ECU", "c": "R", "top": 10}, {"n": "Impact", "c": "R", "top": 10}]
    combos = [{"n": "Backbone", "b": "x", "p": ["ECU", "Impact"], "cats": "R"}]
    th = {"text": "#fff", "card": "#111", "border": "#222", "accent": "#e10600"}
    html = combo_visual.build_html(parts, combos, {"ECU": 6, "Impact": 4}, th, car=parts, team="Edge")
    assert "Backbone" in html and "__" not in re.sub(r"__[a-z]+__|__next_f", "", html).replace("__DATA", "")


def test_discord():
    assert D.hook_ok("https://discord.com/api/webhooks/123/abc-_x") and not D.hook_ok("https://evil.com/api/webhooks/1/a") and not D.hook_ok("http://discord.com/api/webhooks/1/a")
    assert D.post("nope", "x")[0] is False
    e = D.patch_embed({"v": "1.0", "title": "t", "added": ["**A:** b"], "fixed": ["c"], "tag": "X", "date": "d"})
    assert [f["name"] for f in e["fields"]] == ["New", "Fixed"]
    assert len(D.clip("x" * 5000, 100)) == 100


def test_alerts():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import discord_alerts as A, pll_rounds as PR
    now, hm = 1_000_000_000_000, (17, 0)
    w = PR.next_daily_ms(now, hm)
    assert A.daily(w - 10 * 60000, hm) and A.daily(w - 3 * 60000, hm) is None and A.daily(w - 20 * 60000, hm) is None


def test_setup_permissions():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import discord_setup as S
    ids = {"@everyone": "1", "Admin": "2", "Team Lead": "3", "Driver": "4", "App Tester": "5", "Edge": "6"}
    deny_view = lambda ows: any(o["id"] == "1" and int(o["deny"]) & 1024 for o in ows)
    assert deny_view(S.overwrites("staff", "rw", ids, False)) and deny_view(S.overwrites(("team", "Edge"), "rw", ids, False))
    assert not deny_view(S.overwrites("member", "rw", ids, False)) and deny_view(S.overwrites("member", "rw", ids, True))
    assert any(o["id"] == "1" and int(o["deny"]) & 2048 for o in S.overwrites("open", "ro", ids, False))  # announcements: nobody posts


def test_starter_page():
    import pll_driver_page as DP
    rows, heads = DP.build_starter("Ann", "Edge", "ann1", {"Engine": 5, "ECU": 3}, {"Pace": 10}, "50")
    assert rows[0] == ["Driver", "Ann", "Team", "Edge", "Handle", "ann1"] and ["Main", "Engine", 5] in rows and ["Pace", 10] in rows
    assert all(rows[h - 1] for h in heads) and max(len(r) for r in rows) <= 6          # fits the snapshot columns A:F
    rows, _ = DP.build_starter("Bo", "Snow", "", None, {}, "")
    assert ["Driver level", "-"] in rows and ["No car levels on the stats sheet yet."] in rows


def test_claim_codes():
    now = 1000
    rows = [["h"], [CL.hash_code("ABCD2345"), "42", "annie|ann", 900, now + 500, ""], [CL.hash_code("USED2222"), "1", "ann", 1, now + 500, "x"], [CL.hash_code("OLD22222"), "2", "ann", 1, now - 1, ""]]
    assert CL.check(rows, "Ann", "abcd-2345", now) == (True, "", 2, "42")
    assert not any(CL.check(rows, d, c, now)[0] for d, c in [("Bob", "ABCD2345"), ("Ann", "USED2222"), ("Ann", "OLD22222"), ("Ann", "NOPE2222")])
    al = [["Bob", "42"], ["Cy", "annie"], ["Dee", "99"]]
    assert CL.check(rows, "Bob", "ABCD2345", now, aliases=al)[0]       # listed by Discord ID
    assert CL.check(rows, "Cy", "ABCD2345", now, aliases=al)[0]        # listed by a name
    assert not CL.check(rows, "Dee", "ABCD2345", now, aliases=al)[0]   # a different person's ID
    assert not CL.check(rows, "Bob", "ABCD2345", now, aliases=[])[0]


def test_bot_core():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "discord-bot"))
    import bot_core as B
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    k = Ed25519PrivateKey.generate()
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    body, ts = b'{"type":1}', "123"
    sig = k.sign(ts.encode() + body).hex()
    assert B.verify_signature(pub, sig, ts, body) and not B.verify_signature(pub, sig, ts, body + b"x") and not B.verify_signature("", "", ts, body)
    assert B.handle({"type": 1}, None) == B.PONG
    assert B.hash_code("abcd-2345") == CL.hash_code("ABCD2345")   # bot and app hash codes the same way


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok", n)


def test_access_roles():
    T = ["Edge", "BMW", "Carbon", "Ferrari", "Snow"]
    ro = {"Ann": {"team": "BMW"}, "Bo": {"team": "Edge"}, "Cy": {"team": "Snow"}}
    H = AC.HEADER
    row = lambda u, d, team, st, role="": [u, "c", d, team, "h" + d, st, "", "", role, "disc"]
    rows = [H, row("ann", "Ann", "BMW", "Active"), row("boss", "Bo", "Edge", "Active", "Admin"), row("pend", "Cy", "Snow", "Pending", "admin"),
            row("odd", "Cy", "Snow", "Active", "Moderator"), row("moved", "Ann", "Edge", "Active"), row("Gone", "Nobody", "Edge", "Active")]
    acc = lambda u: AC.resolve_access(AC.user_links(rows, u), T, ro)
    assert acc("ann")["role"] == "BMW"
    assert acc("boss")["role"] == "admin"                                  # capitals in the Role cell are fine
    assert acc("pend")["role"] is None                                     # pending row: no access, and its admin Role is ignored
    assert acc("odd")["role"] == "Snow"                                    # a stray Role value never grants admin
    assert acc("moved")["role"] == "BMW"                                   # team follows the roster, not the stale row
    assert acc("Gone")["role"] == "Edge"                                   # driver not on roster: falls back to the row team
    assert AC.resolve_access([], T, ro)["role"] is None
    mixed = [{**AC._row(row("m", "Ann", "BMW", "Active")), "_row": 2}, {**AC._row(row("m", "Cy", "Snow", "Pending", "admin")), "_row": 3}]
    assert AC.resolve_access(mixed, T, ro)["role"] == "BMW"                # a pending admin row does not lift an active member
    rep = {x["Username"]: x for x in AC.audit(rows, T, ro)}
    assert rep["boss"]["Access"] == "admin" and "ignored" in rep["pend"]["Flags"] and "Moderator" in rep["odd"]["Flags"] and "roster says BMW" in rep["moved"]["Flags"]
    fx = {(r, c): v for r, c, v, _ in AC.fixes(rows, T, ro)}
    assert fx[(3, "I")] == "admin" and fx[(5, "I")] == "driver" and fx[(2, "I")] == "driver" and fx[(6, "D")] == "BMW"
    assert AC.resolve_access(AC.user_links(rows, "ann"), T, {"Ann": {"team": "BMW"}})["teams"] == ["BMW"]
    two = [AC._row(row("t", "Ann", "BMW", "Active")) | {"_row": 2}, AC._row(row("t", "Cy", "Snow", "Active")) | {"_row": 3}]
    assert AC.resolve_access(two, T, ro)["teams"] == ["BMW", "Snow"]
    assert all(v != "admin" or r == 3 for (r, c), v in fx.items())          # fixes never make a new admin


def test_telemetry():
    L, rate, sp = 1000, 30, [100, 125]
    snaps = [{"tick": 100 + k, "s": [min(v * max(0, k / rate - 1), 3 * L) for v in sp], "v": sp} for k in range(40 * rate)]
    rec = {"hello": {"myIdx": 0, "tickRate": rate, "laps": 3, "track": {"length": L}, "racers": [{"handle": "me", "engine": 5, "banner": "x"}, {"handle": "rv"}]}, "snapshots": snaps, "events": [], "finish": None}
    la = PTL.laps(rec)
    assert abs(la["times"][1][0] - 10) < 0.05 and abs(la["times"][1][1] - 8) < 0.05
    assert abs(PTL.gains(la, 0, 1)[1]["Lap gain"] + 2) < 0.06 and PTL.positions(la, ["me", "rv"])[2]["rv"] == 1
    assert "banner" not in PTL.racers(rec)[0]
    try:
        PTL.load(b"junk"); assert False
    except ValueError:
        pass


def test_team_handles():
    import pll_scan as S
    li = lambda h, r, n: f'<li class="tm-member"><div class="tm-member-name"><a href="/racers/{h}">@{h}</a></div><style>.a{{}}</style>{r}Driver level {n}</li>'
    mem = S.parse_team_members("".join([li("h0n0r4ble5w0rd", "Principal", 60), li("ime48550", "", 51), li("newguy", "", 4), li("<x>", "", 1)]))
    assert [m["handle"] for m in mem] == ["h0n0r4ble5w0rd", "ime48550", "newguy"] and mem[0]["role"] == "Principal" and mem[1]["level"] == 51
    ro = {"H0n0r": {"team": "Edge", "handle": "h0n0r4ble5w0rd"}, "Ime": {"team": "Edge", "handle": ""}, "Gone": {"team": "Edge", "handle": "old"}}
    st = {r["driver"] or r["handle"]: r["status"] for r in S.plan_handles(ro, {"Edge": mem})}
    assert st == {"H0n0r": "Known", "Ime": "Fill", "Gone": "No match", "newguy": "Not in roster"}
    assert S.find_team_slug("SF26", get=lambda p: '{"teams":[{"slug":"scuderia-ferrari-hp","tag":"SF26"}]}') == "scuderia-ferrari-hp"


def test_build_reader():
    a = {"handle": "x", "car": {"engine": {"Engine": 8, "compressor": 7, "launch_map": 6}, "handling": {"antiRoll": 3, "brakeDiscs": 2}}, "pit": {"tyre": 5, "fuel": 4},
         "stats": {"pace": 70, "racecraft": 50, "intellect": 45}, "cards": [{"name": "Turbocharger", "rank": "gold"}], "tyres": "Soft-Hard"}
    p = PB.parse(a)
    assert p["Engine"] == {"Engine": 8, "Compressor": 7, "Launch Map": 6} and p["Handling"] == {"Anti-Roll": 3, "Brake Discs": 2}
    assert p["Pit"] == {"Tyre": 5, "Fuel": 4} and p["Driver"] == {"Pace": 70, "Craft": 50, "Intel": 45} and p["Cards"] == ["Turbocharger"] and p["Tyre plan"] == ["Soft-Hard"]
    assert PB.total(p, "Engine") == 21 and PB.line(p, "Engine").startswith("Engine 8 · Compressor 7")
    q = PB.parse({"setup": [{"part": "Aerodynamics", "level": 7}, {"part": "ECU", "value": "4"}], "driver": {"Nerve": 38}})
    assert q["Aero"] == {"Aerodynamics": 7} and q["Reliability"] == {"ECU": 4} and q["Driver"] == {"Nerve": 38}
    rec = {"snapshots": [{}], "hello": {"racers": [{"handle": "me", **a}]}}
    row = PTL.sheet_rows(rec, "o", "t")[0]
    assert len(row) == len(PTL.SHEET_HEADER) and row[15].startswith("Engine 8")


def test_social_and_uploads():
    import gzip, base64, json
    assert SOC.clean("@h0n0r") == "h0n0r" and SOC.clean("https://www.instagram.com/some.name_1/?hl=en") == "some.name_1" and SOC.clean("") == ""
    for bad in ("a..b", "javascript:alert(1)", "x" * 31, "instagram.com/p/xyz", "a b", "@.bad"):
        try:
            SOC.clean(bad)
            assert False, bad
        except ValueError:
            pass
    assert SOC.url("h0n0r") == "https://www.instagram.com/h0n0r/" and SOC.url("a b") == ""
    b = base64.b64encode(gzip.compress(json.dumps({"a": 1}).encode())).decode()
    assert UP.decode(UP.split(b, 10)) == b'{"a": 1}'
    rows = [UP.HEADER, ["r1", "1", "2", "2026-12-07 01:00", "me"], ["r1", "2", "2", "2026-12-07 01:00", "me"], ["r2", "1", "3", "2026-12-07 02:00", "x"]]
    ix = {e["id"]: e for e in UP.index(rows)}
    assert ix["r1"]["complete"] and (ix["r1"]["first"], ix["r1"]["last"]) == (2, 3) and not ix["r2"]["complete"]


def test_build_reader_game_setup():
    rec = {"snapshots": [{}], "hello": {"myIdx": 1, "racers": [{"handle": "a"}, {"handle": "me"}],
           "youStats": {"stats": {"engine": 8, "handling": 7, "aero": 6, "reliability": 5}, "driver": {"pace": 70, "racecraft": 45, "intellect": 40},
                        "crew": {"tyreGun": 4, "fuelRig": 3, "mechanics": 2, "calm": 1}, "tyres": [0, 2], "fuelStart": 12}}}
    b = dict(PTL.builds(rec))["me"]
    assert b["Engine"] == {"Engine": 8} and b["Aero"] == {"Aerodynamics": 6} and b["Pit"] == {"Tyre": 4, "Fuel": 3, "Mechanic": 2, "Composure": 1}
    assert b["Driver"] == {"Pace": 70, "Craft": 45, "Intel": 40} and b["Tyre plan"] == ["Soft", "Hard"] and not dict(PTL.builds(rec))["a"]["Engine"]


def test_merge_overlapping_recordings():
    import pll_merge as M
    import pll_build as B
    import pll_uploads as U

    def mk(me, t0, ticks, ys, finish=False, room="r1"):
        return {"recordedAt": t0, "hello": {"room": room, "myIdx": me, "track": {"id": "mon", "length": 1000}, "laps": 3, "racers": [{"handle": "A"}, {"handle": "B"}], "youStats": ys},
                "snapshots": [{"tick": t, "s": [t * 1.0, t * 0.9], "v": [1, 2]} for t in ticks], "events": [{"type": "x", "t": 5}], "phases": [],
                "finish": {"order": [0, 1]} if finish else None, "n": len(ticks)}
    a = mk(0, "2026-12-07T01:00:00.000Z", range(0, 60), {"stats": {"engine": 8}})
    b = mk(1, "2026-12-07T01:00:30.000Z", range(30, 100), {"stats": {"engine": 5}}, finish=True)
    assert M.same_session(a, b)[0]
    m = M.merge(a, b)
    assert len(m["snapshots"]) == 100 and m["finish"] and len(m["events"]) == 1 and m["merged"]["count"] == 2
    bl = dict(PTL.builds(m))
    assert bl["A"]["Engine"] == {"Engine": 8} and bl["B"]["Engine"] == {"Engine": 5}
    rows = B.combined(PTL.builds(m), seen={"A", "B"})
    assert rows[0]["Setup"] == "Own recording" and rows[0]["Car total"] == 8 and "Pit · Tyre" not in rows[0]
    assert not M.same_session(a, mk(1, "2026-12-07T05:00:00.000Z", range(30, 100), {}))[0]
    assert not M.same_session(a, mk(1, "2026-12-07T01:00:30.000Z", range(30, 100), {}, room="r2"))[0]
    far = mk(1, "2026-12-07T01:00:30.000Z", range(30, 100), {})
    for s in far["snapshots"]:
        s["s"] = [s["s"][0] + 500, s["s"][1]]
    assert not M.same_session(a, far)[0]
    ents = [{"id": "20261207T01000000-r1-0", "complete": True}, {"id": "20261207T01003000-r1-1", "complete": True}, {"id": "20261207T09003000-r1-1", "complete": True}]
    assert [[e["id"] for e in c] for c in M.clusters(ents)] == [["20261207T01000000-r1-0", "20261207T01003000-r1-1"]]
    assert M.merged_id(ents[:2]) == "20261207T01000000-r1-M"
    assert PTL.load(U.decode(U.split(U.encode(m)))) == m
    assert [r[7] for r in PTL.sheet_rows(m, "o", "s")] == ["me", "me"]


def test_race_numbers_and_instagram_claim():
    import pll_link as K
    rows = [["Race ID", "Part", "Parts", "Up", "Label"], ["a-r-0", "1", "2", "t", "x"], ["a-r-0", "2", "2", "t", "x"]]
    e = UP.index(rows, [["Short ID"], ["R0007"], ["R0007"]])[0]
    assert e["short"] == "R0007" and e["complete"] and UP.index(rows)[0]["short"] == ""
    assert PTL.SHEET_HEADER[-1] == "Race ID" and PTL.sheet_rows({"snapshots": [], "hello": {"racers": [{"handle": "A"}]}}, "o", "s", "R0007")[0][-1] == "R0007"
    assert K.clean_claim(" ab12-CD34 ") == "ab12-CD34"
    assert K.clean_claim("https://racing.mdesigns.dk/login?code=XyZ123") == "XyZ123"
    assert K.clean_claim("https://racing.mdesigns.dk/c/Tok3nValue/") == "Tok3nValue"
    for bad in ("", "https://evil.example/x?code=abc12345", "a b", "ab"):
        try:
            K.clean_claim(bad)
            assert False, bad
        except ValueError:
            pass
    assert K.claim_login("")[0] is False


def test_player_identity():
    import pll_identity as I
    head = '<nav class="nav"><a href="/shop">Shop</a><a href="/teams/some-other-team">Teams</a></nav><div class="topbar-right"><span class="hud-handle hide-sm">@<!-- -->new.player_1</span>'
    assert I.parse_header(head) == {"handle": "new.player_1", "slug": "some-other-team"}
    assert I.parse_header('<nav class="nav"><a href="/teams">Teams</a></nav><span class="hud-handle">@<!-- -->solo</span>') == {"handle": "solo", "slug": ""}
    team = '<h1 class="pagetitle tm-name">Other Racing Club [ORC]</h1><ul><li class="tm-member"><a href="/racers/new.player_1">x</a> Engineer Driver level 12</li></ul>'
    r = I.read(head, team)
    assert (r["handle"], r["name"], r["team"], r["tag"], r["role"], r["league_team"]) == ("new.player_1", "new.player_1", "Other Racing Club", "ORC", "Engineer", "")
    assert I.read(head.replace("some-other-team", "smazash-mbw-racing"), team.replace("[ORC]", "[BMW]"))["league_team"] == "BMW"
    assert I.read('<span class="hud-handle">@<!-- -->solo</span>')["team"] == "" and I.read("<html></html>")["handle"] == ""
    assert I.tracked_page("Max", ["max", "H0n0r"]) == "Max (game)" and I.tracked_page("zed", ["max"]) == "zed" and I.tracked_page("a/b[c]", []) == "abc"


def test_short_names_and_registration():
    import pll_identity as I
    assert I.short_name("H0n0r4ble5w0rd") == "Honorabl" and I.short_name("Pr3cis1esleut3l") == "Precisie"
    assert I.short_name("x", ["X"]) == "X2" and I.short_name("1234") == "Iea"                  # never empty, never a duplicate
    assert I.short_name("abcdefghij", ["Abcdefgh"]) == "Abcdefghi"                           # more of the handle before a number
    rows = [{"Username": "sam", "Credential": "h$1", "Driver": "Honre", "Status": "Active"}]
    p = I.register_plan("new.player", "Newplaye", {"Honre"}, {"Honre": "honre56"}, rows)
    assert (p["add_driver"], p["add_handle"], p["add_claim"], p["credential"], p["driver"]) == (True, True, True, "h$1", "Newplaye")
    q = I.register_plan("@HONRE56", "x", {"Honre"}, {"Honre": "honre56"}, rows)                # already a roster driver: never added twice
    assert (q["add_driver"], q["add_handle"], q["driver"]) == (False, False, "Honre")
    assert I.register_plan("", "x", set(), {}, rows)["skip"] == "no handle"


def test_independent_access():
    teams = ["Edge", "BMW"]
    roster = {"Honre": {"team": "Edge"}, "Newplaye": {"team": "Independent"}}
    only = [{"Driver": "Newplaye", "Handle": "np", "Status": "Active", "Role": "", "Team": "Independent"}]
    a = AC.resolve_access(only, teams, roster)
    assert a["role"] == "Independent" and a["own"] == {"Newplaye": "np"} and a["role"] != "admin"
    both = [only[0], {"Driver": "Honre", "Handle": "h", "Status": "Active", "Role": "", "Team": "Edge"}]
    b = AC.resolve_access(both, teams, roster)
    assert b["role"] == "Edge" and set(b["own"]) == {"Newplaye", "Honre"} and b["teams"] == ["Edge"]
    assert AC.resolve_access([{**only[0], "Status": "Pending"}], teams, roster)["role"] is None


def test_catalog_fill():
    import pll_catalog as C
    rows = [(2, "Turbo", "Bronze", "4"), (3, "Turbo", "Gold", ""), (4, "Steady", "Bronze", ""), (5, "Save It", "Bronze", "")]
    cards = [{"Type": "Skill", "Name": "Turbocharger", "Rarity": "Gold", "Copies": "3", "Uses total": "12"},
             {"Type": "Skill", "Name": "Steady Hands", "Rarity": "Gold", "Copies": "2", "Uses total": "10"},
             {"Type": "Skill", "Name": "Mystery Card", "Rarity": "Gold", "Copies": "1", "Uses total": "5"}]
    held, unk = C.per_copy(cards, ["Turbo", "Steady", "Save It", "Cannon"], [])
    p = C.plan(rows, held, unk)
    assert [(r, v) for r, v, _ in p["fill"]] == [(3, 4), (4, 5)]                              # proven by held copies only
    assert p["unseen"] == ["Save It"] and p["unknown"] == [["Skill", "Mystery Card", "Gold"]]
    assert p["rule_holds"] is True
    bad = C.plan(rows + [(6, "Cannon", "Bronze", "2"), (7, "Cannon", "Gold", "3")], held, unk)
    assert bad["rule_holds"] is False and bad["fill"] == []                                   # counts that differ by rarity switch filling off


def _fake_race(times0, times1, weather=("dry",), length=1000.0, rate=30):
    """A recording of two cars with the given lap times (seconds), 1 snapshot per tick."""
    def pos(times, t):
        done, d = 0.0, 0.0
        for x in times:
            if t <= done + x:
                return d + length * (t - done) / x
            done += x; d += length
        return d
    total = max(sum(times0), sum(times1))
    snaps = []
    for k in range(int(total * rate) + 2):
        t = k / rate
        s = {"tick": k, "s": [pos(times0, t), pos(times1, t)], "v": [0, 0]}
        if k % 90 == 1:
            s["wx"] = {"out": {"now": weather[min(len(weather) - 1, k * len(weather) // max(1, int(total * rate)))]}}
        snaps.append(s)
    you = {"stats": {"engine": 13, "handling": 15, "aero": 10, "reliability": 10}, "driver": {"pace": 10, "focus": 10, "control": 10, "racecraft": 10, "intellect": 10, "nerve": 10},
           "crew": {"tyreGun": 10, "fuelRig": 10, "mechanics": 10, "calm": 10}, "tyres": 0, "fuelStart": 20}
    return {"v": 1, "recordedAt": "2026-12-07T20:00:00Z", "snapshots": snaps, "events": [], "finish": None,
            "hello": {"track": {"name": "Albert Park", "length": length}, "tickRate": rate, "laps": len(times0), "myIdx": 0, "youStats": you,
                      "racers": [{"handle": "Me"}, {"handle": "Other"}]}}


def test_testloop_clean_and_rows():
    import pll_testloop as T
    c = T.clean([12.0, 10.0, 10.1, 9.9, 24.0, 10.0, 10.2])           # lap 1 and the pit lap are dropped
    assert c["dropped"] == [1, 5] and c["n"] == 5 and abs(c["median"] - 10.0) < 0.11
    rec = _fake_race([12, 10, 10.1, 9.9, 24, 10, 10.2], [12.5, 10.6, 10.5, 10.7, 10.6, 10.6, 10.5], weather=("dry", "wet"))
    runs = T.run_rows(rec, "R0001")
    assert len(runs) == 1 and runs[0]["pitted"] == "yes" and runs[0]["weather"] == "dry" and runs[0]["changed"] == "yes"
    r = runs[0]
    assert abs(r["clean_median"] - 10.0) < 0.15 and abs(r["other"] - 10.6) < 0.15
    assert r["key"].startswith("13|15|10|10|10|10|10|10|10|10|Soft|20|") and len(r["setup"]) == 16
    cells = T.sheet_cells(r, 7, 2, "R2-1")
    assert len(cells) == 32 and cells[0] == 7 and cells[24] == 2 and cells[25] == "R2-1"       # A..AF; Round is column Y, Plan ID Z


def test_testloop_plan():
    import pll_testloop as T
    key = lambda comp, fuel: f"13|15|10|10|10|10|10|10|10|10|{comp}|{fuel}|10|10|10|10"
    run = lambda k, m, pid="", w="dry": {"key": k, "comp": "", "fuel": None, "median": m, "delta": None, "weather": w, "round": 1, "plan_id": pid, "race": ""}
    p0 = T.plan_round([], [])
    assert len(p0) == 6 and all(r[1] == "CAL" for r in p0) and p0[0][5] == "Pending"              # calibration comes first
    cal = [dict(run(key("Soft", 20), 85 + d, "CAL"), delta=d) for d in (0.1, -0.1, 0.2, -0.2, 0.0, 0.1)]
    assert T.noise_floor(cal) is not None
    runs = cal + [run(key("Soft", 20), 85.0), run(key("Hard", 20), 86.0), run(key("Hard", 20), 86.1), run(key("Hard", 20), 86.0), run(key("Soft", 20), 85.1, w="wet")]
    plan = T.plan_round(runs, [])
    kinds = [r[3] for r in plan]
    assert plan[0][2] == key("Soft", 20) and kinds.count("none (leader)") == 2 and any("Medium" in k for k in kinds)   # the leader (7 runs) is repeated twice, everything else goes to other setups
    assert not any("Hard" in k for k in kinds)                                                     # Hard has 3 runs and is clearly behind: not tested again
    wet = runs + [run(key("Hard", 20), 90.0, w="storm")]
    assert any(r[5] == "Waiting: weather storm" for r in T.plan_round(wet, [], force=True))      # a weather the leader never ran in is queued to wait for it
    assert T.plan_round(runs, plan) == [] and T.plan_round(runs, plan, force=True)                 # no new round while the last one is open
    i = T.match_plan(plan, key("Soft", 20), "dry")
    assert i is not None and plan[i][2] == key("Soft", 20)
    assert T.match_plan([["1", "CAL", "(your usual setup, the same in both cars)", "", "", "Pending"]], "anything") == 0
    assert T.runs_from_sheet([["Run #"] + ["x"] * 15 + ["a"], []]) == []


def test_testloop_plan_scope():
    """A round tests many setups, each more than once; steady weather decides the ranking; a lucky single run does not take over; waiting rows never hold a round up."""
    import pll_testloop as T
    base = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off"
    alt = "6|7|2|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off"
    mk = lambda k, d, w="dry", ch=False, pid="": {"key": k, "comp": "", "fuel": None, "median": 30 + d, "delta": d, "weather": w, "changed": ch, "round": 1, "plan_id": pid, "race": "", "disturbed": False}
    cal = [mk(base, d, pid="CAL") for d in (0.1, -0.1, 0.2, -0.2, 0.0, 0.1)]
    steady = [mk(base, d) for d in (-0.3, -0.2, -0.4, -0.1, -0.3, -0.2, -0.25, -0.35, -0.3, -0.3, -0.2, -0.3, -0.25, -0.3)]
    runs = cal + steady + [mk(alt, -2.5)] + [mk(base, 11.0, "rain"), mk(base, 12.0, "heavy"), mk(base, 9.0, "dry", True), mk(alt, -3.0, "fog")]
    sr = T.stable(runs)
    assert len(sr) == 22 and T.noise_floor(runs) > 3 and T.noise_floor(sr) < 1                       # wet and changing-weather runs are what made the noise floor 6 s
    assert T.leader(T.stats(sr, T.noise_floor(sr))) == base                                            # alt has one lucky run: it needs 3 before it can lead
    short = [mk(base, -0.3)] * 3 + [mk(base, 11.0, "rain")]
    assert len(T.stable(short)) == 4                                                                   # too few steady runs: every run counts
    plan = T.plan_round(runs, [], map_name="M")
    rows = [r for r in plan if not str(r[5]).startswith("Waiting")]
    assert len(rows) <= T.BUDGET and [r[2] for r in rows].count(base) == 0                             # 20 runs on the leader: past LEAD_CAP (16) it is not repeated at all, the budget goes to the others
    assert [r[2] for r in rows].count(alt) == 2 and any(r[4].startswith("Follow-up") and r[3] == "Engine 7 to 6, Aero 1 to 2" for r in rows)   # the promising setup (two runs) is run again, twice
    counts = {}
    for r in rows:
        counts[r[2]] = counts.get(r[2], 0) + 1
    assert all(c == 2 for k, c in counts.items() if k != base) and len(counts) >= 6                    # every other setup gets 2 runs, and there are many of them
    whys = " ".join(r[4] for r in rows)
    assert "Challenger:" in whys and "Experiment:" in whys                                             # one-input changes and bigger experiments
    assert len({r[2] for r in rows[:len(counts)]}) == len(counts)                                      # the first pass runs each setup once before any is repeated
    kinds = {T._kind(r[3]) for r in rows if r[3] != "none (leader)" and r[4].startswith("Challenger")}
    assert len(kinds) >= 3                                                                            # car, tactics, tyres, pit crew, driver: not one kind only
    ex = T.explore(base)
    assert any(w == "Aero 1 to 3, Handling 7 to 5" or w == "Handling 7 to 5, Aero 1 to 3" for _, w in ex) and any(w.startswith("Tire 6 to 4") for _, w in ex)
    assert any(w.startswith("Strategy Balanced to") and "Pace mode Balanced to" in w for _, w in ex)
    nb = [w for _, w in T.neighbours(base)]
    assert any(w.startswith("Tire 6 to 7, Fuel 4 to 3") for w in nb), nb                              # pit crew points are tested too
    assert T.describe(base, alt) == "Engine 7 to 6, Aero 1 to 2"
    # a weather the leader never ran in is queued once; that waiting row (or a stale one) never blocks the next round
    waiting = [r for r in plan if str(r[5]).startswith("Waiting")]
    assert [r[5] for r in waiting] == ["Waiting: weather fog"] and waiting[0][2] == base
    open_rows = [["2", "R2-1", base, "none (leader)", "x", "Waiting: weather fog", "M"]]
    again = T.plan_round(runs, open_rows, map_name="M")
    assert again and not any(str(r[5]).startswith("Waiting") for r in again)
    assert T.plan_round(runs, open_rows + [["2", "R2-2", base, "none", "x", "Pending", "M"]], map_name="M") == []   # an unfinished test still holds the round
    assert T.plan_round(runs, open_rows + [["2", "R2-2", base, "none", "x", "Running since 2026-01-01 00:00 UTC by A", "M"]], map_name="M") == []


def test_testloop_maps_and_intel():
    import pll_testloop as T
    assert T.map_tab_name("Albert Park [GP]") == "Albert Park GP" and T.map_tab_name("Plan") == "Plan (map)" and T.map_tab_name("") == "Unknown map"
    assert T.map_tab_name("It's a map") == "Its a map" and T.is_map_tab("Albert park") and not T.is_map_tab("Albert park Findings") and not T.is_map_tab("Template") and not T.is_map_tab("Map intel")
    rec = _fake_race([12, 10, 10.1, 9.9, 10], [12.5, 10.6, 10.5, 10.7, 10.6], weather=("dry", "wet"))
    rec["hello"]["track"].update({"id": "albert-park", "corners": 14})
    i = T.map_intel(rec)
    assert i["map"] == "Albert Park" and i["id"] == "albert-park" and i["length"] == 1000.0 and i["laps"] == 5 and i["fastest"] is not None and abs(i["fastest"] - 9.9) < 0.05 and i["by"] == "Me"
    assert i["weather"] == ["dry", "wet"] and '"corners":14' in i["data"]
    row = T.merge_intel(None, i, "R0001")
    assert row[0] == "Albert Park" and row[4] == 1 and row[5] == "R0001" and row[8] == "dry, wet"
    again = T.merge_intel(row, dict(i, fastest=10.5, by="Other", weather=["dry", "fog"]), "R0002")
    assert again[4] == 2 and again[5] == "R0002" and again[6] == row[6] and again[7] == "Me" and again[8] == "dry, wet, fog"       # a slower race keeps the old record
    # plan rows belong to a map: a row for another map is never matched, and a new round is planned per map
    plan = [["1", "R1-1", "13|15|10|10|10|10|10|10|10|10|Soft|20|10|10|10|10", "none", "x", "Pending", "Albert Park"]]
    assert T.match_plan(plan, plan[0][2], "dry", "Albert Park") == 0 and T.match_plan(plan, plan[0][2], "dry", "Monza") is None
    assert T.plan_round([], plan, map_name="Monza")[0][6] == "Monza"                           # Monza has no open round, so it gets its own
    assert T.plan_round([], plan, map_name="Albert Park") == []


def test_testloop_tactics_nitro():
    import pll_testloop as T
    rec = _fake_race([12, 10, 10, 10, 10, 10], [12.5, 10.6, 10.6, 10.6, 10.6, 10.6])
    rec["hello"]["racers"][0].update({"strategy": "Attack", "paceMode": "push", "defend": True, "carType": "GT Coupe", "wxMode": "dry"})
    for s in rec["snapshots"]:                       # nitro falls between 14 s and 15 s and between 33 s and 34 s for car 0; car 1 never uses it
        t = s["tick"] / 30
        if s["tick"] % 6 == 1:
            n0 = 1.0 - (t - 14) if 14 <= t < 15 else 0.0 if 15 <= t < 33 else 1.0 - (t - 33) if 33 <= t < 34 else 1.0 if t < 14 else 0.0
            s["nitro"] = [round(n0, 3), 1.0]
    tac = T.tactics_of(rec, 0)
    assert tac == {"car": "GT Coupe", "strategy": "Attack", "mode": "Push", "defend": "On"}        # the weather 'mode' field is not mistaken for a pace mode
    assert T.tactics_of(rec, 1) == {"car": "", "strategy": "", "mode": "", "defend": ""}
    n, where = T.nitro_uses(rec, 0)
    assert n == 2 and where.startswith("L2 ") and "; L4 " in where and T.nitro_uses(rec, 1) == (0, "")
    r = T.run_rows(rec, "R9")[0]
    assert r["key"].split("|")[16:] == ["GT Coupe", "Attack", "Push", "On"] and r["nitro_n"] == 2
    assert len(T.tail_cells(r)) == 35 and T.tail_cells(r)[0] == "R9" and len(T.TAIL_HEADER) == 35
    # a run whose tactics could not be read still answers a plan row; one whose tactics differ does not
    plan_key = r["key"]
    blank = "|".join(plan_key.split("|")[:16] + ["", "", "", ""])
    assert T.keys_match(plan_key, blank) and not T.keys_match(plan_key, plan_key.replace("|Attack|", "|Safe|"))
    nb = [w for _, w in T.neighbours(plan_key)]
    assert "Strategy Attack to Safe" in nb and "Pace mode Push to Conserve" in nb and "Defend On to Off" in nb and any(x.startswith("Tire Compound") for x in nb)


def test_weather_per_lap():
    import pll_testloop as T
    rec = _fake_race([12, 10, 10.1, 9.9, 10, 10], [12.5, 10.6, 10.5, 10.7, 10.6, 10.5], weather=("dry", "dry", "dry", "rain", "rain", "rain"))
    L = PTL.laps(rec)
    w, changed, per = T.weather_of(rec, 0, L["length"], L["laps"], [1])
    assert changed and len(per) == 6 and per[0] == "dry" and per[-1] == "rain" and w in ("dry", "rain")
    none = _fake_race([12, 10, 10], [12.5, 10.6, 10.5], weather=("dry",))
    for sn in none["snapshots"]:
        sn.pop("wx", None)
    assert T.weather_of(none, 0, 1000.0, 3)[0] == "unknown"
    late = _fake_race([12, 10, 10, 10], [12.5, 10.6, 10.5, 10.4], weather=("Wet ",))
    for sn in late["snapshots"][:60]:
        sn.pop("wx", None)
    assert T.weather_of(late, 0, 1000.0, 4)[0] == "wet"                # a late first reading is trimmed and lower-cased, earlier laps are not guessed


def test_fuel_use():
    import pll_testloop as T
    snaps = [{"tick": k, "s": [k * 100.0], "fuel": [20.0 - k * 1.0 + (6.0 if k >= 7 else 0)]} for k in range(10)]
    rec = {"snapshots": snaps}
    f = T.fuel_use(rec, 0, 400.0, 2, 20)
    assert f["start"] == 20 and f["used"] == 8.0 and f["added"] == 5.0 and f["per_lap"] == 4.0 and f["by_lap"].startswith("L1 ")
    assert T.fuel_use({"snapshots": []}, 0)["used"] is None
    assert len(T.tail_cells({"race_id": "R", "car": "", "strategy": "", "mode": "", "defend": "", "nitro_n": 0, "nitro_where": "", "fuel": f})) == len(T.TAIL_HEADER) == 35


def test_run_sig_same_race_twice():
    import json, pll_testloop as T
    a = json.dumps({"driver": "Nothing", "times": [30.782, 29.78, 29.669, 29.969], "race": "R0012"})
    b = json.dumps({"driver": "nothing", "times": [30.7820001, 29.78, 29.669, 29.969], "race": "R0013"})
    c = json.dumps({"driver": "nothing", "times": [30.0, 29.78, 29.669, 29.969]})
    assert T.run_sig(a) == T.run_sig(b) and T.run_sig(a) != T.run_sig(c) and T.run_sig("not json") is None


def test_request_governor_waits_instead_of_failing():
    import pll_ratelimit as RL
    t = {"now": 0.0, "slept": 0.0}
    def sleep(x):
        t["now"] += x; t["slept"] += x
    g = RL.Governor(limit=3, window=60.0, clock=lambda: t["now"], sleep=sleep)
    for _ in range(3):
        assert g.acquire() == 0
    assert g.acquire() > 0 and 59 < t["slept"] < 61     # the 4th call waits for the oldest slot to expire
    class Fake:
        def request(self, *a): return "ok"
    f = Fake()
    assert RL.wrap(f, "request", g) and not RL.wrap(f, "request", g) and f.request() == "ok"


def test_governor_backs_off_on_429():
    import pll_ratelimit as RL
    t = {"now": 0.0}
    g = RL.Governor(limit=5, window=60.0, clock=lambda: t["now"], sleep=lambda x: t.__setitem__("now", t["now"] + x))
    class Fake:
        calls = 0
        def request(self, *a):
            Fake.calls += 1
            if Fake.calls == 1:
                raise RuntimeError("APIError: [429]: Quota exceeded for quota metric 'Read requests'")
            return "ok"
    f = Fake()
    RL.wrap(f, "request", g)
    assert f.request() == "ok" and Fake.calls == 2 and t["now"] >= 59       # waited out the minute, then retried
    class Bad:
        def request(self, *a): raise RuntimeError("404 not found")
    b = Bad(); RL.wrap(b, "request", g)
    try:
        b.request(); assert False
    except RuntimeError:
        pass


def test_keys_match_ignores_missing_tactics_and_case():
    import pll_testloop as T
    assert T.keys_match("9|5|1|1|10|1|1|1|1|10|Hard||6|4|1|1", "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||")
    assert not T.keys_match("9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1", "9|4|1|1|10|1|1|1|1|10|hard||6|4|1|1||||")


def test_stash_profiles():
    import pll_stash as S
    assert S.profile(10) == "thin" and S.profile(30) == "standard" and S.profile(70) == "deep" and S.profile(30, 200) == "deep"
    assert S.profile(70, 0, "thin") == "thin" and S.profile(5, 0, "bogus") == "thin"
    # Bronze and Silver are always sold, whatever the card scores and in every stash size
    for p in S.PROFILES:
        assert S.advise(100, "Bronze", p, 2)[0] == "Sell" and S.advise(95, "Silver", p, 2)[0] == "Sell" and S.advise(None, "Bronze", p, 2)[0] == "Sell"
    # Gold goes by score; Platinum and Diamond are sold only when clearly weak
    assert S.advise(60, "Gold", "standard", 2)[0] == "Sell" and S.advise(70, "Gold", "standard", 2)[0] == "Keep"
    assert S.advise(40, "Platinum", "standard", 2)[0] == "Keep" and S.advise(20, "Platinum", "standard", 2)[0] == "Sell"
    assert S.advise(30, "Diamond", "standard", 2)[0] == "Keep" and S.advise(20, "Diamond", "standard", 2)[0] == "Sell"
    # a small stash sells less, a large one sells more
    assert S.advise(60, "Gold", "thin", 2)[0] == "Keep" and S.advise(50, "Gold", "thin", 2)[0] == "Sell"
    assert S.advise(70, "Gold", "deep", 2)[0] == "Sell" and S.advise(40, "Platinum", "deep", 3)[0] == "Sell"
    # a large stash also trims spare copies of keepers
    v = S.advise(90, "Diamond", "deep", 5)
    assert v[0] == "Surplus" and v[1] == 2
    assert S.advise(90, "Diamond", "deep", 3)[0] == "Keep"
    # never sell what is in the loadout, in any profile
    assert all(S.advise(1, "Bronze", p, 4, using=True)[0] == "Keep" for p in S.PROFILES)
    # no score and not a Bronze or Silver: nothing to go on
    assert S.advise(None, "Gold", "deep", 4)[0] == "" and S.advise(None, "Diamond", "standard", 1)[0] == ""
    assert S.perf_score(90, "Bronze") > S.perf_score(60, "Diamond")


def test_changes_diff():
    import pll_changes as C
    old = C.snapshot([{"Name": "Boost", "Rarity": "Gold", "Top Speed": "5", "Risk": ""}, {"Name": "Grip", "Rarity": "Silver", "Top Speed": "1"}])
    new = C.snapshot([{"Name": "Boost", "Rarity": "Gold", "Top Speed": "6", "Risk": ""}, {"Name": "Nitro", "Rarity": "Bronze", "Top Speed": "2"}, {"Name": "", "Rarity": "x"}])
    d = C.diff(old, new)
    assert ("Boost|Gold", "Changed", "Top Speed: 5 to 6") in d and ("Grip|Silver", "Removed", "") in d and ("Nitro|Bronze", "Added", "") in d and len(d) == 3
    assert C.diff(None, new) == [] and C.diff(old, old) == [] and C.loads(C.dumps(new)) == new and C.loads("not json") is None


def test_extras_of():
    import pll_testloop as T
    snaps = [{"tick": k, "s": [k * 100.0], "wear": [k * 10.0], "hp": [100 - k], "dmg": [k], "press": [30 + k], "v": [100 + k]} for k in range(1, 5)]
    rec = {"hello": {"racers": [{"model": "formula"}], "kind": "match", "visibility": "private", "carSource": "setup", "pit": {"wearX": 1.5, "tank": 6}},
           "snapshots": snaps, "events": [{"type": "mistake", "racerIdx": 0}, {"type": "contact", "racerIdx": 1, "racerIdx2": 0}, {"type": "slingshot", "racerIdx": 0, "dur": 1.5}],
           "finish": {"results": [{"racerIdx": 0, "finishPos": 1, "gapToWinner": 0, "dnf": False}]}}
    x = dict(zip(T.EXTRA_HEADER, T.extras_of(rec, 0, {"nitro": 3}, 200.0, 2)))
    assert x["Car model"] == "formula" and x["Nitro charges"] == 3 and x["Start fuel setting"] == "auto" and x["Tyre wear end %"] == 40
    assert x["Tyre wear by lap %"] == "L1 20; L2 40" and x["Min health"] == 96 and x["Max damage"] == 4 and x["Mistakes"] == 1 and x["Contacts"] == 1
    assert x["Slipstreams"] == 1 and x["Slipstream seconds"] == 1.5 and x["Finish pos"] == 1 and x["DNF"] == "no" and x["Room (kind/visibility/car source)"] == "match/private/setup"
    assert len(T.extras_of({}, 0, None)) == len(T.EXTRA_HEADER)


def test_insights():
    import pll_insights as I
    head = ["Run #", "Laps", "Weather", "Clean median", "Other car avg lap", "Setup key", "Round", "Plan ID", "Race ID", "Top speed", "Tyre wear end %", "Contacts", "Max damage", "DNF", "Finish pos", "Fuel at end", "Fuel added (pit)"]
    ka, kb = "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"
    rows = [head]
    for i in range(10):   # A is faster and has higher top speed; one A run had contact
        rows.append([i + 1, 4, "dry", 30.8, 31.0, ka, 1, "", f"R{i}", 130 + i, 80, 1 if i == 0 else 0, 0, "no", 1, 1.0, 0])
    for i in range(10):
        rows.append([i + 11, 4, "dry", 31.2 + i * 0.01, 31.0, kb, 1, "", f"R{i + 20}", 120 - i, 97, 0, 0, "yes" if i == 3 else "no", 2, 0.1, 0])
    runs = I.read(rows)
    assert len(runs) == 20 and runs[0]["disturbed"] and runs[3 + 10]["disturbed"] and not runs[1]["disturbed"]
    ps = I.per_setup(runs)
    assert ps[0]["Setup"] == ka and ps[0]["Runs"] == 10 and ps[0]["Clean runs"] == 9 and ps[0]["Win rate"] == 1.0 and ps[1]["DNF rate"] == 0.1
    assert any(d["Field"] == "Top speed" and d["Correlation with lap time"] < -0.5 for d in I.pace_drivers(runs))
    rk = {r["Setup"]: r["Flags"] for r in I.risks(runs)}
    assert "tyres at 95 %+" in rk[kb] and "DNF" in rk[kb] and "fuel nearly out" in rk[kb]
    assert I.weather_leaders(runs)[0]["Best setup"] == ka
    assert {c["Field"]: c["All runs %"] for c in I.coverage(runs)}["Top speed"] == 100 and I.coverage(runs)[0]["All runs %"] == 0


def test_backfill_plan():
    import pll_backfill as BF
    import pll_testloop as T
    head = ["Run #", "Race ID", "Fastest Lap"] + [""] * 44 + ["Car model"]
    rows = [head, ["1", "R1", "30.100"], ["2", "R1", "31.000"], ["3", "R2", "30.100"], ["4", "R1", "30.100"] + [""] * 44 + ["formula"]]
    run = {"race_id": "R1", "car": "", "strategy": "", "mode": "", "defend": "", "nitro_n": 0, "nitro_where": "", "fuel": {}, "fastest": 30.1, "extra": ["formula"] + [1] * 21}
    plan = BF.plan(rows, {"R1": [run]})
    assert [n for n, _ in plan] == [2] and len(plan[0][1]) == len(T.EXTRA_HEADER) and plan[0][1][0] == "formula"   # row 3: other lap time, row 4: other race, row 5: already filled


def test_input_tactics():
    import pll_testloop as T
    rec = {"hello": {"myIdx": 0, "racers": [{"model": "formula"}, {}]}, "snapshots": [], "events": [],
           "inputs": [{"at": 1000, "msg": {"type": "input", "aggression": "attack"}}, {"at": 1010, "msg": {"type": "input", "pace": "neutral"}},
                      {"at": 1020, "msg": {"type": "input", "defend": True}}, {"at": 9000, "msg": {"type": "input", "pace": "push"}}]}
    t = T.tactics_of(rec, 0)
    assert (t["car"], t["strategy"], t["mode"], t["defend"]) == ("formula", "Attack", "Balanced", "On"), t
    assert T.tactics_of(rec, 1)["strategy"] == ""   # only the recorder's own car
    assert T.input_log(rec)[3] == [8000, {"type": "input", "pace": "push"}]
    stale = {"hello": {"myIdx": 0, "racers": [{}]}, "snapshots": [], "events": [],
             "inputs": [{"at": 1, "by": "page", "msg": {"type": "input", "aggression": "safe", "pace": "push", "defend": False}}, {"at": 2, "by": "runner", "msg": {"type": "input", "aggression": "balanced"}},
                        {"at": 3, "by": "runner", "msg": {"type": "input", "pace": "neutral"}}, {"at": 90, "by": "runner", "msg": {"type": "input", "pace": "push"}}]}
    s = T.input_tactics(stale)   # the page's leftover Safe/Push is not the setup: the runner's first value of each kind is, and a kind it never set keeps the page's
    assert (s["strategy"], s["mode"], s["defend"]) == ("Balanced", "Balanced", "Off"), s


def test_changes_pack_unpack():
    import pll_changes as C
    big = {"Skills": "x" * 130000, "Sponsors": "{}"}
    rows = C.pack(big, "now")
    assert max(len(r[1]) for r in rows) <= C.CELL and len(rows) == 5
    assert C.unpack(rows) == big
    assert C.unpack([["Skills", '{"a":1}', "t"]]) == {"Skills": '{"a":1}'}   # the older one-row layout still reads


def test_helper_dev_and_combo_priority():
    import pll_logic as L, pll_advice as AD
    parts = ["Engine", "Handling", "Aerodynamics", "Reliability", "Compressor", "Anti-Roll", "Diffuser"]
    costs = {"level": {l: {"Main/Pit": 1000.0 * l, "Sub": 500.0 * l, **{f"Dev {k}": 5000.0 + 400 * (10 * (k - 1) + l) for k in range(1, 7)}} for l in range(1, 21)},
             "dev_points": {l: float(l - 10) for l in range(11, 21)}, "combos": [], "totals": {}}
    combos = [{"name": "Rotation", "boosts": "", "requires": "Anti-Roll + Handling"}, {"name": "Big Turbo", "boosts": "", "requires": "Compressor + Engine"},
              {"name": "Sealed", "boosts": "", "requires": "Diffuser + Aerodynamics"}]
    assign = {"Rotation": "H", "Big Turbo": "E", "Sealed": "A"}
    cur = {p: 1 for p in parts}
    steps, *_ = L.upgrade_path(costs, cur, {p: 5 for p in parts}, combos, assign=assign)
    first = [s["Part"] for s in steps[:2]]
    assert set(first) == {"Handling", "Anti-Roll"}, first   # Handling combo first
    assert {s["Part"] for s in steps[2:4]} == {"Engine", "Compressor"}   # then Engine
    assert {s["Part"] for s in steps[4:6]} == {"Aerodynamics", "Diffuser"}   # then Aero
    full = {p: 10 for p in parts}
    res = L.auto_car_plan(costs, full, combos, 10 ** 9, {}, assign)
    over = {p: v for p, v in res["targets"].items() if v > 10}
    assert over and set(over) <= {"Engine", "Handling"}, over   # dev upgrades only on Engine and Handling


def _plan_costs():
    return {"level": {l: {"Main/Pit": 1000.0 * l, "Sub": 500.0 * l, **{f"Dev {k}": 5000.0 + 400 * (10 * (k - 1) + l) for k in range(1, 7)}} for l in range(1, 21)},
            "dev_points": {l: float(l - 10) for l in range(11, 21)}, "combos": [], "totals": {}}


def test_priority_plan_order():
    """One list: mains to 10 (Handling, Engine, Aero, Reliability), then Handling, Engine, Aero combo parts, then dev points on Handling and Engine only (taking turns), then Pit only for Group A."""
    import pll_advice as AD
    parts = ["Engine", "Handling", "Aerodynamics", "Reliability", "Compressor", "Anti-Roll", "Diffuser", "Tyre", "Mechanic"]
    combos = [{"name": "Rotation", "boosts": "", "requires": "Anti-Roll + Handling"}, {"name": "Big Turbo", "boosts": "", "requires": "Compressor + Engine"},
              {"name": "Sealed", "boosts": "", "requires": "Diffuser + Aerodynamics"}]
    assign = {"Rotation": "H", "Big Turbo": "E", "Sealed": "A"}
    cur = {p: 1 for p in parts}
    steps, stages = AD.priority_plan(_plan_costs(), cur, combos, assign, group_a=True)
    order = []
    for x in steps:
        if not order or order[-1] != x["Stage"]:
            order.append(x["Stage"])
    assert order == ["Mains to 10", "Handling combos", "Engine combos", "Aero combos", "Dev points", "Pit upgrades"], order
    mains = [x["_p"] for x in steps if x["Stage"] == "Mains to 10"]
    assert [p for i, p in enumerate(mains) if i == 0 or mains[i - 1] != p] == ["Handling", "Engine", "Aerodynamics", "Reliability"]
    assert len(mains) == 36   # every Main from 1 to 10, one level at a time
    first = {}
    for x in steps:
        first.setdefault(x["Stage"], x)   # the first step of each stage
    assert first["Handling combos"]["_p"] == "Anti-Roll" and first["Handling combos"]["Upgrade"] == "Anti-Roll 1→2"
    dev = [x for x in steps if x["Stage"] == "Dev points"]
    assert {x["_p"] for x in dev} == {"Handling", "Engine"} and dev[0]["_p"] == "Handling"
    assert [x["_p"] for x in dev[:6]] == ["Handling", "Engine", "Handling", "Engine", "Handling", "Engine"]   # the two take turns, Handling a level ahead
    end = AD.targets_after(cur, steps)
    assert end["Handling"] == 17 and end["Engine"] == 17   # 56 of the 60 dev points, shared evenly; the next level of either would pass the cap
    assert sum(x["Dev points"] for x in steps) <= 60
    assert all(x["Running total"] > y["Running total"] for x, y in zip(steps[1:], steps[:-1]))   # the running total only grows
    unlock = next(x for x in steps if x["Stage"] == "Handling combos" and "Rotation unlocks" in x["Why"])
    assert unlock["Upgrade"] == "Anti-Roll 4→5" and "unlocks at 50%" in unlock["Why"]   # Handling is already 10, so the fifth Anti-Roll level is the one that switches the combo on
    assert [r["State"] for r in stages] == ["Next", "Waiting", "Waiting", "Waiting", "Waiting", "Waiting"]


def test_priority_plan_pit_and_cheapest():
    import pll_advice as AD
    parts = ["Engine", "Handling", "Aerodynamics", "Reliability", "Compressor", "Launch Map", "Tyre", "Fuel"]
    combos = [{"name": "Big Turbo", "boosts": "", "requires": "Compressor + Launch + Engine"}]
    cur = {**{p: 10 for p in ("Engine", "Handling", "Aerodynamics", "Reliability")}, "Compressor": 3, "Launch Map": 1, "Tyre": 4, "Fuel": 2}
    steps, stages = AD.priority_plan(_plan_costs(), cur, combos, {"Big Turbo": "E"}, group_a=False)
    assert steps[0]["Stage"] == "Engine combos" and steps[0]["Upgrade"] == "Launch Map 1→2", steps[0]   # the cheapest single level among the combo's parts
    coins = [x["Coins"] for x in steps if x["Stage"] == "Engine combos"]
    assert coins == sorted(coins)   # cheapest first all the way (the price of a level only rises with the level)
    assert not any(x["Stage"] == "Pit upgrades" for x in steps)
    assert {r["Stage"]: r["State"] for r in stages}["Pit upgrades"] == "Ignore"
    steps2, stages2 = AD.priority_plan(_plan_costs(), cur, combos, {"Big Turbo": "E"}, group_a=True)
    pit = [x["Upgrade"] for x in steps2 if x["Stage"] == "Pit upgrades"]
    assert pit[0] == "Fuel 2→3" and len(pit) == 14   # Tyre 4→10 (6 levels) and Fuel 2→10 (8 levels), the cheapest next level first
    assert {r["Stage"]: r["State"] for r in stages2}["Pit upgrades"] == "Waiting"


def test_changes_ignore_fills():
    import pll_changes as C
    old = {"A|Gold": {"Braking": "", "Top Speed": "3%"}}
    new = {"A|Gold": {"Braking": "5%", "Top Speed": "3%"}}
    assert C.diff(old, new) == []   # a blank cell filled in is not a game change
    assert C.diff(old, {"A|Gold": {"Braking": "", "Top Speed": "4%"}})[0][1] == "Changed"


def test_pb_advice():
    import pll_spend as SP
    a = SP.pb_advice(250)
    assert a["chests"] == 2 and a["left"] == 50 and "2 Legendary chests for 200 PB" in a["headline"]
    b = SP.pb_advice(60)
    assert b["chests"] == 0 and b["need"] == 40 and "40 PB" in b["headline"] and "Do not spend" in b["detail"]
    assert SP.pb_advice(100)["headline"].startswith("buy 1 Legendary chest")
    assert SP.pb_rows({"a": 130, "a#2": 20})[1]["Recommendation"].startswith("Save")


def test_plan_renames_and_cells():
    import pll_scan as S
    ro = {"Honre": {"team": "Edge", "handle": "honre56"}, "H0n0r": {"team": "Edge", "handle": "H0n0r4ble"},
          "TTT": {"team": "Edge", "handle": "Jon1234564321"}, "Nathan": {"team": "Snow", "handle": "nathan_potassium"},
          "Exo": {"team": "Snow", "handle": "exo.celestial"}}
    f = {"Edge": [{"handle": "honre"}, {"handle": "jon1234564321"}], "Snow": [{"handle": "apex_entropy"}, {"handle": "exo.celestial"}]}
    r = {x["driver"]: x for x in S.plan_renames(ro, f)}
    assert r["Honre"]["status"] == "Rename" and r["Honre"]["new"] == "honre"
    assert r["H0n0r"]["status"] == "Unresolved"
    assert r["Nathan"]["status"] == "Suggest" and "TTT" not in r
    assert S.rename_cells([["x"], ["@Honre56"], ["honre"], ["HONRE56"]], 0, "honre56", "honre", first_row=2) == [(3, "honre"), (5, "honre")]


def test_with_redirects():
    import pll_scan as S
    rows = [dict(team="Snow", driver="N", old="a", new="", status="Unresolved", why=""), dict(team="Snow", driver="M", old="b", new="", status="Unresolved", why="")]
    out = S.with_redirects(rows, redirect=lambda h: "z" if h == "a" else "")
    assert out[0]["status"] == "Rename" and out[0]["new"] == "z" and out[1]["status"] == "Unresolved"


def test_every_patch_note_shows_its_lines():
    import patch_notes as L, patch_notes_beta as B
    for pt in B.BETA_PATCHES + L.PATCHES:
        shown = sum(len(L.section_items(pt, k)) for k, _ in L.SECTIONS)
        listed = sum(len(v) for k, v in pt.items() if isinstance(v, list))
        assert shown == listed and shown > 0, pt["v"]   # a list under an unknown name would never reach the page


def test_pb_advice_survives_odd_values():
    import pll_spend as SP
    for v in [None, "", "abc", " ", "1,250", "52", 52.9, -3, [1], {"a": 1}, 10 ** 30, float("inf"), float("nan")]:
        a = SP.pb_advice(v, "A")
        assert isinstance(a["chests"], int) and a["left"] >= 0
    assert SP.pb_advice("1,250")["chests"] == 12 and SP.pb_advice("52.9")["need"] == 48
    rows = SP.pb_rows({"x#2": "120", "x": None, "x#bad": "abc"})
    assert [r["Account"] for r in rows] == ["1", "1", "2"] and rows[-1]["Legendary chests"] == 1


def test_new_map_race_end_to_end_through_the_core():
    """A race on a map the workbook has never seen (accented name) becomes a safe tab name, an intel row and run rows; helper tabs are never taken for maps."""
    import json, os
    import pll_testloop as T
    rec = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "new_map_race.json"), encoding="utf-8"))
    intel, runs = T.map_intel(rec), T.run_rows(rec, "R0068")
    name = "Autódromo Hermanos Rodríguez"
    assert intel["map"] == name and intel["id"] == "aut-dromo" and intel["fastest"] and len(runs) == 1 and runs[0]["track"] == name
    assert T.map_tab_name(name) == name and T.is_map_tab(name) and not T.is_map_tab(name + " Findings")
    row = T.merge_intel(None, intel, "R0068")
    assert row[0] == name and row[4] == 1 and row[5] == "R0068"
    row2 = T.merge_intel(row, intel, "R0069")
    assert row2[4] == 2 and row2[5] == "R0069"
    cells = T.sheet_cells(runs[0], 1, "", "")
    assert cells[0] == 1 and len(T.tail_cells(runs[0])) > 5 and T.run_sig(runs[0]["raw"])
    for tab in ["Run sigs", "Changes", "Template", "Findings template", "Plan", "Map intel", "PLL Race Uploads", "How it works"]:
        assert not T.is_map_tab(tab), tab
    assert T.map_tab_name("Changes") == "Changes (map)" and T.map_tab_name("Run sigs") == "Run sigs (map)"


def test_game_sync_fills_ladder():
    """A game sync hands the player's real ladder rounds and the league tier to the same updater the profile scan uses: each round's finish lands on its day's Ladder column, and the tier on League."""
    import datetime as dt
    import pll_garage as G, pll_scan as SC
    g = {"races": [], "ladder": {"name": "Champions", "tier": 9, "href": "/leagues/champions"}}
    rounds = [{"round": 1, "date": dt.date(2026, 12, 3), "race": 4}, {"round": 2, "date": dt.date(2026, 12, 4), "race": None}, {"round": 3, "date": dt.date(2026, 12, 5), "race": 7}]
    prof = G.to_profile(g, rounds)
    assert [r["finish"] for r in prof["races"]] == [4, 7]   # the DNF round has no finish to write
    grid = [["Driver", "Team", "League(T1-9)", "Skill", "AVG Placement", "12-3", "12-4", "12-5"], ["Pig", "BMW", "6", "", "", "", "", ""]]
    w, notes = SC.plan_updates("Pig", prof, {"Ladder": grid, "Daily": [], "Vej": []}, today=dt.date(2026, 12, 9))
    got = {(x["tab"], x["row"], x["col"]): x["value"] for x in w}
    assert got[("Ladder", 2, 6)] == 4 and got[("Ladder", 2, 8)] == 7 and got[("Ladder", 2, 3)] == 9
    assert ("Ladder", 2, 7) not in got
    # a rerun writes nothing once the sheet matches
    grid[1][5], grid[1][7], grid[1][2] = "4", "7", "9"
    assert SC.plan_updates("Pig", prof, {"Ladder": grid, "Daily": [], "Vej": []}, today=dt.date(2026, 12, 9))[0] == []


def test_styled_tables():
    """Standings tables: medal chips for the top three, a team colour pill, bars where lower is better, dashes for blanks, everything escaped, and one line so markdown cannot read it as code."""
    import pandas as pd
    import pll_tables as PT
    df = pd.DataFrame({"#": ["🥇", "🥈", "3", "4"], "Driver": ["H0n0r ⭐", "<b>x</b>", "Pig", "Ime"], "Team": ["Edge", "BMW", "Independent", ""],
                       "Composite": [1.5, 2.25, None, 9.0], "Daily AVG": [3.0, 4.2, 5.5, float("nan")], "Pair rank": [1, 2, None, 3], "Notes": ["a & b", None, "", 3]})
    h = PT.table_html(df)
    assert "\n" not in h and h.startswith('<div class="ptw">')
    assert h.count('class="rk g"') == 2 and h.count('class="rk s"') == 2 and h.count('class="rk b"') == 2 and h.count('class="rk"') == 1   # '#' and 'Pair rank' chips: gold, silver, bronze; only the 4 is plain (the blank pair rank is a dash)
    assert "&lt;b&gt;x&lt;/b&gt;" in h and "<b>x</b>" not in h and "a &amp; b" in h
    assert '--c:#0aac23">Edge' in h and "Independent" in h
    assert '<span class="you"' in h and 'class="mine"' in h   # your driver: a star and a tinted row
    assert 'width:100%"' in h   # the lowest composite gets the full bar
    assert h.count("–") >= 4    # blanks are dashes, never 'None' or 'nan'
    assert "None" not in h and "nan" not in h and "NaN" not in h
    assert PT.rank_of("🥉") == 3 and PT.rank_of("12") == 12 and PT.rank_of("") is None


def test_pit_parts_grow_in_proportion_and_after_the_dev_points():
    """The tested ranked builds spend pit points mostly on Tyre, then Fuel, almost none on Mechanic and Composure; the planner follows that and keeps pit behind the dev points."""
    import pll_advice as AD
    parts = ["Engine", "Handling", "Aerodynamics", "Reliability", "Tyre", "Fuel", "Mechanic", "Composure"]
    cur = {**{p: 10 for p in parts[:4]}, "Tyre": 1, "Fuel": 1, "Mechanic": 1, "Composure": 1}
    steps, _ = AD.priority_plan(_plan_costs(), cur, [], {}, group_a=True)
    stages = [x["Stage"] for x in steps]
    assert stages.index("Pit upgrades") > max(i for i, s in enumerate(stages) if s == "Dev points")   # dev points first
    pit = [x["_p"] for x in steps if x["Stage"] == "Pit upgrades"]
    assert pit[:2] == ["Tyre", "Fuel"]                                                                   # Tyre, then Fuel lead
    levels = {"Tyre": 1, "Fuel": 1, "Mechanic": 1, "Composure": 1}
    for p in pit[:12]:                                                                                   # halfway through, Tyre is ahead of Fuel and Fuel of the other two
        levels[p] += 1
    assert levels["Tyre"] > levels["Fuel"] >= levels["Mechanic"] >= levels["Composure"]
    assert pit.count("Tyre") == pit.count("Fuel") == pit.count("Mechanic") == pit.count("Composure") == 9   # every part still gets to 10
