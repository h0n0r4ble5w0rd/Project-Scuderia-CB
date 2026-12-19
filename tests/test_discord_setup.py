"""The Discord setup script's pure parts: the channel list, the permission overwrites, and the zxy cleanup, with a fake API and made-up channels."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import discord_setup as DS

IDS = {"@everyone": "900", "Admin": "1", "Driver": "10", "App Tester": "16", **{t: str(20 + i) for i, t in enumerate(DS.TEAMS)}, **{DS.LEAD[t]: str(30 + i) for i, t in enumerate(DS.TEAMS)}}
ALL = {name: (kind, mode) for _, kind, chs in DS.CATEGORIES for name, _, _, mode in chs for kind in [kind]}


def perms(overs):
    return {o["id"]: (int(o["allow"]), int(o["deny"])) for o in overs}


def test_removed_channels_are_not_recreated_and_every_team_gets_two_new_ones():
    names = {n for _, _, chs in DS.CATEGORIES for n, _, _, _ in chs}
    for gone in ("welcome", "get-verified", "daily-results", "vej-and-ladder", "mod-log", "race-alerts", "app-updates"):
        assert gone not in names
    for t in DS.TEAMS:
        assert {f"{t.lower()}-updates", f"{t.lower()}-leadership"} <= names
    assert {"announcements", "app-feedback-inbox"} <= names and "race-alerts" not in names and "app-updates" not in names   # the two removed with the zxy cleanup
    assert all(w in names for w in DS.WEBHOOK_CHANNELS)                                       # every webhook target still exists in the list
    assert "welcome" not in DS.POSTS and "get-verified" not in DS.POSTS
    assert "race-alerts" not in " ".join(DS.POSTS.values())                                  # no post points at a channel that is gone


def test_updates_channel_is_read_only_for_the_team_and_writable_for_leadership():
    kind = ("team", "Edge")
    p = perms(DS.overwrites(kind, "updates", IDS, False))
    assert p["900"][1] & DS.VIEW                                       # hidden from everyone else
    allow, deny = p[IDS["Edge"]]
    assert allow & DS.READ == DS.READ and deny & DS.SEND and not allow & DS.SEND
    assert p[IDS["Edge Leadership"]][0] & DS.SEND
    assert IDS["BMW"] not in p and IDS["BMW Leadership"] not in p     # no other team sees it


def test_leadership_channel_is_leadership_and_admin_only():
    p = perms(DS.overwrites(("team", "Snow"), "lead", IDS, False))
    assert set(p) == {"900", "1", IDS["Snow Leadership"]}
    assert p[IDS["Snow Leadership"]][0] & DS.SEND


def test_staff_category_is_open_to_every_leadership_role_but_not_to_drivers():
    p = perms(DS.overwrites("staff", "rw", IDS, False))
    assert all(IDS[DS.LEAD[t]] in p for t in DS.TEAMS) and "1" in p and IDS["Driver"] not in p and p["900"][1] & DS.VIEW


def test_a_missing_leadership_role_does_not_crash_a_dry_run():
    ids = {"@everyone": "900", "Admin": "1"}
    for kind, mode in (("staff", "rw"), (("team", "Edge"), "updates"), (("team", "Edge"), "lead"), (("team", "Edge"), "rw")):
        assert DS.overwrites(kind, mode, ids, False)


def test_palette_has_no_duplicate_colours_among_hoisted_roles_and_leadership_matches_its_team():
    cols = {n: c for n, c, _ in DS.ROLES}
    for t in DS.TEAMS:
        assert cols[DS.LEAD[t]] == cols[t]
    team_cols = [cols[t] for t in DS.TEAMS]
    assert len(set(team_cols)) == 5 and cols["Admin"] not in team_cols and "Team Lead" not in cols


class FakeApi:
    guild = "g"

    def __init__(self, hooks):
        self.calls, self.hooks = [], hooks

    def req(self, method, path, body=None):
        self.calls.append((method, path))
        if method == "GET" and path.endswith("/webhooks"):
            return [{}] * self.hooks.get(path.split("/")[2], 0)
        return {}


CHANS = [{"id": "1", "type": 4, "name": "OLD STUFF"}, {"id": "2", "type": 0, "name": "zxy", "parent_id": "1"}, {"id": "3", "type": 0, "name": "ZXY-two", "parent_id": "1"},
         {"id": "4", "type": 0, "name": "race-alerts", "parent_id": "1"}, {"id": "5", "type": 2, "name": "zxy", "parent_id": "1"}]


def test_prune_lists_flags_webhooks_and_deletes_only_listed_zxy_ids(capsys=None):
    import contextlib
    import io
    api = FakeApi({"3": 1})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        DS.prune(api, CHANS, {}, False, "", False)
    out = buf.getvalue()
    assert "Channels renamed to zxy (3)" in out and "id 3" in out and "1 webhook(s)" in out and "race-alerts" not in out
    assert not [c for c in api.calls if c[0] == "DELETE"]               # listing never deletes
    api = FakeApi({})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        DS.prune(api, CHANS, {}, True, "2, 4", False)                      # 4 is race-alerts: not a zxy channel
    assert ("DELETE", "/channels/2") in api.calls and ("DELETE", "/channels/4") not in api.calls and "SKIPPED 4" in buf.getvalue()
    api = FakeApi({})
    with contextlib.redirect_stdout(io.StringIO()):
        DS.prune(api, CHANS, {"team lead": {"id": "77"}}, False, "2", True)   # no --apply: nothing is deleted
    assert not [c for c in api.calls if c[0] == "DELETE"]
    with contextlib.redirect_stdout(io.StringIO()):
        DS.prune(api, CHANS, {"team lead": {"id": "77"}}, True, "", True)
    assert ("DELETE", "/guilds/g/roles/77") in api.calls
