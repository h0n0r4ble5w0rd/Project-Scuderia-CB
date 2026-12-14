import pll_cardscore as C
import pll_logic as L

SKILLS = [
    {"Name": "Boost", "Rarity": "Gold", "Top Speed": "10%", "Acceleration": "5%", "Use Count": "4", "Rating": "4"},
    {"Name": "Grip", "Rarity": "Gold", "Cornering Grip": "6%", "Use Count": "4", "Rating": ""},
    {"Name": "Risky", "Rarity": "Gold", "Top Speed": "12%", "Mistake rate": "2.0*", "Use Count": "4"},
    {"Name": "Meh", "Rarity": "Gold", "Braking": "1%", "Use Count": "2"},
    {"Name": "Blank", "Rarity": "Gold"},
    {"Name": "Boost", "Rarity": "Diamond", "Top Speed": "20%", "Acceleration": "10%", "Use Count": "6"},
]
SPONSORS = [
    {"Name": "Acme", "Rarity": "Gold", "Flat Coins": "100", "Use Count": "3", "Rating": "★★"},
    {"Name": "Bolt", "Rarity": "Gold", "Flat Coins": "300", "Use Count": "3"},
    {"Name": "Cog", "Rarity": "Gold", "Flat Coins": "200", "Use Count": "6"},
    {"Name": "Dyn", "Rarity": "Gold", "Flat Coins": "50", "Use Count": "3"},
]


def test_parse_rating_formats():
    p = C.parse_rating
    assert p("4") == 80 and p("4/5") == 80 and p("★★★★") == 80 and p("3.5") == 70 and p("3,5") == 70
    assert p("7/10") == 70 and p("8.5/10") == 85 and p("7") == 70 and p("85") == 85 and p("85/100") == 85 and p("85%") == 85
    assert p("") is None and p(None) is None and p("0") is None and p("abc") is None and p("101") is None and p("6/5") is None and p("★★★★★★") is None
    assert L.to_stars(None) == 0 and L.to_stars(20) == 1 and L.to_stars(50) == 3 and L.to_stars(70) == 4 and L.to_stars(100) == 5 and L.to_stars(5) == 1


def test_old_star_helpers_still_work():
    r = L.card_ratings([{"Name": "A", "Rating": "3.5"}, {"Name": "B", "Rating": "★★"}, {"Name": "C", "Rating": ""}, {"Name": "D", "Rating": "7/10"}, {"Name": "A", "Rating": "1"}])
    assert r == {"a": 4, "b": 2, "d": 4}


def test_manual_rating_per_rarity_and_fallback():
    m = C.manual_scores([{"Name": "X", "Rarity": "Gold", "Rating": "3"}, {"Name": "X", "Rarity": "Diamond", "Rating": "5"}, {"Name": "X", "Rarity": "Bronze", "Rating": ""}])
    assert m[("x", "Gold")] == 60 and m[("x", "Diamond")] == 100 and ("x", "Bronze") not in m and m[("x", "")] == 60
    sc = C.score_cards([{"Name": "X", "Rarity": "Gold", "Rating": "3"}, {"Name": "X", "Rarity": "Diamond", "Rating": "5"}, {"Name": "X", "Rarity": "Bronze", "Rating": ""}], [])
    assert sc[("Skill", "x", "Gold")]["Score"] == 60 and sc[("Skill", "x", "Diamond")]["Score"] == 100
    assert sc[("Skill", "x", "Bronze")]["Score"] == 60 and sc[("Skill", "x", "Bronze")]["Source"] == "Yours"   # no rating of its own: the card's first rating covers it


def test_auto_score_orders_cards_by_what_they_add():
    sc = C.score_cards(SKILLS, SPONSORS)
    a = {n: sc[("Skill", n, "Gold")]["Auto"] for n in ("boost", "grip", "risky", "meh")}
    assert a["boost"] > a["risky"] > a["grip"] > a["meh"]
    assert abs(a["boost"] - 85.625) < 0.01                                  # power 87.5, no drawback, uses 62.5
    assert sc[("Skill", "risky", "Gold")]["Safety"] < 60 and sc[("Skill", "grip", "Gold")]["Safety"] == 100   # a drawback takes back part of the gain
    assert sc[("Skill", "blank", "Gold")]["Score"] is None and sc[("Skill", "blank", "Gold")]["Rank"] is None and sc[("Skill", "blank", "Gold")]["Source"] == ""


def test_score_blends_yours_with_auto():
    sc = C.score_cards(SKILLS, SPONSORS)
    b = sc[("Skill", "boost", "Gold")]
    assert b["Source"] == "Blend" and b["Manual"] == 80
    assert abs(b["Score"] - (0.65 * 80 + 0.35 * b["Auto"])) < 1e-9
    assert sc[("Skill", "grip", "Gold")]["Source"] == "Auto" and sc[("Skill", "grip", "Gold")]["Score"] == sc[("Skill", "grip", "Gold")]["Auto"]
    s = sc[("Sponsor", "acme", "Gold")]
    assert s["Source"] == "Blend" and s["Manual"] == 40


def test_rank_follows_score_with_tier_credit():
    sc = C.score_cards(SKILLS, SPONSORS)
    assert sc[("Skill", "boost", "Diamond")]["Rank"] == 1 and sc[("Skill", "boost", "Gold")]["Rank"] == 2    # the Diamond copy outranks the Gold one
    assert [sc[("Skill", n, "Gold")]["Tier rank"] for n in ("boost", "risky", "grip", "meh")] == [1, 2, 3, 4]
    ranks = sorted(v["Rank"] for k, v in sc.items() if k[0] == "Skill" and v["Rank"])
    assert ranks == list(range(1, len(ranks) + 1))
    sp = {n: sc[("Sponsor", n, "Gold")]["Rank"] for n in ("acme", "bolt", "cog", "dyn")}
    assert sp["bolt"] == 1 and sorted(sp.values()) == [1, 2, 3, 4]                                            # sponsors rank among sponsors


def test_equal_scores_share_a_rank():
    rows = [{"Name": n, "Rarity": "Gold", "Rating": "4"} for n in ("A", "B", "C")] + [{"Name": "D", "Rarity": "Gold", "Rating": "5"}]
    sc = C.score_cards(rows, [])
    assert sc[("Skill", "d", "Gold")]["Rank"] == 1 and {sc[("Skill", n, "Gold")]["Rank"] for n in "abc"} == {2}


def test_sell_keep_by_rarity():
    for r in ("Bronze", "Silver"):
        assert all(C.advice(s, r) == "Sell" for s in (None, 0, 50, 100))            # whatever the card is
    assert C.advice(64, "Gold") == "Sell" and C.advice(65, "Gold") == "Keep"
    assert C.advice(34, "Platinum") == "Sell" and C.advice(35, "Platinum") == "Keep"
    assert C.advice(24, "Diamond") == "Sell" and C.advice(25, "Diamond") == "Keep"
    assert C.advice(None, "Gold") == "" and C.advice(50, "Mythic") == ""
    assert C.line("Gold", "thin") < C.line("Gold") < C.line("Gold", "deep") and C.line("Bronze") is None
    assert C.line("Platinum") < C.line("Gold") and C.line("Diamond") < C.line("Platinum")                 # the higher the tier, the more it takes to sell
    assert "Bronze" in C.why(90, "Bronze") and "under" in C.why(10, "Gold") and "usually kept" in C.why(60, "Platinum")


def test_auto_score_alone_never_sells():
    sc = C.score_cards(SKILLS, SPONSORS)
    grip, boost = sc[("Skill", "grip", "Gold")], sc[("Skill", "boost", "Gold")]
    assert grip["Score"] is not None and grip["Manual"] is None and C.decision_score(grip) is None          # ranked, but nothing to judge it by
    assert C.advice(C.decision_score(grip), "Gold") == ""
    assert C.decision_score(boost) == boost["Score"] and C.decision_score({}) is None and C.decision_score(None) is None
    assert C.advice(C.decision_score(grip), "Bronze") == "Sell"                                              # Bronze and Silver never wait for a rating
