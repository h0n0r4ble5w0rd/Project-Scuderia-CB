"""Race recordings sent from the recorder script to a Google Sheet tab, and read back by the app. No streamlit imports.
The recorder (through a small Google Apps Script) writes the gzipped recording as base64 text in pieces of at most CHUNK characters, one row per piece.
Rows: Race ID | Part | Parts | Uploaded | Label | Data."""
import base64
import gzip

CHUNK = 45000          # a cell holds 50,000 characters
HEADER = ["Race ID", "Part", "Parts", "Uploaded (UTC)", "Label", "Data", "Short ID"]
MAX_BYTES = 40_000_000  # refuse to unpack more than this


def split(b64, size=CHUNK):
    return [b64[i:i + size] for i in range(0, len(b64), size)] or [""]


def index(rows, shorts=None):
    """From the rows without their Data column (header first) -> newest first list of
    {id, short, uploaded, label, parts, first, last, complete}; first/last are sheet row numbers (1-based, header is row 1).
    shorts = the Short ID column (G) in the same row order, header first; short is "" for races uploaded before numbers existed."""
    out = {}
    for n, r in enumerate(rows[1:], start=2):
        if not r or not str(r[0]).strip():
            continue
        r = list(r) + [""] * (5 - len(r))
        sh = str((shorts[n - 1][0] if shorts and n - 1 < len(shorts) and shorts[n - 1] else "") or "").strip()
        e = out.setdefault(r[0], {"id": r[0], "short": sh, "uploaded": r[3], "label": r[4], "parts": int(str(r[2]) or 0) if str(r[2]).isdigit() else 0, "first": n, "last": n, "seen": 0})
        e["short"] = e["short"] or sh
        e["last"] = max(e["last"], n)
        e["first"] = min(e["first"], n)
        e["seen"] += 1
    done = []
    for e in out.values():
        e["complete"] = e["parts"] > 0 and e["seen"] == e["parts"] and e["last"] - e["first"] + 1 == e["parts"]
        done.append(e)
    return sorted(done, key=lambda e: e["uploaded"], reverse=True)


def decode(pieces):
    """The base64 pieces (in order) -> the recording's bytes (gunzipped when it is gzip)."""
    raw = base64.b64decode("".join(pieces), validate=False)
    if raw[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=__import__("io").BytesIO(raw)) as g:
            data = g.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("The recording is too large to open.")
        return data
    return raw


def encode(obj):
    """A recording (dict) -> gzipped base64 text, rounded like the recorder does, ready for split()."""
    import json
    raw = json.dumps(obj, separators=(",", ":"), default=str).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, 9)).decode("ascii")
