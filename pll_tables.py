"""Standings and team tables drawn as styled HTML: medal chips for the top three, team colour pills, and a small bar under the numbers where lower is better
(a longer bar is a better value). Pure functions, no streamlit; every cell is escaped, and the result is a single line so markdown never reads it as code.
The look (colours, spacing) comes from the page's CSS classes (.ptw, .ptbl, .rk, .tm, .pb), which follow the logged-in team's theme."""
import html
import math

import pll_charts as CH

RANK_COLS = {"#", "Rank", "Pair rank", "Alliance rank", "Alliance pair rank"}
NAME_COLS = {"Driver", "Driver A", "Driver B", "Partner", "Best driver (Daily)", "Best driver"}
TEAM_COLS = {"Team"}
BAR_COLS = {"Composite", "Avg composite", "Median composite", "Team composite", "Daily AVG", "Median Daily average", "Best Daily average"}   # lower is better for all of them
FORMATS = {"Composite": "{:.2f}", "Avg composite": "{:.2f}", "Daily AVG": "{:.1f}", "Ballast": "{:.2f}", "Daily Skill": "{:.1f}", "Ladder Skill": "{:.2f}", "Vej": "{:.1f}",
           "Spread": "{:.2f}", "Median composite": "{:.2f}", "Team composite": "{:.2f}", "Median Daily average": "{:.1f}", "Best Daily average": "{:.1f}", "Tier gap": "{:.0f}"}
MEDALS = {"🥇": 1, "🥈": 2, "🥉": 3}
STAR = " ⭐"


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(f) or math.isinf(f)) else f


def _blank(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() in ("", "None", "nan", "<NA>", "NaT")


def rank_of(v):
    """1, 2, 3 ... from a rank cell (a number, '4', or a medal emoji); None when it is not a rank."""
    if str(v).strip() in MEDALS:
        return MEDALS[str(v).strip()]
    f = _num(v)
    return int(f) if f is not None and f >= 1 else None


def _rank_cell(v):
    r = rank_of(v)
    if r is None:
        return '<span class="mute">–</span>'
    cls = {1: " g", 2: " s", 3: " b"}.get(r, "")
    return f'<span class="rk{cls}">{r}</span>'


def _team_cell(v):
    t = str(v).strip()
    if _blank(v):
        return '<span class="mute">–</span>'
    return f'<span class="tm" style="--c:{CH.team_color(t)}">{html.escape(t)}</span>'


def _name_cell(v):
    t = str(v)
    star = t.endswith(STAR)
    t = t[:-len(STAR)] if star else t
    if _blank(t):
        return '<span class="mute">–</span>'
    return f'<b>{html.escape(t)}</b>' + ('<span class="you" title="Your driver">⭐</span>' if star else "")


def table_html(df, own_tint=True):
    """A DataFrame as one styled table. Column kinds come from the column names (rank, team, name, bar columns, other numbers); a row with a Team gets that team's colour on its left edge."""
    cols = [str(c) for c in df.columns]
    colors = []
    if "Team" in cols:
        colors = [CH.team_color(t) for t in df["Team"]]
    ranges = {}
    for c in cols:
        if c in BAR_COLS:
            vals = [x for x in (_num(v) for v in df[c]) if x is not None]
            if vals:
                ranges[c] = (min(vals), max(vals))
    head = "".join(f'<th class="{"c" if c in RANK_COLS else "n" if c in FORMATS else ""}">{html.escape(c)}</th>' for c in cols)
    rows = []
    for i, (_, r) in enumerate(df.iterrows()):
        cells = []
        mine = own_tint and any(str(r[c]).endswith(STAR) for c in cols if c in NAME_COLS)
        edge = f' style="--c:{colors[i]}"' if colors else ""
        for c in cols:
            v = r[c]
            if c in RANK_COLS:
                cells.append(f'<td class="c">{_rank_cell(v)}</td>')
            elif c in TEAM_COLS:
                cells.append(f"<td>{_team_cell(v)}</td>")
            elif c in NAME_COLS:
                cells.append(f"<td>{_name_cell(v)}</td>")
            elif c in FORMATS or (_num(v) is not None and not isinstance(v, str)):
                x = _num(v)
                if x is None:
                    cells.append('<td class="n"><span class="mute">–</span></td>')
                    continue
                text = FORMATS[c].format(x) if c in FORMATS else (f"{x:,.0f}" if x == int(x) else f"{x:g}")
                if c in ranges:
                    lo, hi = ranges[c]
                    share = 1.0 if hi == lo else 1 - (x - lo) / (hi - lo)   # the lowest value gets the full bar
                    cells.append(f'<td class="n"><span class="pv">{text}</span><span class="pb"><i style="width:{max(6, round(share * 100))}%"></i></span></td>')
                else:
                    cells.append(f'<td class="n"><span class="pv">{text}</span></td>')
            elif _blank(v):
                cells.append('<td><span class="mute">–</span></td>')
            else:
                cells.append(f"<td>{html.escape(str(v))}</td>")
        klass = ' class="mine"' if mine else ""
        rows.append(f"<tr{klass}{edge}>" + "".join(cells) + "</tr>")
    return f'<div class="ptw"><table class="ptbl"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
