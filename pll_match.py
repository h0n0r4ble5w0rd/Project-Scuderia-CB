"""Match tracker for ranked rounds. No streamlit imports.
Feed it a snapshot every few seconds (the game's live ranked message plus, when a game account is linked, coins and ladder position).
It notices when a round starts and ends and works out what the round changed: coins, Pit Bucks, ladder rank and tier.
This is near-live (seconds), built only from data the app already reads. It is not frame-by-frame telemetry."""

HEADER = ["Logged", "Owner", "Track", "Mode", "Laps", "Pit stops", "Started (UTC)", "Ended (UTC)", "Minutes", "Peak racing",
          "Coins before", "Coins after", "Coins change", "Pit Bucks change", "Rank before", "Rank after", "Rank change", "Tier before", "Tier after"]


def snapshot(now, ranked=None, hud=None, garage=None):
    """One flat reading. Any part may be missing."""
    r, h, g = ranked or {}, hud or {}, garage or {}
    lad = g.get("ladder") or {}
    return {"t": now, "ok": bool(ranked), "active": r.get("active") is True, "track": r.get("track", ""), "mode": r.get("mode", ""),
            "laps": r.get("laps", 0), "pit": r.get("pit"), "racing": r.get("racing", 0), "queued": r.get("queued", 0), "next_at": r.get("at", 0),
            "coins": h.get("coins", g.get("coins")), "pit_bucks": h.get("pit_bucks", g.get("pit_bucks")),
            "rank": lad.get("rank"), "of": lad.get("of"), "tier": lad.get("tier")}


def _diff(a, b):
    return None if a is None or b is None else b - a


class Tracker:
    """Keeps the current round and the finished ones. update() returns the events a reading caused: ("start", info) and ("end", row)."""

    def __init__(self, owner=""):
        self.owner, self.last, self.cur, self.done = owner, None, None, []
        self.base = {}          # the latest coins and ladder reading, kept while no round runs so a round has a "before"
        self.pending = None     # a round that just ended and still waits for its "after" ladder reading

    def _remember(self, s):
        for k in ("coins", "pit_bucks", "rank", "of", "tier"):
            if s.get(k) is not None:
                self.base[k] = s[k]

    def update(self, s):
        ev = []
        if not s["ok"]:
            return ev
        was = self.last["active"] if self.last else None
        if s["active"] and not was and self.cur is None:
            self.cur = {"start": s["t"], "track": s["track"], "mode": s["mode"], "laps": s["laps"], "pit": s["pit"], "peak": s["racing"], "before": dict(self.base)}
            ev.append(("start", dict(self.cur)))
        elif s["active"] and self.cur:
            self.cur["peak"] = max(self.cur["peak"], s["racing"])
            for k in ("track", "mode", "laps"):  # the round's details can arrive a moment after it opens
                if s[k] and not self.cur.get(k):
                    self.cur[k] = s[k]
        if not s["active"] and self.cur:
            self.pending = {**self.cur, "end": s["t"]}
            self.cur = None
            ev.append(("ended", dict(self.pending)))
        if not s["active"] or not self.cur:
            self._remember(s)
        self.last = s
        return ev

    def finish(self, s):
        """Call with a reading taken after a round ended (ladder and coins updated). -> the finished row, or None."""
        p = self.pending
        if not p:
            return None
        self._remember(s)
        a, b = p["before"], {k: s.get(k) for k in ("coins", "pit_bucks", "rank", "tier")}
        row = {**p, "after": b, "coins_d": _diff(a.get("coins"), b["coins"]), "pit_d": _diff(a.get("pit_bucks"), b["pit_bucks"]),
               "rank_d": _diff(b["rank"], a.get("rank")) if a.get("rank") is not None and b["rank"] is not None else None}  # positive = moved up
        self.done.insert(0, row)
        self.pending = None
        return row


def _hm(ms):
    import datetime as dt
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if ms else ""


def to_row(owner, r, now_ms):
    a, b = r["before"], r["after"]
    return [_hm(now_ms), owner, r.get("track", ""), r.get("mode", ""), r.get("laps", ""), "yes" if r.get("pit") else "", _hm(r["start"]), _hm(r["end"]),
            round((r["end"] - r["start"]) / 60000, 1), r.get("peak", ""), a.get("coins", ""), b.get("coins", ""),
            "" if r["coins_d"] is None else r["coins_d"], "" if r["pit_d"] is None else r["pit_d"],
            a.get("rank", ""), b.get("rank", ""), "" if r["rank_d"] is None else r["rank_d"], a.get("tier", ""), b.get("tier", "")]


def summary(r):
    """One line for a finished round, for the page and for Discord."""
    bits = [f"{r.get('track') or 'Ranked round'}" + (f" ({r['mode']})" if r.get("mode") else "") + f", {round((r['end'] - r['start']) / 60000, 1)} min"]
    if r.get("rank_d") is not None:
        bits.append("ladder " + ("unchanged" if r["rank_d"] == 0 else f"{'up' if r['rank_d'] > 0 else 'down'} {abs(r['rank_d'])} to P{r['after']['rank']}"))
    if r.get("coins_d") is not None:
        bits.append(f"coins {r['coins_d']:+,}")
    if r.get("pit_d"):
        bits.append(f"Pit Bucks {r['pit_d']:+}")
    return " · ".join(bits)
