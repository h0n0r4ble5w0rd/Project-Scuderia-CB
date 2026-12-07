"""Combine recordings of the same race made by different drivers into one. No streamlit imports.
Two drivers in one race each record the whole field, so the two files overlap: the same cars, the same track, the same ticks.
Joining them keeps one copy of the race instead of two, fills the gaps either recorder missed, and adds each recorder's own
starting setup (the game only sends a driver their own exact setup), so more of the field's builds can be read."""
import copy
import datetime as dt
import json

import pll_telemetry as PTL

WINDOW_MIN = 20        # two recordings of one race start within this many minutes of each other


def _when(rec):
    try:
        return dt.datetime.fromisoformat(str(rec.get("recordedAt", "")).replace("Z", "+00:00"))
    except Exception:
        return None


def _track(h):
    t = h.get("track") or {}
    return str(t.get("id") or t.get("name") or "")


def perspectives(rec):
    """[{idx, name, youStats, recordedAt}] for every driver whose own setup this recording holds."""
    h = rec.get("hello") or {}
    names = [r["name"] for r in PTL.racers(rec)]
    out = []
    for p in h.get("perspectives") or []:
        if isinstance(p, dict) and isinstance(p.get("idx"), int):
            out.append(dict(p))
    me, ys = h.get("myIdx"), h.get("youStats")
    if isinstance(me, int) and isinstance(ys, dict) and not any(p["idx"] == me for p in out):
        out.append({"idx": me, "name": names[me] if 0 <= me < len(names) else f"Racer {me + 1}", "youStats": ys, "recordedAt": rec.get("recordedAt", "")})
    return out


def same_session(a, b, minutes=WINDOW_MIN):
    """(True/False, reason). The same field, track, lap count and room, started close together, and where both have the same ticks the cars are in the same places."""
    ha, hb = a.get("hello") or {}, b.get("hello") or {}
    na, nb = [r["name"] for r in PTL.racers(a)], [r["name"] for r in PTL.racers(b)]
    if not na or na != nb:
        return False, "different racers"
    if _track(ha) != _track(hb):
        return False, "different track"
    if ha.get("laps") and hb.get("laps") and ha["laps"] != hb["laps"]:
        return False, "different lap count"
    ra, rb = ha.get("room"), hb.get("room")
    if ra and rb and ra != rb:
        return False, "different room"
    ta, tb = _when(a), _when(b)
    if ta and tb and abs((ta - tb).total_seconds()) > minutes * 60:
        return False, "started too far apart"
    sa = {s["tick"]: s for s in a["snapshots"] if isinstance(s, dict) and "tick" in s and isinstance(s.get("s"), list)}
    sb = {s["tick"]: s for s in b["snapshots"] if isinstance(s, dict) and "tick" in s and isinstance(s.get("s"), list)}
    common = sorted(set(sa) & set(sb))
    if not common:
        return (True, "no shared ticks, same room") if ra and rb else (False, "no shared ticks to compare")
    length = float((ha.get("track") or {}).get("length") or 0)
    tol = max(1.0, 0.005 * length)
    pick = common[:: max(1, len(common) // 60)]
    bad = 0
    for t in pick:
        x, y = sa[t]["s"], sb[t]["s"]
        if len(x) != len(y) or any(abs(float(p or 0) - float(q or 0)) > tol for p, q in zip(x, y)):
            bad += 1
    if bad > 0.3 * len(pick):
        return False, "the cars are in different places at the same time"
    return True, "same race"


def merge(a, b):
    """One recording from two of the same race. Raises ValueError when they are not the same race."""
    ok, why = same_session(a, b)
    if not ok:
        raise ValueError(f"Not the same race ({why}).")
    base_rec, other = (a, b) if (bool(a.get("finish")), len(a["snapshots"])) >= (bool(b.get("finish")), len(b["snapshots"])) else (b, a)
    out = copy.deepcopy(base_rec)
    snaps = {}
    for rec in (base_rec, other):
        for s in rec["snapshots"]:
            if not isinstance(s, dict) or "tick" not in s:
                continue
            cur = snaps.get(s["tick"])
            if cur is None:
                snaps[s["tick"]] = copy.deepcopy(s)
            else:
                for k, v in s.items():
                    cur.setdefault(k, copy.deepcopy(v))
    out["snapshots"] = [snaps[t] for t in sorted(snaps)]
    seen, events = set(), []
    for e in list(base_rec.get("events") or []) + list(other.get("events") or []):
        k = json.dumps(e, sort_keys=True, default=str)
        if k not in seen:
            seen.add(k)
            events.append(e)
    out["events"] = events
    seen, phases = set(), []
    for p in list(base_rec.get("phases") or []) + list(other.get("phases") or []):
        k = (p.get("type"), p.get("phase"), p.get("goInMs")) if isinstance(p, dict) else json.dumps(p, default=str)
        if k not in seen:
            seen.add(k)
            phases.append(p)
    out["phases"] = phases
    if not out.get("finish") and other.get("finish"):
        out["finish"] = copy.deepcopy(other["finish"])
    pers = {}
    for p in perspectives(base_rec) + perspectives(other):
        if p["idx"] not in pers or (not pers[p["idx"]].get("youStats") and p.get("youStats")):
            pers[p["idx"]] = p
    out.setdefault("hello", {})["perspectives"] = [pers[i] for i in sorted(pers)]
    out["n"] = len(out["snapshots"])
    ts = [t for t in (_when(a), _when(b)) if t]
    if ts:
        out["recordedAt"] = min(ts).isoformat().replace("+00:00", "Z")
    out["merged"] = {"count": len(out["hello"]["perspectives"]), "from": (base_rec.get("merged") or {}).get("from", [base_rec.get("recordedAt")]) + (other.get("merged") or {}).get("from", [other.get("recordedAt")])}
    return out


def merge_all(recs):
    """Merge a list of recordings of one race, skipping any that do not match the first. -> (merged, [reasons for skipped])."""
    out, skipped = recs[0], []
    for r in recs[1:]:
        try:
            out = merge(out, r)
        except ValueError as e:
            skipped.append(str(e))
    return out, skipped


def _parse_id(rid):
    """Race id from the recorder: <time>-<room>-<racer>[-partial] -> (datetime, room) or None."""
    parts = str(rid).split("-")
    if len(parts) < 3:
        return None
    try:
        return dt.datetime.strptime(parts[0][:15], "%Y%m%dT%H%M%S"), parts[1]
    except Exception:
        return None


def clusters(entries, minutes=WINDOW_MIN):
    """Entries from pll_uploads.index -> lists of 2+ complete uploads that look like the same race (same room, started close together).
    A guess from the ids only; merge() makes the final check on the data."""
    info = []
    for e in entries:
        p = _parse_id(e["id"]) if e.get("complete") else None
        if p:
            info.append((p[1], p[0], e))
    out = []
    for room in sorted({i[0] for i in info}):
        grp = sorted((i for i in info if i[0] == room), key=lambda i: i[1])
        cur = [grp[0]]
        for i in grp[1:]:
            if (i[1] - cur[-1][1]).total_seconds() <= minutes * 60:
                cur.append(i)
            else:
                out.append(cur)
                cur = [i]
        out.append(cur)
    return [[i[2] for i in c] for c in out if len(c) > 1]


def merged_id(entries):
    """A stable id for a combined race: the earliest start, the room, and M."""
    first = min(entries, key=lambda e: (_parse_id(e["id"]) or (dt.datetime.max, ""))[0])
    p = first["id"].split("-")
    return f"{p[0]}-{p[1]}-M"
