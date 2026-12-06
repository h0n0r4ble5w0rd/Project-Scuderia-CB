"""Server-side sign-in throttle. Pure Python, no Streamlit. One Throttle object lives for the life of the server process (the app keeps it in
st.cache_resource), so reloading the page does not reset it, unlike a counter kept in the browser session.
Failures are counted per key (a lower-cased username, or 'team:<Team>' for the claim flow) and across everything."""
import threading
import time


class Throttle:
    def __init__(self, per_key=6, window=15 * 60, global_max=80, global_window=10 * 60):
        self.per_key, self.window, self.global_max, self.global_window = per_key, window, global_max, global_window
        self._k, self._g, self._lock = {}, [], threading.Lock()

    @staticmethod
    def _norm(key):
        return str(key or "").strip().lower()[:80]

    def _prune(self, now):
        self._g = [t for t in self._g if now - t < self.global_window]
        for k in list(self._k):
            self._k[k] = [t for t in self._k[k] if now - t < self.window]
            if not self._k[k]:
                del self._k[k]

    def wait(self, key, now=None):
        """Seconds until this key may try again (0 = go ahead)."""
        now = time.time() if now is None else now
        with self._lock:
            self._prune(now)
            k = self._k.get(self._norm(key), [])
            w = 0
            if len(k) >= self.per_key:
                w = max(w, int(self.window - (now - k[0])) + 1)
            if len(self._g) >= self.global_max:
                w = max(w, int(self.global_window - (now - self._g[0])) + 1)
            return w

    def fail(self, key, now=None):
        now = time.time() if now is None else now
        with self._lock:
            self._prune(now)
            self._k.setdefault(self._norm(key), []).append(now)
            self._g.append(now)

    def ok(self, key):
        with self._lock:
            self._k.pop(self._norm(key), None)


def wait_text(sec):
    m = max(1, (int(sec) + 59) // 60)
    return f"Too many wrong attempts. Try again in about {m} minute{'s' if m != 1 else ''}."
