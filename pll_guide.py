"""The how-it-works guide: its steps and quick checks, and who has already seen it. No streamlit imports.
Seen flags live on their own tab ("PLL Guide": Username | Guide seen), so the Accounts tab is never touched.

The guide is a pop-up that a new personal login has to step through. Every step explains one thing about how the app works and ends with one tap-the-right-answer
check, so the next step only opens once the point has landed. A player who already knows the app can hide the guide from its first screen."""
import re

HEADER = ["Username", "Guide seen"]
TAB = "PLL Guide"

from pll_upgrade import DRIVER_ORDER, MAIN_ORDER   # driver stats one category at a time (Pace, Nerve, Intel, Focus, Control, Craft); mains Handling, Engine, Aero, Reliability

INTRO_TITLE = "How this app works"
INTRO_BODY = "A short tour, about a minute. Each card ends with one quick question: tap the right answer to move on."
START_LABEL = "Start the tour"
HIDE_LABEL = "I already know this app: hide the guide"
HIDE_NOTE = "You can open it again any time from your name menu, under How it works."


def _key(user):
    return re.sub(r"\s+", " ", str(user or "").strip().lower())


def has_seen(rows, user):
    """rows = the tab as read (header first, or not) -> True when this login is already listed."""
    k = _key(user)
    return bool(k) and any(r and _key(r[0]) == k for r in rows or [] if r and _key(r[0]) not in ("username", ""))


def steps():
    """-> [{"title", "body", "ask": {"q", "options", "answer", "why"}}]: only what explains how the app works, in plain words. No names of people, no sheet ids, nothing a stranger could use.
    ask.answer is the index of the right option in ask.options; ask.why is the line shown once it is answered."""
    return [
        {"title": "Build is your garage",
         "body": "Build starts with My garage, which shows where you stand in your car, driver and cards and opens each page. The Car Planner tells you what to buy next. Driver Skills, Loadout and Stash give advice from your own data.",
         "ask": {"q": "Where do you find what to buy next?", "options": ["Patch notes", "Car Planner", "Ranked"], "answer": 1,
                 "why": "The Car Planner lists your next upgrades in order."}},
        {"title": "Upgrade in this order",
         "body": "Upgrade the four main parts in this order: " + ", ".join(MAIN_ORDER) + ". Raise driver stats one category at a time: " + ", ".join(DRIVER_ORDER) + ".",
         "ask": {"q": "Which main part do you upgrade first?", "options": ["Handling", "Reliability", "Aero"], "answer": 0,
                 "why": "Handling first, then Engine, Aero and Reliability."}},
        {"title": "What your garage runs",
         "body": "Races that are not ranked run on your garage setup by themselves, working with your Subs. The Ladder, and ranked rounds that use your garage car, also use your pit levels, "
                 "so pit upgrades are only listed for drivers who are often in Group A.",
         "ask": {"q": "Which races also use your pit levels?", "options": ["Every race", "Only the Daily", "The Ladder and ranked rounds with your garage car"], "answer": 2,
                 "why": "Pit levels only count there, which is why they are only listed for drivers who are often in Group A."}},
        {"title": "Cards",
         "body": "Cards matter a lot: the Turbocharger and the DDC are among the most important. Loadout and Stash tell you which cards to keep and which to sell.",
         "ask": {"q": "What do Loadout and Stash tell you?", "options": ["What to keep and what to sell", "Your lap times", "Who is on your team"], "answer": 0,
                 "why": "Keep and sell advice for your cards."}},
        {"title": "Sync keeps it current",
         "body": "Sync now, in Account settings, copies your car, driver stats, cards, coins, ballast and ladder results from the game. The game only lists your last few races, so sync every day or two.",
         "ask": {"q": "How often should you sync?", "options": ["Once a month", "It is automatic, never", "Every day or two"], "answer": 2,
                 "why": "The game only lists your last few races, so older ones are missed."}},
        {"title": "Ranked strategies",
         "body": "Ranked shows the best setup found for each map and weather, updated as more tests come in. Use it for ranked rounds; your garage setup is for everything else.",
         "ask": {"q": "What does Ranked show?", "options": ["The best setup for each map and weather", "Your coin balance", "Your daily results"], "answer": 0,
                 "why": "It changes as more tests come in."}},
        {"title": "Ballast",
         "body": "Ballast only matters in the Daily. The app reads it from the game when you sync and eases it off over five days, so there is nothing to type. "
                 "If a number looks wrong, you can still enter it yourself on the garage page.",
         "ask": {"q": "Which race does ballast matter in?", "options": ["Ranked rounds", "The Daily", "Every race"], "answer": 1,
                 "why": "Only the Daily."}},
    ]


def is_right(i, choice):
    """True when choice (an index into the step's options) is the right answer for step i; anything out of range is wrong."""
    S = steps()
    return isinstance(choice, int) and 0 <= i < len(S) and choice == S[i]["ask"]["answer"]


def can_go_next(i, answered):
    """Next opens once step i has been answered right. answered = the set of step numbers answered right so far."""
    return i in set(answered or ())


def finished(answered):
    """The guide is complete when every step has been answered right."""
    return set(answered or ()) >= set(range(len(steps())))
