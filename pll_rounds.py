"""The game's public round schedule: the next ranked round (map, type, countdown) and the daily race time. No streamlit imports.

Where it comes from (the same sources the game's own pages use):
- Ranked: the game's live socket (wss://<host>/rt). Sending {"type": "list"} is answered with a "ranked" message holding
  nextRoundAt (ms since 1970), roundActive, intervalMin, modeLabel, trackName, laps, pit and upcoming (the next round types, no maps yet).
- Daily race: the home page carries dailyTime ("HH:MM", UTC).
Nothing from the game is trusted: text is length-capped and numbers are range-checked. Only the fixed PLL host is contacted.
"""
import base64
import html
import json
import os
import re
import socket
import ssl
import time
import urllib.parse
import urllib.request

BASE = "https://racing.mdesigns.dk"
UA = "PLLAssistant/2.1 (round timers)"
MAX_MSG = 2_000_000
DAILY_RE = re.compile(r'dailyTime\\*"\s*:\s*\\*"(\d{1,2}):(\d{2})')


def _txt(x, n=60):
    return re.sub(r"[<>]", "", str(x or ""))[:n].strip()


def _ms(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0
    return int(v) if 1e12 < v < 4e12 else 0


def parse_ranked(msg):
    """The game's ranked message as a small safe dict, or None if it isn't one."""
    r = msg.get("ranked") if isinstance(msg, dict) and msg.get("type") == "rooms" else msg
    if not isinstance(r, dict) or r.get("enabled") is False or "nextRoundAt" not in r:
        return None
    try:
        gap = max(1, min(int(r.get("intervalMin") or 5), 120))
        laps = int(r.get("laps") or 0)
    except (TypeError, ValueError):
        gap, laps = 5, 0
    up = [{"label": _txt(u.get("label") or u.get("mode"), 30)} for u in (r.get("upcoming") or [])[:4] if isinstance(u, dict)]
    return {"at": _ms(r.get("nextRoundAt")), "active": r.get("roundActive") is True, "gap_min": gap,
            "mode": _txt(r.get("modeLabel") or r.get("mode"), 30), "blurb": _txt(r.get("modeBlurb"), 120),
            "track": _txt(r.get("trackName"), 60), "laps": laps if 0 < laps < 200 else 0, "pit": r.get("pit") is True,
            "queued": _num(r.get("queued")), "racing": _num(r.get("racing")), "upcoming": [u for u in up if u["label"]]}


def _num(x):
    try:
        return max(0, min(int(x), 10**6))
    except (TypeError, ValueError):
        return 0


# ---- a small WebSocket client (RFC 6455) on the standard library, so nothing extra has to be installed
def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf


def _send_frame(sock, opcode, payload=b""):
    mask = os.urandom(4)
    n = len(payload)
    head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big") if n < 65536 else bytes([0x80 | 127]) + n.to_bytes(8, "big"))
    sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))


def _read_message(sock):
    """The next whole text message as a string (pings answered, fragments joined), or None when the server closes."""
    parts = []
    while True:
        b1, b2 = _recv_exact(sock, 2)
        opcode, n = b1 & 0x0F, b2 & 0x7F
        if n == 126:
            n = int.from_bytes(_recv_exact(sock, 2), "big")
        elif n == 127:
            n = int.from_bytes(_recv_exact(sock, 8), "big")
        if n > MAX_MSG:
            raise ValueError("message too large")
        data = _recv_exact(sock, n) if n else b""  # a server never masks its frames
        if opcode == 8:
            return None
        if opcode == 9:
            _send_frame(sock, 10, data)
            continue
        if opcode in (1, 0, 2):
            parts.append(data)
            if b1 & 0x80:
                return b"".join(parts).decode("utf-8", "replace")


def _listen(base, cookie, wait):
    """Opens the socket, asks for the room list and returns the first ranked schedule that arrives. Raises with a short reason otherwise."""
    u = urllib.parse.urlparse(base)
    tls = u.scheme in ("https", "wss")
    host, port = u.hostname, u.port or (443 if tls else 80)
    sock = socket.create_connection((host, port), timeout=wait)
    try:
        if tls:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        sock.settimeout(wait)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET /rt HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
               f"Sec-WebSocket-Version: 13\r\nOrigin: {base}\r\nUser-Agent: {UA}\r\n" + (f"Cookie: {cookie}\r\n" if cookie else "") + "\r\n")
        sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(4096)
            if not chunk or len(head) > 16384:
                raise ConnectionError("no handshake")
            head += chunk
        head, _, rest = head.partition(b"\r\n\r\n")
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status + " ":
            raise ConnectionError("the game refused the socket: " + status[:40])
        if rest:  # frames that arrived with the handshake
            sock = _Prefixed(sock, rest)
        _send_frame(sock, 1, json.dumps({"type": "list"}).encode())
        end = time.time() + wait
        while time.time() < end:
            raw = _read_message(sock)
            if raw is None:
                raise ConnectionError("closed before a schedule arrived")
            try:
                got = parse_ranked(json.loads(raw))
            except Exception:
                got = None
            if got:
                return got
        raise TimeoutError("no schedule in time")
    finally:
        try:
            sock.close()
        except Exception:
            pass


class _Prefixed:
    """A socket that first hands back bytes already read."""

    def __init__(self, sock, first):
        self.sock, self.buf = sock, first

    def recv(self, n):
        if self.buf:
            out, self.buf = self.buf[:n], self.buf[n:]
            return out
        return self.sock.recv(n)

    def __getattr__(self, name):
        return getattr(self.sock, name)


def fetch_ranked(cookies=None, wait=5, base=None):
    """(schedule or None, reason). Tries without a sign-in first (the game answers that), then with the given session cookies."""
    base = base or BASE
    why = ""
    try:
        return _listen(base, "", wait), ""
    except Exception as e:
        why = f"{type(e).__name__}: {str(e)[:80]}"
    jar_src = cookies() if callable(cookies) else cookies  # only looked up now that the open request failed
    jar = "; ".join(f"{k}={v}" for k, v in (jar_src or {}).items())
    if jar:
        try:
            return _listen(base, jar, wait), ""
        except Exception as e:
            why = f"{type(e).__name__}: {str(e)[:80]}"
    return None, why


def fetch_daily_time(base=None, timeout=8):
    """The daily race time as (hour, minute) in UTC, from the home page, or None."""
    try:
        req = urllib.request.Request((base or BASE) + "/", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed host
            body = r.read(1_500_000).decode("utf-8", "replace")
    except Exception:
        return None
    m = DAILY_RE.search(body)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return (h, mi) if h < 24 and mi < 60 else None


def next_daily_ms(now_ms, hm):
    """Epoch ms of the next daily race (UTC) after now_ms."""
    day = 86_400_000
    t = (now_ms // day) * day + (hm[0] * 60 + hm[1]) * 60_000
    return t if t > now_ms else t + day


def schedule(r, now_ms):
    """Rounds in order, each {'when': ms, 'mode', 'track'}. The first is the one in front of the player; later rounds know their type, not their map."""
    if not r or not (r["at"] or r["active"]):
        return []
    gap, at = r["gap_min"] * 60_000, r["at"]
    if not at:  # a round is running and the game has not said when the next one opens
        return [{"when": 0, "mode": r["mode"], "track": r["track"], "laps": r["laps"], "pit": r["pit"]}]
    rounds = [{"when": at, "mode": r["mode"], "track": r["track"], "laps": r["laps"], "pit": r["pit"]}]
    for i, u in enumerate(r["upcoming"][:2], start=1):
        rounds.append({"when": at + i * gap, "mode": u["label"], "track": "", "laps": 0, "pit": None})
    return rounds


def banner_html(r, daily_ms, now_ms, accent="#E10600", why=""):
    """The banner as one self-contained HTML block. A small script ticks every timer each second from the timestamps in it."""
    esc = lambda s: html.escape(str(s))
    cells = []
    for i, rd in enumerate(schedule(r, now_ms)):
        title = "Next round" if i == 0 and not (r and r["active"]) else ("Round in progress" if i == 0 else "Then")
        if i == 0 and r and r["active"]:
            when = '<span class="t live">LIVE</span>'
        else:
            when = f'<span class="t" data-at="{rd["when"]}">--:--</span>'
        sub = []
        if rd["track"]:
            sub.append(esc(rd["track"]))
        else:
            sub.append("Map shown when the round opens")
        if rd["laps"]:
            sub.append(f'{rd["laps"]} laps')
        if rd["pit"]:
            sub.append("pit stops")
        cells.append(f'<div class="c"><div class="k">{title}</div><div class="m">{esc(rd["mode"])}</div><div class="s">{" · ".join(sub)}</div>{when}</div>')
    if not cells:
        cells.append('<div class="c"><div class="k">Ranked</div><div class="m">Schedule unavailable</div><div class="s">The game did not answer' + (f" ({esc(why)})" if why else "") + '. Timers return on the next refresh.</div></div>')
    if r:
        q, rc = r["queued"], r["racing"]
        who = f"{q} waiting" if q else "Nobody waiting"
        extra = f"{rc} racing now" if rc else ("Round in progress" if r["active"] else "Queue is open")
        cells.append(f'<div class="c q"><div class="k">Currently queued</div><div class="m">{who}</div><div class="s">{extra}</div><span class="t qn">{q}</span></div>')
    daily = (f'<div class="c d"><div class="k">Daily race</div><div class="m">Daily round</div><div class="s">{time.strftime("%H:%M", time.gmtime(daily_ms / 1000))} UTC</div><span class="t" data-at="{daily_ms}" data-hms="1">--:--:--</span></div>'
             if daily_ms else '<div class="c d"><div class="k">Daily race</div><div class="m">Time unavailable</div></div>')
    css = ("body{margin:0;font-family:system-ui,sans-serif;color:#e8ecf4}.bar{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x proximity;padding-bottom:6px;-webkit-overflow-scrolling:touch}"
           f".c{{flex:1 0 160px;scroll-snap-align:start;background:#10141d;border:1px solid #262c3a;border-left:4px solid {accent};border-radius:10px;padding:8px 12px}}"
           ".c.d{border-left-color:#5AA9FF}.c.q{border-left-color:#F5C542}.t.qn{color:#F5C542}.k{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#8e98ad}"
           ".m{font-weight:700;font-size:16px;margin-top:1px}.s{font-size:12px;color:#aab3c5;min-height:16px}"
           ".t{display:block;font-size:22px;font-weight:800;font-variant-numeric:tabular-nums;margin-top:3px}.t.live{color:#3ddc84}.t.soon{color:#F5C542}.t.now{color:#3ddc84}")
    js = ("function f(ms,h){var s=Math.max(0,Math.floor(ms/1000)),a=Math.floor(s/3600),m=Math.floor(s%3600/60),c=s%60,p=function(n){return String(n).padStart(2,'0')};"
          "return h?p(a)+':'+p(m)+':'+p(c):(a?a+':':'')+p(m)+':'+p(c)}"
          "function tick(){document.querySelectorAll('.t[data-at]').forEach(function(e){var d=+e.dataset.at-Date.now();"
          "if(d<=0){e.textContent='starting…';e.className='t now'}else{e.textContent=f(d,e.dataset.hms);e.className='t'+(d<60000?' soon':'')}})}"
          "tick();setInterval(tick,1000)")
    return f"<style>{css}</style><div class='bar'>{''.join(cells)}{daily}</div><script>{js}</script>"
