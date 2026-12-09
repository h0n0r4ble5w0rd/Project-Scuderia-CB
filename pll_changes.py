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
            ch = [f"{c}: {old[k].get(c, '')} to {new[k].get(c, '')}" for c in sorted(set(old[k]) | set(new[k])) if old[k].get(c, "") != new[k].get(c, "")]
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
