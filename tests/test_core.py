"""Run with: python -m pytest tests  (or: python tests/test_core.py). Pure-module checks, no Streamlit and no network."""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pll_session as SS, pll_throttle as PT, pll_accounts as AC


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


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok", n)
