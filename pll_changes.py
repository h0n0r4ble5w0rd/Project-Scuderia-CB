"""Card and stat change tracking (pure): compare today's Skills / Sponsors tables with the last snapshot and describe what the game changed."""
from __future__ import annotations

import json


def snapshot(rows, key_cols=("Name", "Rarity")):
    """list of row dicts -> {"Name|Rarity": {column: value as text}}. Rows with no name are ignored."""
    out = {}
    for r in rows or []:
        parts = [str(r.get(c, "")).strip() for c in key_cols]
        if not parts[0]:
            continue
        out["|".join(parts)] = {k: str(v).strip() for k, v in r.items() if k not in key_cols and str(k).strip()}
    return out


def diff(old, new):
    """-> list of (key, kind, detail). kind is Added, Removed or Changed; detail lists 'column: old to new' for a change. Both None-safe: no old snapshot means no changes (a baseline)."""
    if not old:
        return []
    out = []
    for k in sorted(set(old) | set(new)):
        if k not in old:
            out.append((k, "Added", ""))
        elif k not in new:
            out.append((k, "Removed", ""))
        else:
            # a blank cell that gets a value is somebody filling the sheet in, not the game changing a card
            ch = [f"{c}: {old[k].get(c, '')} to {new[k].get(c, '')}" for c in sorted(set(old[k]) | set(new[k])) if old[k].get(c, "") != new[k].get(c, "") and old[k].get(c, "") != ""]
            if ch:
                out.append((k, "Changed", "; ".join(ch)))
    return out


def dumps(snap):
    return json.dumps(snap, sort_keys=True, separators=(",", ":"))


def loads(text):
    try:
        v = json.loads(text)
        return v if isinstance(v, dict) else None
    except Exception:
        return None


CELL = 40000   # a sheet cell holds at most 50,000 characters


def pack(saved, now, size=CELL):
    """{table: snapshot text} -> rows [table, piece, saved, piece number], one row per piece of at most `size` characters, so a big table never overflows a cell."""
    rows = []
    for table, text in saved.items():
        text = text or ""
        pieces = [text[i:i + size] for i in range(0, len(text), size)] or [""]
        rows += [[table, p, now, n] for n, p in enumerate(pieces)]
    return rows


def unpack(rows):
    """The rows written by pack (or the older one-row-per-table layout, piece number blank) -> {table: snapshot text}."""
    parts = {}
    for i, r in enumerate(rows or []):
        if not r or not str(r[0]).strip():
            continue
        try:
            n = int(r[3]) if len(r) > 3 and str(r[3]).strip() != "" else 0
        except ValueError:
            n = 0
        parts.setdefault(str(r[0]).strip(), []).append((n, i, r[1] if len(r) > 1 else ""))
    return {t: "".join(p[2] for p in sorted(v)) for t, v in parts.items()}
