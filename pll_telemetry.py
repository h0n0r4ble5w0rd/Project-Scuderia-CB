"""Race telemetry from a file saved by tools/pll_recorder.user.js. No streamlit imports.
The game streams its race to the browser: about 30 snapshots a second with each car's distance along the track (s) and speed (v),
slower tyre, fuel, damage and nitro readings, race events, and a result list at the end. This turns a recording into lap times,
lap gains, positions, speeds, events and builds. It reads the recording tolerantly: anything missing is simply left out."""
import gzip
import json
import math

import pll_build as PB

BUILD_SKIP = {"banner", "country", "avatar", "icon", "color", "colour", "flag"}


def load(raw):
    """Bytes of a .json or .json.gz recording -> dict. Raises ValueError with a plain message."""
    try:
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        rec = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        raise ValueError("That is not a telemetry file from the recorder.")
    if not isinstance(rec, dict) or not isinstance(rec.get("snapshots"), list) or not isinstance(rec.get("hello"), dict):
        raise ValueError("That file has no race in it. Record a race with the recorder script and save it when the race ends.")
    return rec


def _flat(d, pre="", out=None, depth=0):
    out = {} if out is None else out
    for k, v in (d or {}).items():
        if k in BUILD_SKIP:
            continue
        key = f"{pre}{k}"
        if isinstance(v, dict) and depth < 2:
            _flat(v, key + ".", out, depth + 1)
        elif isinstance(v, (str, int, float, bool)) or v is None:
            out[key] = v
        elif isinstance(v, list) and len(v) <= 12 and all(isinstance(x, (str, int, float)) for x in v):
            out[key] = ", ".join(str(x) for x in v)
    return out


def racers(rec):
    """One dict per racer: idx, name and every other plain field the game sent about them (the build), flattened."""
    out = []
    for i, r in enumerate((rec.get("hello") or {}).get("racers") or []):
        r = r if isinstance(r, dict) else {}
        f = _flat(r)
        name = next((str(r[k]) for k in ("handle", "name", "driver", "displayName", "username") if r.get(k)), f"Racer {i + 1}")
        out.append({"idx": i, "name": name, **f})
    return out


def _series(rec):
    """-> (ticks, [per racer cumulative distance list]) with wrap-arounds unwrapped, ticks sorted and de-duplicated."""
    snaps = sorted((s for s in rec["snapshots"] if isinstance(s, dict) and isinstance(s.get("s"), list) and "tick" in s), key=lambda s: s["tick"])
    length = float(((rec.get("hello") or {}).get("track") or {}).get("length") or 0)
    if not snaps:
        return [], []
    n = len(snaps[0]["s"])
    ticks, cols, last, off = [], [[] for _ in range(n)], [0.0] * n, [0.0] * n
    for s in snaps:
        if (ticks and s["tick"] == ticks[-1]) or len(s["s"]) != n:
            continue
        for i, x in enumerate(s["s"]):
            x = float(x or 0)
            if length and x < last[i] - length / 2:  # the game wrapped the distance back to the start line
                off[i] += length * max(1, round((last[i] - x) / length))
            last[i] = x
            cols[i].append(x + off[i])
        ticks.append(s["tick"])
    return ticks, cols


def laps(rec):
    """-> {"length", "rate", "laps": N, "times": [[lap seconds per racer] per lap], "marks": [[cumulative seconds per racer] per lap]} or None.
    A lap is each time a car's distance passes a multiple of the track length; the crossing moment is interpolated between snapshots.
    Time zero is the first moment any car moves, so lap 1 includes the standing start."""
    h = rec.get("hello") or {}
    length = float((h.get("track") or {}).get("length") or 0)
    rate = float(h.get("tickRate") or 30) or 30.0
    ticks, cols = _series(rec)
    if not ticks or not cols or length <= 0:
        return None
    n = len(cols)
    t0 = next((ticks[k] for k in range(len(ticks)) if any(c[k] > 0.5 for c in cols)), ticks[0])
    total = int(h.get("laps") or 0) or max(int(c[-1] // length) for c in cols)
    marks = [[None] * n for _ in range(total)]
    for i, c in enumerate(cols):
        k = 0
        for lap in range(1, total + 1):
            target = lap * length
            while k < len(c) and c[k] < target:
                k += 1
            if k >= len(c):
                break
            if k == 0 or c[k] == c[k - 1]:
                tk = ticks[k]
            else:
                tk = ticks[k - 1] + (ticks[k] - ticks[k - 1]) * (target - c[k - 1]) / (c[k] - c[k - 1])
            marks[lap - 1][i] = round((tk - t0) / rate, 3)
    times = []
    for lap in range(total):
        row = []
        for i in range(n):
            a, b = (marks[lap - 1][i] if lap else 0.0), marks[lap][i]
            row.append(None if a is None or b is None else round(b - a, 3))
        times.append(row)
    return {"length": length, "rate": rate, "laps": total, "times": times, "marks": marks}


def lap_table(L, names):
    """Rows for a table: Lap, then one column per racer."""
    return [{"Lap": i + 1, **{names[j]: row[j] for j in range(len(names))}} for i, row in enumerate(L["times"])]


def gains(L, me, rival):
    """Per lap: how much faster (+) or slower (-) racer `me` was than `rival`, and the running gap (+ means me ahead)."""
    out, run = [], 0.0
    for i, row in enumerate(L["times"]):
        a, b = row[me], row[rival]
        d = None if a is None or b is None else round(b - a, 3)
        mk_a, mk_b = L["marks"][i][me], L["marks"][i][rival]
        gap = None if mk_a is None or mk_b is None else round(mk_b - mk_a, 3)
        out.append({"Lap": i + 1, "Lap gain": d, "Gap after lap": gap})
    return out


def positions(L, names):
    """Running order at the end of each lap: rows of Lap and each racer's position."""
    out = []
    for i, mk in enumerate(L["marks"]):
        order = sorted((j for j in range(len(names)) if mk[j] is not None), key=lambda j: mk[j])
        pos = {names[j]: p + 1 for p, j in enumerate(order)}
        out.append({"Lap": i + 1, **{n: pos.get(n) for n in names}})
    return out


def speeds(rec, names):
    """Top and average speed per racer, in the game's speed unit, from the v readings while the car was moving."""
    cols = None
    for s in rec["snapshots"]:
        if isinstance(s, dict) and isinstance(s.get("v"), list):
            cols = cols or [[] for _ in s["v"]]
            if len(s["v"]) == len(cols):
                for i, x in enumerate(s["v"]):
                    if isinstance(x, (int, float)) and x > 0.5:
                        cols[i].append(float(x))
    return [{"Racer": names[i] if i < len(names) else f"Racer {i + 1}", "Top speed": round(max(c), 1) if c else None, "Average speed": round(sum(c) / len(c), 1) if c else None} for i, c in enumerate(cols or [])]


def speed_trace(rec, idxs, every=15):
    """Downsampled speed per tick for a few racers: list of dicts {Time, name: speed}."""
    rate = float((rec.get("hello") or {}).get("tickRate") or 30) or 30.0
    nm = {r["idx"]: r["name"] for r in racers(rec)}
    snaps = sorted((s for s in rec["snapshots"] if isinstance(s, dict) and isinstance(s.get("v"), list) and "tick" in s), key=lambda s: s["tick"])
    if not snaps:
        return []
    t0 = snaps[0]["tick"]
    return [{"Time": round((s["tick"] - t0) / rate, 1), **{nm.get(i, f"Racer {i + 1}"): s["v"][i] for i in idxs if i < len(s["v"])}} for k, s in enumerate(snaps) if k % every == 0]


def results(rec, names):
    fin = rec.get("finish") or {}
    rows = []
    for r in fin.get("results") or []:
        if not isinstance(r, dict):
            continue
        i = r.get("racerIdx")
        rows.append({"Pos": r.get("finishPos"), "Racer": names[i] if isinstance(i, int) and i < len(names) else f"Racer {i}", "Best lap": r.get("bestLap"),
                     "Gap to winner": r.get("gapToWinner"), "Stops": r.get("stops"), "DNF": ("yes" + (f" ({r['dnfReason']})" if r.get("dnfReason") else "")) if r.get("dnf") else ""})
    return sorted(rows, key=lambda x: (x["Pos"] is None, x["Pos"] if x["Pos"] is not None else 0))


def events(rec, names):
    rate = float((rec.get("hello") or {}).get("tickRate") or 30) or 30.0
    out = []
    for e in rec.get("events") or []:
        if not isinstance(e, dict):
            continue
        i, j = e.get("racerIdx"), e.get("racerIdx2")
        nm = lambda x: names[x] if isinstance(x, int) and 0 <= x < len(names) else ""
        out.append({"Time": round(float(e.get("t", 0)) / rate, 1) if isinstance(e.get("t"), (int, float)) else None, "Event": e.get("type"), "Racer": nm(i), "With": nm(j), "Detail": str(e.get("text") or e.get("reason") or "")[:80]})
    return out


def builds(rec):
    """[(racer name, parsed build)] for every racer: car parts by group, pit and driver attributes, cards (see pll_build)."""
    out = []
    for i, r in enumerate((rec.get("hello") or {}).get("racers") or []):
        raw = r if isinstance(r, dict) else {}
        f = _flat(raw)
        name = next((str(raw[k]) for k in ("handle", "name", "driver", "displayName", "username") if raw.get(k)), f"Racer {i + 1}")
        out.append((name, PB.parse(raw)))
    import pll_merge as PM   # every driver whose own setup was recorded (one, or several when recordings were combined)
    for p in PM.perspectives(rec):
        i = p["idx"]
        if not (isinstance(p.get("youStats"), dict) and 0 <= i < len(out)):
            continue
        mine, base = PB.parse(p["youStats"]), out[i][1]
        for k, v in mine.items():
            if k == "Unread":
                base["Unread"].update({f"youStats.{a}": b for a, b in v.items()})
            elif isinstance(v, dict):
                for a, b in v.items():
                    base[k].setdefault(a, b)
            elif v:
                base[k] = list(dict.fromkeys(base[k] + v))
    return out


def structure(rec):
    """Field names the recording holds, for checking what the game sends."""
    h = rec.get("hello") or {}
    snap = next((s for s in rec["snapshots"] if "wear" in s or "hp" in s), rec["snapshots"][0] if rec["snapshots"] else {})
    return {"hello keys": sorted(h.keys()), "racer keys": sorted((h.get("racers") or [{}])[0].keys()) if h.get("racers") else [], "snapshot keys": sorted(snap.keys()),
            "event types": sorted({str(e.get("type")) for e in rec.get("events") or [] if isinstance(e, dict)}), "snapshots": len(rec["snapshots"])}


def sheet_rows(rec, owner, stamp, race_id=""):
    """One row per racer for the PLL Telemetry tab: race, result, lap times and the build as JSON."""
    import pll_merge as PM
    rs = racers(rec)
    names = [r["name"] for r in rs]
    L = laps(rec)
    res = {r["Racer"]: r for r in results(rec, names)}
    sp = {r["Racer"]: r for r in speeds(rec, names)}
    h = rec.get("hello") or {}
    out = []
    bl = dict(builds(rec))
    for r in rs:
        n = r["idx"]
        lt = [row[n] for row in L["times"]] if L else []
        rr = res.get(r["name"], {})
        best = min((x for x in lt if x), default=None)
        out.append([stamp, owner, rec.get("recordedAt", ""), str((h.get("track") or {}).get("name") or (h.get("track") or {}).get("id") or ""), h.get("laps", ""), "yes" if h.get("ranked") else "",
                    r["name"], "me" if n in {p["idx"] for p in PM.perspectives(rec)} or h.get("myIdx") == n else "", rr.get("Pos", ""), rr.get("Best lap", best if best is not None else ""), rr.get("Gap to winner", ""), rr.get("Stops", ""),
                    sp.get(r["name"], {}).get("Top speed", ""), " | ".join("" if x is None else f"{x:.3f}" for x in lt),
                    json.dumps({k: v for k, v in r.items() if k not in ("idx", "name")}, ensure_ascii=False)[:2000],
                    *[PB.line(bl.get(r["name"], {}), g) for g in ("Engine", "Handling", "Aero", "Reliability", "Pit", "Driver")], ", ".join((bl.get(r["name"]) or {}).get("Cards", [])), race_id])
    return out


SHEET_HEADER = ["Logged", "Owner", "Recorded", "Track", "Laps", "Ranked", "Racer", "Me", "Finish", "Best lap", "Gap to winner", "Stops", "Top speed", "Lap times (s)", "Build", "Engine build", "Handling build", "Aero build", "Reliability build", "Pit build", "Driver attributes", "Cards", "Race ID"]
