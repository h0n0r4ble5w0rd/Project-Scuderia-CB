"""The game's public round schedule: the next ranked round (map, type, countdown) and the daily race time. No streamlit imports.

Where it comes from (the same sources the game's own pages use):
- Ranked: the game's live socket (wss://<host>/rt). Sending {"type": "list"} is answered with a "ranked" message holding
  nextRoundAt (ms since 1970), roundActive, intervalMin, modeLabel, trackName, laps, pit and upcoming (the next round types, no maps yet).
- Daily race: the home page carries dailyTime ("HH:MM", UTC).
Nothing from the game is trusted: text is length-capped and numbers are range-checked. Only the fixed PLL host is contacted.
"""
import asyncio
import html
import json
import re
import time
import urllib.request

BASE = "https://racing.mdesigns.dk"
UA = "PLLAssistant/2.1 (round timers)"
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


async def _listen(url, cookie, wait):
    from tornado.httpclient import HTTPRequest
    from tornado.websocket import websocket_connect

    headers = {"Origin": BASE, "User-Agent": UA}
    if cookie:
        headers["Cookie"] = cookie
    conn = await websocket_connect(HTTPRequest(url, headers=headers, connect_timeout=wait, request_timeout=wait), connect_timeout=wait)
    try:
        await conn.write_message(json.dumps({"type": "list"}))
        end = time.time() + wait
        while time.time() < end:
            raw = await asyncio.wait_for(conn.read_message(), timeout=max(0.5, end - time.time()))
            if raw is None:
                return None
            try:
                got = parse_ranked(json.loads(raw))
            except Exception:
                got = None
            if got:
                return got
    finally:
        conn.close()
    return None


def fetch_ranked(cookies=None, wait=6, base=None):
    """The current ranked schedule, or None. Tries without a sign-in first, then with the given session cookies."""
    url = (base or BASE).replace("https://", "wss://").replace("http://", "ws://") + "/rt"
    jar = "; ".join(f"{k}={v}" for k, v in (cookies or {}).items())
    for cookie in ([""] + ([jar] if jar else [])):
        try:
            got = asyncio.run(_listen(url, cookie, wait))
        except Exception:
            got = None
        if got:
            return got
    return None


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


def banner_html(r, daily_ms, now_ms, accent="#E10600"):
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
        cells.append('<div class="c"><div class="k">Ranked</div><div class="m">Schedule unavailable</div><div class="s">The game did not answer. Timers return on the next refresh.</div></div>')
    daily = (f'<div class="c d"><div class="k">Daily race</div><div class="m">Daily round</div><div class="s">{time.strftime("%H:%M", time.gmtime(daily_ms / 1000))} UTC</div><span class="t" data-at="{daily_ms}" data-hms="1">--:--:--</span></div>'
             if daily_ms else '<div class="c d"><div class="k">Daily race</div><div class="m">Time unavailable</div></div>')
    css = ("body{margin:0;font-family:system-ui,sans-serif;color:#e8ecf4}.bar{display:flex;gap:10px;flex-wrap:wrap}"
           f".c{{flex:1 1 170px;min-width:150px;background:#10141d;border:1px solid #262c3a;border-left:4px solid {accent};border-radius:10px;padding:8px 12px}}"
           ".c.d{border-left-color:#5AA9FF}.k{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#8e98ad}"
           ".m{font-weight:700;font-size:16px;margin-top:1px}.s{font-size:12px;color:#aab3c5;min-height:16px}"
           ".t{display:block;font-size:22px;font-weight:800;font-variant-numeric:tabular-nums;margin-top:3px}.t.live{color:#3ddc84}.t.soon{color:#F5C542}.t.now{color:#3ddc84}")
    js = ("function f(ms,h){var s=Math.max(0,Math.floor(ms/1000)),a=Math.floor(s/3600),m=Math.floor(s%3600/60),c=s%60,p=function(n){return String(n).padStart(2,'0')};"
          "return h?p(a)+':'+p(m)+':'+p(c):(a?a+':':'')+p(m)+':'+p(c)}"
          "function tick(){document.querySelectorAll('.t[data-at]').forEach(function(e){var d=+e.dataset.at-Date.now();"
          "if(d<=0){e.textContent='starting…';e.className='t now'}else{e.textContent=f(d,e.dataset.hms);e.className='t'+(d<60000?' soon':'')}})}"
          "tick();setInterval(tick,1000)")
    return f"<style>{css}</style><div class='bar'>{''.join(cells)}{daily}</div><script>{js}</script>"
