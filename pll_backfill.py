"""Fill the extra run columns (Car model ... Tank) on run rows that were written before they were tracked, by re-reading the stored recording of the same race.
Pure functions; the app's admin button does the sheet reads and writes."""
import pll_merge as PM
import pll_testloop as TL

EXTRA_START = 47            # column AV (0-based): Car model, the first extra column
EXTRA_END = EXTRA_START + len(TL.EXTRA_HEADER)


def candidates(recs):
    """recs = [(short id, recording)] in upload order -> {short id: run rows}: from the recording alone and from it merged with the recording before or after it (a race another
    driver recorded too holds that driver's run under this race number)."""
    out = {}
    for i, (s, rec) in enumerate(recs):
        out.setdefault(s, []).extend(TL.run_rows(rec, s))
        for j in (i - 1, i + 1):
            if 0 <= j < len(recs):
                try:
                    out[s].extend(TL.run_rows(PM.merge(rec, recs[j][1]), s))
                except Exception:
                    pass
    return out


def plan(values, cand):
    """The tab's values (header first) -> [(sheet row number, 22 extra cells)] for each run row whose Car model is blank and whose race has a recording holding a run with the same fastest lap."""
    if not values:
        return []
    head = [str(h).strip() for h in values[0]]
    col = {h: i for i, h in enumerate(head)}
    if "Car model" not in col or "Race ID" not in col or "Fastest Lap" not in col:
        return []
    get = lambda r, n: str(r[col[n]]).strip() if col[n] < len(r) else ""
    out = []
    for n, r in enumerate(values[1:], start=2):
        if not r or not get(r, "Run #") or get(r, "Car model"):
            continue
        fl = TL._f(get(r, "Fastest Lap"))
        hit = [x for x in cand.get(get(r, "Race ID"), []) if fl is not None and x["fastest"] is not None and abs(fl - x["fastest"]) < 0.002]
        if hit:
            out.append((n, TL.tail_cells(hit[0])[len(TL.TAIL_HEADER) - len(TL.EXTRA_HEADER):]))
    return out
