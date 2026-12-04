"""Pit Lane Legends assistant: password-locked Streamlit app on top of the PLLTrack / PLLStats Google Sheets."""
import datetime as dt
import hashlib
import hmac
import json
import os

import pandas as pd
import streamlit as st

import pll_logic as L

st.set_page_config(page_title="PLL Assistant", page_icon="🏁", layout="wide")

TEAMS = ["Edge", "BMW", "Carbon", "Ferrari"]
PAIR_BLOCKS = {"Edge": (7, 14), "BMW": (18, 25), "Carbon": (29, 36), "Ferrari": (40, 47)}  # 1-based data rows on Pairs
STAT_COLS = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]
MODES = ["Daily", "Ladder", "Vej", "Ranked", "Other"]
RARITIES = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"]
RARITY_ICON = {"Bronze": "🟤", "Silver": "⚪", "Gold": "🟡", "Platinum": "🔷", "Diamond": "💎"}
STATUS_ICON = {"Locked": "🔒 Locked", "Active (part strength)": "🟡 Active", "Full": "🟢 Full"}
NUM_CFG = {
    "Composite": st.column_config.NumberColumn("Composite", format="%.2f"),
    "Avg composite": st.column_config.NumberColumn("Avg composite", format="%.2f"),
    "Daily AVG": st.column_config.NumberColumn("Daily AVG", format="%.1f"),
    "Ladder Skill": st.column_config.NumberColumn("Ladder Skill", format="%.2f"),
    "Vej": st.column_config.NumberColumn("Vej", format="%.1f"),
    "Spread": st.column_config.NumberColumn("Spread", format="%.2f"),
    "Coins": st.column_config.NumberColumn("Coins", format="%d"),
}
THEMES = {
    "Edge": dict(bg="#0B2E22", text="#F2F4F8", hero_bg="#1E8E3E", hero_text="#FFFFFF", card="#12402F", border="#1E6B4A", accent="#2ECC71"),
    "BMW": dict(bg="#0A3A7A", text="#FFFFFF", hero_bg="#D4AF37", hero_text="#1A1A1A", card="#0F4A9A", border="#2F66B3", accent="#D4AF37"),
    "Ferrari": dict(bg="#B00000", text="#FFFFFF", hero_bg="#FFD200", hero_text="#1A1A1A", card="#C41A1A", border="#E04040", accent="#FFD200"),
    "Carbon": dict(bg="#0A0A0A", text="#F2F4F8", hero_bg="#D00000", hero_text="#FFFFFF", card="#171717", border="#2E2E2E", accent="#D00000"),
    "admin": dict(bg="#0E1117", text="#F2F4F8", hero_bg="linear-gradient(90deg,#E10600 0%,#7A0300 100%)", hero_text="#FFFFFF", card="#161B26", border="#2A3142", accent="#E10600"),
}
SITE = "https://racing.mdesigns.dk/leaderboard"


def css(role):
    t = THEMES.get(role, THEMES["admin"])
    return f"""<style>
.stApp{{background:{t['bg']};color:{t['text']}}}
[data-testid="stHeader"]{{background:transparent}}
[data-testid="stSidebar"]{{background:{t['card']}}}
.block-container{{padding-top:1.6rem;max-width:1200px}}
.stApp [data-testid="stMarkdownContainer"] *,.stApp [data-testid="stCaptionContainer"] *,.stApp [data-testid="stWidgetLabel"] *,
.stApp [data-testid="stMetricLabel"] *,.stApp [data-testid="stMetricValue"] *,.stApp [data-testid="stMetricDelta"] *,
.stApp .stTabs [data-baseweb="tab"] p{{color:{t['text']}}}
[data-testid="stMetric"]{{background:{t['card']};border:1px solid {t['border']};border-radius:12px;padding:12px 16px}}
.stTabs [data-baseweb="tab"]{{font-weight:600;padding-left:14px;padding-right:14px}}
.stTabs [data-baseweb="tab-highlight"]{{background:{t['accent']}}}
.hero{{background:{t['hero_bg']};border-radius:14px;padding:14px 22px;margin-bottom:10px;display:flex;align-items:center;gap:16px}}
.hero img{{height:64px;width:64px;object-fit:contain;border-radius:10px}}
.stApp .hero h1,.stApp .hero p{{color:{t['hero_text']} !important;margin:0}}
.hero h1{{font-size:1.8rem}}
.hero p{{font-size:.95rem;opacity:.9}}
[data-testid="stDataFrame"]{{border-radius:10px;border:1px solid {t['border']}}}
.cgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin:6px 0 14px}}
.ccard{{background:{t['card']};border:1px solid {t['border']};border-radius:14px;padding:12px 14px}}
.ctop{{display:flex;justify-content:space-between;align-items:center;font-weight:700}}
.cpill{{font-size:.72rem;padding:2px 8px;border-radius:999px;font-weight:700;color:#fff}}
.cbar{{height:8px;background:rgba(127,127,127,.25);border-radius:6px;margin:8px 0 4px;overflow:hidden}}
.cbar>div{{height:100%;border-radius:6px}}
.cpct{{font-size:.78rem;opacity:.85}}
.cchips{{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}}
.cchip{{font-size:.78rem;padding:3px 8px;border-radius:8px;border:1px solid;font-weight:600}}
.cnext{{font-size:.78rem;opacity:.9}}
.cboost{{font-size:.74rem;opacity:.7;margin-top:4px}}
.ctags{{display:flex;gap:5px;margin:2px 0 6px}}
.ctag{{font-size:.7rem;padding:1px 7px;border-radius:6px;font-weight:700;background:{t['border']};color:inherit}}
.prow{{display:flex;align-items:center;gap:6px;font-size:.76rem;margin:2px 0}}
.prow .pn{{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.prow .pb{{width:64px;height:6px;border-radius:4px;background:{t['border']};overflow:hidden}}
.prow .pb div{{height:100%}}
.csec{{font-size:.7rem;text-transform:uppercase;letter-spacing:.06em;opacity:.65;margin-top:8px}}
</style>"""


def _data_uri(path):
    import base64
    import mimetypes

    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def local_asset(folder, key):
    from pathlib import Path

    base = Path(__file__).parent / "assets" / folder
    if base.exists():
        for f in base.iterdir():
            if f.stem.lower() == key.lower() and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".svg", ".webp"):
                return _data_uri(f)
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def site_images():
    """Best-effort: every <img> on the leaderboard page as (absolute url, alt text)."""
    import re
    import urllib.request
    from urllib.parse import urljoin

    try:
        req = urllib.request.Request(SITE, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore")
    except Exception:
        return []
    out = []
    for tag in re.findall(r"<img\b[^>]*>", html, flags=re.I):
        src = re.search(r"""(?:data-src|src)=["']([^"']+)""", tag)
        alt = re.search(r"""alt=["']([^"']*)""", tag)
        if src and not src.group(1).startswith("data:"):
            out.append((urljoin(SITE, src.group(1)), alt.group(1) if alt else ""))
    return out


def _find(key, prefer):
    key = key.lower()
    hits = [(u, a) for u, a in site_images() if key in (u + " " + a).lower()]
    best = [h for h in hits if prefer in (h[0] + " " + h[1]).lower()]
    return (best or hits or [(None, "")])[0][0]


def fallback_logo(role):
    import base64

    t = THEMES.get(role, THEMES["admin"])
    fill = t["accent"]
    txt = "PL" if role == "admin" else role[:2].upper()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="{fill}" stroke="#fff" stroke-width="3"/>'
           f'<text x="32" y="40" font-size="22" font-weight="700" text-anchor="middle" fill="#fff" font-family="sans-serif">{txt}</text></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def team_logo(role):
    if role == "admin":
        return fallback_logo(role)
    return local_asset("logos", role) or _find(role, "logo") or fallback_logo(role)


def car_image(name):
    return local_asset("cars", name) or _find(name, "car")


def level_cfg(top):
    return {"Level": st.column_config.ProgressColumn("Level", min_value=0, max_value=top, format="%d")}


# ---------------------------------------------------------------- secrets + login
def secrets_ok() -> bool:
    """Show a plain-language diagnosis (never any values) if required secrets are missing."""
    try:
        found = list(st.secrets.keys())
    except Exception as e:
        print("SECRETS PARSE ERROR:", str(e)[:300], flush=True)
        found = None
    has_gcp = found is not None and ("gcp_service_account_json" in found or "gcp_service_account" in found)
    if found is not None and "passwords" in found and "app" in found and has_gcp:
        return True
    st.error("The app is not configured yet. Tell the admin.")
    print("SECRETS PROBLEM: sections found =", found, "| required = passwords, app, gcp_service_account_json", "| cwd =", os.getcwd(), flush=True)
    return False


def check_password(role: str, password: str) -> bool:
    stored = st.secrets["passwords"].get(role)
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
    return hmac.compare_digest(test, digest)


def login():
    if st.session_state.get("role"):
        return True
    st.markdown(css("admin"), unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        st.markdown('<div class="hero"><h1>🏁 PLL Assistant</h1><p>Pit Lane Legends team hub</p></div>', unsafe_allow_html=True)
        with st.form("login"):
            role = st.selectbox("Team", TEAMS + ["admin"])
            pw = st.text_input("Password", type="password")
            go = st.form_submit_button("Log in", type="primary", width="stretch")
    if go:
        fails = st.session_state.get("fails", 0)
        if fails >= 5:
            st.error("Too many attempts. Reload the page in a few minutes.")
        elif check_password(role, pw):
            st.session_state["role"] = role
            st.session_state["fails"] = 0
            st.rerun()
        else:
            st.session_state["fails"] = fails + 1
            st.error("Wrong password.")
    return False


# ---------------------------------------------------------------- data
@st.cache_resource
def client():
    import gspread

    if "gcp_service_account_json" in st.secrets:
        info = json.loads(st.secrets["gcp_service_account_json"])
    else:
        info = dict(st.secrets["gcp_service_account"])
    return gspread.service_account_from_dict(info)


def to_df(grid, header_row=0):
    if not grid:
        return pd.DataFrame()
    cols = [str(c) for c in grid[header_row]]
    if len(grid) <= header_row + 1:
        return pd.DataFrame(columns=cols)
    width = len(cols)
    rows = [(r + [""] * width)[:width] for r in grid[header_row + 1:]]
    return pd.DataFrame(rows, columns=cols)


@st.cache_data(ttl=300, show_spinner="Reading sheets...")
def load():
    gc = client()
    track = gc.open_by_key(st.secrets["app"]["PLLTRACK_ID"])
    stats = gc.open_by_key(st.secrets["app"]["PLLSTATS_ID"])

    ovr = to_df(track.worksheet("OVR").get_values("A1:K100", value_render_option="UNFORMATTED_VALUE"))
    ovr = ovr[ovr["Driver"].astype(str).str.strip() != ""].copy()
    for c in ["Daily AVG", "Ballast", "Daily Skill", "Ladder Skill", "Vej", "Composite", "Rank", "Tier"]:
        ovr[c] = pd.to_numeric(ovr[c], errors="coerce")
    teams = to_df(track.worksheet("Teams").get_values("A4:I8"))
    pairs_raw = track.worksheet("Pairs").get_values("F1:O47")
    syn = to_df(track.worksheet("Synergy").get_values("A4:E100"))
    syn = syn[syn["Driver 1"].astype(str).str.strip() != ""]

    drivers = to_df(stats.worksheet("Driver").get_values("A1:I60"))
    drivers = drivers[drivers["Driver"].astype(str).str.strip() != ""]
    car = to_df(stats.worksheet("Car").get_values("A1:Z60"))
    car = car[car["Driver"].astype(str).str.strip() != ""]
    costs = L.parse_costs(stats.worksheet("Car").get_values("AA1:AJ60"))
    skills = to_df(stats.worksheet("Skills").get_values("A1:W400"))
    skills = skills[skills["Name"].astype(str).str.strip() != ""]
    sponsors = to_df(stats.worksheet("Sponsors").get_values("A1:G200"))
    sponsors = sponsors[sponsors["Name"].astype(str).str.strip() != ""]
    ranked = to_df(stats.worksheet("Ranked").get_values("A1:V60"))
    ranked = ranked[ranked["Map"].astype(str).str.strip() != ""]
    log = to_df(stats.worksheet("Loadout Log").get_values("A1:J2000"))
    log = log[log["Driver"].astype(str).str.strip() != ""] if not log.empty else log
    try:  # which of E/H/A/R each combo improves, kept in the sheet so it can be edited there
        assign = {r[0].strip(): "".join(ch for ch in r[1].upper() if ch in "EHAR")
                  for r in stats.worksheet("Combo Assignments").get_values("A2:B60") if len(r) > 1 and r[0].strip()}
    except Exception:
        assign = {}
    return dict(ovr=ovr, teams=teams, pairs=pairs_raw, syn=syn, drivers=drivers, car=car, costs=costs,
                skills=skills, sponsors=sponsors, ranked=ranked, log=log, assign=assign)


def pairs_for(team, raw):
    lo, hi = PAIR_BLOCKS[team]
    cols = ["Pair", "Rank A", "Rank B", "Driver A", "Driver B", "Avg composite", "Spread", "Tier gap", "Ladder overlap", "Known synergy"]
    rows = []
    for r in raw[lo - 1:hi]:
        r = list(r) + [""] * (10 - len(r))
        if str(r[3]).strip():
            rows.append(r[:10])
    return pd.DataFrame(rows, columns=cols)


def append_row(sheet_key, tab, row):
    ss = client().open_by_key(st.secrets["app"][sheet_key])
    ss.worksheet(tab).append_row(row, value_input_option="USER_ENTERED")
    load.clear()


# ---------------------------------------------------------------- sections
def is_admin() -> bool:
    return st.session_state.get("role") == "admin"


def car_parts(d):
    return [c for c in d["car"].columns if c not in ("Driver", "Team")]


def car_levels(d, name):
    r = d["car"][d["car"]["Driver"] == name]
    if r.empty:
        return None
    r = r.iloc[0]
    vals = {p: str(r[p]).strip() for p in car_parts(d)}
    if all(v == "" for v in vals.values()):
        return None
    return {p: int(L.num(v)) for p, v in vals.items()}


def driver_stats(d, name):
    r = d["drivers"][d["drivers"]["Driver"] == name]
    if r.empty:
        return {}, ""
    r = r.iloc[0]
    stats = {s: int(L.num(r[s])) for s in STAT_COLS if str(r[s]).strip() != ""}
    return stats, str(r.get("Level", ""))


def team_of(d, name):
    r = d["drivers"][d["drivers"]["Driver"] == name]
    return r.iloc[0]["Team"] if not r.empty else ""


def save_error(e):
    st.error(f"Could not save: {e}" if is_admin() else "Could not save right now. Tell your team lead.")


def _row_for(ws_vals, name, what):
    rows = [i for i, r in enumerate(ws_vals) if i > 0 and r and r[0] == name]
    if len(rows) != 1:
        raise ValueError(f"Expected one {what} row for {name}, found {len(rows)}")
    return rows[0] + 1


def write_car(name, levels):
    """Write part levels into the driver's row on the Car tab (columns C:Z only). Pass only parts that changed."""
    from gspread.utils import rowcol_to_a1

    ws = client().open_by_key(st.secrets["app"]["PLLSTATS_ID"]).worksheet("Car")
    vals = ws.get_values("A1:Z80")
    hdr = vals[0]
    r = _row_for(vals, name, "Car")
    updates = [{"range": rowcol_to_a1(r, hdr.index(p) + 1), "values": [[int(v)]]} for p, v in levels.items() if p in hdr]
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    load.clear()


def write_driver(name, stats, level):
    """Write the six driver stats and level into the driver's row on the Driver tab (columns C:I)."""
    ws = client().open_by_key(st.secrets["app"]["PLLSTATS_ID"]).worksheet("Driver")
    vals = ws.get_values("A1:I80")
    r = _row_for(vals, name, "Driver")
    ws.update(range_name=f"C{r}:I{r}", values=[[int(stats[s]) for s in STAT_COLS] + [int(level)]], value_input_option="USER_ENTERED")
    load.clear()


def plans_for(name):
    """Saved plans for a driver as (sheet row number, dict) pairs, newest last."""
    try:
        grid = client().open_by_key(st.secrets["app"]["PLLSTATS_ID"]).worksheet("Car Plans").get_values("A1:K1000")
    except Exception:
        return []
    out = []
    for i, r in enumerate(grid[1:], start=2):
        r = list(r) + [""] * (11 - len(r))
        if r[2] == name and r[3] and r[3] != "Applied to Car tab":
            out.append((i, {"Date": r[0], "Plan name": r[3], "Total": r[4], "Levels": r[6], "Notes": r[8], "Status": r[9] or "Saved", "Updated": r[10]}))
    return out


def save_plan(name, team, pname, total, pts, levels_txt, active, notes, status):
    """Update the driver's plan with this name in place, or add a new row."""
    ws = client().open_by_key(st.secrets["app"]["PLLSTATS_ID"]).worksheet("Car Plans")
    today = str(dt.date.today())
    row = [today, team, name, pname, total, pts, levels_txt, active, notes, status, today]
    match = [r for r, pl in plans_for(name) if pl["Plan name"] == pname]
    if match:
        ws.update(range_name=f"A{match[-1]}:K{match[-1]}", values=[row], value_input_option="USER_ENTERED")
        return "updated"
    ws.append_row(row, value_input_option="USER_ENTERED")
    return "added"


def combo_board(d, levels, compare=None, title=None):
    """Card grid: one card per car combo with status, strength, base upgrades of each part and the cheapest next step."""
    import html

    if title:
        st.markdown(f"**{title}**")
    cards = []
    now = {c["name"]: c for c in L.combo_status(compare, d["costs"]["combos"])} if compare else {}
    for c in L.combo_status(levels, d["costs"]["combos"]):
        s = c["strength"]
        color = "#2E9E5B" if c["status"] == "Full" else "#E0A100" if c["status"].startswith("Active") else "#C0392B"
        label = {"Full": "FULL", "Locked": "LOCKED"}.get(c["status"], "ACTIVE")
        cats = L.combo_categories(c["name"], c["parts"], d.get("assign"))
        tags = "".join(f'<span class="ctag" title="{L.CATEGORY[x]}">{x}</span>' for x in cats)
        # Base improvement of each part: its own level out of 10 (Mains can pass 10 with dev upgrades).
        rows, by_cat = "", {}
        for pt in c["parts"]:
            lv = levels[pt]
            cc = "#2E9E5B" if lv >= 10 else "#E0A100" if lv >= 5 else "#C0392B"
            cat = L.PART_CAT.get(pt, "")
            by_cat.setdefault(cat, []).append(min(lv, 10))
            extra = f" +{lv - 10} dev" if lv > 10 else ""
            was = ""
            if compare and compare.get(pt, lv) != lv:
                was = f" (was {compare[pt]})"
            rows += (f'<div class="prow"><span class="pn">{html.escape(pt)} <span class="cpct">{L.CATEGORY.get(cat, "")}</span></span>'
                     f'<span class="pb"><div style="width:{min(lv, 10) * 10}%;background:{cc}"></div></span>'
                     f'<span style="color:{cc};font-weight:700">{lv}{extra}{was}</span></div>')
        base = " · ".join(f"{L.CATEGORY.get(k, k)} base {sum(v) * 10 // len(v)}%" for k, v in by_cat.items())
        if c["lowest"] >= 10:
            nxt = "Complete: every part is at 10"
        else:
            tgt = 5 if c["lowest"] < 5 else c["lowest"] + 1
            low = [pt for pt in c["parts"] if levels[pt] < tgt]
            cost = sum(L.coin_cost(d["costs"], L.part_group(pt), levels[pt], tgt if tgt == 5 else levels[pt] + 1) for pt in low)
            nxt = ("Unlock: " if tgt == 5 else "Next: ") + ", ".join(f"{pt} {levels[pt]}→{tgt if tgt == 5 else levels[pt] + 1}" for pt in low) + f" · {cost:,.0f} coins"
            nxt += f" → combo {min(100, tgt * 10)}%"
        delta = ""
        if c["name"] in now and now[c["name"]]["strength"] != s:
            delta = f' <span class="cpct">(was {now[c["name"]]["strength"]}%)</span>'
        cards.append(
            f'<div class="ccard"><div class="ctop"><span>{html.escape(c["name"])}</span><span class="cpill" style="background:{color}">{label}</span></div>'
            f'<div class="cbar"><div style="width:{s}%;background:{color}"></div></div><div class="cpct">Combo bonus at {s}% of full{delta}</div>'
            f'<div class="csec">Combo improves</div><div class="ctags">{tags}</div>'
            f'<div class="cboost">{html.escape(str(c["boosts"]))}</div>'
            f'<div class="csec">Base upgrades in this combo</div>{rows}<div class="cpct">{html.escape(base)}</div>'
            f'<div class="csec">Next step</div><div class="cnext">{html.escape(nxt)}</div></div>')
    st.markdown('<div class="cgrid">' + "".join(cards) + "</div>", unsafe_allow_html=True)
    st.caption("Base: each part's own level (out of 10) improves its category whether or not the combo is active. "
               "Combo bonus: lowest part level x 10% of full (level 5 = 50%, level 10 = 100%), unlocked once every part is at 5. "
               "E = Engine, H = Handling, A = Aero, R = Reliability. The categories come from the Combo Assignments tab.")


def stats_block(d, name):
    """Driver settings: the six driver stats as bars, with the weakest flagged."""
    stats, level = driver_stats(d, name)
    st.markdown("**Driver settings**")
    if not stats:
        st.caption("No driver stats on file for this driver.")
        return
    df = pd.DataFrame({"Stat": list(stats), "Level": list(stats.values())})
    st.dataframe(df, hide_index=True, width="stretch", column_config=level_cfg(10))
    weak = [f"{s} {v}" for s, v in sorted(stats.items(), key=lambda kv: kv[1]) if v <= 5]
    st.caption((f"Driver level {level}. " if level else "") + ("Weakest stats (5 or below): " + ", ".join(weak) if weak else "No stat at 5 or below."))


def all_pairs(raw):
    frames = []
    for t in TEAMS:
        pr = pairs_for(t, raw)
        pr.insert(0, "Team", t)
        frames.append(pr)
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if df.empty:
        return df
    df = df[~df["Driver B"].astype(str).isin(["", "(unpaired)"])].copy()
    df["Avg composite"] = pd.to_numeric(df["Avg composite"], errors="coerce")
    df = df.sort_values("Avg composite").reset_index(drop=True)
    df.insert(0, "Pair rank", range(1, len(df) + 1))
    return df


def partner_map(pairs):
    m = {}
    for _, r in pairs.iterrows():
        m[r["Driver A"]] = (r["Driver B"], r["Pair rank"], r["Known synergy"])
        m[r["Driver B"]] = (r["Driver A"], r["Pair rank"], r["Known synergy"])
    return m


def profile_overview(d, name, pairs):
    levels = car_levels(d, name)
    o = d["ovr"][d["ovr"]["Driver"] == name]
    pm = partner_map(pairs).get(name) if not pairs.empty else None
    img = car_image(name)
    if img:
        ic, mc = st.columns([1, 3])
        ic.image(img, caption=f"{name}'s car", width="stretch")
    else:
        mc = st.container()
    m1, m2, m3, m4 = mc.columns(4)
    if o.empty:
        m1.metric("Rank", "-")
        m2.metric("Composite", "-")
        m3.metric("Daily AVG", "-")
    else:
        r = o.iloc[0]
        m1.metric("Rank", f"#{int(r['Rank'])}" if pd.notna(r["Rank"]) else "-")
        m2.metric("Composite", f"{r['Composite']:.2f}" if pd.notna(r["Composite"]) else "-")
        m3.metric("Daily AVG", f"{r['Daily AVG']:.1f}" if pd.notna(r["Daily AVG"]) else "-")
    m4.metric("Partner", pm[0] if pm else "-", delta=(f"Pair #{pm[1]}" if pm else None), delta_color="off")
    if pm and str(pm[2]) not in ("", "Not tested"):
        st.caption(f"Pair synergy: {pm[2]}")
    if is_admin() and not o.empty:
        st.dataframe(o[["Ladder Skill", "Vej", "Tier"]], hide_index=True, width="stretch", column_config=NUM_CFG)
    left, right = st.columns(2)
    with left:
        st.markdown("**Loadout**")
        lg = d["log"]
        mine = lg[lg["Driver"] == name] if not lg.empty else lg
        if mine is None or mine.empty:
            st.caption("No loadout logged yet. Add one in the Loadout tab.")
        else:
            last = mine.iloc[-1]
            st.markdown(f"{RARITY_ICON.get(last['Skill rarity'], '')} **{last['Skill']}** {last['Skill rarity']}  \n"
                        f"{RARITY_ICON.get(last['Sponsor rarity'], '')} **{last['Sponsor']}** {last['Sponsor rarity']}")
            st.caption(f"Logged {last['Date']}")
    with right:
        stats_block(d, name)
    st.markdown("**Car build**")
    if levels is None:
        st.caption("No car data on file. Enter it in the Car Planner tab.")
        return
    cols = st.columns(3)
    for col, (title, group, top) in zip(cols, [("Main", "Main", 20), ("Subs", "Sub", 10), ("Pit", "Pit", 10)]):
        parts = [p for p in levels if L.part_group(p) == group]
        with col:
            st.caption(title)
            st.dataframe(pd.DataFrame({"Part": parts, "Level": [levels[p] for p in parts]}), hide_index=True,
                         width="stretch", column_config=level_cfg(top), height=min(38 * (len(parts) + 1), 640))
    combo_board(d, levels, title="Combos")


def tab_planner(d, name):
    st.caption("Edit Current to match the real car: changes are written to the sheet automatically. Edit Target to plan and price upgrades. Mains can go to 20; levels above 10 are dev upgrades.")
    sheet_cur = car_levels(d, name)
    if sheet_cur is None:
        st.warning("No car data on file for this driver. Fill in the Current column; it is saved to the sheet as you go.")
        sheet_cur = {p: 0 for p in car_parts(d)}
    parts = list(sheet_cur)
    rec = L.recommend_combo_upgrades(d["costs"], sheet_cur, d["costs"]["combos"])
    st.markdown("**Recommended upgrades**")
    st.caption("Unlock means every listed part at 5. Complete means every part at 10. Cheapest first.")
    if rec:
        st.dataframe(pd.DataFrame(rec).drop(columns=["_parts", "_target"]).head(6), hide_index=True, width="stretch", column_config=NUM_CFG)
    else:
        st.caption("Every combo is complete.")
    stats_block(d, name)

    plans = plans_for(name)
    opts = ["Start fresh"] + [f"{pl['Plan name']} ({pl['Status']}, {pl['Updated'] or pl['Date']})" for _, pl in plans]
    pick = st.selectbox("Reopen a saved plan", opts, key=f"pl_open_{name}")
    reopened = plans[opts.index(pick) - 1][1] if pick != opts[0] else None
    srcs = ["My current car"] + [f"Combo: {r['Combo']} ({r['Step'].lower()})" for r in rec[:6]]
    src = st.selectbox("Start the targets from", srcs, key=f"pl_src_{name}", disabled=reopened is not None)
    start = dict(sheet_cur)
    if reopened:
        lv = L.parse_levels(reopened["Levels"])
        start = {p: lv.get(p, sheet_cur[p]) for p in parts}
    elif src.startswith("Combo: "):
        r = rec[srcs.index(src) - 1]
        start = L.targets_for_combo(sheet_cur, r["_parts"], r["_target"])
    base = pd.DataFrame({"Part": parts, "Group": [L.part_group(p) for p in parts], "Current": [sheet_cur[p] for p in parts], "Target": [start[p] for p in parts]})
    ed = st.data_editor(base, hide_index=True, width="stretch", key=f"plan_{name}_{pick}_{src}", disabled=["Part", "Group"],
                        column_config={"Current": st.column_config.NumberColumn(min_value=0, max_value=20, step=1),
                                       "Target": st.column_config.NumberColumn(min_value=0, max_value=20, step=1)})
    cur2 = dict(zip(ed["Part"], ed["Current"].fillna(0).astype(int)))
    tgt = dict(zip(ed["Part"], ed["Target"].fillna(0).astype(int)))
    bad = [p for p in parts if L.part_group(p) != "Main" and (cur2[p] > 10 or tgt[p] > 10)]
    if bad:
        st.error("Only Main parts (Engine, Handling, Aerodynamics, Reliability) go above level 10: " + ", ".join(bad))
        return

    # Changes to Current are written straight to the Car tab.
    changed = {p: cur2[p] for p in parts if cur2[p] != sheet_cur[p]}
    if changed:
        try:
            write_car(name, changed)
            st.toast(f"Car updated: {', '.join(f'{p} {v}' for p, v in changed.items())}")
            st.rerun()
        except Exception as e:
            save_error(e)
            return

    used_now = L.dev_used(d["costs"], cur2)
    with st.expander("Dev points (advanced)"):
        st.caption(f"Dev points are shared across the whole car (limit {L.DEV_CAP}). Each point costs the next price on the sheet's Dev list, "
                   "starting at 5,000 and rising by 400 per point. This is how many points the car has already spent.")
        made = st.number_input("Dev points already spent", 0, L.DEV_CAP, int(used_now), key=f"dev_made_{name}_{int(used_now)}")
    by_group, total, pts = L.plan_cost(d["costs"], cur2, tgt, dev_made=made)
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total coins", f"{total:,.0f}")
    m2.metric("Main", f"{by_group['Main']:,.0f}")
    m3.metric("Subs", f"{by_group['Sub']:,.0f}")
    m4.metric("Pit", f"{by_group['Pit']:,.0f}")
    m5.metric("Dev (11+)", f"{by_group['Dev']:,.0f}")
    st.caption(f"Dev points: {made:g} spent + {pts:g} in this plan = {made + pts:g} of {L.DEV_CAP}")
    if made + pts > L.DEV_CAP:
        st.error(f"This plan needs {made + pts:g} dev points but a car holds {L.DEV_CAP}. Lower a Main target.")
    br = L.plan_breakdown(d["costs"], cur2, tgt, dev_made=made)
    if br:
        st.markdown("**Cost of each upgrade in this plan**")
        st.dataframe(pd.DataFrame(br), hide_index=True, width="stretch", column_config={
            "Coins": st.column_config.NumberColumn("Coins", format="%d"), "of which dev": st.column_config.NumberColumn("of which dev", format="%d")})
        steps, _, _, _ = L.upgrade_path(d["costs"], cur2, tgt, d["costs"]["combos"], dev_made=made)
        st.markdown("**Upgrade path: do these in this order**")
        st.caption("Unlock combos first (level 5), then fill out to 10, then dev upgrades. Parts that sit in more combos come first, cheaper ones before dearer ones.")
        pdf = pd.DataFrame(steps)
        pdf["Step"] = [f"{x['Step']}. {x['Part']} {x['From']}→{x['To']}" for x in steps]
        pdf = pdf[["Step", "Phase", "Coins", "Total so far", "Dev points", "Combo effect"]]
        st.dataframe(pdf, hide_index=True, width="stretch", column_config={
            "Coins": st.column_config.NumberColumn(format="%d"), "Total so far": st.column_config.NumberColumn(format="%d")})
        if any(x["Over cap"] for x in steps):
            st.warning(f"Steps past {L.DEV_CAP} total dev points cannot be bought.")
    else:
        st.caption("No target is higher than the current level yet.")
    combo_board(d, tgt, compare=cur2, title="Combos at your target levels")

    active = ", ".join(c["name"] for c in L.combo_status(tgt, d["costs"]["combos"]) if c["status"] != "Locked")
    levels_txt = "; ".join(f"{p}={tgt[p]}" for p in tgt)
    st.markdown("**Save plan**")
    with st.form(f"save_plan_{name}_{pick}"):
        pname = st.text_input("Plan name", value=reopened["Plan name"] if reopened else "Plan")
        status = st.radio("Status", ["In progress", "Completed"], horizontal=True,
                          index=1 if reopened and reopened["Status"] == "Completed" else 0)
        notes = st.text_input("Notes", value=reopened["Notes"] if reopened else "")
        exists = any(pl["Plan name"] == pname for _, pl in plans)
        st.caption("A plan with this name already exists, so saving updates it." if exists else "Saving creates a new plan.")
        if st.form_submit_button("Save plan"):
            try:
                res = save_plan(name, team_of(d, name), pname, total, pts, levels_txt, active, notes, status)
                st.success(f"Plan {res} ({status}).")
            except Exception as e:
                save_error(e)
    with st.form(f"apply_build_{name}"):
        st.caption(f"Marks every Target above as bought: writes them to the Car tab as the current levels. Worth {total:,.0f} coins of upgrades.")
        sure = st.checkbox("I have bought these upgrades in the game")
        if st.form_submit_button("Mark targets as bought"):
            if not sure:
                st.error("Tick the box first.")
            else:
                try:
                    write_car(name, {p: tgt[p] for p in parts if tgt[p] != cur2[p]})
                    save_plan(name, team_of(d, name), pname, total, pts, levels_txt, active, "bought", "Completed")
                    st.success("Current car updated.")
                    st.rerun()
                except Exception as e:
                    save_error(e)
    if plans:
        st.markdown("**Saved plans for this driver**")
        st.dataframe(pd.DataFrame([pl for _, pl in plans]).drop(columns=["Levels"]), hide_index=True, width="stretch")


def tab_skills(d, name):
    stats, level = driver_stats(d, name)
    have_level = str(level).strip() != ""
    old_total = sum(stats.values()) if len(stats) == len(STAT_COLS) else None
    st.caption("Each of the six paths has 9 upgrade levels, so a stat runs from 1 to 10 and every stat point is one level. "
               "Your level goes up by itself as you raise stats. Once all six stats are at 10 you can raise the level yourself.")
    cols = st.columns(6)
    new = {}
    for c, x in zip(cols, STAT_COLS):
        cur = min(10, max(1, int(stats.get(x, 1))))
        new[x] = int(c.number_input(x, 1, 10, cur, 1, key=f"sk_{name}_{x}"))
    total = sum(new.values())
    maxed = all(v >= 10 for v in new.values())
    pairs = []
    for _, r in d["drivers"].iterrows():
        vals = [str(r[x]).strip() for x in STAT_COLS]
        if all(vals) and str(r["Level"]).strip() != "" and not all(L.num(v) >= 10 for v in vals):
            pairs.append((sum(L.num(v) for v in vals), L.num(r["Level"])))
    est, off, n = L.estimate_level(pairs, total)
    if have_level and old_total is not None:
        auto = max(1, int(L.num(level)) + total - old_total)  # level follows the stat total
        how = f"Sheet level {int(L.num(level))} {total - old_total:+d} from your stat changes"
    elif have_level:
        auto, how = int(L.num(level)), "Level on file"
    else:
        auto, how = est, f"Estimated: stat total - {off:g}" + (f", checked against {n} drivers" if n else "")
    shown = auto
    m1, m2 = st.columns(2)
    m1.metric("Stat points used", f"{total - 6} of 54")
    if maxed:
        floor = max(auto, 55)
        shown = int(m2.number_input("Level (all stats at 10: you can raise it)", floor, 300, floor, 1, key=f"sk_lvl_{name}_{floor}"))
        st.caption(f"{how}. With every stat at 10 the level can only go up from here.")
    else:
        m2.metric("Level", shown)
        st.caption(how + ".")
    if st.button("Save driver skills", key=f"sk_save_{name}"):
        try:
            write_driver(name, new, shown)
            st.success(f"Saved: stat total {total}, level {shown}.")
            st.rerun()
        except Exception as e:
            save_error(e)


def tab_loadout(d, name):
    sk, sp = d["skills"], d["sponsors"]
    with st.form("log_loadout"):
        c1, c2 = st.columns(2)
        mode = c1.selectbox("Mode", MODES)
        place = c2.text_input("Placement (leave blank to just record the loadout)")
        c4, c5, c6, c7 = st.columns(4)
        skill = c4.selectbox("Skill", sorted(sk["Name"].unique()))
        srar = c5.selectbox("Skill rarity", RARITIES, index=2)
        spon = c6.selectbox("Sponsor", sorted(sp["Name"].unique()))
        sprar = c7.selectbox("Sponsor rarity", RARITIES, index=2)
        notes = st.text_input("Notes")
        if st.form_submit_button("Save loadout"):
            if place.strip() and not place.strip().isdigit():
                st.error("Placement must be a whole number.")
            else:
                try:
                    append_row("PLLSTATS_ID", "Loadout Log", [str(dt.date.today()), team_of(d, name), name, mode, skill, srar, spon, sprar, place.strip(), notes])
                    st.success("Saved.")
                except Exception as e:
                    save_error(e)
    lg = d["log"]
    mine = lg[lg["Driver"] == name] if not lg.empty else lg
    if mine is not None and not mine.empty:
        st.markdown("**This driver's loadout history**")
        st.dataframe(mine.drop(columns=["Team", "Driver"]).tail(15).iloc[::-1], hide_index=True, width="stretch")


def tab_profile(d, mine_drivers, pairs):
    if not mine_drivers:
        st.info("No drivers found for this login.")
        return
    name = st.selectbox("Driver", mine_drivers, key="prof_driver")
    t1, t2, t3, t4 = st.tabs(["Overview", "Car Planner", "Driver Skills", "Loadout"])
    with t1:
        profile_overview(d, name, pairs)
    with t2:
        tab_planner(d, name)
    with t3:
        tab_skills(d, name)
    with t4:
        tab_loadout(d, name)


def tab_ranked(d):
    q = st.text_input("Search maps", placeholder="Type a map name", key="rk_search")
    rk = d["ranked"]
    if q.strip():
        rk = rk[rk["Map"].astype(str).str.contains(q.strip(), case=False, regex=False)]
    st.dataframe(rk, hide_index=True, width="stretch")
    if rk.empty:
        st.caption("No maps match.")


def tab_standings(d, pairs, admin, role):
    ovr = d["ovr"].copy()
    pm = partner_map(pairs) if not pairs.empty else {}
    ovr["Partner"] = ovr["Driver"].map(lambda n: pm.get(n, ("", "", ""))[0])
    ovr["Pair rank"] = ovr["Driver"].map(lambda n: pm.get(n, ("", "", ""))[1])
    medal = {1: "🥇", 2: "🥈", 3: "🥉"}
    ovr["#"] = ovr["Rank"].map(lambda r: medal.get(int(r), str(int(r))) if pd.notna(r) else "")
    st.caption("Lower is better. Pair rank orders all pairs by their average composite.")
    if admin:
        st.dataframe(ovr.sort_values("Rank"), hide_index=True, width="stretch", column_config=NUM_CFG)
        st.bar_chart(ovr.set_index("Driver")["Composite"].sort_values().head(15), color="#E10600")
        cols = ["Pair rank", "Team", "Driver A", "Driver B", "Avg composite", "Spread", "Tier gap", "Ladder overlap", "Known synergy"]
    else:
        st.markdown(f"**{role}**")
        st.dataframe(ovr[ovr["Team"] == role].sort_values("Rank")[["#", "Driver", "Composite", "Daily AVG", "Partner", "Pair rank"]],
                     hide_index=True, width="stretch", column_config=NUM_CFG)
        st.markdown("**League**")
        st.dataframe(ovr.sort_values("Rank")[["#", "Driver", "Team", "Composite", "Partner", "Pair rank"]], hide_index=True, width="stretch", column_config=NUM_CFG)
        cols = ["Pair rank", "Team", "Driver A", "Driver B", "Avg composite", "Known synergy"]
    st.markdown("**Pair ranking**")
    if pairs.empty:
        st.caption("No pairs yet.")
    else:
        st.dataframe(pairs[cols], hide_index=True, width="stretch", column_config=NUM_CFG)


def tab_knowledge(d, role):
    t1, t2, t3 = st.tabs(["Cards", "Combos", "Prices"])
    with t1:
        tab_cards(d)
    with t2:
        tab_combos(d, role)
    with t3:
        tab_prices(d)


def tab_combos(d, role):
    st.markdown("**Skill + sponsor results logged by drivers**")
    cols = ["Skill", "Skill rarity", "Sponsor", "Sponsor rarity", "Runs", "Avg placement", "Best", "Worst"]
    lg = d["log"]
    res = []
    if lg is not None and not lg.empty:
        view = lg if role == "admin" else lg[lg["Team"] == role]
        res = L.combos_from_log(view.to_dict("records"))
    mn = st.slider("Minimum runs", 1, 10, 1)
    st.dataframe(pd.DataFrame([r for r in res if r["Runs"] >= mn], columns=cols), hide_index=True, width="stretch")
    st.caption("Lower average placement is better. Small run counts are not reliable."
               + ("" if res else " No results logged yet: log a loadout with a placement in your Profile and this fills in."))
    st.markdown("**Car combos**")
    st.dataframe(pd.DataFrame(d["costs"]["combos"], columns=["name", "boosts", "requires"]).rename(columns={"name": "Combo", "boosts": "Boost", "requires": "Needs"}),
                 hide_index=True, width="stretch")


def tab_cards(d):
    st.subheader("Cards")
    kind = st.radio("Show", ["Skills", "Sponsors"], horizontal=True)
    df = d["skills"] if kind == "Skills" else d["sponsors"]
    f1, f2 = st.columns(2)
    names = f1.multiselect("Name", sorted(df["Name"].unique()))
    rar = f2.multiselect("Rarity", [r for r in RARITIES if r in set(df["Rarity"])])
    if kind == "Skills":
        eff = [c for c in df.columns if c not in ("Name", "Rarity", "Type")]
        want = st.multiselect("Has effect", eff)
    out = df.copy()
    if names:
        out = out[out["Name"].isin(names)]
    if rar:
        out = out[out["Rarity"].isin(rar)]
    if kind == "Skills" and want:
        for w in want:
            out = out[out[w].astype(str).str.strip() != ""]
    keep = [c for c in out.columns if c in ("Name", "Rarity", "Type") or (out[c].astype(str).str.strip() != "").any()]
    shown = out[keep].copy()
    shown["Rarity"] = shown["Rarity"].map(lambda r: f"{RARITY_ICON.get(r, '')} {r}")
    st.dataframe(shown, hide_index=True, width="stretch")
    st.caption("A * is a multiplier and is usually a drawback (for example Mistake rate or Form Swing). Card data is still being filled in.")


def tab_prices(d):
    st.subheader("Upgrade prices")
    c = d["costs"]
    lv = pd.DataFrame(c["level"]).T
    lv.index.name = "Level"
    st.markdown("**Coin price to reach each level** (Main/Pit apply to Engine, Handling, Aerodynamics, Reliability and the four Pit parts; Sub apply to the other 16 parts)")
    st.dataframe(lv.reset_index(), hide_index=True, width="stretch")
    st.caption("Blank prices in the sheet are shown as 0. Dev columns are listed exactly as the sheet gives them.")
    if c["totals"]:
        st.markdown("**Cost to max out a car (from the sheet)**")
        st.dataframe(pd.DataFrame({"Section": list(c["totals"]), "Cost": list(c["totals"].values())}), hide_index=True, width="stretch")
    if c["dev_points"]:
        st.markdown("**Main parts above level 10: dev points per level**")
        st.dataframe(pd.DataFrame({"Main level": list(c["dev_points"]), "Point cost": list(c["dev_points"].values())}), hide_index=True, width="stretch")


def tab_assistant(d, scope_drivers, scope_label, pairs_text):
    key = st.secrets.get("anthropic", {}).get("api_key", "")
    if not key:
        st.info("Assistant is off. Add an Anthropic API key under [anthropic] in the app secrets to turn it on.")
        return
    import anthropic

    api = anthropic.Anthropic(api_key=key)
    model = st.secrets["anthropic"].get("model", "claude-sonnet-5-5")
    ovr = d["ovr"][d["ovr"]["Driver"].isin(scope_drivers)]
    stats = d["drivers"][d["drivers"]["Driver"].isin(scope_drivers)]
    car = d["car"][d["car"]["Driver"].isin(scope_drivers)]
    combos = pd.DataFrame(d["costs"]["combos"])
    system = (
        "You are the race-league assistant for the game Pit Lane Legends. Lower placement and composite are better. "
        "Data covers only a few days, so say when a conclusion rests on small samples. Never invent stats, prices or card values; "
        "if something is blank, say it is unknown. Car part levels cost coins as given in the price table. Combos need all listed parts at 5+. "
        f"You are talking to: {scope_label}. Use only the data below.\n\nRANKINGS:\n{ovr.to_csv(index=False)}\n\nDRIVER STATS:\n{stats.to_csv(index=False)}"
        f"\n\nCAR LEVELS:\n{car.to_csv(index=False)}\n\nCAR COMBOS:\n{combos.to_csv(index=False)}\n\nPRICES (level: Main/Pit, Sub, Dev):\n"
        f"{pd.DataFrame(d['costs']['level']).T.to_csv()}\n\nPAIRS:\n{pairs_text}"
    )
    hist = st.session_state.setdefault("chat", [])
    for m in hist:
        st.chat_message(m["role"]).write(m["content"])
    q = st.chat_input("Ask about builds, combos, prices, pairs...")
    if q:
        if len(hist) >= 40:
            st.warning("Chat is long; press Clear chat.")
            return
        hist.append({"role": "user", "content": q})
        st.chat_message("user").write(q)
        resp = api.messages.create(model=model, max_tokens=900, system=system, messages=hist)
        a = resp.content[0].text
        hist.append({"role": "assistant", "content": a})
        st.chat_message("assistant").write(a)
    if hist and st.button("Clear chat"):
        st.session_state["chat"] = []
        st.rerun()


# ---------------------------------------------------------------- main
def main():
    if not secrets_ok():
        return
    if not login():
        return
    role = st.session_state["role"]
    admin = role == "admin"
    d = load()
    pairs = all_pairs(d["pairs"])
    mine = TEAMS if admin else [role]
    mine_drivers = sorted(d["drivers"][d["drivers"]["Team"].isin(mine)]["Driver"].unique())

    with st.sidebar:
        st.write(f"Logged in as **{role}**")
        if st.button("Refresh data"):
            load.clear()
            st.rerun()
        if st.button("Log out"):
            st.session_state.clear()
            st.rerun()
        st.caption("Data refreshes every 5 minutes.")

    st.markdown(css(role), unsafe_allow_html=True)
    st.markdown(f'<div class="hero"><img src="{team_logo(role)}" alt=""><div><h1>PLL Assistant</h1>'
                f'<p>{"Admin view: all teams" if admin else role + " team hub"}</p></div></div>', unsafe_allow_html=True)
    labels = {"Profile": "👤 Profile", "Knowledge": "📚 Knowledge", "Ranked": "🏁 Ranked", "Standings": "🏆 Standings",
              "Teams": "👥 Teams", "Synergy": "🔗 Synergy", "Assistant": "🤖 Assistant"}
    names = ["Profile", "Knowledge", "Ranked", "Standings"]
    if admin:
        names += ["Teams", "Synergy", "Assistant"]
    tabs = dict(zip(names, st.tabs([labels[n] for n in names])))

    with tabs["Profile"]:
        tab_profile(d, mine_drivers, pairs)
    with tabs["Knowledge"]:
        tab_knowledge(d, role)
    with tabs["Ranked"]:
        tab_ranked(d)
    with tabs["Standings"]:
        tab_standings(d, pairs, admin, role)
    if admin:
        with tabs["Teams"]:
            st.dataframe(d["teams"], hide_index=True, width="stretch")
        with tabs["Synergy"]:
            st.dataframe(d["syn"], hide_index=True, width="stretch")
        with tabs["Assistant"]:
            pairs_text = pairs.to_csv(index=False) if not pairs.empty else ""
            tab_assistant(d, mine_drivers, "admin (all teams)", pairs_text)


main()
