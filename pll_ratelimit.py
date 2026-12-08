"""Keeps the app under Google Sheets' per-minute request quota (about 60 reads a minute per user) by making every Sheets call take a slot first.
Pure Python. One Governor lives for the life of the server process, so every session shares the same count. A call that would go over the limit
waits for the oldest slot to expire instead of failing with a 429."""
import threading
import time


class Governor:
    def __init__(self, limit=48, window=60.0, clock=time.time, sleep=time.sleep):
        self.limit, self.window, self.clock, self.sleep = limit, window, clock, sleep
        self._hits, self._lock = [], threading.Lock()

    def acquire(self):
        """Take one slot, waiting if the last `window` seconds already hold `limit` of them. -> seconds waited."""
        waited = 0.0
        while True:
            with self._lock:
                now = self.clock()
                self._hits = [t for t in self._hits if now - t < self.window]
                if len(self._hits) < self.limit:
                    self._hits.append(now)
                    return waited
                wait = self.window - (now - self._hits[0]) + 0.05
            self.sleep(wait)
            waited += wait


def wrap(obj, name, gov):
    """Replace obj.<name> (a callable) with a version that takes a slot first. Returns True when something was wrapped."""
    fn = getattr(obj, name, None)
    if not callable(fn) or getattr(fn, "_governed", False):
        return False

    def governed(*a, **k):
        gov.acquire()
        return fn(*a, **k)
    governed._governed = True
    setattr(obj, name, governed)
    return True
