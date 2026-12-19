"""The /challenge and /comeback bot commands, with made-up drivers and a stand-in data object."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "discord-bot"))
import bot_core as B

OVR = [["Driver", "Team", "Rank", "Composite", "Tier", "Daily AVG", "Vej"],
       ["Aria", "BMW", 3, 10.5, 7, 40.2, 1.1], ["Bram", "Snow", 8, 14.25, 6, 55.0, 2.0], ["Bramble", "Edge", 9, 14.25, 6, 30.0, 2.0],
       ["Cato", "Ferrari", 1, 5.0, 9, 10.0, 0.5], ["Dee", "Carbon", 20, 30.0, 5, "", 3.0]]
COMEBACKS = [["Driver", "Team", "Kind", "Places gained", "From", "To", "Track", "Round", "Saved"],
             ["Aria", "BMW", "Ladder", 4, 8, 4, "Made Up Ring", 1, "x"], ["Cato", "Ferrari", "Ladder", 30, 40, 10, "", 2, "x"],
             ["Bram", "Snow", "Ladder", 11, 15, 4, "", 3, "x"], ["Dee", "Carbon", "Daily", 50, 60, 10, "", "", "x"]]


class Data:
    def ovr(self):
        return OVR

    def comebacks(self):
        return COMEBACKS


def text(out):
    d = out["data"]
    return (d.get("content") or "") + " ".join((e.get("title", "") + " " + e.get("description", "")) for e in d.get("embeds", []))


def run(name, **opts):
    return B.handle({"type": 2, "data": {"name": name, "options": [{"name": k, "value": v} for k, v in opts.items()]}}, Data())


def test_challenge_scores_three_rows_and_names_a_winner():
    out = text(run("challenge", driver1="aria", driver2="Bram"))
    assert "Aria vs Bram" in out and "Aria** takes it 3-0" in out


def test_challenge_prefix_match_and_ties():
    out = text(run("challenge", driver1="Bramble", driver2="Bram"))                         # exact "Bram" is not confused with "Bramble"
    assert "Bramble vs Bram" in out and "🤝 **Composite**" in out and "Dead level" in out    # a tie row, and 1-1 overall
    out = run("challenge", driver1="Bra", driver2="Aria")                                    # "Bra" fits two drivers: not guessed
    assert out["data"]["flags"] == B.EPHEMERAL and "could not find" in text(out)


def test_challenge_hidden_team_missing_data_and_same_driver():
    assert run("challenge", driver1="Cato", driver2="Aria")["data"]["flags"] == B.EPHEMERAL          # Ferrari is hidden by default
    assert "Dee vs Aria" in text(run("challenge", driver1="Dee", driver2="Aria"))                   # a blank Daily AVG is skipped, not an error
    assert "different drivers" in text(run("challenge", driver1="Aria", driver2="ARIA"))


def test_comeback_lists_ladder_only_and_hides_ferrari():
    out = text(run("comeback"))
    assert out.index("Bram") < out.index("Aria") and "Cato" not in out and "Dee" not in out and "+11 places" in out
    assert "not tracked" in text(run("comeback", category="daily"))


def test_new_commands_are_registered_with_the_right_options():
    names = {c["name"]: c for c in B.COMMANDS}
    assert {"challenge", "comeback"} <= set(names)
    assert [o["name"] for o in names["challenge"]["options"]] == ["driver1", "driver2"]
