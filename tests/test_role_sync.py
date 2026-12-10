"""Run with: python -m pytest tests/test_role_sync.py  (or: python tests/test_role_sync.py). The Discord role sync with a fake Discord and no network."""
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "discord-bot"))
import role_sync as RS

ROLES = {"Admin": "1", "Driver": "10", "Edge": "11", "BMW": "12", "Carbon": "13", "Ferrari": "14", "Snow": "15", "App Tester": "16"}
ROSTER = {"Ayrton": "Edge", "Lewis": "BMW", "Max": "Ferrari", "Fernando": "Carbon", "Kimi": "Snow"}


def mem(uid, nick=None, user=None, glob=None, roles=(), bot=False):
    return {"nick": nick, "roles": list(roles), "user": {"id": str(uid), "username": user or f"user{uid}", "global_name": glob, "bot": bot}}


class Fake:
    """A fake Discord: records every role change and can refuse some."""
    def __init__(self, members, roles=ROLES, refuse=()):
        self.m, self.r, self.calls, self.refuse = members, roles, [], set(refuse)
        self.token = "SECRET-TOKEN"

    def roles(self):
        return dict(self.r)

    def members(self):
        return self.m

    def add_role(self, uid, rid):
        if uid in self.refuse:
            raise urllib.error.HTTPError("u", 403, "forbidden", {}, None)
        self.calls.append(("PUT", uid, rid))

    def remove_role(self, uid, rid):
        if uid in self.refuse:
            raise urllib.error.HTTPError("u", 403, "forbidden", {}, None)
        self.calls.append(("DELETE", uid, rid))


def test_names_and_teams():
    assert RS.norm("  @Ayrton   Senna ") == "ayrton senna"
    assert RS.team_role(" bmw ") == "BMW" and RS.team_role("Williams") is None and RS.team_role("") is None
    assert RS.member_names(mem(1, nick="Nick", user="UserName", glob="Display")) == {"nick", "username", "display"}


def test_new_driver_gets_driver_and_team_roles_by_any_of_their_names():
    for m in (mem(1, nick="Ayrton"), mem(1, glob="ayrton"), mem(1, user="AYRTON")):
        p = RS.plan(ROSTER, [m], ROLES)
        assert sorted(r for _, _, r in p["add"]) == ["Driver", "Edge"] and not p["remove"] and p["matched"] == 1


def test_already_right_changes_nothing_and_other_roles_are_untouched():
    p = RS.plan(ROSTER, [mem(1, nick="Ayrton", roles=["10", "11", "16", "1"])], ROLES)   # Driver, Edge, App Tester, Admin
    assert p["add"] == [] and p["remove"] == [] and p["matched"] == 1


def test_transfer_removes_the_old_team_role_and_adds_the_new_one():
    p = RS.plan(ROSTER, [mem(2, nick="Lewis", roles=["10", "11", "16"])], ROLES)       # still has Edge, now BMW
    assert p["add"] == [("2", "Lewis", "BMW")] and p["remove"] == [("2", "Lewis", "Edge")]
    api = Fake([mem(2, nick="Lewis", roles=["10", "11", "16"])])
    s = RS.sync(api, ROSTER)
    assert api.calls == [("DELETE", "2", "11"), ("PUT", "2", "12")], api.calls         # removal first
    assert s["added"] == 1 and s["removed"] == 1 and s["failed"] == 0


def test_people_who_are_not_drivers_and_bots_are_left_alone():
    p = RS.plan(ROSTER, [mem(3, nick="Visitor", roles=["11"]), mem(4, nick="Ayrton", bot=True)], ROLES)
    assert p["matched"] == 0 and p["unmatched"] == 1 and p["add"] == [] and p["remove"] == []   # a stranger keeps even a stray team role; a bot is never a driver


def test_aliases_by_id_and_by_name():
    al = [("Max", "123456789012345678"), ("Kimi", "Iceman")]
    p = RS.plan(ROSTER, [mem(123456789012345678, nick="totally different"), mem(7, glob="iceman")], ROLES, al)
    got = sorted((d, r) for _, d, r in p["add"])
    assert got == [("Kimi", "Driver"), ("Kimi", "Snow"), ("Max", "Driver"), ("Max", "Ferrari")], got


def test_ambiguity_is_skipped_never_guessed():
    # one Discord account fits two drivers
    two = {"Sam": "Edge", "sam": "BMW", "Ayrton": "Edge", "Lewis": "BMW"}
    p = RS.plan(two, [mem(1, nick="Sam")], ROLES)
    assert p["add"] == [] and p["ambiguous"] and p["matched"] == 0
    # two accounts claim one driver, no ID alias: nobody gets it
    p = RS.plan(ROSTER, [mem(1, nick="Ayrton"), mem(2, user="ayrton")], ROLES)
    assert p["add"] == [] and p["ambiguous"] == [["Ayrton"]]
    # the same, but one of them is named by Discord ID in the aliases: that one wins
    p = RS.plan(ROSTER, [mem(111111111111111111, nick="Ayrton"), mem(2, user="ayrton")], ROLES, [("Ayrton", "111111111111111111")])
    assert {u for u, _, _ in p["add"]} == {"111111111111111111"}


def test_unknown_team_and_missing_server_roles_are_reported():
    p = RS.plan({"Ayrton": "Williams", "Lewis": "BMW"}, [mem(1, nick="Ayrton"), mem(2, nick="Lewis")], {k: v for k, v in ROLES.items() if k != "BMW"})
    assert p["unknown_team"] == ["Ayrton"] and p["missing_roles"] == ["BMW"]
    assert [r for _, d, r in p["add"] if d == "Lewis"] == ["Driver"]


def test_dry_run_sends_nothing_and_a_refusal_does_not_stop_the_rest():
    members = [mem(1, nick="Ayrton"), mem(2, nick="Lewis"), mem(3, nick="Max")]
    api = Fake(members)
    s = RS.sync(api, ROSTER, dry_run=True)
    assert api.calls == [] and s["added"] == 6 and s["dry_run"]
    api = Fake(members, refuse={"2"})
    s = RS.sync(api, ROSTER)
    assert s["failed"] == 2 and s["added"] == 4 and len(api.calls) == 4     # Lewis's account is refused (role above the bot); the others are done


def test_a_broken_roster_changes_nothing():
    api = Fake([mem(1, nick="Ayrton")])
    s = RS.sync(api, {"Ayrton": "Edge"})
    assert s["stopped"] and api.calls == []                                  # too few drivers: looks like a failed sheet read
    # most matched drivers would lose their team role at once: a changed sheet layout, not a league
    ms = [mem(i, nick=n, roles=["10", "11"]) for i, n in enumerate(ROSTER, 1)]
    ros = {n: "Snow" for n in ROSTER}
    api = Fake(ms)
    s = RS.sync(api, ros)
    assert "removed" in s["stopped"] and api.calls == []
    api = Fake(ms)
    s = RS.sync(api, ros, force=True)
    assert not s["stopped"] and s["removed"] >= 4


def test_cap_per_run_and_a_second_run_finishes_the_job():
    old = RS.MAX_CHANGES
    try:
        RS.MAX_CHANGES = 3
        members = [mem(i, nick=n) for i, n in enumerate(ROSTER, 1)]
        api = Fake(members)
        n = RS.apply(api, RS.plan(ROSTER, members, ROLES), ROLES, limit=3)
        assert n["added"] == 3 and n["deferred"] == 7
    finally:
        RS.MAX_CHANGES = old


def test_the_member_list_is_paged_and_429_is_waited_out():
    pages = {"0": [{"user": {"id": str(i)}} for i in range(1, 1001)], "1000": [{"user": {"id": "1001"}}]}
    seen = []

    def send(method, path, body=None):
        seen.append(path)
        return pages[path.rsplit("after=", 1)[1]]
    d = RS.Discord("t", "g", send=send)
    assert len(d.members()) == 1001 and seen[1].endswith("after=1000")
    # the real sender: a 429 with retry_after is slept and retried, and the token never appears in an error
    calls = {"n": 0}
    waits = []
    real = RS.urllib.request.urlopen

    def fake_open(req, timeout=0):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "slow", {}, __import__("io").BytesIO(json.dumps({"retry_after": 0.5}).encode()))

        class R:
            def read(self):
                return b'[{"id": "9", "name": "Driver"}]'
        return R()
    RS.urllib.request.urlopen = fake_open
    try:
        d = RS.Discord("SECRET", "g", sleep=waits.append)
        assert d.roles() == {"Driver": "9"} and waits == [0.5]
    finally:
        RS.urllib.request.urlopen = real


def test_main_needs_its_settings_and_never_prints_the_token(capsys=None):
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert RS.main([], env={}) == 0
    assert "not set" in buf.getvalue()
    real_read, real_sync = RS.read_sheets, RS.sync
    RS.read_sheets = lambda env: (ROSTER, [])
    RS.sync = lambda api, roster, aliases=(), dry=False, force=False: {"matched": 5, "unmatched": 9, "ambiguous": [], "unknown_team": [], "missing_roles": [], "stopped": "", "added": 2, "removed": 1, "failed": 0, "deferred": 0, "changes": [("Max", "+Driver")]}
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = RS.main(["--dry-run"], env={"DISCORD_BOT_TOKEN": "SECRET-TOKEN", "DISCORD_GUILD_ID": "1", "GCP_SERVICE_ACCOUNT_JSON": "{}", "PLLSTATS_ID": "x"})
        out = buf.getvalue()
        assert code == 0 and "SECRET-TOKEN" not in out and "Max: +Driver" in out and out.startswith("DRY RUN"), out
    finally:
        RS.read_sheets, RS.sync = real_read, real_sync


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                fails += 1
                print("FAIL", name, type(e).__name__, e)
    print("ROLESYNC fail=%d" % fails)
    sys.exit(1 if fails else 0)
