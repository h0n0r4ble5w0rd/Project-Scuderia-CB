"""Pit Lane Legends assistant: password-locked Streamlit app on top of the PLLTrack / PLLStats Google Sheets."""
import base64
import datetime as dt
import functools
import hashlib
import hmac
import json
import os
import time

import pandas as pd
import streamlit as st

import html as html_mod
import importlib
import glob
import sys


def _refresh_local_modules():
    """Streamlit keeps imported modules between updates, so after a redeploy a running app can hold an older copy of one of our own files
    and fail with a missing-function error. Reload each of our modules once per process, and again whenever its file changes."""
    here = os.path.dirname(os.path.abspath(__file__))
    for path in glob.glob(os.path.join(here, "*.py")):
        name = os.path.basename(path)[:-3]
        mod = sys.modules.get(name)
        if mod is None or name == "streamlit_app" or name.startswith("test"):
            continue
        try:
            mt = os.path.getmtime(path)
            if getattr(mod, "_loaded_mtime", None) != mt:
                importlib.reload(mod)
                mod._loaded_mtime = mt
        except Exception:
            pass


_refresh_local_modules()
import pll_logic as L
import pll_stash as STASH
import pll_cardscore as CS
import pll_ratecards as RC
import pll_changes as CHG
import pll_insights as INS
import pll_backfill as BF
import pll_scan as SC
import pll_accounts as AC
import pll_session as SS
import pll_throttle as PT
import pll_ratelimit as RL
import pll_discord as PD
import pll_telemetry as PTL
import pll_build as PB
import pll_spend as SP
import pll_uploads as UP
import pll_merge as PM
import pll_social as SOC
import pll_identity as PID
import pll_catalog as CAT
import pll_testloop as TL
import pll_claim as PCL
import pll_trends as TR
import pll_tables as TBL
import pll_art as ART
import pll_ranked as RK
import pll_release as REL
import pll_offload as OFF
import pll_link as PLK
import pll_rounds as PR
import pll_garage as PLG
import pll_sync as PSY
import pll_driver_page as DP
import pll_advice as AD
import pll_income as INC
import pll_comeback as CB
import pll_group as GR
import pll_guide as GD
import pll_upgrade as UPG
import pll_charts as CH
import pll_embed as EMB
if not (hasattr(L, "parse_effect_map") and hasattr(L, "want_level")):  # a running app can keep an older cached copy of pll_logic after an update
    L = importlib.reload(L)

def closed_beta() -> bool:
    """Closed test build: only admins get in and it is marked ALPHA. Set BETA = "true" under [app] on a private test deployment. Off on the live app."""
    try:
        return str(st.secrets.get("app", {}).get("BETA", "false")).lower() in ("1", "true", "yes")
    except Exception:
        return False


def beta_on() -> bool:
    """The current look (side menu, team icons, banners). It is the standard UI now, on every build."""
    return True


def vshow(v):
    """A version as players see it: a closed test build keeps its stage ('1.0-alpha.16'); the live app shows plain '1.0.16'."""
    v = str(v)
    return v if closed_beta() else v.replace("-alpha.", ".").replace("-beta.", ".").replace("-rc.", ".")


def sshow(name):
    """A patch-note series name without the stage word on the live app."""
    n = str(name)
    return n if closed_beta() else n.replace("1.0 Alpha", "1.0").replace("1.0 Public beta", "1.0").replace("1.0 Release candidate", "1.0")


def menu_on():
    """The beta side-menu layout is showing (its icons are drawn by CSS, so button and title text stays plain)."""
    return beta_on() and st.session_state.get("exp_layout", True)


def lbl(emoji, text):
    return text if menu_on() else f"{emoji} {text}"


EMOJI_FOR = {"Tires": "🛞", "Systems": "⚙️", "Nitro": "⚡", "Notes": "📝", "Push": "⏩", "Attack": "🎯", "Fuel": "⛽", "Pit": "🔧"}


def _page_icon():
    from pathlib import Path
    f = Path(__file__).parent / "assets" / "art" / "favicon.png"
    return str(f) if f.exists() else ("🧪" if closed_beta() else "🏁")


st.set_page_config(page_title="PLL Assistant (alpha)" if closed_beta() else "PLL Assistant", page_icon=_page_icon(), layout="wide", initial_sidebar_state="auto")
HERO_ART = ART.data_uri(ART.hero_art())

def _hidden_setting():
    try:
        return st.secrets.get("app", {}).get("HIDDEN_TEAMS")
    except Exception:
        return None


HIDDEN_TEAMS = OFF.parse_hidden(_hidden_setting())  # teams offloaded from the app (see pll_offload.py); an admin can still open them, empty
TEAMS_ALL = list(OFF.TEAMS_ALL)
TEAMS = OFF.public_teams(HIDDEN_TEAMS)  # the teams that have data, pages and logins
PAIR_BLOCKS = {"Edge": (7, 14), "BMW": (18, 25), "Carbon": (29, 36), "Ferrari": (40, 47), "Snow": (51, 58)}  # 1-based data rows on Pairs
STAT_COLS = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]
RARITIES = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"]
RARITY_ICON = {"Bronze": "🟤", "Silver": "⚪", "Gold": "🟡", "Platinum": "🔷", "Diamond": "💎"}
NUM_CFG = {
    "Composite": st.column_config.NumberColumn("Composite", format="%.2f"),
    "Avg composite": st.column_config.NumberColumn("Avg composite", format="%.2f"),
    "Daily AVG": st.column_config.NumberColumn("Daily AVG", format="%.1f"),
    "Ladder Skill": st.column_config.NumberColumn("Ladder Skill", format="%.2f"),
    "Vej": st.column_config.NumberColumn("Vej", format="%.1f"),
    "Spread": st.column_config.NumberColumn("Spread", format="%.2f"),
    "Coins": st.column_config.NumberColumn("Coins", format="%d"),
}


def _tel_default(lap_df, names, me, extra=3):
    """The racers a telemetry chart starts with: you, plus the fastest few by best lap (so the chart opens on a useful comparison, not twenty lines)."""
    mine = names[me] if names and 0 <= me < len(names) else None
    best = sorted((n for n in names if n != mine and n in lap_df.columns and not lap_df[n].dropna().empty), key=lambda n: lap_df[n].min())[:extra]
    return ([mine] if mine else []) + best


def show_chart(built):
    """Draw a chart from pll_charts (a (html, height) pair). The chart builds itself in the browser at its real width."""
    html, height = built
    EMB.embed_html(html, height)


def _slots(key, picks):
    """Each picked name keeps its colour while the selection changes (a new pick takes the lowest free colour)."""
    st.session_state[key] = CH.assign_slots(st.session_state.get(key), list(picks))
    return st.session_state[key]


def show_table(df, **kw):
    """One look for every standings table (pll_tables): medal chips for the top three, team colour pills, a small bar under values where lower is better, and a dash where there is no value yet."""
    try:
        st.markdown(TBL.table_html(df), unsafe_allow_html=True)
    except Exception:   # never lose a table over its styling
        df = df.copy()
        fm = {c: f for c, f in TBL.FORMATS.items() if c in df.columns}
        for c in fm:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        st.dataframe(df.style.format(na_rep="–").format(fm, na_rep="–"), hide_index=True, width="stretch", **kw)


THEMES = {
    "Edge": dict(bg="#0B2E22", text="#F2F4F8", hero_bg="#1E8E3E", hero_text="#FFFFFF", card="#12402F", border="#1E6B4A", accent="#2ECC71"),
    "BMW": dict(bg="#0A3A7A", text="#FFFFFF", hero_bg="#D4AF37", hero_text="#1A1A1A", card="#0F4A9A", border="#2F66B3", accent="#D4AF37"),
    "Ferrari": dict(bg="#B00000", text="#FFFFFF", hero_bg="#FFD200", hero_text="#1A1A1A", card="#C41A1A", border="#E04040", accent="#FFD200"),
    "Snow": dict(bg="#000000", text="#F2F4F8", hero_bg="#87CEEB", hero_text="#0A0A0A", card="#0B0F12", border="#2A5A73", accent="#87CEEB"),
    "Carbon": dict(bg="#0A0A0A", text="#F2F4F8", hero_bg="#D00000", hero_text="#FFFFFF", card="#171717", border="#2E2E2E", accent="#D00000"),
    "admin": dict(bg="#101114", text="#F4F1E8", hero_bg="linear-gradient(90deg,#D4AF37 0%,#C0C0C0 100%)", hero_text="#14110A", card="#1A1B20", border="#8A8D93", accent="#D4AF37"),
}
SITE = "https://racing.mdesigns.dk/leaderboard"


def _on(hex_color):
    """Readable text colour (dark or white) for a given background colour."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#14161c" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def palette_options():
    """Colour palettes this login may pick: an admin any team's or the gold and silver admin one, a personal login with drivers on several teams those teams."""
    if st.session_state.get("_real"):
        return []
    role = st.session_state.get("role")
    if role == "admin":
        return ["admin"] + TEAMS_ALL
    t = [x for x in st.session_state.get("teams_ok") or [] if x in TEAMS]
    return t if len(t) > 1 else []


def tk(role):
    """The theme key to draw with: the palette the person picked if it is allowed, else the role's own. Only applies to the logged-in role."""
    p = st.session_state.get("palette")
    if role == st.session_state.get("role") and p in palette_options():
        return p
    return role


def css(role):
    return _css(role, beta_on())


@functools.lru_cache(maxsize=16)
def _css(role, _beta):
    t = THEMES.get(tk(role), THEMES["admin"])
    on = _on(t["accent"])
    art_css = ""
    if beta_on():  # racing art behind the header, plus a faint, oversized copy of the team logo
        art_css = (".hero{background:url(\"" + HERO_ART + "\") right center/cover no-repeat," + t["hero_bg"] + "}.hero:after{display:none}"
                   + ART.icon_css_by_name(t["accent"]) +
                   ".hero>*{position:relative;z-index:1}"
                   ".hero:before{content:\"\";position:absolute;z-index:0;right:4%;top:50%;height:200%;aspect-ratio:1;transform:translateY(-50%);pointer-events:none;"
                   "background:url(\"" + team_logo(role) + "\") center/contain no-repeat;opacity:.16;"
                   "-webkit-mask-image:radial-gradient(closest-side,#000 45%,transparent 100%);mask-image:radial-gradient(closest-side,#000 45%,transparent 100%)}")
    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Rajdhani:wght@500;600;700&family=Inter:wght@400;500;600&display=swap');
html,body,.stApp{{font-family:'Inter',system-ui,sans-serif}}
.stApp{{background:radial-gradient(1200px 500px at 85% -10%,{t['accent']}33 0%,transparent 60%),
        repeating-linear-gradient(135deg,transparent 0 22px,rgba(255,255,255,.018) 22px 44px),{t['bg']};color:{t['text']}}}
[data-testid="stHeader"]{{background:transparent}}
[data-testid="stSidebar"]{{background:linear-gradient(180deg,{t['card']},{t['bg']});border-right:1px solid {t['border']}}}
.block-container{{padding-top:1.4rem;max-width:1240px}}
h1,h2,h3,.stApp [data-testid="stHeading"] *{{font-family:'Rajdhani','Inter',sans-serif !important;letter-spacing:.02em}}
.stApp h2,.stApp h3{{border-left:4px solid {t['accent']};padding-left:10px;margin-top:.6rem}}
.stApp [data-testid="stMarkdownContainer"] *,.stApp [data-testid="stCaptionContainer"] *,.stApp [data-testid="stWidgetLabel"] *,
.stApp [data-testid="stMetricLabel"] *,.stApp [data-testid="stMetricValue"] *,.stApp [data-testid="stMetricDelta"] *,
.stApp .stTabs [data-baseweb="tab"] p{{color:{t['text']}}}
[data-testid="stMetric"]{{background:linear-gradient(145deg,{t['card']},{t['bg']}88);border:1px solid {t['border']};border-left:4px solid {t['accent']};
  border-radius:12px;padding:12px 16px;box-shadow:0 4px 14px rgba(0,0,0,.25)}}
[data-testid="stMetricValue"]{{font-family:'Rajdhani',sans-serif;font-weight:700}}
.stTabs [data-baseweb="tab-list"]{{gap:6px;border-bottom:1px solid {t['border']};padding-bottom:6px;flex-wrap:wrap}}
.stTabs [data-baseweb="tab"]{{font-weight:600;padding:6px 14px;border-radius:999px;background:{t['card']};border:1px solid {t['border']};height:auto}}
.stTabs [data-baseweb="tab"]:hover{{border-color:{t['accent']}}}
.stApp .stTabs [data-baseweb="tab"][aria-selected="true"]{{background:{t['accent']};border-color:{t['accent']}}}
.stApp .stTabs [data-baseweb="tab"][aria-selected="true"] p{{color:{on};font-weight:700}}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{{display:none}}
[data-testid="stBaseButton-primary"],button[kind="primary"]{{background:linear-gradient(135deg,{t['accent']},{t['accent']}cc);border:0;color:{on};font-weight:700;
  border-radius:10px;box-shadow:0 3px 10px {t['accent']}55}}
[data-testid="stBaseButton-primary"] *,button[kind="primary"] *{{color:{on} !important}}
[data-testid="stBaseButton-secondary"],button[kind="secondary"]{{border:1px solid {t['border']};border-radius:10px;background:{t['card']}}}
[data-testid="stBaseButton-primary"]:hover,[data-testid="stBaseButton-secondary"]:hover{{border-color:{t['accent']}}}
[data-testid="stExpander"]{{border:1px solid {t['border']};border-radius:12px;background:{t['card']}99}}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"]{{border-radius:10px !important}}
[data-testid="stAlert"]{{border-radius:12px}}
[data-testid="stDataFrame"]{{border-radius:12px;border:1px solid {t['border']};box-shadow:0 4px 14px rgba(0,0,0,.2);overflow:hidden}}
::-webkit-scrollbar{{width:10px;height:10px}}::-webkit-scrollbar-thumb{{background:{t['border']};border-radius:8px}}
.hero{{position:relative;overflow:hidden;background:{t['hero_bg']};border-radius:16px;padding:16px 24px;margin-bottom:14px;display:flex;align-items:center;gap:18px;
  box-shadow:0 8px 24px rgba(0,0,0,.35);border-bottom:4px solid {t['accent']}}}
.hero:after{{content:"";position:absolute;right:0;top:0;bottom:0;width:180px;opacity:.16;
  background:repeating-conic-gradient(#000 0 25%,#fff 0 50%) 0 0/28px 28px;-webkit-mask-image:linear-gradient(90deg,transparent,#000);mask-image:linear-gradient(90deg,transparent,#000)}}
.hero img{{height:68px;width:68px;object-fit:contain;border-radius:12px;background:rgba(255,255,255,.12);padding:4px}}
.stApp .hero h1,.stApp .hero p{{color:{t['hero_text']} !important;margin:0}}
.hero h1{{font-size:2.1rem;font-family:'Rajdhani',sans-serif;font-weight:700;letter-spacing:.04em;text-transform:uppercase}}
.hero p{{font-size:.95rem;opacity:.92}}
.hchips{{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}}
.hchip{{font-size:.72rem;font-weight:700;padding:2px 10px;border-radius:999px;background:rgba(0,0,0,.28);color:{t['hero_text']}}}
.lfeat{{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:6px 0 14px}}
.lfeat div{{background:{t['card']};border:1px solid {t['border']};border-radius:12px;padding:8px 10px;font-size:.82rem}}
.dcard{{display:flex;gap:18px;align-items:center;flex-wrap:wrap;background:linear-gradient(135deg,{t['card']},{t['bg']}aa);border:1px solid {t['border']};
  border-left:5px solid {t['accent']};border-radius:16px;padding:16px 20px;margin:4px 0 14px;box-shadow:0 6px 20px rgba(0,0,0,.3)}}
.davatar{{width:64px;height:64px;border-radius:50%;background:{t['accent']};color:{on};display:flex;align-items:center;justify-content:center;
  font:700 1.6rem 'Rajdhani',sans-serif;box-shadow:0 0 0 4px {t['accent']}44}}
.dmain{{min-width:180px}}
.dname{{font:700 1.7rem 'Rajdhani',sans-serif;letter-spacing:.03em}}
.dpills{{display:flex;gap:6px;flex-wrap:wrap;margin-top:4px}}
.dpill{{font-size:.74rem;font-weight:700;padding:2px 10px;border-radius:999px;background:{t['border']}}}
.dpill.hot{{background:{t['accent']};color:{on}}}
.dstats{{flex:1;min-width:260px;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px 18px}}
.sbar{{display:flex;align-items:center;gap:8px;font-size:.78rem}}
.sbar span{{width:52px;opacity:.85}}.sbar b{{width:18px;text-align:right}}
.sbar .sb{{flex:1;height:7px;border-radius:5px;background:rgba(127,127,127,.28);overflow:hidden}}
.sbar .sb div{{height:100%;border-radius:5px;background:linear-gradient(90deg,{t['accent']}aa,{t['accent']})}}
.stApp [data-testid="stSidebar"] h3,.stApp [data-testid="stSidebar"] .sidehead{{font:700 .78rem 'Rajdhani',sans-serif;letter-spacing:.14em;text-transform:uppercase;opacity:.7}}
.stApp [data-testid="stSidebar"] .st-key-navsub{{margin:-2px 0 6px 16px;padding-left:8px;border-left:2px solid {t['accent']}}}
.stApp [data-testid="stSidebar"] .st-key-navsub [role="radiogroup"] label{{padding:5px 10px;font-size:.92rem}}
.stApp [data-testid="stSidebar"] .st-key-pillbox{{position:relative}}
.stApp [data-testid="stSidebar"] .st-key-pillbox .sidecard{{margin-bottom:0;cursor:pointer}}
.stApp [data-testid="stSidebar"] .st-key-pillbox .sidecard:hover{{border-color:{t['accent']}}}
.stApp [data-testid="stSidebar"] .st-key-pillbox .chev{{margin-left:auto;opacity:.6;font-size:.8rem}}
.stApp [data-testid="stSidebar"] .st-key-pillbox [data-testid="stPopover"]{{position:absolute;inset:0}}
.stApp [data-testid="stSidebar"] .st-key-pillbox [data-testid="stPopover"] button{{height:100%;opacity:0}}
.stApp [data-testid="stSidebar"] [data-testid="stPopover"] button{{width:100%;justify-content:flex-start;background:{t['card']};border:1px solid {t['border']};border-radius:999px;padding:6px 14px;font-weight:700}}
.stApp [data-testid="stSidebar"] .st-key-pill_profile button{{width:100%;justify-content:flex-start;background:{t['card']};border:1px solid {t['border']};border-radius:999px;padding:6px 14px;font-weight:700}}
.stApp [data-testid="stSidebar"] .st-key-pill_profile button:hover{{border-color:{t['accent']}}}
.stApp [data-testid="stSidebar"] .st-key-pill_logout button{{width:100%;border-radius:999px;padding:2px 14px;min-height:0;opacity:.85}}
.stApp [data-testid="stSidebar"] [role="radiogroup"]{{gap:4px}}
.stApp [data-testid="stSidebar"] [role="radiogroup"] label{{width:100%;padding:8px 12px;border-radius:10px;border:1px solid transparent;cursor:pointer}}
.stApp [data-testid="stSidebar"] [role="radiogroup"] label>div:first-child{{display:none}}
.stApp [data-testid="stSidebar"] [role="radiogroup"] label:hover{{background:{t['card']};border-color:{t['border']}}}
.stApp [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){{background:{t['accent']};color:{on};border-color:{t['accent']}}}
.stApp [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p{{color:{on};font-weight:700}}
.pn-ver{{display:flex;align-items:center;gap:8px;margin:10px 0 4px}}
.pn-ver b{{font:700 1.05rem 'Rajdhani',sans-serif}}
.pn-tag{{font-size:.66rem;font-weight:700;padding:1px 8px;border-radius:999px;background:{t['accent']};color:{on}}}
.pn-date{{font-size:.7rem;opacity:.6}}
[data-testid="stDataFrame"] [role="columnheader"]{{font-weight:700}}
.foot{{text-align:center;opacity:.55;font-size:.74rem;margin:26px 0 6px}}
.cgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin:6px 0 14px}}
.ccard{{background:{t['card']};border:1px solid {t['border']};border-radius:14px;padding:12px 14px;box-shadow:0 4px 14px rgba(0,0,0,.2)}}
.ccard:hover{{border-color:{t['accent']}}}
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
.ptw{{overflow:auto;max-height:640px;border:1px solid {t['border']};border-radius:14px;margin:4px 0 12px;box-shadow:0 4px 14px rgba(0,0,0,.22);background:{t['card']}88}}
.ptbl{{width:100%;border-collapse:separate;border-spacing:0;font-size:.88rem}}
.stApp .ptbl th{{position:sticky;top:0;z-index:1;background:{t['card']};text-align:left;font:700 .68rem 'Inter',sans-serif;letter-spacing:.1em;text-transform:uppercase;
  padding:9px 12px;border-bottom:2px solid {t['accent']};white-space:nowrap;opacity:1}}
.stApp .ptbl td{{padding:7px 12px;border-bottom:1px solid {t['border']}55;vertical-align:middle;white-space:nowrap}}
.ptbl th.n,.ptbl td.n{{text-align:right}}
.ptbl th.c,.ptbl td.c{{text-align:center}}
.ptbl tbody tr{{box-shadow:inset 3px 0 0 var(--c,transparent);transition:background .12s}}
.ptbl tbody tr:nth-child(even){{background:rgba(255,255,255,.035)}}
.ptbl tbody tr:hover{{background:{t['accent']}22}}
.ptbl tbody tr.mine{{background:{t['accent']}1f}}
.ptbl tbody tr:last-child td{{border-bottom:0}}
.stApp .ptbl .rk{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;padding:0;border-radius:999px;font:700 .82rem 'Rajdhani',sans-serif;background:rgba(127,127,127,.22)}}
.stApp .ptbl .rk.g{{background:linear-gradient(145deg,#FFE27A,#D4A017);color:#2a1f00}}
.stApp .ptbl .rk.s{{background:linear-gradient(145deg,#F1F3F6,#A9B0BA);color:#1d2228}}
.stApp .ptbl .rk.b{{background:linear-gradient(145deg,#E9B07C,#A8693A);color:#2a1606}}
.stApp .ptbl .tm{{display:inline-flex;align-items:center;gap:6px;padding:2px 10px 2px 8px;border-radius:999px;font-size:.76rem;font-weight:700;background:color-mix(in srgb,var(--c) 22%,transparent);border:1px solid color-mix(in srgb,var(--c) 60%,transparent)}}
.ptbl .tm:before{{content:"";width:8px;height:8px;border-radius:50%;background:var(--c)}}
.ptbl .pv{{font-variant-numeric:tabular-nums;font-weight:600}}
.ptbl .pb{{display:block;height:4px;margin:3px 0 0 auto;width:72px;border-radius:3px;background:rgba(127,127,127,.25);overflow:hidden}}
.ptbl .pb i{{display:block;height:100%;border-radius:3px;background:linear-gradient(90deg,color-mix(in srgb,var(--c,{t['accent']}) 55%,transparent),var(--c,{t['accent']}))}}
.ptbl .mute{{opacity:.4}}
.ptbl .you{{margin-left:6px;font-size:.8rem}}
.pnext{{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;background:linear-gradient(135deg,{t['card']},{t['bg']}aa);border:1px solid {t['border']};
  border-left:6px solid {t['accent']};border-radius:16px;padding:14px 20px;margin:6px 0 10px;box-shadow:0 6px 20px rgba(0,0,0,.3)}}
.pnext small{{flex-basis:100%;font-size:.7rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase;opacity:.65}}
.pnext b{{font:700 1.9rem 'Rajdhani',sans-serif;letter-spacing:.02em}}
.pnext .pcoins{{font-weight:700;color:{t['accent']}}}
.pnext i{{font-style:normal;font-size:.82rem;opacity:.75}}
.pstages{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:0 0 12px}}
.pstage{{background:{t['card']};border:1px solid {t['border']};border-radius:12px;padding:8px 12px;position:relative;overflow:hidden}}
.pstage small{{display:block;font-size:.64rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;opacity:.6}}
.pstage b{{display:block;font:700 1.05rem 'Rajdhani',sans-serif}}
.pstage span{{font-size:.72rem;opacity:.75}}
.pstage.next{{border-color:{t['accent']};box-shadow:0 0 0 1px {t['accent']}88,0 4px 14px {t['accent']}33}}
.pstage.next small{{color:{t['accent']};opacity:1}}
.pstage.done{{opacity:.55}}
.pstage.ignore{{opacity:.5;border-style:dashed}}
.pstage.ignore b{{text-decoration:line-through}}
.hero .htag{{font-size:.74rem;font-weight:700;letter-spacing:.18em;text-transform:uppercase;opacity:.8}}
{art_css}
.flagbar{{height:10px;border-radius:6px;margin:0 0 14px;opacity:.85;
  background:repeating-conic-gradient(#fff 0 25%,#111 0 50%) 0 0/20px 20px}}
.ribbon{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:0 0 14px}}
.rtile{{position:relative;overflow:hidden;background:linear-gradient(145deg,{t['card']},{t['bg']}99);border:1px solid {t['border']};border-radius:14px;
  padding:10px 14px;box-shadow:0 4px 14px rgba(0,0,0,.22)}}
.rtile:hover{{border-color:{t['accent']}}}
.rtile:before{{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:{t['accent']}}}
.rtile small{{display:block;font-size:.68rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;opacity:.65}}
.rtile b{{font:700 1.6rem 'Rajdhani',sans-serif;line-height:1.15}}
.rtile i{{font-style:normal;font-size:.74rem;opacity:.7;margin-left:6px}}
.podium{{display:grid;grid-template-columns:1fr 1.15fr 1fr;gap:10px;align-items:end;margin:8px 0 16px}}
.pstep{{text-align:center;background:linear-gradient(180deg,{t['card']},{t['bg']}aa);border:1px solid {t['border']};border-radius:14px 14px 6px 6px;
  padding:12px 8px 10px;box-shadow:0 6px 18px rgba(0,0,0,.28)}}
.pstep.p1{{padding-top:22px;border-color:#E8B923;box-shadow:0 6px 22px #E8B92344}}
.pstep.p2{{border-color:#B8C0CC}}.pstep.p3{{border-color:#C9804B}}
.mapgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px;margin:8px 0 14px}}
.mcard{{background:linear-gradient(135deg,color-mix(in srgb,var(--pc) 16%,{t['card']}),{t['card']} 60%);border:1px solid {t['border']};border-left:6px solid var(--pc);border-radius:14px;padding:12px 14px}}
.mhead{{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px}}
.mhead b{{font:700 1.2rem 'Rajdhani',sans-serif;letter-spacing:.03em}}
.rchip{{display:inline-block;font-size:.7rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:2px 10px;border-radius:999px;background:var(--pc);color:#fff}}
.rlegend{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:2px 0 6px}}.rlegend small{{opacity:.7;margin-right:4px}}
.mcols{{display:grid;grid-template-columns:1fr 1fr;gap:6px 16px}}.mcols small,.tlabel{{display:block;font-size:.68rem;text-transform:uppercase;letter-spacing:.1em;opacity:.65;margin-bottom:3px}}
.rb{{display:flex;align-items:center;gap:6px;font-size:.76rem;margin:2px 0}}.rb span{{width:50px;opacity:.85}}.rb b{{width:20px;text-align:right}}
.rbt{{flex:1;height:6px;border-radius:4px;background:rgba(127,127,127,.28);overflow:hidden}}.rbt div{{height:100%;border-radius:4px}}
.rfoot{{margin-top:8px;font-size:.8rem;opacity:.9}}
.rnote{{margin-top:8px;font-size:.8rem}}.rnote summary{{cursor:pointer;opacity:.8}}.rnote p{{margin:6px 0 0;opacity:.9;line-height:1.45}}
.tlabel{{margin-top:6px}}.tgrid{{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}}
.tc{{background:rgba(127,127,127,.14);border-radius:8px;padding:5px 7px;min-width:0}}.tc small{{display:block;font-size:.64rem;opacity:.65}}.tc b{{font-size:.8rem;word-break:break-word}}.tc.empty b{{opacity:.4;font-weight:500}}
.pstep .pm{{font-size:1.7rem;display:flex;justify-content:center;min-height:52px;align-items:center}}
.dbadge{{display:inline-flex;vertical-align:middle;margin-left:2px}}
.pstep .pn2{{font:700 1.25rem 'Rajdhani',sans-serif;letter-spacing:.03em}}
.pstep .pt{{font-size:.72rem;opacity:.7;text-transform:uppercase;letter-spacing:.08em}}
.pstep .pc{{font-size:.8rem;font-weight:700;margin-top:4px;color:{t['accent']}}}
.sidecard{{display:flex;align-items:center;gap:10px;background:{t['card']};border:1px solid {t['border']};border-radius:14px;padding:10px 12px;margin-bottom:10px}}
.sidecard .sav{{width:38px;height:38px;border-radius:50%;background:{t['accent']};color:{on};display:flex;align-items:center;justify-content:center;font:700 1rem 'Rajdhani',sans-serif}}
.sidecard small{{display:block;opacity:.65;font-size:.7rem;text-transform:uppercase;letter-spacing:.08em}}
.dcard.dcard:hover{{box-shadow:0 10px 26px rgba(0,0,0,.38)}}
[data-testid="stMetric"][data-testid="stMetric"]:hover{{border-color:{t['accent']}}}
.stApp .stTabs [data-baseweb="tab"][aria-selected="true"]{{box-shadow:0 4px 14px {t['accent']}66}}
[data-testid="stExpander"] summary{{font-weight:600}}
[data-testid="stExpander"]:hover{{border-color:{t['accent']}}}
[data-baseweb="input"]:focus-within,[data-baseweb="select"]>div:focus-within{{box-shadow:0 0 0 2px {t['accent']}88 !important}}
[data-testid="stImage"] img{{border-radius:14px;border:1px solid {t['border']};box-shadow:0 4px 14px rgba(0,0,0,.25)}}
.stApp hr{{border:0;height:2px;background:linear-gradient(90deg,{t['accent']},transparent)}}
.lfeat div.lfeat div:hover{{border-color:{t['accent']}}}
.hero h1{{text-shadow:0 2px 12px rgba(0,0,0,.35)}}
@media (max-width:768px){{
.block-container{{padding:1rem .8rem 3rem !important}}
.hero{{padding:12px 14px;gap:12px;border-radius:14px}}.hero:after{{display:none}}.hero p{{font-size:.82rem}}.hchip{{font-size:.68rem;padding:2px 8px}}
.stTabs [data-baseweb="tab-list"]{{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}}.stTabs [data-baseweb="tab-list"]::-webkit-scrollbar{{display:none}}
.stTabs [data-baseweb="tab"]{{padding:6px 12px;white-space:nowrap;flex:0 0 auto}}
[data-testid="stMetric"]{{padding:8px 10px}}[data-testid="stMetricValue"]{{font-size:1.35rem}}
[data-testid="stHorizontalBlock"]:has([data-testid="stMetric"])>[data-testid="stColumn"]{{min-width:calc(50% - .5rem) !important;flex:1 1 calc(50% - .5rem) !important}}
.dcard{{padding:12px 14px;gap:12px}}.dmain,.dstats{{min-width:0;flex-basis:100%}}.dname{{font-size:1.4rem}}
.tgrid{{grid-template-columns:repeat(2,1fr)}}.cgrid{{grid-template-columns:1fr}}.ribbon{{grid-template-columns:repeat(2,1fr)}}.rtile b{{font-size:1.3rem}}
.podium{{grid-template-columns:1fr}}.pstep.p1{{order:-1}}.pstep{{padding:10px}}.pstep .pm{{min-height:36px}}
.stApp button,.stApp [data-baseweb="select"]>div,.stApp [role="radiogroup"] label{{min-height:42px}}
[data-testid="stExpander"] summary{{padding:.6rem .7rem}}
.stApp h1{{font-size:1.7rem}}.stApp h2{{font-size:1.35rem}}.stApp h3{{font-size:1.15rem}}
}}
@media (max-width:640px){{.hero h1{{font-size:1.5rem}}.hero img{{height:48px;width:48px}}}}
</style>"""


@functools.lru_cache(maxsize=64)
def _data_uri_cached(path, mtime):
    return _data_uri_raw(__import__("pathlib").Path(path))


def _data_uri(path):
    return _data_uri_cached(str(path), path.stat().st_mtime_ns)


def _data_uri_raw(path):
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

    t = THEMES.get(tk(role), THEMES["admin"])
    fill = t["accent"]
    txt = "PL" if role == "admin" else role[:2].upper()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="{fill}" stroke="#fff" stroke-width="3"/>'
           f'<text x="32" y="40" font-size="22" font-weight="700" text-anchor="middle" fill="#fff" font-family="sans-serif">{txt}</text></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def team_logo(role):
    role = tk(role)
    if role == "admin":
        return fallback_logo(role)
    return local_asset("logos", role) or _find(role, "logo") or fallback_logo(role)


def car_image(name):
    return local_asset("cars", name) or _find(name, "car")


def level_cfg(top):
    return {"Level": st.column_config.ProgressColumn("Level", min_value=0, max_value=top, format="%d")}


def why(e, n=160):
    """An error for the screen: full detail for admins, just the kind of error for everyone else (the detail can name sheets and accounts)."""
    try:
        if is_admin():
            return f"{type(e).__name__}: {str(e)[:n]}"
    except Exception:
        pass
    return "a Google Sheets or network problem; try again in a minute"


def ai_on() -> bool:
    """AI features (assistant tab, card screenshot scan, auto builds) are paused. Set AI_FEATURES = "true" under [app] to bring them back."""
    try:
        return str(st.secrets.get("app", {}).get("AI_FEATURES", "false")).lower() in ("1", "true", "yes")
    except Exception:
        return False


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


# ---------------------------------------------------------------- personal accounts
PERSONAL_ID = "PLLTRACK_ID"   # logins, Discord names and aliases, claim codes, saved game sessions and feedback live in PLLTrack, not in the PLLStats data sheet


def accounts_ws(create=False):
    import gspread
    sh = book(PERSONAL_ID)
    try:
        ws = sh.worksheet("Accounts")
        if create and ws.col_count < len(AC.HEADER):  # older sheets lack the Role and Discord columns
            ws.add_cols(len(AC.HEADER) - ws.col_count)
            ws.update(range_name="A1", values=[AC.HEADER])
        return ws
    except gspread.exceptions.WorksheetNotFound:
        if not create:
            return None
        ws = sh.add_worksheet("Accounts", rows=500, cols=len(AC.HEADER))
        ws.append_row(AC.HEADER)
        return ws


@st.cache_data(ttl=20, show_spinner=False)
def accounts_rows():
    """The Accounts tab, kept for 20 seconds so a screen redraw does not read the sheet again. Cleared after every write."""
    ws = accounts_ws()
    return ws.get_values("A1:J500") if ws else []


@st.cache_data(ttl=120, show_spinner=False)
def roster():
    """driver -> {team, handle}. Used before login, so it holds only names, teams and handles."""
    sh = book("PLLSTATS_ID")
    out = {}
    drv, hnd = _vals(sh, ["Driver!A2:B400", "Settings!K2:L400"])
    for r in drv:
        if r and r[0].strip():
            out[r[0].strip()] = {"team": (r[1].strip() if len(r) > 1 else ""), "handle": ""}
    for r in hnd:
        if r and r[0].strip() in out and len(r) > 1:
            out[r[0].strip()]["handle"] = r[1].strip().lstrip("@")
    return out


def _access_for(links):
    """The role and own drivers for a username, from its Accounts rows and the current roster (see pll_accounts.resolve_access)."""
    try:
        ro = roster()
    except Exception:
        ro = {}
    return AC.resolve_access(links, TEAMS, ro)


def _apply_links(links, stamp=True):
    """Fill the session from a user's Accounts rows. Returns '' on success, else a message.
    Admin only comes from an Active row whose Role column says admin; everyone else gets the team of their driver."""
    acc = _access_for(links)
    if not acc["role"]:
        return "Your claim is waiting for admin approval."
    st.session_state.update({"role": acc["role"], "user": links[0]["Username"], "own": acc["own"], "teams_ok": acc["teams"]})
    if stamp:
        try:
            ws = accounts_ws()
            ws.batch_update([{"range": f"H{x['_row']}", "values": [[f"{dt.datetime.now():%Y-%m-%d %H:%M}"]]} for x in links if x["Driver"] in acc["own"]], value_input_option="RAW")
        except Exception:
            pass
    return ""


def revalidate_session():
    """Personal logins only: on every run, check the sheet still gives this person the access the session holds. Demoted, removed or
    re-teamed accounts lose the old access within about 20 seconds instead of keeping it until they log out. If the sheet cannot be read, nothing changes."""
    user = st.session_state.get("user")
    if not user or st.session_state.get("_real"):
        return
    try:
        links = AC.user_links(accounts_rows(), user)
        acc = _access_for(links) if links else {"role": None, "own": {}, "teams": []}
    except Exception:
        return
    if not acc["role"]:
        forget()
        st.session_state["_revoked"] = True
        st.rerun()
    st.session_state["teams_ok"] = acc["teams"]
    if acc["role"] != st.session_state.get("role") or acc["own"] != st.session_state.get("own"):
        st.session_state.update({"role": acc["role"], "own": acc["own"]})
        st.rerun()


def personal_login(user, pw, keep=False):
    """Returns '' on success (and fills the session), else a message."""
    links = AC.user_links(accounts_rows(), user)
    if not links or not AC.verify_password(pw, links[0]["Credential"]):
        return "Wrong username or password."
    msg = _apply_links(links)
    if not msg and keep:
        remember("u", links[0]["Username"], SS.fingerprint(links[0]["Credential"]))
    return msg


# ---------------------------------------------------------------- stay signed in
COOKIE = "pll_session"
LINK_PARAM = "s"


def _secret():
    s = str(st.secrets.get("app", {}).get("SESSION_SECRET", "") or "")
    return s or "|".join(f"{k}={v}" for k, v in sorted(dict(st.secrets["passwords"]).items()))


def remember(kind, ident, fp):
    """Queue a signed cookie to be written to this browser on the next draw."""
    tok = SS.make_token(_secret(), kind, ident, fp)
    st.session_state["_cookie_op"] = ("set", tok)
    try:  # for browsers that refuse the cookie: the page address carries the same signed token, so a reload or a bookmark signs you back in
        st.query_params[LINK_PARAM] = SS.make_token(_secret(), kind, ident, fp, max_age=SS.URL_MAX_AGE)
    except Exception:
        pass


def forget():
    st.session_state.clear()
    st.session_state["signed_out"] = True  # do not restore from the old cookie in this session
    try:
        st.query_params.pop(LINK_PARAM, None)
    except Exception:
        pass
    st.session_state["_cookie_op"] = ("clear", "")


def apply_cookie_op():
    """Write the sign-in cookie. The script is drawn on every run while a cookie is wanted: a one-off draw was lost whenever the page
    re-ran right after logging in, and drawing it each run also renews the 30 days."""
    op = st.session_state.pop("_cookie_op", None)
    if op:
        st.session_state["_cookie_cur"] = (op[1], SS.MAX_AGE) if op[0] == "set" else ("", 0)
    cur = st.session_state.get("_cookie_cur")
    if not cur:
        return
    val, age = cur
    js = ('<script>try{var sec=(window.parent.location.protocol==="https:")?";Secure":"";'
          f'window.parent.document.cookie="{COOKIE}={val};max-age={age};path=/;SameSite=Lax"+sec;}}catch(e){{}}</script>')
    EMB.embed_html(js, 0)


def restore_session():
    """Sign in from the cookie on a fresh page load. Passwords are never in the cookie; a changed password or removed account stops it working.
    The reason it did or did not work is kept in _restore_note so an admin can see it under Account settings."""
    if st.session_state.get("role") or st.session_state.get("signed_out"):
        return
    note = "no sign-in cookie or page-address token reached the app"
    try:
        tok = st.context.cookies.get(COOKIE)
        src = "cookie"
        if not tok:
            tok, src = st.query_params.get(LINK_PARAM), "page address"
        if tok:
            got = SS.parse_token(_secret(), tok)
            if not got:
                note = f"{src} found but its signature or date is not valid (was SESSION_SECRET changed?)"
            else:
                kind, ident, fp = got
                if kind == "t":
                    role = next((r for r in TEAMS + ["admin"] if r == ident), None)
                    stored = st.secrets["passwords"].get(role) if role else None
                    if stored and SS.fingerprint(stored) == fp:
                        st.session_state["role"] = role
                        remember("t", role, fp)
                        note = f"restored from the {src}"
                    else:
                        note = f"{src} found but the password changed since"
                else:
                    links = AC.user_links(accounts_rows(), ident)
                    if links and SS.fingerprint(links[0]["Credential"]) == fp:
                        _apply_links(links, stamp=False)
                        remember("u", ident, fp)
                        note = f"restored from the {src}"
                    else:
                        note = f"{src} found but the account or password changed since"
    except Exception as e:
        note = f"restore failed: {why(e, 120)}"
    st.session_state["_restore_note"] = note


def set_handle_in_settings(driver, handle):
    ws = book("PLLSTATS_ID").worksheet("Settings")
    for i, r in enumerate(ws.get_values("K1:L60")):
        if i and r and r[0].strip() == driver:
            ws.batch_update([{"range": f"L{i + 1}", "values": [[handle]]}], value_input_option="RAW")
            break
    else:
        ws.append_row([driver, handle, ""], value_input_option="RAW")
    roster.clear()
    load.clear()


def apply_handle_renames(renames):
    """Rename a changed in-game handle everywhere it is stored: Settings (driver's handle), the Accounts tab and the PLL Inventory history.
    renames = {old: (driver, new)}. Returns a list of text lines saying what changed. Nothing is deleted; the old handle's rows are rewritten to the new one."""
    done = []
    for old, (driver, new) in renames.items():
        if not SC.HANDLE_OK.match(new or ""):
            done.append(f"{driver}: skipped, '{new}' is not a valid handle.")
            continue
        set_handle_in_settings(driver, new)
        n_acc = n_inv = 0
        ws = accounts_ws()
        if ws:
            ups = SC.rename_cells(ws.get_values("E1:E500"), 0, old, new)
            if ups:
                ws.batch_update([{"range": f"E{r}", "values": [[v]]} for r, v in ups], value_input_option="RAW")
                n_acc = len(ups)
                accounts_rows.clear()
        try:
            iw = book("PLLSTATS_ID").worksheet("PLL Inventory")
            ups = SC.rename_cells(iw.get_values("P1:P5000"), 0, old, new)
            for k in range(0, len(ups), 200):
                iw.batch_update([{"range": f"P{r}", "values": [[v]]} for r, v in ups[k:k + 200]], value_input_option="RAW")
            n_inv = len(ups)
        except Exception:
            pass
        done.append(f"{driver}: @{old} -> @{new} (Settings, {n_acc} account row(s), {n_inv} inventory row(s)).")
    return done


def claim_by_code():
    """True when profile claims must be proven with a one-time code from the Discord bot (set CLAIM_MODE = "discord" under [app] in Secrets)."""
    try:
        return str(st.secrets.get("app", {}).get("CLAIM_MODE", "")).lower() == "discord"
    except Exception:
        return False


def claim_code_check(driver, code):
    """(ok, message, sheet row, discord id) for a code typed by someone claiming `driver`. Read fresh every time."""
    try:
        rows = book(PERSONAL_ID).worksheet("Claim Codes").get_values("A1:F2000")
    except Exception:
        return False, "Claim codes are not set up yet. Ask an admin.", 0, ""
    try:
        aliases = book(PERSONAL_ID).worksheet("Discord Aliases").get_values("A2:B500")
    except Exception:
        aliases = []
    return PCL.check(rows, driver, code, aliases=aliases)


def claim_code_use(row):
    try:
        book(PERSONAL_ID).worksheet("Claim Codes").update_acell(f"F{row}", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"))
    except Exception:
        pass


def claim_flow(p, user=None):
    """Claim a driver profile: handle, team password and a consent tick, then a login. Turns on at once only if the handle matches the one on file; otherwise an admin approves it.
    user is set when an already logged-in personal account links another game account."""
    key = f"claim_{p}"
    S = st.session_state.setdefault(key, {"step": "start"})
    rows = []
    if S["step"] == "start":
        st.caption("Claim your driver to get your own login. You can claim more than one game account and use them all from one login.")
        drv = st.text_input("Your Discord name (the name used in the spreadsheets)", key=f"{key}_drv",
                            help="Your in-game username can be different. Use the name your team knows you by on Discord.")
        ros = OFF.strip_roster(roster(), HIDDEN_TEAMS)
        canon = next((k for k in ros if k.lower() == drv.strip().lower()), "") if drv.strip() else ""
        pre = ros.get(canon, {}).get("handle", "") if canon else ""
        handle = st.text_input("Your in-game username (the part after /racers/ in your profile link)", value=pre, key=f"{key}_hd_{canon}",
                               help="Filled in for you if your team already added it.")
        by_code = claim_by_code()
        if by_code:
            tpw = st.text_input("Claim code from Discord", key=f"{key}_tpw", max_chars=12,
                                help="In the league Discord server, type /link. The bot privately sends you a one-time code. It proves the Discord account is yours.")
        else:
            tpw = st.text_input("Your team password (the one your team uses to log in)", type="password", key=f"{key}_tpw",
                                help="Shows you are on that team. Ask your team lead if you do not have it.")
        ok = st.checkbox("This game account is mine, and I allow PLL Assistant to read its public profile page to fill in my race results.", key=f"{key}_ok")
        if st.button("Next", key=f"{key}_next", type="primary", disabled=not ok):
            h = handle.strip().lstrip("@")
            rows = accounts_rows()
            fails = st.session_state.get("fails", 0)
            tkey = "team:" + str((ros.get(canon) or {}).get("team", "?"))
            if fails >= 5 or THR().wait(tkey):
                st.error(PT.wait_text(THR().wait(tkey) or 900))
            elif not canon:
                st.error("No driver with that Discord name. Use it exactly as it appears in the league tables.")
            elif not SC.HANDLE_OK.match(h):
                st.error("The handle can only use letters, numbers, dots, dashes and underscores.")
            elif by_code and THR().wait("code:" + canon.lower()):
                st.error(PT.wait_text(THR().wait("code:" + canon.lower())))
            elif by_code and not (cc := claim_code_check(canon, tpw))[0]:
                st.session_state["fails"] = fails + 1
                THR().fail("code:" + canon.lower())
                st.error(cc[1])
            elif not by_code and not check_password(ros[canon]["team"], tpw):
                st.session_state["fails"] = fails + 1
                THR().fail(tkey)
                st.error("That is not the team password for this driver's team.")
            elif AC.claimed_by(rows, driver=canon):
                st.error("That driver is already claimed. Ask your team lead if it needs to be released.")
            elif AC.claimed_by(rows, handle=h):
                st.error("That handle is already linked to another driver.")
            else:
                S.update({"step": "creds", "discord": drv.strip(), "driver": canon, "team": ros[canon]["team"], "handle": h, "auto": ros[canon]["handle"].lower() == h.lower()})
                if by_code:
                    S["discord_id"] = cc[3]
                    claim_code_use(cc[2])
                st.rerun()
    elif S["step"] == "creds":
        status = "Active" if S.get("auto") else "Pending"
        if status == "Pending":
            st.info("Your team has no handle on file for this driver yet, so an admin will check @" + S["handle"] + " before the link turns on.")
        else:
            st.success(("Discord code accepted" if S.get("discord_id") else "Team password accepted") + f" and @{S['handle']} matches the one on file for {S['driver']}.")
        username = pw = pw2 = ""
        if not user:
            rows = accounts_rows()
            username = st.text_input("Choose a username", key=f"{key}_u")
            pw = st.text_input("Choose a password (8+ characters)", type="password", key=f"{key}_p1")
            pw2 = st.text_input("Repeat the password", type="password", key=f"{key}_p2")
        if st.button("Link it" if user else "Create my login", key=f"{key}_fin", type="primary"):
            err = ""
            if not user:
                rows = accounts_rows()
                err = AC.check_username(username, TEAMS_ALL + ["admin"], rows) or AC.check_password(pw, pw2)
            if err:
                st.error(err)
            else:
                try:
                    ws = accounts_ws(create=True)
                    cred = AC.hash_password(pw) if not user else AC.user_links(accounts_rows(), user)[0]["Credential"]
                    ws.append_row([user or username.strip(), cred, S["driver"], S["team"], S["handle"], status, f"{dt.date.today()}", "", "driver", S.get("discord", S["driver"])], value_input_option="RAW")
                    accounts_rows.clear()
                    if S.get("discord_id") and dcfg("bot_token") and dcfg("guild_id"):  # give the Driver and team roles in Discord
                        PD.grant_roles(dcfg("bot_token"), dcfg("guild_id"), S["discord_id"], ["Driver", S["team"]])
                    if status == "Active" and not roster().get(S["driver"], {}).get("handle"):
                        set_handle_in_settings(S["driver"], S["handle"])
                    st.session_state.pop(key, None)
                    if status == "Active":
                        if user:
                            st.session_state.setdefault("own", {})[S["driver"]] = S["handle"]
                        else:
                            personal_login(username.strip(), pw)
                        st.rerun()
                    st.success("Request sent. You can log in once an admin approves it.")
                except Exception as e:
                    save_error(e)


@st.cache_resource
def THR():
    """The one sign-in throttle for this server process, shared by every browser session."""
    return PT.Throttle()


def login():
    restore_session()
    apply_cookie_op()
    if st.session_state.get("role"):
        return True
    st.markdown(css("admin"), unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        st.markdown('<div class="hero"><div><div class="htag">Pit Lane Legends</div><h1>🏁 PLL Assistant</h1><p>Your Pit Lane Legends pit wall</p></div></div>'
                    '<div class="flagbar"></div><div class="lfeat"><div>🔧 Plan car upgrades and see what they cost</div><div>🃏 Build loadouts from your stash</div>'
                    '<div>📈 Track your results and rank</div><div>🔗 Find combos worth chasing</div></div>', unsafe_allow_html=True)
        if st.session_state.pop("_revoked", None):
            st.warning("Your access changed, so you were signed out. Log in again.")
        if closed_beta():
            st.warning("🧪 Closed alpha. Admins only. The live app is somewhere else.")
        with st.form("login"):
            user = st.text_input("Username")
            pw = st.text_input("Password", type="password")
            keep = st.checkbox("Keep me signed in on this device", value=True)
            go = st.form_submit_button("Log in", type="primary", width="stretch")
        st.caption("Forgot your password? Ask an admin to reset it.")
        with st.expander("New here? Claim your profile"):
            claim_flow("login")
    if go:
        fails = st.session_state.get("fails", 0)
        ukey = user.strip().lower()
        if fails >= 5 or THR().wait(ukey):
            st.error(PT.wait_text(THR().wait(ukey) or 900))
        elif (role := next((r for r in TEAMS + ["admin"] if r.lower() == user.strip().lower()), None)) and check_password(role, pw):
            st.session_state["role"] = role
            st.session_state["fails"] = 0
            THR().ok(ukey)
            if keep:
                remember("t", role, SS.fingerprint(st.secrets["passwords"].get(role)))
            st.rerun()
        elif not role:
            try:
                msg = personal_login(user.strip(), pw, keep)
            except Exception:
                msg = "Could not check that login right now. Try again in a minute."
            if not msg:
                st.session_state["fails"] = 0
                THR().ok(ukey)
                st.rerun()
            st.session_state["fails"] = fails + 1
            THR().fail(ukey)
            st.error(msg)
        else:
            st.session_state["fails"] = fails + 1
            THR().fail(ukey)
            st.error("Wrong username or password.")
    return False


# ---------------------------------------------------------------- data
@st.cache_resource
def sheets_governor():
    """One shared request counter for the whole server process (Google allows about 60 reads a minute); see pll_ratelimit."""
    return RL.Governor(limit=30, window=60.0)


@st.cache_resource
def client():
    import gspread

    if "gcp_service_account_json" in st.secrets:
        info = json.loads(st.secrets["gcp_service_account_json"])
    else:
        info = dict(st.secrets["gcp_service_account"])
    gc = gspread.service_account_from_dict(info)
    gov = sheets_governor()
    for target, name in ((getattr(gc, "http_client", None), "request"), (gc, "request")):   # gspread 6 keeps it on http_client, older versions on the client
        if target is not None:
            RL.wrap(target, name, gov)
    return gc


@st.cache_resource(ttl=3600)
def book(key):
    """A workbook handle by its Secrets name. Opening one costs a Google request, so each is opened once an hour, not on every read and write."""
    return _remember_tabs(client().open_by_key(st.secrets["app"][key]))


def _remember_tabs(sh, keep=300):
    """gspread asks Google for the tab list on every sh.worksheet(name), one read each. This keeps the list for a few minutes
    (a missing tab refreshes it first, and adding a tab clears it), which cuts a sync's reads a lot."""
    import time

    memo = {"at": 0.0, "tabs": {}}
    fetch, make = sh.worksheet, getattr(sh, "add_worksheet", None)

    def worksheet(title):
        if title in memo["tabs"] and time.time() - memo["at"] < keep:
            return memo["tabs"][title]
        ws = fetch(title)  # raises WorksheetNotFound when it is not there
        if time.time() - memo["at"] >= keep:
            memo["tabs"].clear()
        memo["at"] = memo["at"] or time.time()
        memo["tabs"][title] = ws
        return ws

    def add_worksheet(*a, **k):
        memo["tabs"].clear()
        memo["at"] = 0.0
        return make(*a, **k)

    sh.worksheet = worksheet
    if make:
        sh.add_worksheet = add_worksheet
    return sh


@st.cache_resource(ttl=3600, show_spinner=False)
def book_by_id(sheet_id):
    """A workbook by its ID (for example the PLLDrivers sheet), opened once an hour."""
    return _remember_tabs(client().open_by_key(sheet_id))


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
    """Read both workbooks. Google sometimes answers 429/5xx under load, so those are retried a few times before giving up."""
    import time
    import gspread
    for attempt in range(4):
        try:
            d = _load_once()
            d["loaded_at"] = time.time()
            return d
        except gspread.exceptions.APIError as e:
            code = getattr(e.response, "status_code", 0)
            if code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def _vals(sh, ranges, render=None):
    """Several ranges of one workbook in a single request (Google allows about 60 read requests a minute, so this matters)."""
    res = sh.values_batch_get(ranges, params={"valueRenderOption": render} if render else None)
    return [vr.get("values", []) for vr in res.get("valueRanges", [])]


def _stamp(ovr_rows):
    """Short fingerprint of the OVR tab (drivers, composites, ranks). The pairs and team tables follow from it, so when it changes every leaderboard changes."""
    return hashlib.md5(json.dumps(ovr_rows, default=str).encode()).hexdigest()


@st.cache_data(ttl=60, show_spinner=False)
def data_stamp():
    """One cheap read of OVR, shared by every open session, at most once a minute."""
    track = book("PLLTRACK_ID")
    return _stamp(_vals(track, ["OVR!A1:K100"], "UNFORMATTED_VALUE")[0])


def _load_once():
    import gspread
    track = book("PLLTRACK_ID")
    stats = book("PLLSTATS_ID")

    ovr_g = _vals(track, ["OVR!A1:K100"], "UNFORMATTED_VALUE")[0]
    teams_g, pairs_raw, syn_g = _vals(track, ["Teams!A4:I9", "Pairs!F1:O58", "Synergy!A4:E100"])
    core = ["Driver!A1:I400", "Car!A1:Z400", "Car!AA1:AJ100", "Skills!A1:AN400", "Sponsors!A1:AN200", "Ranked!A1:V60", "'Loadout Log'!A1:L2000", "Driver!J1:O60"]
    opt = ["Stash!A1:G3000", "Settings!A1:R400"]
    try:
        got = _vals(stats, core + opt)
    except gspread.exceptions.APIError as e:
        if getattr(e.response, "status_code", 0) != 400:  # 400 = an optional tab is missing: read without them
            raise
        got = _vals(stats, core) + [[], []]
    drv_g, car_g, cost_g, sk_g, sp_g, rk_g, lg_g, sell_g, stash_g, cfg = got

    ovr = to_df(ovr_g)
    ovr = ovr[ovr["Driver"].astype(str).str.strip() != ""].copy()
    for c in ["Daily AVG", "Ballast", "Daily Skill", "Ladder Skill", "Vej", "Composite", "Rank", "Tier"]:
        ovr[c] = pd.to_numeric(ovr[c], errors="coerce")
    teams = to_df(teams_g)
    syn = to_df(syn_g)
    syn = syn[syn["Driver 1"].astype(str).str.strip() != ""]

    drivers = to_df(drv_g)
    drivers = drivers[drivers["Driver"].astype(str).str.strip() != ""]
    car = to_df(car_g)
    car = car[car["Driver"].astype(str).str.strip() != ""]
    costs = L.parse_costs(cost_g)
    skills = to_df(sk_g)
    skills = skills[skills["Name"].astype(str).str.strip() != ""]
    sponsors = to_df(sp_g)
    sponsors = sponsors[sponsors["Name"].astype(str).str.strip() != ""]
    ranked = to_df(rk_g)
    ranked = ranked[ranked["Map"].astype(str).str.strip() != ""]
    log = to_df(lg_g)
    if not log.empty:
        log["_row"] = range(2, len(log) + 2)  # sheet row, so an edited loadout can be updated in place
    log = log[log["Driver"].astype(str).str.strip() != ""] if not log.empty else log
    if stash_g:
        stash = to_df(stash_g)
        stash = stash[stash["Driver"].astype(str).str.strip() != ""]
    else:
        stash = pd.DataFrame(columns=["Team", "Driver", "Type", "Name", "Rarity", "Uses", "Updated"])
    pick = lambda lo, hi: [(list(r) + [""] * 18)[lo:hi] for r in cfg]
    assign = {r[0].strip(): "".join(ch for ch in r[1].upper() if ch in "EHAR") for r in pick(0, 2)[1:] if r[0].strip()}
    try:  # which car area each card effect helps (editable in the sheet)
        emap = L.parse_effect_map(to_df(pick(6, 9)).to_dict("records"))
    except Exception:
        emap = dict(L.DEFAULT_EFFECT_CAT)
    sells = L.sell_values(sell_g)
    try:  # driver -> site handle for profile scans
        handles = {}
        for i, r in enumerate(pick(10, 14)):
            if i and r and r[0].strip():
                handles[r[0].strip()] = {"handle": (r[1].strip() if len(r) > 1 else ""), "last": (r[2].strip() if len(r) > 2 else ""), "row": i + 1, "insta": (r[3].strip() if len(r) > 3 else "")}
    except Exception:
        handles = {}
    ballast_rec = {}  # driver -> (last ballast reading, the day it applies to)
    for i, r in enumerate(pick(10, 16)):
        try:
            if i and r[0].strip() and str(r[4]).strip() and str(r[5]).strip():
                ballast_rec[r[0].strip()] = (float(str(r[4]).replace(",", ".")), dt.date.fromisoformat(str(r[5]).strip()))
        except ValueError:
            pass
    group_rec = {}  # driver -> (rounds in Group A, rounds that showed a group, the day it was saved), written by a sync
    for i, r in enumerate(pick(10, 18)):
        try:
            gs = GR.stored(r[6]) if i and r[0].strip() else None
            if gs:
                group_rec[r[0].strip()] = (gs[0], gs[1], dt.date.fromisoformat(str(r[7]).strip()))
        except ValueError:
            pass
    ratings = {"Skill": L.card_ratings(skills.to_dict("records")), "Sponsor": L.card_ratings(sponsors.to_dict("records"))}
    scores = CS.score_cards(skills.to_dict("records"), sponsors.to_dict("records"))   # one 0-100 score and rank per card and rarity (pll_cardscore)
    return OFF.strip(dict(stamp=_stamp(ovr_g), ballast_rec=ballast_rec, group_rec=group_rec, handles=handles, sells=sells, emap=emap, ratings=ratings, scores=scores, ovr=ovr, teams=teams, pairs=pairs_raw, syn=syn, drivers=drivers, car=car, costs=costs,
                          skills=skills, sponsors=sponsors, ranked=ranked, log=log, assign=assign, stash=stash), HIDDEN_TEAMS)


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
    ss = book(sheet_key)
    ss.worksheet(tab).append_row(row, value_input_option="USER_ENTERED")
    load.clear()


# ---------------------------------------------------------------- sections
def trends_for(d):
    """League trends from the drivers that have data: what the better half run, plus what Ranked maps ask for."""
    comp = {r["Driver"]: r["Composite"] for _, r in d["ovr"].iterrows() if pd.notna(r["Composite"])}
    rows = []
    for drv in d["drivers"]["Driver"]:
        if drv in comp:
            stats, _ = driver_stats(d, drv)
            rows.append({"composite": float(comp[drv]), "stats": stats, "car": car_levels(d, drv) or {}})
    return L.league_trends(rows, d["ranked"].to_dict("records"))


SCAN_PROMPT = (
    "These are screenshots of cards from the racing game Pit Lane Legends. Read every card you can see, in order. "
    "Return ONLY a JSON array, one object per card: "
    '{"type": "skill" or "sponsor", "name": str, "rarity": one of ' + ", ".join(L.RARITY_ORDER) + ', "uses": the number of uses or the count shown on the card, or null, '
    '"effects": {effect name: value text exactly as printed}, "confidence": "high" | "medium" | "low"}. '
    "Skill effect names must be one of: " + ", ".join(L.SKILL_EFFECTS) + ". Sponsor effect names must be one of: " + ", ".join(L.SPONSOR_FIELDS) + ". "
    "Write values exactly as printed: percentages like 3.5%, multipliers like 2.3*, counts like 3, sponsor placement gains like 4 X P. "
    "Only report what is clearly visible. Never guess a number. Use confidence high only when name, rarity and every value are sharp and unambiguous. "
    "If an image has no card, skip it. Output nothing but the JSON array."
)


def scan_cards(files):
    key = st.secrets.get("anthropic", {}).get("api_key", "")
    import anthropic

    api = anthropic.Anthropic(api_key=key)
    content = [{"type": "image", "source": {"type": "base64", "media_type": f.type or "image/png", "data": base64.b64encode(f.getvalue()).decode()}} for f in files]
    content.append({"type": "text", "text": SCAN_PROMPT})
    resp = api.messages.create(model=st.secrets["anthropic"].get("model", "claude-sonnet-5-5"), max_tokens=3000, messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    a, b = text.find("["), text.rfind("]")
    return L.validate_scan(json.loads(text[a:b + 1]) if a >= 0 and b > a else [])


def write_chart(driver, team, cards):
    """Fill empty cells on the Skills / Sponsors chart from scanned cards that read cleanly. Never overwrites a value.
    Every write is listed on the Scan Log tab. Returns the log rows."""
    from gspread.utils import rowcol_to_a1

    ss = book("PLLSTATS_ID")
    today, log = str(dt.date.today()), []
    for kind, tab, rng in (("Skill", "Skills", "A1:X400"), ("Sponsor", "Sponsors", "A1:H200")):
        cs = [c for c in cards if c["Type"] == kind and c["ok"] and c["effects"]]
        if not cs:
            continue
        ws = ss.worksheet(tab)
        vals = ws.get_values(rng)
        hdr = vals[0]
        updates = []
        for c in cs:
            vals = [list(r) + [""] * (len(hdr) - len(r)) for r in vals]
            hit = next((i for i, r in enumerate(vals) if i > 0 and r[0].strip().lower() == c["Name"].lower() and r[1].strip() == c["Rarity"]), None)
            if hit is None:  # reuse an empty template row of this rarity, else add at the bottom
                hit = next((i for i, r in enumerate(vals) if i > 0 and not r[0].strip() and r[1].strip() == c["Rarity"]), None)
                if hit is not None:
                    vals[hit][0] = c["Name"]
                    updates.append({"range": rowcol_to_a1(hit + 1, 1), "values": [[c["Name"]]]})
                    log.append([today, team, driver, kind, c["Name"], c["Rarity"], "new card row", "Name", c["Name"]])
            existing = dict(zip(hdr, vals[hit])) if hit is not None else None
            fills = L.chart_fills(existing, c)
            if hit is None:
                row = [""] * len(hdr)
                row[0], row[1], row[2] = c["Name"], c["Rarity"], kind
                for k, v in fills.items():
                    row[hdr.index(k)] = v
                ws.append_row(row, value_input_option="USER_ENTERED")
                vals.append(row)
                log += [[today, team, driver, kind, c["Name"], c["Rarity"], "new card row", k, v] for k, v in fills.items()]
                continue
            for k, v in fills.items():
                updates.append({"range": rowcol_to_a1(hit + 1, hdr.index(k) + 1), "values": [[v]]})
                vals[hit][hdr.index(k)] = v
                log.append([today, team, driver, kind, c["Name"], c["Rarity"], "filled empty cell", k, v])
        if updates:
            ws.batch_update(updates, value_input_option="USER_ENTERED")
    if log:
        try:
            logws = ss.worksheet("Scan Log")
        except Exception:  # the tab is only needed once scanning is switched on
            logws = ss.add_worksheet("Scan Log", rows=2000, cols=9)
            logws.append_row(["Date", "Team", "Driver", "Type", "Name", "Rarity", "Action", "Field", "Value"])
        logws.append_rows(log, value_input_option="USER_ENTERED")
    load.clear()
    return log


def _append_scan_log(ss, rows):
    """Adds rows to the Scan Log tab (made first if it is missing). A failed log never undoes a write that already happened."""
    if not rows:
        return
    try:
        logws = ss.worksheet("Scan Log")
    except Exception:
        logws = ss.add_worksheet("Scan Log", rows=2000, cols=9)
        logws.append_row(["Date", "Team", "Driver", "Type", "Name", "Rarity", "Action", "Field", "Value"])
    logws.append_rows(rows, value_input_option="USER_ENTERED")


def write_ratings(items):
    """Admin only. items = plan items from pll_ratecards.plan (set and clear). Reads the two card tabs again, writes ONLY the Rating cell of each card row that
    still says what the admin saw, and lists every write on the Scan Log tab. Returns (applied items, [(item, why skipped)], log note)."""
    need_admin()
    from gspread.utils import rowcol_to_a1

    ss = book("PLLSTATS_ID")
    today, who = str(dt.date.today()), str(st.session_state.get("user") or "admin")
    applied, skipped = [], []
    for kind, tab, rng in (("Skill", "Skills", "A1:AN400"), ("Sponsor", "Sponsors", "A1:AN200")):
        mine = [c for c in items if c["Type"] == kind]
        if not mine:
            continue
        ws = ss.worksheet(tab)
        grid = _with_retry(lambda: ws.get_values(rng))
        ups, skip = RC.plan_writes(grid, mine)
        skipped += skip
        if ups:
            _with_retry(lambda: ws.batch_update([{"range": rowcol_to_a1(r, c), "values": [[v]]} for r, c, v, _ in ups], value_input_option="RAW"))
            applied += ups
    note = ""
    try:
        _append_scan_log(ss, RC.log_rows(applied, who, today))
    except Exception:
        note = "The ratings were saved, but they could not be listed on the Scan Log tab."
    load.clear()
    return [u[3] for u in applied], skipped, note


def card_row(d, kind, name, rarity):
    df = d["skills"] if kind == "Skill" else d["sponsors"]
    m = df[(df["Name"] == name) & (df["Rarity"] == rarity)]
    return m.iloc[0].to_dict() if not m.empty else {}


def stash_entries(d, driver):
    """Cards this driver holds, as dicts with Type, Name, Rarity and total Uses (> 0 only)."""
    s = d["stash"]
    s = s[s["Driver"] == driver] if not s.empty else s
    out = [{"Type": r["Type"], "Name": r["Name"], "Rarity": r["Rarity"], "Uses": int(L.num(r["Uses"]))} for _, r in s.iterrows()]
    return [e for e in out if e["Uses"] > 0]


def _with_retry(fn, tries=4):
    """Run a sheet call again after a short wait when Google says it is going too fast (429 or 5xx)."""
    import time
    for n in range(tries):
        try:
            return fn()
        except Exception as e:
            if n == tries - 1 or not any(x in str(e) for x in ("429", "Quota", "500", "502", "503")):
                raise
            time.sleep((15 if ("429" in str(e) or "Quota" in str(e)) else 2) * (n + 1))  # the read quota is per minute, so a short wait does not help


def save_stash(team, driver, entries):
    """entries = [(Type, Name, Rarity, total uses)]. Updates the matching row or adds one; 0 uses keeps the row at 0.
    One read and one write per 200 rows, each retried when Google is rate limiting."""
    need_edit(driver)
    ws = book("PLLSTATS_ID").worksheet("Stash")
    vals = _with_retry(lambda: ws.get_values("A1:G3000"))
    index = {(r[1], r[2], r[3], r[4]): i + 1 for i, r in enumerate(vals) if i > 0 and len(r) > 4}
    today, updates, new = str(dt.date.today()), [], []
    for t, n, rar, u in entries:
        row = [team, driver, t, n, rar, int(u), today]
        key = (driver, t, n, rar)
        if key in index:
            updates.append({"range": f"A{index[key]}:G{index[key]}", "values": [row]})
        else:
            new.append(row)
    for k in range(0, len(updates), 200):
        _with_retry(lambda k=k: ws.batch_update(updates[k:k + 200], value_input_option="USER_ENTERED"))
    if new:
        # write below the last used row of the Stash data instead of letting Sheets guess where the table ends
        start = max(len(vals), 1) + 1
        need = start + len(new) - 1
        if need > ws.row_count:
            _with_retry(lambda: ws.add_rows(need - ws.row_count + 20))
        _with_retry(lambda: ws.update(range_name=f"A{start}", values=new, value_input_option="USER_ENTERED"))
    load.clear()


def count_input(label, row, held, key):
    """Ask how many of a card the driver owns. The sheet's Use Count (uses per stack) is used to show the stack breakdown."""
    total = int(st.number_input(label, 0, 99999, int(held), 1, key=key))
    size = L.stack_size(row)
    if size > 0 and total:
        st.caption(f"{L.uses_text(total, size)} (1 stack = {size})")
    return total


def stars_for(d, kind, name):
    return L.stars(d.get("ratings", {}).get(kind, {}).get(str(name).lower()))


def card_info(d, kind, name, rarity) -> dict:
    """The score record of one card and rarity (Score, Manual, Auto, Rank...), or {} when the sheet has no such card."""
    return d.get("scores", {}).get((kind, str(name).strip().lower(), rarity)) or {}


def card_score(d, kind, name, rarity):
    return card_info(d, kind, name, rarity).get("Score")


def card_decision(d, kind, name, rarity):
    """The score the sell/keep advice may use: only for cards the admin has rated (an auto score alone ranks a card but never sells it)."""
    return CS.decision_score(card_info(d, kind, name, rarity))


def is_admin() -> bool:
    return st.session_state.get("role") == "admin"


def need_admin():
    """Stops anything that is not an admin session (a team login, or an admin looking at the app as a team) before it changes shared data."""
    if not is_admin():
        raise PermissionError("Only admins can do this.")


def locked(name) -> bool:
    """True when this login may look at the driver but not change it.
    Admins can change anyone. A personal login changes only the drivers it claimed. A team login changes a driver only until somebody claims it."""
    if is_admin():
        return False
    if st.session_state.get("user"):
        return name not in st.session_state.get("own", {})
    try:
        return AC.active_claim(accounts_rows(), name) is not None
    except Exception:
        return False


def need_edit(name):
    if locked(name):
        raise PermissionError("This driver has been claimed. Only the owner or an admin can change it.")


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
    if "429" in str(e) or "Quota" in str(e):
        st.warning("Google is limiting how fast the app can use the sheets. Wait about a minute and try again.")
        return
    st.error(f"Could not save: {e}" if is_admin() else "Could not save right now. Tell your team lead.")


def _row_for(ws_vals, name, what):
    rows = [i for i, r in enumerate(ws_vals) if i > 0 and r and r[0] == name]
    if len(rows) != 1:
        raise ValueError(f"Expected one {what} row for {name}, found {len(rows)}")
    return rows[0] + 1


def write_car(name, levels):
    """Write part levels into the driver's row on the Car tab (columns C:Z only). Pass only parts that changed."""
    need_edit(name)
    from gspread.utils import rowcol_to_a1

    ws = book("PLLSTATS_ID").worksheet("Car")
    vals = ws.get_values("A1:Z80")
    hdr = vals[0]
    r = _row_for(vals, name, "Car")
    updates = [{"range": rowcol_to_a1(r, hdr.index(p) + 1), "values": [[int(v)]]} for p, v in levels.items() if p in hdr]
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    load.clear()


def write_driver(name, stats, level):
    """Write the six driver stats and level into the driver's row on the Driver tab (columns C:I)."""
    need_edit(name)
    ws = book("PLLSTATS_ID").worksheet("Driver")
    vals = ws.get_values("A1:I80")
    r = _row_for(vals, name, "Driver")
    ws.update(range_name=f"C{r}:I{r}", values=[[int(stats[s]) for s in STAT_COLS] + [int(level)]], value_input_option="USER_ENTERED")
    load.clear()


@st.cache_data(ttl=120, show_spinner=False)
def _plans_grid():
    """The Car Plans tab, read at most every two minutes (the planner reruns on every click, so reading it each time used up the quota)."""
    try:
        return book("PLLSTATS_ID").worksheet("Car Plans").get_values("A1:K1000")
    except Exception:
        return []


def plans_for(name):
    """Saved plans for a driver as (sheet row number, dict) pairs, newest last."""
    grid = _plans_grid()
    out = []
    for i, r in enumerate(grid[1:], start=2):
        r = list(r) + [""] * (11 - len(r))
        if r[2] == name and r[3] and r[3] != "Applied to Car tab":
            out.append((i, {"Date": r[0], "Plan name": r[3], "Total": r[4], "Levels": r[6], "Notes": r[8], "Status": r[9] or "Saved", "Updated": r[10]}))
    return out


def save_plan(name, team, pname, total, pts, levels_txt, active, notes, status):
    """Update the driver's plan with this name in place, or add a new row."""
    need_edit(name)
    ws = book("PLLSTATS_ID").worksheet("Car Plans")
    today = str(dt.date.today())
    row = [today, team, name, pname, total, pts, levels_txt, active, notes, status, today]
    _plans_grid.clear()  # decide from the sheet as it is now, not from the cached copy
    match = [r for r, pl in plans_for(name) if pl["Plan name"] == pname]
    try:
        if match:
            ws.update(range_name=f"A{match[-1]}:K{match[-1]}", values=[row], value_input_option="USER_ENTERED")
            return "updated"
        ws.append_row(row, value_input_option="USER_ENTERED")
        return "added"
    finally:
        _plans_grid.clear()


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
    df["_spread"] = pd.to_numeric(df["Spread"], errors="coerce")
    df = df.sort_values(["Avg composite", "_spread"], na_position="last").drop(columns="_spread").reset_index(drop=True)  # best average first; the closer pair wins a tie
    scored = df["Avg composite"].notna()  # a pair with a driver who has no composite yet is listed last and not ranked
    df.insert(0, "Pair rank", pd.array([None] * len(df), dtype="Int64"))
    df.loc[scored, "Pair rank"] = range(1, int(scored.sum()) + 1)
    return df


def by_rank(df):
    """Drivers best first: overall rank, then composite. Drivers with no rank yet go last."""
    out = df.copy()
    out["_c"] = pd.to_numeric(out.get("Composite"), errors="coerce")
    return out.sort_values(["Rank", "_c"], na_position="last", kind="stable").drop(columns="_c")


def team_ranking(teams):
    """The Teams tab best first: lowest median composite, then lowest median Daily average. Teams with no ranked drivers go last."""
    if teams is None or teams.empty:
        return teams
    t = teams.copy()
    num = lambda c: pd.to_numeric(t[c], errors="coerce") if c in t else pd.Series([float("nan")] * len(t), index=t.index)
    t["_m"], t["_d"] = num("Median composite"), num("Median Daily average")
    t = t[t["Team"].astype(str).str.strip() != ""].sort_values(["_m", "_d"], na_position="last", kind="stable").drop(columns=["_m", "_d"]).reset_index(drop=True)
    for c in ("Median composite", "Median Daily average", "Best Daily average"):
        if c in t:
            t[c] = pd.to_numeric(t[c], errors="coerce")
    medal = {1: "🥇", 2: "🥈", 3: "🥉"}
    t.insert(0, "#", [medal.get(i, str(i)) for i in range(1, len(t) + 1)])
    return t


@st.fragment(run_every="60s")
def live_watch(d):
    """Every minute, checks whether the sheet's standings moved. If so, reloads, so drivers, teams and pairs all re-sort without a manual refresh."""
    try:
        now = data_stamp()
    except Exception:
        return
    seen = st.session_state.setdefault("_stamp_seen", d.get("stamp"))
    if now and now != d.get("stamp") and now != seen:
        st.session_state["_stamp_seen"] = now  # act once per change, so a lagging cache cannot cause a reload loop
        load.clear()
        st.rerun()


def partner_map(pairs):
    m = {}
    for _, r in pairs.iterrows():
        pr = "" if pd.isna(r["Pair rank"]) else int(r["Pair rank"])
        m[r["Driver A"]] = (r["Driver B"], pr, r["Known synergy"])
        m[r["Driver B"]] = (r["Driver A"], pr, r["Known synergy"])
    return m


def change_password_panel():
    """Personal accounts can change their own password; this device stays signed in."""
    user = st.session_state.get("user")
    if not user:
        return
    with st.expander(lbl("🔑", "Change my password")):
        cur = st.text_input("Current password", type="password", key="cp_cur")
        n1 = st.text_input("New password (8+ characters)", type="password", key="cp_new")
        n2 = st.text_input("New password again", type="password", key="cp_new2")
        if st.button("Change password", key="cp_go"):
            links = AC.user_links(accounts_rows(), user)
            msg = AC.check_password(n1, n2)
            if not links or not AC.verify_password(cur, links[0]["Credential"]):
                st.error("Your current password is not right.")
            elif msg:
                st.error(msg)
            else:
                try:
                    cred = AC.hash_password(n1)
                    accounts_ws().batch_update([{"range": f"B{x['_row']}", "values": [[cred]]} for x in links], value_input_option="RAW")
                    accounts_rows.clear()
                    remember("u", user, SS.fingerprint(cred))
                    st.success("Password changed. Other devices will ask you to log in again.")
                except Exception as e:
                    save_error(e)


def patch_notes_panel():
    """Sidebar line pointing at the Patch notes page."""
    from patch_notes_beta import BETA_VERSION
    st.caption(lbl("📝", f"v{vshow(BETA_VERSION)} · what's new is under Patch notes"))


def patch_notes_page():
    """The Patch notes page: one card per patch, the same shape every time, grouped by series."""
    from patch_notes import PATCHES, SECTIONS, series_of
    from patch_notes_beta import BETA_PATCHES, BETA_VERSION
    from patch_notes_beta import CHANNEL
    if is_admin() and (dcfg("updates_webhook") or dcfg("announce_webhook")):
        if st.button("Post the latest patch notes to Discord", key="pn_dc"):
            ok, m = discord_send("updates", [PD.patch_embed(BETA_PATCHES[0])])
            if ok:
                st.success("Posted.")
            else:
                st.error(m or "No Discord webhook is set.")
    _render_patches(BETA_PATCHES + PATCHES, f"v{vshow(BETA_VERSION)}" + (f" ({CHANNEL})" if closed_beta() else ""), lambda v: "Pre-release " + ("0.x" if series_of(v) == "Before 1.0" else series_of(v)))


def _render_patches(patches, current, series_of):
    from patch_notes import SECTIONS, section_items
    st.subheader("Patch notes")
    st.caption(f"You are on {current}. Newest first.")
    groups = {}
    for pt in patches:
        groups.setdefault(sshow(pt.get("series") or series_of(pt["v"])), []).append(pt)
    opts = list(groups) + ["All"]
    pick = st.radio("Show", opts, horizontal=True, key="pn_series", label_visibility="collapsed")
    for pt in (patches if pick == "All" else groups[pick]):
        with st.container(border=True):
            st.markdown(f'<div class="pn-ver"><b>v{vshow(pt["v"])}</b>' + (f'<span class="pn-tag">{pt["tag"]}</span>' if pt.get("tag") and closed_beta() else "")
                        + f'<span class="pn-date">{pt["date"]}</span></div>', unsafe_allow_html=True)
            st.markdown(f'**{pt["title"]}**')
            for key, label in SECTIONS:
                items = section_items(pt, key)
                if items:
                    st.markdown(f"_{label}_\n" + "\n".join(f"- {i}" for i in items))


def ribbon(d, role, admin, mine_drivers):
    """Row of headline tiles under the hero (drivers, best rank, team average, league leader)."""
    try:
        ovr = d["ovr"]
        ranked = ovr[pd.notna(ovr["Composite"])]
        tiles = []
        if admin:
            tiles.append(("Drivers", str(len(ovr)), "all teams"))
        else:
            tm = ovr[ovr["Team"] == role]
            tiles.append(("Team drivers", str(len(tm)), role))
            tr = tm[pd.notna(tm["Composite"])]
            if not tr.empty:
                tiles.append(("Team average", f"{tr['Composite'].mean():.2f}", "composite, lower is better"))
        if not ranked.empty:
            top = ranked.sort_values("Composite").iloc[0]
            tiles.append(("League leader", html_mod.escape(str(top["Driver"])), f"{top['Composite']:.2f}"))
        mine = ovr[ovr["Driver"].isin(mine_drivers or [])]
        mine = mine[pd.notna(mine["Rank"])]
        if not mine.empty and len(mine_drivers or []) <= 3:
            b = mine.sort_values("Rank").iloc[0]
            tiles.append(("Your best rank", f"#{int(b['Rank'])}", html_mod.escape(str(b["Driver"]))))
        if not tiles:
            return
        st.markdown('<div class="ribbon">' + "".join(f'<div class="rtile"><small>{a}</small><b>{b}</b><i>{c}</i></div>' for a, b, c in tiles) + "</div>",
                    unsafe_allow_html=True)
    except Exception:
        pass


def podium(ovr):
    """Top three by overall rank as podium steps (P2, P1, P3 left to right)."""
    try:
        top = ovr[pd.notna(ovr["Rank"])].sort_values("Rank").head(3)
        if len(top) < 3:
            return
        cells = []
        order = [(top.iloc[1], "p2", "🥈"), (top.iloc[0], "p1", "🥇"), (top.iloc[2], "p3", "🥉")]
        for r, cls, medal in order:
            if beta_on():
                medal = ART.rank_badge(int(r["Rank"]), 52) or medal
            comp = f"{r['Composite']:.2f}" if pd.notna(r.get("Composite")) else "-"
            cells.append(f'<div class="pstep {cls}"><div class="pm">{medal}</div><div class="pn2">{html_mod.escape(str(r["Driver"]))}</div>'
                         f'<div class="pt">{html_mod.escape(str(r.get("Team", "")))}</div><div class="pc">{comp}</div></div>')
        st.markdown('<div class="podium">' + "".join(cells) + "</div>", unsafe_allow_html=True)
    except Exception:
        pass


def driver_card(d, name, o):
    """Header card: avatar, name, team/level/rank pills and the six driver stats as bars."""
    stats, level = driver_stats(d, name)
    pills = [f'<span class="dpill">{html_mod.escape(str(team_of(d, name)))}</span>']
    if level:
        pills.append(f'<span class="dpill hot">Level {html_mod.escape(str(level))}</span>')
    if o is not None and not o.empty and pd.notna(o.iloc[0]["Rank"]):
        pills.append(f'<span class="dpill hot">Rank #{int(o.iloc[0]["Rank"])}</span>')
    bars = "".join(f'<div class="sbar"><span>{html_mod.escape(k)}</span><div class="sb"><div style="width:{min(v, 10) * 10}%"></div></div><b>{v}</b></div>' for k, v in stats.items())
    if beta_on() and o is not None and not o.empty:  # league tier hexagon, and a medal for the top ten
        tb = ART.tier_badge(o.iloc[0].get("Tier"), 30)
        rb = ART.rank_badge(o.iloc[0]["Rank"], 34) if pd.notna(o.iloc[0]["Rank"]) else None
        pills += [f'<span class="dbadge" title="League tier">{tb}</span>' if tb else "", f'<span class="dbadge" title="Overall rank">{rb}</span>' if rb else ""]
    st.markdown(f'<div class="dcard"><div class="davatar">{html_mod.escape(name[:2].upper())}</div><div class="dmain"><div class="dname">{html_mod.escape(name)}</div>'
                f'<div class="dpills">{"".join(pills)}</div></div><div class="dstats">{bars}</div></div>', unsafe_allow_html=True)


def profile_overview(d, name, pairs):
    levels = car_levels(d, name)
    o = d["ovr"][d["ovr"]["Driver"] == name]
    driver_card(d, name, o)
    instagram_box(d, name)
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
    if not o.empty:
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


def plan_html(steps, stages, group_a):
    """The planner's header: the next upgrade as one card, and the stages of the list as a strip (done, next, waiting, ignored)."""
    nxt = steps[0] if steps else None
    card = ""
    if nxt:
        card = (f'<div class="pnext"><small>Buy next</small><b>{html_mod.escape(nxt["Upgrade"])}</b>'
                f'<span class="pcoins">{nxt["Coins"]:,.0f} coins' + (f' · {nxt["Dev points"]:g} dev point(s)' if nxt["Dev points"] else "") + '</span>'
                f'<i>{html_mod.escape(nxt["Stage"])}: {html_mod.escape(nxt["Why"])}</i></div>')
    chips = []
    for r in stages:
        label = {"Next": "Working on this", "Waiting": "Later", "Done": "Done", "Ignore": "Ignore for now"}[r["State"]]
        extra = f'{r["Steps"]} upgrades · {r["Coins"]:,.0f} coins' if r["Steps"] else ("not in Group A" if r["State"] == "Ignore" else "nothing left")
        chips.append(f'<div class="pstage {r["State"].lower()}"><small>{label}</small><b>{html_mod.escape(r["Stage"])}</b><span>{extra}</span></div>')
    st.markdown(card + '<div class="pstages">' + "".join(chips) + "</div>", unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def _inv_rows():
    """The PLL Inventory tab (one row per change of a synced game account), read at most every 5 minutes. [] when it cannot be read."""
    try:
        return book("PLLSTATS_ID").worksheet("PLL Inventory").get_values("A2:R4000")
    except Exception:
        return []


def upgrade_eta_block(d, name, steps):
    """Under the planner's list: when each of the next upgrades becomes affordable, from the balance history of this driver's synced game account.
    Hidden until there are enough clean readings; a change of more than 500 coins in a day (a purchase or a chest) is never counted as income."""
    if not steps:
        return
    pts, last = INC.for_driver(_inv_rows(), name)
    est = INC.income(pts)
    with st.container(border=True):
        st.markdown("**How long until you can afford them**")
        if not last:
            st.caption("Sync this driver's game account (Profile, Account) and the app will start keeping a balance history to estimate this.")
            return
        st.caption(f"You had {last[1]:,} coins at the last sync ({last[0]:%-m-%-d}). " + UPG.eta_line(est, len(pts)))
        if est:
            rows = UPG.eta_rows(steps, last[1], est, 5)
            st.dataframe(pd.DataFrame([{"Upgrade": r["Upgrade"], "Cost": f"{r['Coins']:,.0f}", "All of the list up to here": f"{r['Running total']:,.0f}", "Affordable": r["When"]} for r in rows]),
                         hide_index=True, width="stretch")
            st.caption("Assumes you buy in the order of the list and your income stays about the same. It is an estimate, not a promise.")


def driver_focus_card(d, name):
    """Which driver stat to raise next: one category at a time, in the league's order."""
    stats, _ = driver_stats(d, name)
    f = UPG.focus(stats, UPG.DRIVER_ORDER)
    with st.container(border=True):
        if not stats:
            st.caption("No driver stats on file yet. Sync your game account and they fill in.")
        elif not f:
            st.markdown("**Driver stats: every category is at 10.**")
        else:
            st.markdown(f"**Work on {f['name']} next** ({f['level']} of {UPG.CAP}, {f['left']} to go)")
            st.caption("One category at a time, in this order: " + ", ".join(UPG.DRIVER_ORDER) + "." + (f" Then {f['next']}." if f["next"] else ""))


def garage_strip(d, name):
    """The four steps of My garage with where this driver stands in each."""
    cur = car_levels(d, name) or {}
    mf = UPG.focus(cur, UPG.MAIN_ORDER)
    stats, _ = driver_stats(d, name)
    df = UPG.focus(stats, UPG.DRIVER_ORDER)
    rec = d.get("ballast_rec", {}).get(name)
    cols = st.columns(4)
    cols[0].metric("1 · Build", "Mains at 10" if (cur and not mf) else (f"{mf['name']} {mf['level']}/10" if mf else "No car data"))
    cols[1].metric("2 · Driver", "All at 10" if (stats and not df) else (f"{df['name']} {df['level']}/10" if df else "No stats"))
    cols[2].metric("3 · Cards", "Loadout and stash")
    cols[3].metric("4 · Daily and ballast", f"{rec[0]:g}" if rec else "No reading", f"for {rec[1]:%-m-%-d}" if rec else None, delta_color="off")


GARAGE_STEPS = ["1 · Build", "2 · Driver", "3 · Cards", "4 · Daily and ballast"]


def my_garage(d, name, pairs, mine_drivers, view_only):
    """One guided page for everything a driver keeps up to date, in the order the league settled on: build, driver, cards, then daily and ballast.
    Each step is the same editor as before (so it writes to the same sheets); this page only puts them in order and says what to do next."""
    st.caption("Everything here is filled in by Sync now (Profile, Account). Use these pages only to correct something or to plan the next upgrade.")
    garage_strip(d, name)
    step = st.radio("Step", GARAGE_STEPS, horizontal=True, key=f"garage_step_{name}", label_visibility="collapsed")
    if step == GARAGE_STEPS[0]:
        _profile_section("Car Planner", d, name, pairs, mine_drivers, view_only)
    elif step == GARAGE_STEPS[1]:
        _profile_section("Driver Skills", d, name, pairs, mine_drivers, view_only)
    elif step == GARAGE_STEPS[2]:
        which = st.radio("Cards", ["Loadout", "Stash"], horizontal=True, key=f"garage_cards_{name}", label_visibility="collapsed")
        _profile_section(which, d, name, pairs, mine_drivers, view_only)
    else:
        rec = d.get("ballast_rec", {}).get(name)
        st.markdown("**Ballast**")
        st.caption("Ballast only matters in the Daily. Sync reads it from the game and writes it for you; you only need the box below if the number looks wrong." +
                   (f" Last reading {rec[0]:g}, counted from {rec[1]:%-m-%-d}." if rec else ""))
        if view_only:
            st.caption("🔒 View only for a claimed driver.")
        else:
            ballast_panel(d, [name], name)
        st.markdown("**Daily and ladder results**")
        st.caption("Your Daily, Vej and ladder finishes are filled in by Sync now as well. Use Profile, Race data to scan them by hand.")


def pit_choice(d, name):
    """Whether the planner includes pit upgrades. Worked out from the driver's last synced ladder rounds (Group A in half of them, a quarter for Edge); a driver can
    still decide by hand, and one who races garage-car ranked rounds can include them anyway, since those use the garage pit levels too. -> True / False."""
    rec = d.get("group_rec", {}).get(name)
    auto = GR.from_stored(rec[0], rec[1], team_of(d, name)) if rec else None
    with st.container(border=True):
        st.markdown("**Pit upgrades**")
        if auto and auto["qualifies"] is not None:
            st.caption(f"{GR.sentence(auto)} Worked out from your last sync ({rec[2]:%-m-%-d}).")
            if not st.checkbox("Decide this myself instead", key=f"grpa_ov_{name}"):
                if auto["qualifies"]:
                    return True
                return st.checkbox("I race garage-car ranked rounds (they use my pit levels too)", key=f"grpa_rk_{name}")
        else:
            st.caption((GR.sentence(auto) + " " if auto else "") + "Sync your game account and the app works this out by itself. Until then, one quick question:")
        grp = st.radio("Are you in Group A consistently?", ["Yes", "No"], index=0 if (auto and auto["qualifies"]) else 1, horizontal=True, key=f"grpa_{name}",
                       help="Pit upgrades only pay off for a player who races in the top group round after round, or in garage-car ranked rounds.")
        if grp == "No":
            st.caption("Then the Pit upgrades are left out of the list below.")
            return st.checkbox("I race garage-car ranked rounds (they use my pit levels too)", key=f"grpa_rk_{name}")
        return True


def tab_planner(d, name):
    st.caption("Edit Current to match the real car: changes are written to the sheet automatically. Edit Target to plan and price upgrades. Mains can go to 20; levels above 10 are dev upgrades.")
    sheet_cur = car_levels(d, name)
    if sheet_cur is None:
        st.warning("No car data on file for this driver. Fill in the Current column; it is saved to the sheet as you go.")
        sheet_cur = {p: 0 for p in car_parts(d)}
    parts = list(sheet_cur)
    costs_, combos_ = d["costs"], d["costs"]["combos"]
    grp = pit_choice(d, name)
    steps, stages = AD.priority_plan(costs_, sheet_cur, combos_, d.get("assign"), group_a=grp)
    plan_html(steps, stages, grp)
    if steps:
        total_left = steps[-1]["Running total"]
        st.caption(f"{len(steps)} single upgrades left in this list, {total_left:,.0f} coins in all. The first one is the next thing to buy.")
        shown = st.slider("How many of the next upgrades to show", 5, min(len(steps), 60), min(12, len(steps)), key=f"plan_n_{name}") if len(steps) > 5 else len(steps)
        st.dataframe(pd.DataFrame(steps[:shown])[["Order", "Stage", "Upgrade", "Coins", "Running total", "Why"]], hide_index=True, width="stretch", column_config={
            "Coins": st.column_config.NumberColumn("Coins", format="%d"), "Running total": st.column_config.NumberColumn("Running total", format="%d")})
    else:
        st.success("Nothing left in the list for this car.")
    upgrade_eta_block(d, name, steps)
    stats_block(d, name)

    plans = plans_for(name)
    opts = ["Start fresh"] + [f"{pl['Plan name']} ({pl['Status']}, {pl['Updated'] or pl['Date']})" for _, pl in plans]
    pick = st.selectbox("Reopen a saved plan", opts, key=f"pl_open_{name}")
    reopened = plans[opts.index(pick) - 1][1] if pick != opts[0] else None
    srcs = ["My current car"] + ([f"The list: the next {n} upgrades" for n in (3, 10, 25) if len(steps) > n] + [f"The list: all {len(steps)} upgrades"] if steps else [])
    src = st.selectbox("Start the targets from", srcs, key=f"pl_src_{name}", disabled=reopened is not None)
    start = dict(sheet_cur)
    if reopened:
        lv = L.parse_levels(reopened["Levels"])
        start = {p: lv.get(p, sheet_cur[p]) for p in parts}
    elif src.startswith("The list: the next "):
        start = AD.targets_after(sheet_cur, steps[:int(src.split()[4])])
    elif src.startswith("The list: all "):
        start = AD.targets_after(sheet_cur, steps)
    auto_key = f"auto_{name}"
    pb_box()
    if ai_on():
        with st.expander("Auto build (assistant)"):
            auto_on = st.checkbox("Let the assistant suggest targets for me", key=f"auto_on_{name}",
                                  help="Off by default. Uses what the better drivers run, what Ranked maps ask for, and your combos.")
            if auto_on:
                budget = int(st.number_input("Coins to spend", 0, 100_000_000, 100_000, 5_000, key=f"auto_budget_{name}"))
                if st.button("Suggest a build", key=f"auto_go_{name}"):
                    tr = trends_for(d)
                    res = L.auto_car_plan(d["costs"], sheet_cur, d["costs"]["combos"], budget, tr, d.get("assign"))
                    st.session_state[auto_key] = {**res, "n": tr["drivers_with_data"]}
                a = st.session_state.get(auto_key)
                if a:
                    st.caption(f"Suggested targets are filled in below ({a['spent']:,.0f} of {a['budget']:,.0f} coins). " + ("; ".join(a["why"]) + ". " if a["why"] else "")
                               + f"Trends come from {a['n']} drivers with data, so treat them as a starting point. Edit any target.")
    auto_active = ai_on() and bool(st.session_state.get(f"auto_on_{name}")) and st.session_state.get(auto_key) is not None and reopened is None and src == srcs[0]
    if auto_active:
        start = {p: max(sheet_cur[p], st.session_state[auto_key]["targets"].get(p, sheet_cur[p])) for p in parts}
    base = pd.DataFrame({"Part": parts, "Group": [L.part_group(p) for p in parts], "Current": [sheet_cur[p] for p in parts], "Target": [start[p] for p in parts]})
    ed = st.data_editor(base, hide_index=True, width="stretch", key=f"plan_{name}_{pick}_{src}_{int(st.session_state[auto_key]["spent"]) if auto_active else 0}", disabled=["Part", "Group"],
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
        steps, _, _, _ = L.upgrade_path(d["costs"], cur2, tgt, d["costs"]["combos"], dev_made=made, assign=d.get("assign"))
        st.markdown("**Upgrade path: do these in this order**")
        st.caption("Unlock combos first (level 5), then fill out to 10, then dev upgrades. Parts of Handling combos come first, then Engine, then Aero; after that parts that sit in more combos, cheaper ones before dearer ones. The helper only recommends dev upgrades on Engine and Handling.")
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
    if ai_on():
        with st.expander("Auto-suggest stat points (assistant)"):
            sk_on = st.checkbox("Let the assistant suggest where to spend stat points", key=f"sk_auto_on_{name}",
                                help="Off by default. Uses what the better drivers carry and what Ranked maps ask for.")
            if sk_on:
                n_pts = int(st.number_input("Points to spend", 1, 54, 3, 1, key=f"sk_auto_pts_{name}"))
                tr = trends_for(d)
                res = L.auto_driver_build(new, n_pts, tr)
                if res["added"]:
                    st.dataframe(pd.DataFrame({"Stat": STAT_COLS, "Now": [new[x] for x in STAT_COLS], "Suggested": [res["stats"][x] for x in STAT_COLS]}), hide_index=True, width="stretch")
                    st.caption(" · ".join(res["why"].values()) + f". Based on {tr['drivers_with_data']} drivers with data, so it is a guide, not a rule.")
                    st.button("Use these stats", key=f"sk_auto_use_{name}",
                              on_click=lambda: st.session_state.update({f"sk_{name}_{x}": res["stats"][x] for x in STAT_COLS}))
                else:
                    st.caption("Every stat is already at 10.")
    if st.button("Save driver skills", key=f"sk_save_{name}"):
        try:
            write_driver(name, new, shown)
            st.success(f"Saved: stat total {total}, level {shown}.")
            st.rerun()
        except Exception as e:
            save_error(e)


NEW_LOADOUT = 0


def update_loadout_row(row, values, driver):
    need_edit(driver)
    ws = book("PLLSTATS_ID").worksheet("Loadout Log")
    who = ws.get_values(f"C{row}")
    if not who or not who[0] or who[0][0] != driver:
        raise RuntimeError("That log row has moved. Reload the page and try again.")
    ws.batch_update([{"range": f"A{row}:L{row}", "values": [values]}], value_input_option="USER_ENTERED")
    load.clear()


def loadout_label(r):
    pl = f" · P{r['Placement']}" if str(r.get("Placement", "")).strip() else ""
    return f"{r['Date']} · {r['Skill']} {r['Skill rarity']} + {r['Sponsor']} {r['Sponsor rarity']} · {r['Mode']}{pl}"


def load_pick(name, pick):
    """Callback for the Stash tab: open a recommended loadout as a new entry in the Loadout tab."""
    n = st.session_state.get(f"lo_pf_n_{name}", 0) + 1
    st.session_state[f"lo_pf_n_{name}"] = n
    st.session_state[f"lo_pf_{name}"] = {"Skill": pick["Skill"], "Skill rarity": pick["Skill rarity"], "Sponsor": pick["Sponsor"],
                                         "Sponsor rarity": pick["Sponsor rarity"], "Mode": pick.get("Style", ""), "n": n}
    st.session_state[f"lo_force_{name}"] = NEW_LOADOUT
    st.toast("Loaded into your Loadout tab")


def tab_loadout(d, name):
    sk, sp = d["skills"], d["sponsors"]
    held = {(e["Type"], e["Name"], e["Rarity"]): e["Uses"] for e in stash_entries(d, name)}
    lg = d["log"]
    mine = lg[lg["Driver"] == name].sort_values("_row", ascending=False) if not lg.empty else lg
    recs = mine.head(8).to_dict("records") if not mine.empty else []
    byrow = {int(r["_row"]): r for r in recs}
    opts = list(byrow) + [NEW_LOADOUT]
    force = st.session_state.pop(f"lo_force_{name}", None)
    if force is not None:
        st.session_state[f"lo_sel_{name}"] = force if force in opts else opts[0]
    sel = st.selectbox("Loadout to edit", opts, key=f"lo_sel_{name}",
                       format_func=lambda v: "Start a new loadout" if v == NEW_LOADOUT else ("Current: " if v == opts[0] else "") + loadout_label(byrow[v]))
    cur = byrow.get(sel)
    if sel != NEW_LOADOUT:
        st.session_state.pop(f"lo_pf_{name}", None)
    pf = st.session_state.get(f"lo_pf_{name}") if sel == NEW_LOADOUT else None
    base = cur or pf or {}
    sid = str(sel) if cur else f"new{(pf or {}).get('n', 0)}"

    def picker(col, kind, df, label, dname, drar, key):
        owned = sorted({n for (t, n, r) in held if t == kind})
        names = owned + [n for n in sorted(df["Name"].unique()) if n and n not in owned]
        n = col.selectbox(label, names, index=names.index(dname) if dname in names else 0, key=f"{key}_{name}_{sid}",
                          format_func=lambda x: ("✔ " if x in owned else "") + x + (f"  {stars_for(d, kind, x)}" if stars_for(d, kind, x) else ""))
        rars = [r for r in RARITIES if r in set(df[df["Name"] == n]["Rarity"])] or RARITIES
        mine_r = sorted((r for (t, nn, r) in held if t == kind and nn == n), key=L.rarity_index, reverse=True)
        default = drar if (n == dname and drar in rars) else (mine_r[0] if mine_r and mine_r[0] in rars else ("Gold" if "Gold" in rars else rars[0]))
        r = col.selectbox(f"{label} rarity", rars, index=rars.index(default), key=f"{key}r_{name}_{sid}_{n}",
                          format_func=lambda x: f"{RARITY_ICON.get(x, '')} {x}" + (f" · {held[(kind, n, x)]} owned" if (kind, n, x) in held else ""))
        return n, r

    c4, c5 = st.columns(2)
    skill, srar = picker(c4, "Skill", sk, "Skill", base.get("Skill"), base.get("Skill rarity"), "lo_sk")
    spon, sprar = picker(c5, "Sponsor", sp, "Sponsor", base.get("Sponsor"), base.get("Sponsor rarity"), "lo_sp")
    skrow, sprow = card_row(d, "Skill", skill, srar), card_row(d, "Sponsor", spon, sprar)
    st.caption(f"**{skill} {srar}:** {L.effects_text(skrow, 'Skill')}  \n**{spon} {sprar}:** {L.effects_text(sprow, 'Sponsor')}")

    for kd, nm, rw in (("Skill", skill, skrow), ("Sponsor", spon, sprow)):
        sp_ = L.sell_price(rw, srar if kd == "Skill" else sprar, d.get("sells"))
        extra = (f" · sells for {sp_:g}" if sp_ is not None else "")
        rar_ = srar if kd == "Skill" else sprar
        sc_ = card_score(d, kd, nm, rar_)
        dc_ = card_decision(d, kd, nm, rar_)
        adv = CS.advice(dc_, rar_)
        if stars_for(d, kd, nm) or extra or sc_ is not None or adv:
            st.caption(f"{nm}: {stars_for(d, kd, nm)}{' ' if stars_for(d, kd, nm) else ''}{f'score {sc_:.0f}' if sc_ is not None else ''}{extra}" + (f" · {adv}: {CS.why(dc_, rar_)}" if adv else ""))
    st.caption("A card is used once on the Daily and stays active for all the non-ranked rounds that day.")
    mode = str(base.get("Mode", "") or "")  # the recommendation style it came from, if any
    place = st.text_input("Placement (leave blank to just record the loadout)", value=str(base.get("Placement", "")) if cur else "", key=f"lo_pl_{name}_{sid}")
    notes = st.text_input("Notes", value=str(base.get("Notes", "")) if cur else "", key=f"lo_nt_{name}_{sid}")
    newd = {"Skill": skill, "Skill rarity": srar, "Sponsor": spon, "Sponsor rarity": sprar, "Mode": mode, "Placement": place.strip()}
    kind = L.loadout_change_kind(cur, newd) if cur else "new"
    if cur and kind == "update":
        st.info("Same cards, so saving **updates this entry**. Only the placement and notes change.")
    elif cur:
        st.info("The cards or placement changed, so saving **adds a new entry** and keeps the old one.")
    if st.button("Update this loadout" if kind == "update" else "Save as a new entry", key=f"lo_save_{name}_{sid}", type="primary"):
        if place.strip() and not place.strip().isdigit():
            st.error("Placement must be a whole number.")
        else:
            try:
                row = [str(dt.date.today()), team_of(d, name), name, mode, skill, srar, spon, sprar, place.strip(), notes, "", ""]
                if kind == "update":
                    row[0] = str(cur["Date"])
                    update_loadout_row(int(cur["_row"]), row, name)
                    st.session_state[f"lo_force_{name}"] = int(cur["_row"])
                else:
                    need_edit(name)
                    append_row("PLLSTATS_ID", "Loadout Log", row)
                    st.session_state[f"lo_force_{name}"] = (int(lg["_row"].max()) + 1) if not lg.empty else 2
                st.toast("Loadout updated" if kind == "update" else "New loadout saved")
                st.rerun()
            except Exception as e:
                save_error(e)
    if recs:
        st.markdown("**Your loadout history**")
        st.dataframe(mine.drop(columns=["Team", "Driver", "_row"]).head(15), hide_index=True, width="stretch")
    team = team_of(d, name)
    view = lg[lg["Team"] == team] if not lg.empty else lg
    res = L.combos_from_log(view.to_dict("records")) if view is not None and not view.empty else []
    with st.expander("What has worked for your team"):
        if not res:
            st.caption("No loadouts with a placement logged yet.")
        else:
            mn = st.slider("Minimum runs", 1, 10, 1, key=f"lo_min_{name}")
            cols = ["Skill", "Skill rarity", "Sponsor", "Sponsor rarity", "Runs", "Avg placement", "Best", "Worst"]
            st.dataframe(pd.DataFrame([r for r in res if r["Runs"] >= mn], columns=cols), hide_index=True, width="stretch")
            st.caption("Lower average placement is better. Small run counts are not reliable.")


def tab_stash(d, name):
    team = team_of(d, name)
    st.caption("List every card you own and how many of each. Just type the count; the sheet's stack size is used to work out the stacks.")
    c1, c2, c3 = st.columns(3)
    kind = c1.radio("Card type", ["Skill", "Sponsor"], horizontal=True, key=f"st_kind_{name}")
    df = d["skills"] if kind == "Skill" else d["sponsors"]
    cname = c2.selectbox("Card", sorted(df["Name"].unique()), key=f"st_card_{name}_{kind}")
    rars = [r for r in RARITIES if r in set(df[df["Name"] == cname]["Rarity"])] or RARITIES
    rar = c3.selectbox("Rarity", rars, key=f"st_rar_{name}_{kind}_{cname}")
    held = {(e["Type"], e["Name"], e["Rarity"]): e["Uses"] for e in stash_entries(d, name)}
    total = count_input("How many do you have?", card_row(d, kind, cname, rar), held.get((kind, cname, rar), 0), f"st_{name}_{kind}_{cname}_{rar}")
    if st.button("Add or update this card", key=f"st_add_{name}"):
        try:
            save_stash(team, name, [(kind, cname, rar, total)])
            st.toast(f"{cname} {rar}: {total} saved")
            st.rerun()
        except Exception as e:
            save_error(e)

    ents = stash_entries(d, name)
    lg = d["log"]
    latest = lg[lg["Driver"] == name].sort_values("_row", ascending=False).head(1).to_dict("records") if not lg.empty else []
    in_lo = ({("Skill", latest[0]["Skill"], latest[0]["Skill rarity"]), ("Sponsor", latest[0]["Sponsor"], latest[0]["Sponsor rarity"])} if latest else set())
    st.markdown("**Your stash**")
    if not ents:
        st.caption("Nothing in your stash yet.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Cards", len(ents))
        m2.metric("Total cards", sum(e["Uses"] for e in ents))
        m3.metric("Skills / Sponsors", f"{sum(e['Type'] == 'Skill' for e in ents)} / {sum(e['Type'] == 'Sponsor' for e in ents)}")
        sells = d.get("sells")
        prof_ = STASH.profile(len(ents), sum(e["Uses"] for e in ents))
        worth = sum(e["Uses"] * (L.sell_price(card_row(d, e["Type"], e["Name"], e["Rarity"]), e["Rarity"], sells) or 0) for e in ents
                    if STASH.advise(card_decision(d, e["Type"], e["Name"], e["Rarity"]), e["Rarity"], prof_, None, (e["Type"], e["Name"], e["Rarity"]) in in_lo)[0] == "Sell")
        m4.metric("Worth selling", f"{worth:,.0f}" if worth else "—", help="Coins from the cards the advice says to sell: every Bronze and Silver, Golds scoring under the line, and only clearly weak Platinum and Diamond. Cards in your loadout are kept.")
        f1, f2 = st.columns(2)
        tf = f1.radio("Show", ["All", "Skill", "Sponsor"], horizontal=True, key=f"stash_tf_{name}")
        so = f2.selectbox("Sort", ["Rarity (best first)", "Name", "Most", "Fewest", "Best rated", "Best ranked"], key=f"stash_so_{name}")
        view = [e for e in ents if tf == "All" or e["Type"] == tf]
        view.sort(key={"Rarity (best first)": lambda e: (-L.rarity_index(e["Rarity"]), e["Name"]), "Name": lambda e: (e["Name"], L.rarity_index(e["Rarity"])),
                       "Most": lambda e: -e["Uses"], "Fewest": lambda e: e["Uses"],
                       "Best rated": lambda e: -(card_score(d, e["Type"], e["Name"], e["Rarity"]) or 0),
                       "Best ranked": lambda e: (card_info(d, e["Type"], e["Name"], e["Rarity"]).get("Rank") or 10 ** 6, e["Name"])}[so])
        rows = []
        for e in view:
            row = card_row(d, e["Type"], e["Name"], e["Rarity"])
            known = L.skill_profile(row) if e["Type"] == "Skill" else L.sponsor_profile(row)
            rows.append({"Type": e["Type"], "Card": e["Name"], "Rarity": f"{RARITY_ICON.get(e['Rarity'], '')} {e['Rarity']}", "Rating": stars_for(d, e["Type"], e["Name"]), "Score": (None if card_score(d, e["Type"], e["Name"], e["Rarity"]) is None else round(card_score(d, e["Type"], e["Name"], e["Rarity"]))),
                         "Rank": card_info(d, e["Type"], e["Name"], e["Rarity"]).get("Rank"), "Count": e["Uses"],
                         "Stacks": L.uses_text(e["Uses"], L.stack_size(row)) if L.stack_size(row) else "", "Sell value": L.sell_price(row, e["Rarity"], d.get("sells")),
                         "Advice": STASH.advise(card_decision(d, e["Type"], e["Name"], e["Rarity"]), e["Rarity"], prof_, None, (e["Type"], e["Name"], e["Rarity"]) in in_lo)[0],
                         "In loadout": "✔" if (e["Type"], e["Name"], e["Rarity"]) in in_lo else "", "Card data": "✔" if known else "—"})
        if rows:
            ed = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", key=f"stash_ed_{name}_{len(ents)}_{tf}_{so}",
                                disabled=["Type", "Card", "Rarity", "Rating", "Score", "Rank", "Stacks", "Sell value", "Advice", "In loadout", "Card data"],
                                column_config={"Count": st.column_config.NumberColumn(min_value=0, step=1)})
            st.caption("Change a number in Count and press Save. Set Count to 0 to take a card out of the stash. "
                       "Card data shows whether the sheet knows what the card does yet.")
            changed = [(e["Type"], e["Name"], e["Rarity"], int(u)) for e, u in zip(view, ed["Count"].fillna(0).astype(int)) if int(u) != e["Uses"]]
            if changed and st.button("Save stash changes", key=f"stash_save_{name}"):
                try:
                    save_stash(team, name, changed)
                    st.rerun()
                except Exception as e:
                    save_error(e)

    if ai_on():
        st.markdown("**Scan card screenshots (assistant)**")
        on = st.checkbox("Let the assistant read my card screenshots", key=f"scan_on_{name}",
                         help="Off by default. Screenshots are sent to Claude to read; nothing is kept except what you add below.")
        if on:
            if not st.secrets.get("anthropic", {}).get("api_key", ""):
                st.info("Scanning needs the Anthropic API key in the app secrets.")
            else:
                files = st.file_uploader("Card screenshots (up to 6)", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key=f"scan_files_{name}")
                files = [f for f in (files or []) if f.size < 5_000_000][:6]
                c1, c2 = st.columns(2)
                to_chart = c1.checkbox("Also fill empty cells on the shared card chart", key=f"scan_chart_{name}",
                                       help="Only blank cells are filled, only from cards that read with high confidence, and each write is listed on the Scan Log tab.")
                auto = c2.checkbox("Apply automatically without asking me", key=f"scan_auto_{name}")
                how = st.radio("The count on a card is", ["Total I own now", "Extra uses I just got"], horizontal=True, key=f"scan_how_{name}")
                if files and st.button("Scan", key=f"scan_go_{name}"):
                    try:
                        st.session_state[f"scan_res_{name}"] = scan_cards(files)
                        st.session_state[f"scan_done_{name}"] = False
                    except Exception as e:
                        save_error(e)
                cards = st.session_state.get(f"scan_res_{name}")
                if cards is not None:
                    if not cards:
                        st.caption("No cards could be read from those images.")
                    else:
                        st.dataframe(pd.DataFrame([{"Type": c["Type"], "Card": c["Name"], "Rarity": c["Rarity"], "Uses read": c["Uses"], "Confidence": c["confidence"],
                                                    "Effects read": ", ".join(f"{k} {v}" for k, v in c["effects"].items()),
                                                    "Notes": "; ".join(c["problems"])} for c in cards]), hide_index=True, width="stretch")
                        if not st.session_state.get(f"scan_done_{name}") and (auto or st.button("Add these to my stash" + (" and the chart" if to_chart else ""), key=f"scan_add_{name}")):
                            try:
                                held_now = {(e["Type"], e["Name"], e["Rarity"]): e["Uses"] for e in stash_entries(d, name)}
                                add_ents, skipped = [], []
                                for c in cards:
                                    if not c["Name"] or c["Rarity"] not in RARITIES:
                                        skipped.append(c["Name"] or "unnamed card")
                                    elif c["Uses"] <= 0:
                                        skipped.append(f"{c['Name']} (no count read)")
                                    else:
                                        base = held_now.get((c["Type"], c["Name"], c["Rarity"]), 0) if how.startswith("Extra") else 0
                                        add_ents.append((c["Type"], c["Name"], c["Rarity"], base + c["Uses"]))
                                if add_ents:
                                    save_stash(team, name, add_ents)
                                wrote = write_chart(name, team, cards) if to_chart else []
                                st.session_state[f"scan_done_{name}"] = True
                                st.success(f"Added {len(add_ents)} card(s) to your stash" + (f" and filled {len(wrote)} chart cell(s)." if to_chart else ".")
                                           + (f" Skipped: {', '.join(skipped)}. Add those with the form above." if skipped else ""))
                            except Exception as e:
                                save_error(e)
                        st.caption("The assistant can misread a screenshot. Check the table; cards with a note, or without high confidence, are never written to the chart.")

    st.markdown("**Recommended loadouts from your stash**")
    lg = d["log"]
    logv = lg[lg["Team"] == team] if (lg is not None and not lg.empty) else lg
    stats = {(r["Skill"], r["Skill rarity"], r["Sponsor"], r["Sponsor rarity"]): r["Avg placement"]
             for r in (L.combos_from_log(logv.to_dict("records")) if logv is not None and not logv.empty else [])}
    build = L.build_strength(car_levels(d, name))
    if build:
        st.caption("Your build: " + " · ".join(f"{L.CATEGORY[c]} {round(v * 10)}/10" for c, v in build.items()))
    skr, spr = d["skills"].to_dict("records"), d["sponsors"].to_dict("records")
    for mode, tb in zip(L.MODES, st.tabs(L.MODES)):
        with tb:
            st.caption(L.MODE_HELP[mode])
            picks, note = L.recommend_loadouts(ents, skr, spr, mode, stats, build=build, effect_cat=d.get("emap"),
                                               ratings=d.get("ratings", {}).get("Skill"))
            if picks:
                show = pd.DataFrame(picks).drop(columns=["_nodata", "Skill count", "Sponsor count"])
                show["Skill rarity"] = show["Skill rarity"].map(lambda r: f"{RARITY_ICON.get(r, '')} {r}")
                show["Sponsor rarity"] = show["Sponsor rarity"].map(lambda r: f"{RARITY_ICON.get(r, '')} {r}")
                st.dataframe(show, hide_index=True, width="stretch", column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d")})
                p1, p2 = st.columns([1, 2])
                which = p1.selectbox("Pick", list(range(1, len(picks) + 1)), key=f"st_pick_{name}_{mode}")
                p2.button("Load this pick into my Loadout tab", key=f"st_pickgo_{name}_{mode}", on_click=load_pick, args=(name, {**picks[which - 1], "Style": mode}))
            if note:
                st.caption(note)
            if mode == "High Risk High Reward":
                rc, rt = L.risk_ratings(skr, d.get("ratings", {}).get("Skill"))
                if rc:
                    with st.expander("Which risks pay off? (reward:risk for every card with a drawback)"):
                        st.caption("Reward adds up a card's gains; risk is its drawback. A higher reward:risk means more gain per unit of risk (A is best, D is worst).")
                        st.markdown("**By kind of risk**")
                        st.dataframe(pd.DataFrame(rt), hide_index=True, width="stretch")
                        st.markdown("**By card**")
                        st.dataframe(pd.DataFrame(rc), hide_index=True, width="stretch")
    st.caption("Scores compare only your own cards within each style. Card effect data in the sheet is still being filled in. "
               "Logged avg placement is lower-is-better and comes from loadouts your team has logged.")


@st.cache_data(ttl=600, show_spinner=False)
def site_profile(handle):
    """One profile page, kept for 10 minutes so repeated clicks do not hit the site again."""
    return SC.parse_profile(SC.fetch_profile(handle))


def save_handles(d, changes):
    """changes = {driver: handle}. Writes the Settings tab (driver list in K, handle in L)."""
    ws = book("PLLSTATS_ID").worksheet("Settings")
    ups, new = [], []
    for drv in changes:
        need_edit(drv)
    for drv, h in changes.items():
        h = h.strip().lstrip("@")
        if h and not SC.HANDLE_OK.match(h):
            raise ValueError(f"{drv}: the handle can only use letters, numbers, dots, dashes and underscores.")
        info = d["handles"].get(drv)
        if info:
            ups.append({"range": f"L{info['row']}", "values": [[h]]})
        else:
            new.append([drv, h, ""])
    if ups:
        ws.batch_update(ups, value_input_option="RAW")
    if new:
        ws.append_rows(new, value_input_option="RAW")
    load.clear()


def save_instagram(d, driver, text):
    """Set or clear one driver's Instagram handle (Settings column N). Only the driver's owner or an admin can; only a clean handle is stored."""
    need_edit(driver)
    h = SOC.clean(text)
    info = d["handles"].get(driver)
    ws = book("PLLSTATS_ID").worksheet("Settings")
    if info:
        ws.batch_update([{"range": f"N{info['row']}", "values": [[h]]}], value_input_option="RAW")
    elif h:
        ws.append_row([driver, "", "", h], value_input_option="RAW")  # columns K:N
    load.clear()
    return h


def instagram_box(d, name):
    """Profile: the driver's Instagram link, and a box for the owner or an admin to set it. Opt-in: nothing shows until someone fills it in."""
    cur = (d["handles"].get(name, {}) or {}).get("insta", "")
    u = SOC.url(cur)
    if u:
        st.markdown(f"📷 [@{cur} on Instagram]({u})")
    can = is_admin() or name in (st.session_state.get("own") or {})
    if not can:
        return
    with st.expander("Instagram link" + (" (set)" if cur else "")):
        st.caption("Optional. Add your Instagram if you want other drivers in the league to find you. Anyone signed in to this app can see it. Leave it empty or clear it to hide it.")
        v = st.text_input("Instagram handle or link", value=cur, key=f"ig_{name}", placeholder="@yourname or instagram.com/yourname")
        if v.strip().lstrip("@") != cur and st.button("Save", key=f"ig_save_{name}"):
            try:
                save_instagram(d, name, v)
                st.rerun()
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                save_error(e)


def scan_profiles(d, drivers, write, profs=None):
    """Read each driver's profile and fill empty cells on the Daily, Vej and Ladder tabs. Returns one result dict per driver."""
    if write:
        for x in drivers:
            need_edit(x)
    import time
    from gspread.utils import rowcol_to_a1
    sh = book("PLLTRACK_ID")
    out, ups, stamps = [], {}, []
    grids = {t: sh.worksheet(t).get_values("A1:BZ400") for t in ("Daily", "Vej", "Ladder")} if write or drivers else {}
    for i, drv in enumerate(drivers):
        info = d["handles"].get(drv, {})
        h = info.get("handle", "")
        res = {"Driver": drv, "Handle": h, "Status": "", "Filled": 0, "Notes": [], "writes": []}
        if not h and not (profs or {}).get(drv):
            res["Status"] = "No handle set"
            out.append(res)
            continue
        try:
            if i:
                time.sleep(0.4)
            prof = (profs or {}).get(drv) or site_profile(h)
        except Exception as e:
            res["Status"] = "Could not read the profile" + (f": {e}" if is_admin() else "")
            out.append(res)
            continue
        if not prof["races"]:
            res["Status"] = "No races found on the page"
            out.append(res)
            continue
        w, notes = SC.plan_updates(drv, prof, grids)
        res.update({"Notes": notes, "writes": w, "Filled": len(w), "Status": "Ready" if not write else "Scanned",
                    "Tier": prof["tier"], "Ranked": prof["ranked"]})
        for x in w:
            ups.setdefault(x["tab"], []).append({"range": rowcol_to_a1(x["row"], x["col"]), "values": [[x["value"]]]})
            grids[x["tab"]][x["row"] - 1] = list(grids[x["tab"]][x["row"] - 1]) + [""] * (x["col"] - len(grids[x["tab"]][x["row"] - 1]))
            grids[x["tab"]][x["row"] - 1][x["col"] - 1] = str(x["value"])  # so a second driver or race cannot reuse this cell
        if info:
            stamps.append({"range": f"M{info['row']}", "values": [[f"{dt.datetime.now():%Y-%m-%d %H:%M}"]]})
        out.append(res)
    if write:
        for tab, u in ups.items():
            sh.worksheet(tab).batch_update(u, value_input_option="RAW")
        if stamps:
            book("PLLSTATS_ID").worksheet("Settings").batch_update(stamps, value_input_option="RAW")
        try:
            ballast_catchup(d, [r["Driver"] for r in out if r["Status"] == "Scanned"])
        except Exception:
            pass
        load.clear()
    return out


SCAN_BATCH = 12   # drivers one results scan takes (a profile read each, then one batched write per tab)


def sync_handles_panel(d):
    """Admin: read every team page on the game site, fill blank handles on Settings, and (optionally) scan every driver's results."""
    with st.expander("Sync handles from PLL (all teams)", expanded=not any(v.get("handle") for v in d["handles"].values())):
        st.caption("Reads each team's page on the game site, matches members to your roster by name, and fills blank handles. Handles already saved are never changed. "
                   "Matches by name are filled; single leftovers are shown as guesses for you to tick.")
        also = st.checkbox(f"Also scan results afterwards (Daily, Vej, ladder tier) for the {SCAN_BATCH} drivers scanned longest ago", value=False, key="shp_scan",
                           help="Scanning every driver at once gets slower with every driver on the roster and can run into Google's write limit, so it goes in batches. Run it again for the next batch, or pick drivers by hand under Update race results.")
        if st.button("Sync handles now", type="primary", key="shp_go"):
            try:
                with st.spinner("Reading team pages..."):
                    ro = OFF.strip_roster(roster(), HIDDEN_TEAMS)
                    found, slugs = {}, {}
                    for t in sorted({v["team"] for v in ro.values() if v.get("team") in SC.TEAM_SLUGS}):
                        slug, mem = SC.fetch_team(t)
                        slugs[t] = slug
                        if mem:
                            found[t] = mem
                    st.session_state["shp_out"] = (SC.plan_handles(ro, found), slugs)
            except Exception as e:
                save_error(e)
        if st.button("Check for changed handles", key="shp_chk"):
            try:
                with st.spinner("Reading team pages..."):
                    ro = OFF.strip_roster(roster(), HIDDEN_TEAMS)
                    found = {}
                    for t in sorted({v["team"] for v in ro.values() if v.get("team") in SC.TEAM_SLUGS}):
                        mem = SC.fetch_team(t)[1]
                        if mem:
                            found[t] = mem
                    st.session_state["shp_ren"] = SC.with_redirects(SC.plan_renames(ro, found))
            except Exception as e:
                save_error(e)
        ren = st.session_state.get("shp_ren")
        if ren is not None:
            if not ren:
                st.success("No handle changes found. Every saved handle is still on its team page.")
            else:
                st.dataframe(pd.DataFrame([{"Team": r["team"], "Driver": r["driver"], "Saved handle": r["old"], "New handle": r["new"], "Result": r["status"], "Why": r["why"]} for r in ren]),
                             hide_index=True, width="stretch")
                pick = [r for r in ren if r["status"] == "Rename" or (r["status"] == "Suggest" and st.checkbox(f"Accept: {r['driver']} @{r['old']} -> @{r['new']}", key=f"shp_r_{r['driver']}"))]
                if st.button(f"Rename {len(pick)} handle(s) everywhere", key="shp_ren_go", disabled=not pick):
                    try:
                        st.session_state["shp_done"] = " ".join(apply_handle_renames({r["old"]: (r["driver"], r["new"]) for r in pick}))
                        st.session_state.pop("shp_ren", None)
                        st.rerun()
                    except Exception as e:
                        save_error(e)
        got = st.session_state.get("shp_out")
        if not got:
            return
        rows, slugs = got
        miss = [t for t, sl in slugs.items() if not sl]
        if miss:
            st.warning("No team page found for: " + ", ".join(miss))
        st.dataframe(pd.DataFrame([{"Team": r["team"], "Driver": r["driver"], "Handle": r["handle"], "Result": r["status"], "Team role": r["role"], "Level": r["level"]} for r in rows]),
                     hide_index=True, width="stretch")
        fill = [r for r in rows if r["status"] == "Fill"]
        guess = [r for r in rows if r["status"] == "Guess"]
        ok_guess = [r for r in guess if st.checkbox(f"Accept guess: {r['driver']} = @{r['handle']}", key=f"shp_g_{r['driver']}")]
        todo = {r["driver"]: r["handle"] for r in fill + ok_guess}
        st.caption(f"{len(fill)} to fill by name, {len(guess)} guess(es), {sum(1 for r in rows if r['status'] == 'Known')} already saved, "
                   f"{sum(1 for r in rows if r['status'] == 'Not in roster')} member(s) not in the roster.")
        if st.button(f"Save {len(todo)} handle(s)" + (" and scan results" if also else ""), key="shp_save", disabled=not (todo or also)):
            try:
                if todo:
                    save_handles(d, todo)
                    d = load()
                st.session_state.pop("shp_out", None)
                if also:
                    with st.spinner("Scanning results..."):
                        res = scan_profiles(d, sorted((x for x in d["handles"] if d["handles"][x].get("handle")), key=lambda x: d["handles"][x].get("last") or "")[:SCAN_BATCH], write=True)
                    st.session_state["shp_done"] = f"Saved {len(todo)} handle(s); scanned {sum(1 for r in res if r['Status'] == 'Scanned')} driver(s), filled {sum(r['Filled'] for r in res)} cell(s)."
                else:
                    st.session_state["shp_done"] = f"Saved {len(todo)} handle(s)."
                st.rerun()
            except Exception as e:
                save_error(e)


def tab_scan(d, drivers, default):
    if is_admin():
        sync_handles_panel(d)
    if st.session_state.get("shp_done"):
        st.success(st.session_state.pop("shp_done"))
    st.subheader("Update race results from the site")
    st.caption("Reads the public profile page on the game site and updates the Daily and Vej cells for the days it shows, plus the ladder league tier. "
               "If the sheet and the game differ, the game's value is used. The site only lists a driver's last 10 races, so scan at least every 4 days.")
    if not drivers:
        st.info("No drivers found for this login.")
        return
    rows = [{"Driver": x, "Site handle": d["handles"].get(x, {}).get("handle", ""), "Last scan": d["handles"].get(x, {}).get("last", "")} for x in drivers]
    ed = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", disabled=["Driver", "Last scan"], key=f"hdl_{default}_{len(rows)}",
                        column_config={"Site handle": st.column_config.TextColumn(help="The part after /racers/ in the profile link, for example nobleman_robert")})
    changed = {r["Driver"]: str(r["Site handle"] or "") for r in ed.to_dict("records")
               if str(r["Site handle"] or "").strip().lstrip("@") != d["handles"].get(r["Driver"], {}).get("handle", "")}
    if changed and st.button("Save handles", key=f"hdl_save_{default}"):
        try:
            save_handles(d, changed)
            st.rerun()
        except Exception as e:
            save_error(e)
    pick = st.multiselect("Drivers to scan", drivers, default=list(drivers) if default == "all" else ([default] if default in drivers else drivers[:1]), key=f"scan_pick_{default}")
    dry = st.checkbox("Preview only (show what would be filled, write nothing)", key=f"scan_dry_{default}")
    if st.button("Scan now", type="primary", key=f"scan_go_{default}", disabled=not pick):
        try:
            with st.spinner("Reading profiles..."):
                st.session_state[f"scan_out_{default}"] = (scan_profiles(d, pick, write=not dry), dry)
        except Exception as e:
            save_error(e)
    got = st.session_state.get(f"scan_out_{default}")
    if got:
        res, was_dry = got
        cells = [{"Driver": r["Driver"], "Tab": w["tab"], "Date": str(w["date"]), "New": w["value"], "Was": w.get("old") or "", "Race": w["race"]} for r in res for w in r["writes"]]
        fixed = sum(1 for r in res for w in r["writes"] if w.get("old"))
        if was_dry:
            st.markdown("**Preview (nothing written)**")
            st.dataframe(pd.DataFrame([{k: v for k, v in r.items() if k not in ("Notes", "writes")} for r in res]), hide_index=True, width="stretch")
            if cells:
                st.dataframe(pd.DataFrame(cells), hide_index=True, width="stretch")
        else:
            ok = [r for r in res if r["Status"] == "Scanned"]
            if ok:
                st.success(f"Success! Scanned {len(ok)} driver(s): {len(cells)} value(s) updated" + (f", {fixed} corrected to match the game." if fixed else "."))
            bad = [{"Driver": r["Driver"], "Problem": r["Status"]} for r in res if r["Status"] != "Scanned"]
            if bad:
                st.dataframe(pd.DataFrame(bad), hide_index=True, width="stretch")
        for r in res:
            for n in r["Notes"]:
                st.caption(f"{r['Driver']}: {n}")
    st.caption("The public profile has no ladder rounds, so this scan only gives Ladder the league tier. Syncing a connected game account (Account settings) also fills each ladder round's finish.")
    st.divider()
    ballast_panel(d, drivers, default)
    if st.button("Fill ballast gaps for these drivers", key=f"bal_fill_{default}", help="Eases the last reading off over 5 days, or fills 0, for blank days up to tomorrow."):
        try:
            st.success(f"Success! {ballast_catchup(d, drivers)} cell(s) filled.")
        except Exception as e:
            save_error(e)


def ballast_catchup(d, drivers):
    """Fill blank Ballast cells up to tomorrow: eased values after a reading (5 days back to 0), or 0 when there is none. Returns cells written."""
    from gspread.utils import rowcol_to_a1
    ws = book("PLLTRACK_ID").worksheet("Ballast")
    rows = ws.get_values("A1:BZ400")
    ups = []
    for drv in drivers:
        w, _ = SC.plan_ballast(rows, drv, dt.date.today(), old=d.get("ballast_rec", {}).get(drv))
        ups += [{"range": rowcol_to_a1(x["row"], x["col"]), "values": [[x["value"]]]} for x in w]
        for x in w:  # keep the local copy current so later drivers and days do not repeat it
            rows[x["row"] - 1] = list(rows[x["row"] - 1]) + [""] * (x["col"] - len(rows[x["row"] - 1]))
            rows[x["row"] - 1][x["col"] - 1] = str(x["value"])
    if ups:
        ws.batch_update(ups, value_input_option="RAW")
    return len(ups)


def ballast_save(d, driver, value, read_on, before_daily=False, applies=None, auto=False):
    """A reading taken after the Daily goes in the next day's column; one taken before the Daily counts for the same day. Later blank days are eased or zeroed.
    applies = the column day, when the caller already knows it; auto = a reading copied from the game's garage page: a number typed by hand for that day is kept."""
    need_edit(driver)
    from gspread.utils import rowcol_to_a1
    sh = book("PLLTRACK_ID")
    ws = sh.worksheet("Ballast")
    rows = ws.get_values("A1:BZ400")
    applies = applies or (read_on if before_daily else read_on + dt.timedelta(days=1))
    w, notes = SC.plan_ballast(rows, driver, dt.date.today(), new=(value, applies), old=d.get("ballast_rec", {}).get(driver), auto=auto)
    if not w:
        return notes or ["Nothing to write."], False
    ws.batch_update([{"range": rowcol_to_a1(x["row"], x["col"]), "values": [[x["value"]]]} for x in w], value_input_option="RAW")
    cfg = book("PLLSTATS_ID").worksheet("Settings")
    info = d["handles"].get(driver)
    if info:
        cfg.batch_update([{"range": f"O{info['row']}:P{info['row']}", "values": [[value, str(applies)]]}], value_input_option="RAW")
    else:
        cfg.append_row([""] * 10 + [driver, "", "", "", value, str(applies)], value_input_option="RAW")
    load.clear()
    return notes, True


def group_save(d, drv, rounds):
    """After a sync: how often this driver was in Group A over their latest ladder rounds goes on the Settings tab (columns Q and R), so the planner can leave pit
    upgrades out by itself. Nothing is written when the league page showed no groups, or when the count has not changed. -> one line for the sync report."""
    res = GR.assess(rounds, team_of(d, drv))
    if not res["known"]:
        return "Group A: the league page showed no groups, nothing saved."
    rec = d.get("group_rec", {}).get(drv)
    if rec and (rec[0], rec[1]) == (res["a"], res["known"]):
        return GR.sentence(res)
    need_edit(drv)
    cfg = book("PLLSTATS_ID").worksheet("Settings")
    if cfg.col_count < 18:   # columns Q and R may not exist yet on a trimmed sheet
        cfg.add_cols(18 - cfg.col_count)
    info = d["handles"].get(drv)
    vals = [f"{res['a']}/{res['known']}", str(dt.date.today())]
    if info:
        cfg.batch_update([{"range": "Q1:R1", "values": [["Group A rounds", "Group A saved"]]}, {"range": f"Q{info['row']}:R{info['row']}", "values": [vals]}], value_input_option="RAW")
    else:
        cfg.append_row([""] * 10 + [drv, "", "", "", "", ""] + vals, value_input_option="RAW")
    return GR.sentence(res)


def comeback_save(d, drv, rounds):
    """After a sync: the biggest places gained in one ladder round (qualifying place minus finishing place) go on the Comebacks tab, so the Discord bot can show them.
    A saved comeback is only replaced by a bigger one. -> one line for the sync report."""
    cand = CB.best(rounds)
    if not cand:
        return "Comeback: no ladder round gained places yet."
    ws = _tab("Comebacks", CB.HEADER, rows=400)
    hit = CB.find(ws.get_values("A1:I400"), drv)
    if hit and cand["gain"] <= hit[1]:
        return f"Best comeback stays at {hit[1]} places."
    need_edit(drv)
    row = CB.row_for(drv, team_of(d, drv), cand, dt.date.today())
    if hit:
        ws.update(range_name=f"A{hit[0]}:I{hit[0]}", values=[row], value_input_option="RAW")
    else:
        ws.append_row(row, value_input_option="RAW")
    return f"New best comeback: {cand['gain']} places (P{cand['from']} to P{cand['to']})."


def ballast_auto(d, drv, g, now=None):
    """After a sync: the ballast the garage page shows goes on the Ballast tab, so nobody has to type it. A number someone typed by hand for that day stays.
    Skipped when the reading is the same one already on record. -> one line for the sync report."""
    b = g.get("ballast")
    if not b or b.get("pct") is None:
        return "Ballast: the game showed none, nothing written."
    now = now or dt.datetime.now(dt.timezone.utc)
    applies = SC.ballast_applies(g.get("next_race"), now)
    val = round(float(b["pct"]), 2)
    rec = d.get("ballast_rec", {}).get(drv)
    if rec and abs(rec[0] - val) < 0.005 and rec[1] == applies:
        return f"Ballast {val:g} was already on record."
    notes, ok = ballast_save(d, drv, val, applies, True, applies=applies, auto=True)
    return f"Ballast {val:g} written for {applies:%-m-%-d} from the garage page." if ok else "Ballast: " + (" ".join(notes) or "nothing to write.")


def ballast_panel(d, drivers, default):
    st.markdown("**Current ballast**")
    drv = default if len(drivers) < 2 else st.selectbox("Driver", drivers, index=drivers.index(default) if default in drivers else 0, key=f"bal_drv_{default}")
    rec = d.get("ballast_rec", {}).get(drv)
    if rec:
        st.caption(f"Last reading: {rec[0]:g}, applied from {rec[1]:%-m-%-d}.")
    c1, c2 = st.columns(2)
    val = c1.number_input("Current ballast", 0.0, 100.0, float(rec[0]) if rec else 0.0, 0.1, key=f"bal_val_{drv}", help="Enter 0 if you carry none. Starts at your last reading.")
    day = c2.date_input("Reading taken on", dt.date.today(), key=f"bal_day_{drv}", max_value=dt.date.today())
    when = st.radio("Was the reading taken before or after that day's Daily?", ["After the Daily", "Before the Daily"], horizontal=True, key=f"bal_when_{drv}")
    before = when.startswith("Before")
    tgt = day if before else day + dt.timedelta(days=1)
    st.caption(f"This goes in the {tgt:%-m-%-d} column ({'a reading before the Daily counts for the same day' if before else 'a reading after the Daily applies from the next day'}). If you stop entering readings, "
               "it eases off over 5 days; 0 stays 0 and unanswered days count as 0. Ballast tends to rise after a top 50 Daily finish, no exact numbers yet.")
    rec = d.get("ballast_rec", {}).get(drv)
    if rec:
        st.caption(f"Last reading: {rec[0]:g}, applied on {rec[1]}.")
    if st.button("Save ballast", key=f"bal_save_{drv}", type="primary"):
        try:
            notes, ok = ballast_save(d, drv, float(val), day, before)
            if ok:
                st.success("Success! Ballast saved.")
            for n in notes:
                st.caption(n)
        except Exception as e:
            save_error(e)


def tab_scan_driver(d, name):
    """Driver view: set your handle and scan your own results. The all-driver panel is admin only."""
    st.subheader("Update my race results")
    info = d["handles"].get(name, {})
    st.caption("Add your handle from your profile link on the game site (the part after /racers/). Then scan and your Daily, Vej and league tier fill in for you. "
               "If a value in the sheet differs from the game, the game's value is used.")
    verified = st.session_state.get("own", {}).get(name)
    if verified:
        st.caption(f"Handle: @{verified} (verified when you claimed this profile)")
    h = verified or st.text_input("Your site handle", value=info.get("handle", ""), key=f"hd_one_{name}", placeholder="for example nobleman_robert")
    if not verified and h.strip().lstrip("@") != info.get("handle", "") and st.button("Save handle", key=f"hd_one_save_{name}"):
        try:
            save_handles(d, {name: h})
            st.rerun()
        except Exception as e:
            save_error(e)
    if info.get("last"):
        st.caption(f"Last scan: {info['last']}")
        try:
            age = (dt.datetime.now() - dt.datetime.strptime(info["last"][:16], "%Y-%m-%d %H:%M")).days
            if age >= 4:
                st.warning(f"It has been {age} days since your last scan. The site only lists your last 10 races, so scan now to avoid gaps.")
        except Exception:
            pass
    own_h = [x for x in st.session_state.get("own", {}) if d["handles"].get(x, {}).get("handle")]
    if len(own_h) > 1 and st.button(f"Scan all my accounts ({len(own_h)})", key=f"scan_all_{name}"):
        try:
            with st.spinner("Reading your profiles..."):
                res = scan_profiles(d, own_h, write=True)
            st.success(f"Success! Scanned {sum(r['Status'] == 'Scanned' for r in res)} of {len(res)} accounts, {sum(r['Filled'] for r in res)} value(s) updated.")
        except Exception as e:
            save_error(e)
    if st.button("Scan my results", type="primary", key=f"scan_one_{name}", disabled=not info.get("handle")):
        try:
            with st.spinner("Reading your profile..."):
                st.session_state[f"scan_one_out_{name}"] = scan_profiles(d, [name], write=True)[0]
        except Exception as e:
            save_error(e)
    r = st.session_state.get(f"scan_one_out_{name}")
    if r:
        if r["Filled"]:
            fx = sum(1 for w in r["writes"] if w.get("old"))
            st.success(f"Success! Your results are up to date ({r['Filled']} updated" + (f", {fx} corrected to match the game)." if fx else ")."))
        else:
            st.info(r["Status"] if r["Status"] not in ("Scanned", "Ready") else "Everything on your profile is already in the sheet.")
        for n in r["Notes"]:
            st.caption(n)
    if not info.get("handle"):
        st.caption("Add your handle above to turn on scanning.")
    st.divider()
    ballast_panel(d, [name], name)


def access_check(rows):
    """Who gets which access, worked out the same way the login does, with anything odd flagged and a button for the safe fixes."""
    try:
        ro = roster()
    except Exception:
        ro = {}
    rep = AC.audit(rows, TEAMS_ALL, ro)
    admins = [x["Username"] for x in rep if x["Access"] == "admin"]
    with st.expander(lbl("🛡️", "Access check") + f" · {len(admins)} admin account(s)" + (f" · {sum(1 for x in rep if x['Flags'])} to look at" if any(x["Flags"] for x in rep) else ""), expanded=True):
        st.caption("This is what each login gets when the person signs in. Admin only comes from an Active row whose Role column says admin (only people who can edit the sheet can set that). "
                   "Everyone else gets the team their driver is on in the roster. Open sessions re-check this about every 20 seconds.")
        st.markdown("**Admin accounts:** " + (", ".join(admins) if admins else "none personal (the shared admin login still works)"))
        st.dataframe(pd.DataFrame(rep), hide_index=True, width="stretch")
        todo = AC.fixes(rows, TEAMS_ALL, ro)
        if todo:
            st.markdown("**Auto fill: Role is set to driver where blank (admin is never filled in), and Team follows the roster**")
            for t in todo:
                st.caption("• " + t[3])
            if st.button(f"Fill roles and fix teams ({len(todo)})", key="acc_fix"):
                try:
                    accounts_ws().batch_update([{"range": f"{c}{r}", "values": [[v]]} for r, c, v, _ in todo], value_input_option="RAW")
                    accounts_rows.clear()
                    st.rerun()
                except Exception as e:
                    save_error(e)
        else:
            st.caption("Nothing to fix.")


def tab_accounts_admin(d):
    st.subheader("Personal accounts")
    st.caption("Claims from players. Check that the handle really belongs to the driver (open the profile link) before you approve a pending one.")
    rows = accounts_rows()
    links = [AC._row(r) | {"_row": i + 1} for i, r in enumerate(rows) if i and r and str(r[0]).strip()]
    if not links:
        st.info("No claims yet.")
        return
    st.dataframe(pd.DataFrame([{k: v for k, v in x.items() if k not in ("Credential", "_row")} for x in links]), hide_index=True, width="stretch")
    access_check(rows)
    lab = lambda x: f"{x['Username']} · {x['Driver']} · @{x['Handle']} · {x['Status']}"
    pick = st.multiselect("Select claims", [x["_row"] for x in links], format_func=lambda r: lab(next(x for x in links if x["_row"] == r)), key="acc_pick")
    c1, c2 = st.columns(2)
    if c1.button("Approve selected", disabled=not pick, key="acc_ok"):
        try:
            ws = accounts_ws()
            ws.batch_update([{"range": f"F{r}", "values": [["Active"]]} for r in pick], value_input_option="RAW")
            accounts_rows.clear()
            for r in pick:
                x = next(x for x in links if x["_row"] == r)
                if not roster().get(x["Driver"], {}).get("handle") or roster()[x["Driver"]]["handle"].lower() != x["Handle"].lower():
                    set_handle_in_settings(x["Driver"], x["Handle"])
            st.rerun()
        except Exception as e:
            save_error(e)
    if c2.button("Remove selected (releases the driver)", disabled=not pick, key="acc_rm"):
        try:
            ws = accounts_ws()
            for r in sorted(pick, reverse=True):
                ws.delete_rows(r)
            accounts_rows.clear()
            st.rerun()
        except Exception as e:
            save_error(e)
    st.markdown("**Reset a password**")
    u = st.selectbox("Account", sorted({x["Username"] for x in links}), key="acc_reset_u")
    np = st.text_input("New password (8+ characters)", type="password", key="acc_reset_p")
    if st.button("Set new password", key="acc_reset_go"):
        if len(np) < 8:
            st.error("Use at least 8 characters.")
        else:
            try:
                cred = AC.hash_password(np)
                accounts_ws().batch_update([{"range": f"B{x['_row']}", "values": [[cred]]} for x in links if x["Username"] == u], value_input_option="RAW")
                accounts_rows.clear()
                st.success("Password changed.")
            except Exception as e:
                save_error(e)


def view_loadout(d, name):
    lg = d["log"]
    mine = lg[lg["Driver"] == name].sort_values("_row", ascending=False) if not lg.empty else lg
    if mine is None or mine.empty:
        st.caption("No loadout logged yet.")
        return
    last = mine.iloc[0]
    st.markdown(f"**Current loadout**  \n{RARITY_ICON.get(last['Skill rarity'], '')} **{last['Skill']}** {last['Skill rarity']}  \n"
                f"{RARITY_ICON.get(last['Sponsor rarity'], '')} **{last['Sponsor']}** {last['Sponsor rarity']}")
    st.markdown("**Loadout history**")
    st.dataframe(mine.drop(columns=["Team", "Driver", "_row"]).head(15), hide_index=True, width="stretch")


def view_stash(d, name):
    ents = stash_entries(d, name)
    if not ents:
        st.caption("Nothing in the stash yet.")
        return
    rows = [{"Type": e["Type"], "Card": e["Name"], "Rarity": f"{RARITY_ICON.get(e['Rarity'], '')} {e['Rarity']}", "Rating": stars_for(d, e["Type"], e["Name"]), "Score": (None if card_score(d, e["Type"], e["Name"], e["Rarity"]) is None else round(card_score(d, e["Type"], e["Name"], e["Rarity"]))),
             "Rank": card_info(d, e["Type"], e["Name"], e["Rarity"]).get("Rank"), "Count": e["Uses"]}
            for e in sorted(ents, key=lambda e: (-L.rarity_index(e["Rarity"]), e["Name"]))]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def reco_skills(d, name):
    """Driver Skills as advice only: where the next stat points do the most good, from four angles. The stats themselves come from the game sync."""
    stats, level = driver_stats(d, name)
    if not stats:
        empty_state("garage", "No driver stats yet. Sync your game account under Profile, Account and the advice appears here.")
        return
    try:
        trends = trends_for(d)
    except Exception:
        trends = {}
    total = sum(stats.values())
    m1, m2, m3 = st.columns(3)
    m1.metric("Driver level", level or "-")
    m2.metric("Stat points used", f"{total - 6} of 54")
    m3.metric("Weakest stat", min(stats, key=stats.get) + f" {min(stats.values())}")
    st.dataframe(pd.DataFrame(AD.stat_table(stats, trends)), hide_index=True, width="stretch", column_config={"Now": st.column_config.ProgressColumn("Now", min_value=0, max_value=10, format="%d")})
    if all(v >= 10 for v in stats.values()):
        st.success("Every stat is at 10. Nothing left to buy here.")
        return
    takes = AD.skill_takes(stats, trends, n=8)
    if trends.get("drivers_with_data"):
        st.caption(f"Better drivers = the top half of {trends['drivers_with_data']} drivers with data. Ranked maps ask = the average stat the Ranked maps list.")
    st.markdown("**Spend your next points like this**")
    first = {k: v[0]["Step"] for k, v in takes.items() if v}
    for tab, (take, steps) in zip(st.tabs(list(takes)), takes.items()):
        with tab:
            if not steps:
                st.caption("Every stat is already at 10.")
                continue
            st.markdown(f"### Next: {steps[0]['Step']}")
            st.caption(steps[0]["Why"])
            st.dataframe(pd.DataFrame(steps)[["Point", "Step", "Why"]], hide_index=True, width="stretch")
    if len(set(first.values())) > 1:
        st.caption("The views disagree on the first point: " + "; ".join(f"{k}: {v}" for k, v in first.items()) + ". The blend is the safest single answer.")


def _stash_view(d, name):
    """The stash, the latest loadout cards, and what this driver can recommend from them."""
    ents = stash_entries(d, name)
    lg = d["log"]
    mine = lg[lg["Driver"] == name].sort_values("_row", ascending=False) if not lg.empty else lg
    last = mine.iloc[0] if mine is not None and not mine.empty else None
    in_lo = ({("Skill", last["Skill"], last["Skill rarity"]), ("Sponsor", last["Sponsor"], last["Sponsor rarity"])} if last is not None else set())
    return ents, last, in_lo, mine


def reco_loadouts(d, name, ents):
    """{mode: (picks, note)} from the cards this driver holds."""
    team = team_of(d, name)
    lg = d["log"]
    logv = lg[lg["Team"] == team] if (lg is not None and not lg.empty) else lg
    stats = {(r["Skill"], r["Skill rarity"], r["Sponsor"], r["Sponsor rarity"]): r["Avg placement"]
             for r in (L.combos_from_log(logv.to_dict("records")) if logv is not None and not logv.empty else [])}
    build = L.build_strength(car_levels(d, name))
    skr, spr = d["skills"].to_dict("records"), d["sponsors"].to_dict("records")
    return {m: L.recommend_loadouts(ents, skr, spr, m, stats, build=build, effect_cat=d.get("emap"), ratings=d.get("ratings", {}).get("Skill")) for m in L.MODES}, build


def reco_stash(d, name):
    """Stash page as advice only: what to sell, what to keep, and the loadout to use. Nothing here writes to the sheet; a sync fills the stash."""
    ents, last, in_lo, _ = _stash_view(d, name)
    if not ents:
        empty_state("garage", "Nothing in the stash yet. Sync your game account under Profile, Account and your cards show up here.")
        return
    sells, sell_rows, keep_rows, unrated = d.get("sells"), [], [], []
    mode = st.radio("Stash size", ["Auto", "Small stash", "Standard", "Large stash"], horizontal=True, key=f"stash_mode_{name}",
                    help="Small: you need every card that performs, so only clearly weak ones are sold and the keep list is ranked by performance. Large: you can sell more low and mid tier cards and the spare copies. Auto picks from how many different cards you hold.")
    prof = STASH.profile(len(ents), sum(e["Uses"] for e in ents), {"Small stash": "thin", "Standard": "standard", "Large stash": "deep"}.get(mode, ""))
    st.caption({"thin": "Small stash: keeping everything that performs, selling only clearly weak cards.",
                "standard": "Standard stash: the usual keep line.",
                "deep": "Large stash: selling more low and mid tier cards plus spare copies."}[prof] + f" ({len(ents)} different cards)")
    order = (lambda e: (-STASH.perf_score(card_score(d, e["Type"], e["Name"], e["Rarity"]), e["Rarity"]), e["Name"])) if prof == "thin" else (lambda e: (-L.rarity_index(e["Rarity"]), e["Name"]))
    for e in sorted(ents, key=order):
        row = card_row(d, e["Type"], e["Name"], e["Rarity"])
        score, decide = card_score(d, e["Type"], e["Name"], e["Rarity"]), card_decision(d, e["Type"], e["Name"], e["Rarity"])
        size = L.stack_size(row)
        copies = e["Uses"] // size if size else None
        price = L.sell_price(row, e["Rarity"], sells)
        using = (e["Type"], e["Name"], e["Rarity"]) in in_lo
        verdict, n_sell, why = STASH.advise(decide, e["Rarity"], prof, copies, using)
        base = {"Card": f"{e['Name']} {e['Type'].lower()}", "Rarity": f"{RARITY_ICON.get(e['Rarity'], '')} {e['Rarity']}", "Rating": stars_for(d, e["Type"], e["Name"]),
                "Score": None if score is None else round(score), "Rank": card_info(d, e["Type"], e["Name"], e["Rarity"]).get("Rank")}
        if not verdict:
            unrated.append(f"{e['Name']} {e['Rarity']}")
        elif verdict in ("Sell", "Surplus"):
            n = n_sell if n_sell else (copies if copies else e["Uses"])
            sell_rows.append({**base, "Sell": (f"{n} card{'s' if n != 1 else ''}" if copies else f"{e['Uses']} uses"), "Coins": (price * n) if (price is not None and copies) else None, "Why": why})
        else:
            keep_rows.append({**base, "Keep": f"{copies} card{'s' if copies != 1 else ''}" if copies else f"{e['Uses']} uses", "Why": why})
    total = sum(r["Coins"] or 0 for r in sell_rows)
    m1, m2, m3 = st.columns(3)
    m1.metric("Sell", len(sell_rows), help="Cards the advice says to sell: every Bronze and Silver, Golds scoring under the line, and only clearly weak Platinum and Diamond. Cards in your current loadout are never listed.")
    m2.metric("Coins from selling", f"{total:,.0f}" if total else "-")
    m3.metric("Keep", len(keep_rows))
    st.markdown("**Sell these**")
    if sell_rows:
        st.dataframe(pd.DataFrame(sell_rows), hide_index=True, width="stretch")
        gl, pl, dl = (CS.line(r, prof) for r in ("Gold", "Platinum", "Diamond"))
        st.caption(f"Rule: Bronze and Silver are always sold. Gold is sold under a score of {gl:.0f}, Platinum under {pl:.0f} and Diamond under {dl:.0f}, so those two are usually kept."
                   + (" A large stash also sells copies beyond 3, 2 or 1 of a card (by score)." if prof == "deep" else ""))
    else:
        st.success("Nothing to sell right now.")
    with st.expander(f"Keep these ({len(keep_rows)})" + (", best performers first" if prof == "thin" else "")):
        if keep_rows:
            st.dataframe(pd.DataFrame(keep_rows), hide_index=True, width="stretch")
        else:
            st.caption("Nothing.")
    if unrated:
        st.caption("Not rated yet, so no advice (rate them in the sheet; Bronze and Silver are always sold): " + ", ".join(unrated[:12]) + (f" and {len(unrated) - 12} more." if len(unrated) > 12 else "."))
    recs, _ = reco_loadouts(d, name, ents)
    best = next(((m, r[0][0]) for m, r in recs.items() if r[0]), None)
    if best:
        p = best[1]
        st.markdown(f"**Use next:** {p['Skill']} {p['Skill rarity']} with {p['Sponsor']} {p['Sponsor rarity']} ({best[0]} style). More on the Loadout page.")


def reco_loadout(d, name):
    """Loadout page as advice only: which cards to use, per style. The cards come from the synced stash; the loadout log fills from the game."""
    ents, last, in_lo, mine = _stash_view(d, name)
    if last is not None:
        st.markdown(f"**In use now:** {RARITY_ICON.get(last['Skill rarity'], '')} {last['Skill']} {last['Skill rarity']} with {RARITY_ICON.get(last['Sponsor rarity'], '')} {last['Sponsor']} {last['Sponsor rarity']}")
    if not ents:
        empty_state("garage", "No cards yet. Sync your game account under Profile, Account and the advice appears here.")
        return
    recs, build = reco_loadouts(d, name, ents)
    if build:
        st.caption("Your build: " + " · ".join(f"{L.CATEGORY[c]} {round(v * 10)}/10" for c, v in build.items()))
    for mode, tb in zip(L.MODES, st.tabs(L.MODES)):
        with tb:
            picks, note = recs[mode]
            st.caption(L.MODE_HELP[mode])
            if not picks:
                st.info(note or "Not enough cards for this style yet.")
                continue
            top = picks[0]
            same = last is not None and (top["Skill"], top["Skill rarity"], top["Sponsor"], top["Sponsor rarity"]) == (last["Skill"], last["Skill rarity"], last["Sponsor"], last["Sponsor rarity"])
            st.markdown(f"### Use {RARITY_ICON.get(top['Skill rarity'], '')} {top['Skill']} {top['Skill rarity']}  \nwith {RARITY_ICON.get(top['Sponsor rarity'], '')} {top['Sponsor']} {top['Sponsor rarity']}")
            st.caption(top["Why"] + (" This is what you already use." if same else ""))
            if top.get("Logged avg placement") not in (None, ""):
                st.caption(f"Your team's logged average placement with this pair: {top['Logged avg placement']}.")
            if len(picks) > 1:
                with st.expander("Other options"):
                    show = pd.DataFrame(picks[1:]).drop(columns=["_nodata", "Skill count", "Sponsor count"], errors="ignore")
                    st.dataframe(show, hide_index=True, width="stretch")
            if note:
                st.caption(note)
    team = team_of(d, name)
    lg = d["log"]
    view = lg[lg["Team"] == team] if not lg.empty else lg
    res = L.combos_from_log(view.to_dict("records")) if view is not None and not view.empty else []
    with st.expander("What has worked for your team"):
        if not res:
            st.caption("No loadouts with a placement logged yet.")
        else:
            cols = ["Skill", "Skill rarity", "Sponsor", "Sponsor rarity", "Runs", "Avg placement", "Best", "Worst"]
            st.dataframe(pd.DataFrame(res, columns=cols), hide_index=True, width="stretch")
            st.caption("Lower average placement is better. Small run counts are not reliable.")
    if mine is not None and not mine.empty:
        with st.expander("Loadout history"):
            st.dataframe(mine.drop(columns=["Team", "Driver", "_row"]).head(15), hide_index=True, width="stretch")


def _profile_section(sec, d, name, pairs, mine_drivers, view_only):
    """One profile section (menu layout). A claimed driver is view-only: only Overview, Loadout and Stash open."""
    if view_only and sec not in ("Overview", "Loadout", "Stash", "My garage"):
        st.caption("🔒 View only for a claimed driver. Overview, Loadout and Stash are open to look at.")
        return
    if sec == "My garage":
        my_garage(d, name, pairs, mine_drivers, view_only)
    elif sec == "Overview":
        profile_overview(d, name, pairs)
    elif sec == "Car Planner":
        tab_planner(d, name)
    elif sec == "Driver Skills":
        driver_focus_card(d, name)
        if menu_on():
            reco_skills(d, name)
        else:
            tab_skills(d, name)
    elif sec == "Loadout":
        if menu_on():
            reco_loadout(d, name)
        elif view_only:
            view_loadout(d, name)
        else:
            tab_loadout(d, name)
    elif sec == "Stash":
        if menu_on():
            reco_stash(d, name)
        elif view_only:
            view_stash(d, name)
        else:
            tab_stash(d, name)
    elif sec == "Race data":
        if is_admin():
            tab_scan(d, mine_drivers, name)
        else:
            tab_scan_driver(d, name)


def tab_profile(d, mine_drivers, pairs, section=None):
    if not mine_drivers:
        empty_state("garage", "No drivers found for this login.")
        return
    own = [x for x in st.session_state.get("own", {}) if x in mine_drivers]
    if is_admin() and own:
        if st.radio("Show", ["All drivers", "My accounts"], horizontal=True, key="prof_scope") == "My accounts":
            mine_drivers = own
    name = st.selectbox("Driver", mine_drivers, key="prof_driver")
    if st.session_state.get("user") and section is None:
        with st.expander("Link another game account"):
            claim_flow("in", user=st.session_state["user"])
    if locked(name):
        st.info("🔒 This driver has been claimed, so you can look but not change anything. The owner (or an admin) can edit it.")
        if section:
            _profile_section(section, d, name, pairs, mine_drivers, True)
            return
        v1, v2, v3 = st.tabs(["📊 Overview", "🎯 Loadout", "📦 Stash"])
        with v1:
            profile_overview(d, name, pairs)
        with v2:
            view_loadout(d, name)
        with v3:
            view_stash(d, name)
        return
    if section:
        _profile_section(section, d, name, pairs, mine_drivers, False)
        return
    t1, t2, t3, t4, t5, t6 = st.tabs(["📊 Overview", "🔧 Car Planner", "🧠 Driver Skills", "🎯 Loadout", "📦 Stash", "🔄 Race data"])
    with t1:
        profile_overview(d, name, pairs)
    with t2:
        tab_planner(d, name)
    with t3:
        tab_skills(d, name)
    with t4:
        tab_loadout(d, name)
    with t5:
        tab_stash(d, name)
    with t6:
        if is_admin():
            tab_scan(d, mine_drivers, name)
        else:
            tab_scan_driver(d, name)


PLAIN_LABEL = {"Profile": "My profile"}
PLAIN_TO_ICON = {"My profile": "Profile", "Account settings": "Account", "Change my password": "Password", "Link another game account": "Synergy", "Refresh data": "Refresh"}  # the menu draws its own icons, so labels are plain text


def nav_icons(key, names):
    """Draw the icon set in front of a radio's items (matched by the widget key). Collected and written once per run by nav_menu."""
    acc = THEMES.get(tk(st.session_state.get("role")), THEMES["admin"])["accent"]
    st.session_state.setdefault("_ico_rules", []).append(ART.icon_css(f'.st-key-{key}', names, color=acc))


SUBS = {"Home": ["Standings", "Teams"], "Build": ["My garage", "Car Planner", "Driver Skills", "Loadout", "Stash"], "Profile": ["Overview", "Race data", "Account"],
        "Knowledge": ["Cards", "Combos", "Prices"], "Ranked": ["Maps", "Strategy"], "Trends": ["Vej", "Ladder", "Builds vs results"]}
def nav_menu(main_pages, admin_pages, hidden=()):
    """Sidebar page picker. The picked page opens its sections right underneath it (no separate box), and both are kept in the address
    (?page=...&sub=...) so a refresh stays put. The list is split around the open page so the sections sit inside it."""
    allp = main_pages + admin_pages + list(hidden)
    page = st.session_state.get("page")
    if page not in allp:
        try:
            page = st.query_params.get("page")
        except Exception:
            page = None
    if page not in allp:
        page = allp[0]
    clicked = None
    sub = None

    def sections():
        nonlocal sub
        subs = SUBS.get(page)
        if page == "Trends" and not is_admin():
            subs = [x for x in subs if x != "Builds vs results"]  # builds across all teams stay with the admins
        if not subs:
            return
        key = f"nav_s_{page}"
        if key not in st.session_state:
            try:
                q = st.query_params.get("sub")
            except Exception:
                q = None
            st.session_state[key] = q if q in subs else subs[0]
        with st.container(key="navsub"):
            sub = st.radio("Sections", subs, key=key, label_visibility="collapsed")
            nav_icons(key, subs)

    if page in hidden:  # a page reached from the user pill: its sections show at the top of the menu
        st.markdown(f'<div class="sidehead">{PLAIN_LABEL.get(page, page)}</div>', unsafe_allow_html=True)
        sections()
    for gi, (title, group) in enumerate([("Menu", main_pages), ("Admin", admin_pages)]):
        if not group:
            continue
        st.markdown(f'<div class="sidehead"{" style=margin-top:10px" if gi else ""}>{title}</div>', unsafe_allow_html=True)
        if page in group:
            at = group.index(page)
            parts = [(group[:at + 1], at, "a"), (group[at + 1:], None, "b")]
        else:
            parts = [(group, None, "a")]
        for opts, idx, seg in parts:
            if not opts:
                continue
            nk = f"nav_{gi}{seg}_{page}"
            pick = st.radio(title, opts, index=idx, key=nk, format_func=lambda x: PLAIN_LABEL.get(x, x), label_visibility="collapsed")
            nav_icons(nk, opts)
            if pick is not None and pick != page and clicked is None:
                clicked = pick
            if idx is not None:
                sections()  # the open page's sections, right under it
    rules = st.session_state.pop("_ico_rules", [])
    if rules:  # one style block for every menu list (a block per list would add gaps to the menu)
        st.markdown("<style>" + "".join(rules) + "</style>", unsafe_allow_html=True)
    new = clicked or page
    st.session_state["page"] = new
    try:
        st.query_params["page"] = new
        if new != page:
            st.query_params.pop("sub", None)
        elif sub:
            st.query_params["sub"] = sub
    except Exception:
        pass
    if new != page:
        st.rerun()
    return new, sub


def tab_teams(d, admin, role):
    teams = team_ranking(d["teams"])
    if teams is None or teams.empty:
        empty_state("garage", "No team data yet.")
        return
    if not admin:
        teams = teams[teams["Team"].astype(str).str.strip() == role]
    show_table(teams)


def read_upload_index(ws):
    """The uploads list from the PLL Race Uploads tab: ids, race numbers, times and labels, without the data column."""
    got = ws.batch_get(["A1:E3000", "G1:G3000"])
    return UP.index([list(r) for r in got[0]], [list(r) for r in got[1]] if len(got) > 1 else None)


def open_upload(ws, idx, pick_e):
    """Read one upload and any overlapping recordings of the same race by other drivers, and open them together."""
    read_e = lambda e: PTL.load(UP.decode([c[0] if c else "" for c in ws.get(f"F{e['first']}:F{e['last']}")]))
    rec0 = read_e(pick_e)
    mates = next((c for c in PM.clusters(idx) if any(e["id"] == pick_e["id"] for e in c)), [])
    for e in [e for e in mates if e["id"] != pick_e["id"]][:5]:   # the same race recorded by another driver: read both together
        try:
            rec0 = PM.merge(rec0, read_e(e))
        except Exception:
            pass
    st.session_state["tel_raw"] = rec0
    st.session_state["tel_name"] = pick_e["id"]
    st.session_state["tel_short"] = pick_e.get("short") or ""


def PM_saved_rows(got, rec):
    """Row numbers in the PLL Telemetry tab already holding this race (same track, laps and racers, started within 20 minutes), to replace instead of storing twice."""
    h = rec.get("hello") or {}
    track = str((h.get("track") or {}).get("name") or (h.get("track") or {}).get("id") or "")
    names = {r["name"] for r in PTL.racers(rec)}
    t0 = PM._when(rec)
    out = []
    for n, r in enumerate(got[1:], start=2):
        if len(r) < 7 or r[3] != track or str(r[4]) != str(h.get("laps", "")) or r[6] not in names:
            continue
        try:
            t1 = dt.datetime.fromisoformat(str(r[2]).replace("Z", "+00:00"))
        except Exception:
            continue
        if t0 and abs((t0 - t1).total_seconds()) <= PM.WINDOW_MIN * 60:
            out.append(n)
    return out


def combine_uploads(grp):
    """Merge uploaded recordings of one race into a single upload and remove the originals. -> (recordings joined, 1).
    The combined race is written first; the originals are removed only after that worked."""
    ws = book("PLLSTATS_ID").worksheet("PLL Race Uploads")
    recs, used = [], []
    for e in grp:
        try:
            recs.append(PTL.load(UP.decode([c[0] if c else "" for c in ws.get(f"F{e['first']}:F{e['last']}")])))
            used.append(e)
        except Exception:
            pass
    if len(recs) < 2:
        raise ValueError("Fewer than two of these could be read.")
    merged, skipped = PM.merge_all(recs)
    joined = merged.get("merged", {}).get("count", 0)
    if not merged.get("merged"):
        raise ValueError("These do not match as one race" + (f" ({skipped[0]})" if skipped else "") + ".")
    new_id = PM.merged_id(used)
    parts = UP.split(UP.encode(merged))
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    label = "combined: " + ", ".join(dict.fromkeys(e["label"] or "unnamed" for e in used))[:30]
    short = min((e.get("short") for e in used if e.get("short")), default="")   # the combined race keeps the lowest race number of the ones it replaces
    ws.append_rows([[new_id, i + 1, len(parts), stamp, label, p, short] for i, p in enumerate(parts)], value_input_option="RAW")
    fresh = {e["id"]: e for e in read_upload_index(ws)}
    gone = sorted((fresh[e["id"]] for e in used if e["id"] in fresh and fresh[e["id"]]["complete"] and e["id"] != new_id), key=lambda e: -e["first"])
    for e in gone:   # bottom first, so the row numbers above do not move
        ws.delete_rows(e["first"], e["last"])
    return len(used), 1


TESTLOOP_DEFAULT = "1xpCqkEkmrziZ6L3adxFxpAzC1EGv61t7tN-ZO-Ak1zI"   # the test workbook (one tab per track, plus Findings, Plan and How it works)


def testloop_id():
    try:
        return str(st.secrets["app"].get("TESTLOOP_ID") or TESTLOOP_DEFAULT)
    except Exception:
        return TESTLOOP_DEFAULT


def read_upload_merged(ws, idx, e):
    """One upload, with any overlapping recordings of the same race by other drivers merged in (the same reading open_upload does)."""
    read_e = lambda x: PTL.load(UP.decode([c[0] if c else "" for c in ws.get(f"F{x['first']}:F{x['last']}")]))
    rec = read_e(e)
    for m in [m for c in PM.clusters(idx) if any(x["id"] == e["id"] for x in c) for m in c if m["id"] != e["id"]][:5]:
        try:
            rec = PM.merge(rec, read_e(m))
        except Exception:
            pass
    return rec


def ensure_map_tab(sh, name, tabs):
    """The run tab for a map, made the first time a run on that map arrives: a copy of the hidden Template tab, plus a '<map> Findings' tab copied from the
    hidden Findings template with its formulas pointed at the new run tab. -> (worksheet, created?)"""
    title = TL.map_tab_name(name)
    if title.lower() in tabs:
        return tabs[title.lower()], False
    ws = sh.worksheet("Template").duplicate(new_sheet_name=title)
    try:
        ws.show()
    except Exception:
        pass
    f = sh.worksheet("Findings template").duplicate(new_sheet_name=f"{title} Findings")
    try:
        f.show()
    except Exception:
        pass
    sh.batch_update({"requests": [{"findReplace": {"find": "Albert park", "replacement": title, "sheetId": f.id, "matchCase": True, "includeFormulas": True}}]})
    tabs[title.lower()] = ws
    return ws, True


def testloop_import(label_part=""):
    """Read every new finished upload in the test workbook. For each: record what it says about its map on the Map intel tab, make the map's own tabs if they do not exist yet,
    add the run rows to that map's tab, tick off the plan rows they answer, and write the map name next to the upload (column H) so it is only handled once.
    Writes only columns A to AF and AI of a run tab; the formula columns are left alone. -> {"added", "maps": [new map tabs], "intel": n, "done": n, "skipped": [text]}"""
    sh = book_by_id(testloop_id())
    up = sh.worksheet("PLL Race Uploads")   # the recorder's receiver is installed in this same workbook, so test races never touch PLLStats
    plan_ws, intel_ws = sh.worksheet("Plan"), sh.worksheet("Map intel")
    idx = read_upload_index(up)
    marked = {i + 1: (r[0] if r else "") for i, r in enumerate(_with_retry(lambda: up.get("H1:H3000")))}
    tabs = {w.title.lower(): w for w in sh.worksheets() if TL.is_map_tab(w.title)}
    have, count, seen_runs, dupes = set(), {}, set(), 0
    for t, w in list(tabs.items()):
        v = _with_retry(lambda w=w: w.get_values("A1:CC2000"))
        have |= {str(r[34]).strip() for r in v[1:] if len(r) > 34 and str(r[34]).strip()}
        seen_runs |= {x for x in (TL.run_sig(r[23]) for r in v[1:] if len(r) > 23 and str(r[23]).strip()) if x}
        count[t] = len([r for r in v[1:] if r and str(r[0]).strip()])
    first = TL.PLAN_HEADER_ROW + 1
    plan = [list(r) + [""] * (7 - len(r)) for r in _with_retry(lambda: plan_ws.get_values(f"A{first}:G1000"))]
    iv = _with_retry(lambda: intel_ws.get_values("A2:K300"))
    intel_rows = {str(r[0]).strip().lower(): (n + 2, list(r)) for n, r in enumerate(iv) if r and str(r[0]).strip()}
    intel_next = len(iv) + 2
    writes, plan_writes, intel_writes, new_tabs, skipped, added = {}, [], [], [], [], 0
    for e in idx:
        rid = e.get("short") or e["id"]
        if not e["complete"] or (label_part and label_part.lower() not in (e["label"] or "").lower()) or rid in have or marked.get(e["first"]):
            continue
        try:
            rec = read_upload_merged(up, idx, e)
            intel = TL.map_intel(rec)
            runs = TL.run_rows(rec, rid)
        except Exception as ex:
            skipped.append(f"{rid}: could not be read ({why(ex, 80)})")
            continue
        if not intel["map"]:
            skipped.append(f"{rid}: the recording names no map")
            continue
        fresh = []
        for r in runs:
            sig = TL.run_sig(r["raw"])
            if sig and sig in seen_runs:   # already on the sheet: written by the recorder's direct link, or sent by another player's recorder
                dupes += 1
                continue
            if sig:
                seen_runs.add(sig)
            fresh.append(r)
        if fresh:   # a race whose runs are all on the sheet already must not count again in Map intel
            k = intel["map"].strip().lower()
            row_no, old = intel_rows.get(k, (None, None))
            merged = TL.merge_intel(old, intel, rid)
            if row_no is None:
                row_no, intel_next = intel_next, intel_next + 1
            intel_rows[k] = (row_no, merged)
            intel_writes = [w for w in intel_writes if w["range"] != f"A{row_no}:K{row_no}"] + [{"range": f"A{row_no}:K{row_no}", "values": [merged]}]
        for r in fresh:
            ws, made = ensure_map_tab(sh, r["track"], tabs)
            title = ws.title
            if made:
                new_tabs.append(title)
                count[title.lower()] = 0
                writes[title] = [{"range": "AI1:BR1", "values": [TL.TAIL_HEADER + ["Game build"]]}]
            i = TL.match_plan(plan, r["key"], r["weather"], title)
            rnd, pid = (plan[i][0], plan[i][1]) if i is not None else ("", "")
            if i is not None:
                plan[i][5] = f"Done ({rid})"
                plan_writes.append({"range": f"F{first + i}", "values": [[plan[i][5]]]})
            count[title.lower()] += 1
            n = count[title.lower()]
            writes.setdefault(title, []).extend([{"range": f"A{n + 1}:AF{n + 1}", "values": [TL.sheet_cells(r, n, rnd, pid)]}, {"range": f"AI{n + 1}:BQ{n + 1}", "values": [TL.tail_cells(r)]}])
            added += 1
        writes.setdefault("__uploads__", []).append({"range": f"H{e['first']}", "values": [[intel["map"]]]})
        have.add(rid)
    if writes.get("__uploads__"):
        writes["__uploads__"].append({"range": "H1", "values": [["Map"]]})
    for title, w in writes.items():
        target = up if title == "__uploads__" else tabs[title.lower()]
        _with_retry(lambda target=target, w=w: target.batch_update(w, value_input_option="RAW"))
    if intel_writes:
        _with_retry(lambda: intel_ws.batch_update(intel_writes, value_input_option="RAW"))
    if plan_writes:
        _with_retry(lambda: plan_ws.batch_update(plan_writes, value_input_option="RAW"))
    if dupes:
        skipped.append(f"{dupes} run(s) were already on the sheet (written by the recorder directly, or sent by another recorder) and were not added again.")
    return {"added": added, "maps": new_tabs, "intel": len(intel_writes), "done": len(plan_writes), "skipped": skipped}


def testloop_plan(maps=None, force=False, budget=10):
    """Plan the next round for each map (all map tabs when `maps` is empty): read that map's runs and write the tests under the Plan tab's table. -> (rows written, notes)."""
    sh = book_by_id(testloop_id())
    plan_ws = sh.worksheet("Plan")
    first = TL.PLAN_HEADER_ROW + 1
    raw = _with_retry(lambda: plan_ws.get_values(f"A{first}:G1000"))
    total, notes = 0, []
    for ws in sh.worksheets():
        if not TL.is_map_tab(ws.title) or (maps and ws.title not in maps):
            continue
        runs = TL.runs_from_sheet(_with_retry(lambda ws=ws: ws.get_values("A1:CC2000")))
        if not runs and not force:
            continue
        rows = TL.plan_round(runs, raw, budget=budget, force=force, map_name=ws.title)
        if not rows:
            notes.append(f"{ws.title}: the last round is not finished yet (rows still Pending or Waiting).")
            continue
        start = first + len(raw)
        _with_retry(lambda: plan_ws.update(range_name=f"A{start}:G{start + len(rows) - 1}", values=rows, value_input_option="RAW"))
        raw = raw + rows
        total += len(rows)
        noise = TL.noise_floor(runs)
        notes.append(f"{ws.title}: {len(rows)} test(s); " + (f"noise floor {noise:.3f} s" if noise is not None else "calibration first"))
    return total, notes


def catalog_changes_panel():
    """Admin: compare the Skills and Sponsors tables with the last saved snapshot and log what the game changed (new cards, removed cards, changed stats) on the Changes tab."""
    if not st.button("Check card and stat changes", key="chg_check", help="Compares the Skills and Sponsors sheets with the last check. The first check only saves a baseline. Changes are logged on the Changes tab."):
        return
    try:
        d = load()
        snap_ws = _tab("Catalog snapshot", ["Table", "Snapshot JSON", "Saved", "Part"], rows=40)
        saved = CHG.unpack(snap_ws.get_values("A2:D200"))
        log, now = [], dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
        for table, df in (("Skills", d["skills"]), ("Sponsors", d["sponsors"])):
            new = CHG.snapshot(df.to_dict("records"))
            old = CHG.loads(saved.get(table, ""))
            log += [[now, table, k.split("|")[0], k.split("|")[1] if "|" in k else "", kind, det] for k, kind, det in CHG.diff(old, new)]
            saved[table] = CHG.dumps(new)
        packed = CHG.pack(saved, now)   # a table's snapshot can be longer than one cell holds (50,000 characters): it is stored in pieces
        if snap_ws.row_count < len(packed) + 1:
            snap_ws.add_rows(len(packed) + 1 - snap_ws.row_count)
        snap_ws.batch_clear(["A2:D200"])
        snap_ws.update(range_name="A2", values=packed, value_input_option="RAW")
        if log:
            _tab("Changes", ["Time (UTC)", "Table", "Card", "Rarity", "What", "Detail"], rows=1000).append_rows(log, value_input_option="RAW")
            st.warning(f"{len(log)} change(s) logged. Ratings, stash advice and test results from before this may no longer match the game.")
            st.dataframe(pd.DataFrame(log, columns=["Time (UTC)", "Table", "Card", "Rarity", "What", "Detail"]), hide_index=True, width="stretch")
        else:
            st.success("No changes since the last check (a first check saves the baseline).")
    except Exception as e:
        st.error(f"Could not check: {why(e, 160)}")


def testloop_panel():
    """Admin: one button that syncs the test workbook. Imports every new test race (map intel, the map's own tab, run rows, plan rows ticked off), then plans the next round."""
    if st.button("Sync test races (only for races sent without the script-to-sheet link)", key="tl_sync", type="primary", help="Adds every new race in the PLLRanked uploads to its map's tab, then plans the next round for each map."):
        try:
            with st.spinner("Syncing test races"):
                r = testloop_import()
                n, notes = testloop_plan()
            st.success(f"{r['added']} run(s) added" + (f", new map tab(s): {', '.join(r['maps'])}" if r["maps"] else "") + f"; {n} test(s) planned.")
            for x in (r["skipped"] + notes)[:12]:
                st.caption(x)
        except Exception as e:
            st.error(f"Sync failed: {why(e, 160)}")


def insights_panel():
    """Admin: what the stored run data says beyond the lap-time ranking: setup profiles, what moves pace, car models, weather leaders, risks and field coverage."""
    with st.expander("What the collected test data says", expanded=False):
        try:
            sh = book_by_id(testloop_id())
            tabs = [w.title for w in sh.worksheets() if TL.is_map_tab(w.title)]
        except Exception as e:
            st.caption(f"Could not open the test workbook: {why(e, 120)}")
            return
        if not tabs:
            st.caption("No map tabs yet.")
            return
        pick = st.selectbox("Map", tabs, key="ins_map")
        if st.button("Read this map", key="ins_go"):
            try:
                st.session_state["ins_runs"] = (pick, INS.read(_with_retry(lambda: sh.worksheet(pick).get_values("A1:CC2000"))))
            except Exception as e:
                st.error(f"Could not read the map: {why(e, 160)}")
        if is_admin() and st.button("Publish the best build to the Ranked tab", key="ins_pub", help="Writes the setup with the best score (at least 3 counted runs) on this map's Ranked row and clears the tyre plans of other builds, so the best build to date is the only one listed. Your own notes and the Priority stay."):
            try:
                rel_now = release_data()
                if rel_now and any(REL.map_key(r.get("Map")) == REL.map_key(pick) and REL.has_build(r) for r in rel_now["rows"]):
                    st.success(ranked_sync_releases(only=pick))   # the Release tab decides which build a map has; the best build is only the fallback for a map that has no release yet
                else:
                    st.success(ranked_publish_best(pick, _with_retry(lambda: sh.worksheet(pick).get_values("A1:CC2000")), int(st.session_state.get("ins_pub_laps", 6))))
            except Exception as e:
                st.error(f"Could not publish: {why(e, 160)}")
        st.number_input("Run length for the published tyre plan (laps)", 4, 10, 6, 2, key="ins_pub_laps")
        if st.button("Fill the new columns on older runs", key="ins_fill", help="Re-reads the stored recording of each older run on this map and fills the columns that were not tracked then (car model, tyre wear, contacts, finish...). Rows with no stored recording stay blank."):
            try:
                ws_up = sh.worksheet("PLL Race Uploads")
                idx = [e for e in read_upload_index(ws_up) if e["complete"] and e.get("short")]
                ws_map = sh.worksheet(pick)
                vals = _with_retry(lambda: ws_map.get_values("A1:CC2000"))
                hi = vals[0].index("Race ID") if vals and "Race ID" in vals[0] else None
                need = {str(r[hi]).strip() for r in vals[1:] if hi is not None and r and len(r) > hi and str(r[0]).strip() and (len(r) <= 47 or not str(r[47]).strip())}
                nums = {int(k[1:]) for k in need if k[:1] == "R" and k[1:].isdigit()}
                recs = []
                for e in sorted(idx, key=lambda e: e["short"]):
                    if e["short"][1:].isdigit() and any(abs(int(e["short"][1:]) - k) <= 1 for k in nums):
                        recs.append((e["short"], PTL.load(UP.decode([c[0] if c else "" for c in ws_up.get(f"F{e['first']}:F{e['last']}")]))))
                todo = BF.plan(vals, BF.candidates(recs))
                for n, cells in todo:
                    _with_retry(lambda n=n, cells=cells: ws_map.update(range_name=f"AV{n}:BQ{n}", values=[cells], value_input_option="USER_ENTERED"))
                st.success(f"Filled {len(todo)} run(s).")
            except Exception as e:
                st.error(f"Could not fill: {why(e, 160)}")
        got = st.session_state.get("ins_runs")
        if not got or got[0] != pick:
            return
        runs = got[1]
        if not runs:
            st.caption("No runs on this map yet.")
            return
        noise = TL.noise_floor(runs)
        st.caption(f"{len(runs)} runs, {sum(1 for r in runs if r['disturbed'])} with contact, damage or a DNF (set aside when a setup has other runs). Noise floor " + (f"{noise:.3f} s." if noise is not None else "not known yet."))
        st.markdown("**Setups, best first**")
        st.dataframe(INS.per_setup(runs, noise), width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**What moves pace** (rank correlation with lap time)")
            d = INS.pace_drivers(runs)
            if d:
                st.dataframe(d, width="stretch", hide_index=True)
            else:
                st.caption("Needs 8 or more runs with these fields.")
            st.markdown("**Car models**")
            g = INS.by_group(runs, "Car model")
            if g:
                st.dataframe(g, width="stretch", hide_index=True)
            else:
                st.caption("No car model recorded yet.")
        with c2:
            st.markdown("**Best setup per weather**")
            w = INS.weather_leaders(runs, noise)
            if w:
                st.dataframe(w, width="stretch", hide_index=True)
            else:
                st.caption("Needs two runs of one setup in one weather.")
            st.markdown("**Risks**")
            r = INS.risks(runs)
            if r:
                st.dataframe(r, width="stretch", hide_index=True)
            else:
                st.caption("None flagged.")
        st.markdown("**Is every field being filled?**")
        st.dataframe(INS.coverage(runs), width="stretch", hide_index=True)


def tab_telemetry(d):
    st.subheader("Telemetry")
    st.caption("Lap times, gains, running order, speeds, events and every racer's build, from a race your browser recorded. The recorder only listens; it never sends anything to the game.")
    with st.expander("Record a race", expanded=False):
        st.markdown("Install **Tampermonkey**, install the recorder below, set its `UPLOAD_URL` and `UPLOAD_KEY` (steps are at the top of `tools/pll_upload.gs`), then race on the game's Ranked page. "
                    "The race sends itself when it ends. Without the upload set up, the corner button saves a file you can upload here.")
        try:
            st.download_button("Download the recorder", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "pll_recorder.user.js"), "rb").read(),
                               file_name="pll_recorder.user.js", mime="text/javascript", key="tel_dl")
        except Exception:
            st.caption("The recorder is in the app's tools folder (tools/pll_recorder.user.js).")
    with st.expander("Races sent from the recorder (no download needed)", expanded=not st.session_state.get("tel_raw")):
        if st.button("Refresh list", key="tel_up_refresh") or "tel_up_idx" not in st.session_state:
            try:
                ws = book("PLLSTATS_ID").worksheet("PLL Race Uploads")
                st.session_state["tel_up_idx"] = read_upload_index(ws)
            except Exception:
                st.session_state["tel_up_idx"] = None
        idx = st.session_state.get("tel_up_idx")
        if idx is None:
            st.caption("No PLL Race Uploads tab yet. It is created by the upload script the first time a race is sent.")
        elif not idx:
            st.caption("No races uploaded yet.")
        else:
            lab = lambda e: f"{e.get('short') or e['id'][:13]} · {e['uploaded']} UTC · {e['label'] or 'unnamed'}" + (" (partial)" if e["id"].endswith("-partial") else "") + ("" if e["complete"] else " (incomplete)")
            pick_e = st.selectbox("Race", [e for e in idx if e["complete"]], format_func=lab, key="tel_up_pick") if any(e["complete"] for e in idx) else None
            want = st.text_input("Or type a race number", key="tel_up_num", placeholder="R0012").strip().upper()
            if want:
                hit = next((e for e in idx if e["complete"] and (e.get("short") or "").upper() == want), None)
                if hit:
                    pick_e = hit
                else:
                    st.caption("No complete race with that number.")
            if pick_e and st.button("Open this race", key="tel_up_open", type="primary"):
                try:
                    open_upload(book("PLLSTATS_ID").worksheet("PLL Race Uploads"), idx, pick_e)
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not open that race: {why(e, 160)}" if is_admin() else "Could not open that race.")
    if is_admin() and st.session_state.get("tel_up_idx"):
        groups = PM.clusters(st.session_state["tel_up_idx"])
        if groups:
            with st.expander(f"Overlapping races from different drivers ({len(groups)} found)"):
                st.caption("These uploads look like the same race recorded by more than one driver. Combining keeps one copy with every driver's own setup and removes the extras, so the sheet holds less.")
                for gi, grp in enumerate(groups):
                    st.write(f"{len(grp)} recordings · {grp[0]['uploaded']} UTC · " + ", ".join(f"{e.get('short') or e['id'][:8]} ({e['label'] or 'unnamed'})" for e in grp))
                    if st.button(f"Combine these {len(grp)}", key=f"tel_comb_{gi}"):
                        try:
                            n_in, n_out = combine_uploads(grp)
                            st.success(f"Combined {n_in} recordings into one.")
                            st.session_state.pop("tel_up_idx", None)
                        except Exception as e:
                            st.error(f"Could not combine: {why(e, 160)}")
    if is_admin():
        testloop_panel()
        insights_panel()
        catalog_changes_panel()
    up = st.file_uploader("Or upload a race file", type=["json", "gz"], key="tel_up", help="The file the recorder saved when the race ended.")
    if up is not None:
        try:
            st.session_state["tel_raw"] = PTL.load(up.getvalue())
            st.session_state["tel_name"] = up.name
            st.session_state["tel_short"] = ""
        except ValueError as e:
            st.session_state.pop("tel_raw", None)
            st.error(str(e))
    rec = st.session_state.get("tel_raw")
    if not rec:
        return
    rs = PTL.racers(rec)
    names = [r["name"] for r in rs]
    h = rec.get("hello") or {}
    L = PTL.laps(rec)
    me = h.get("myIdx") if isinstance(h.get("myIdx"), int) and 0 <= h.get("myIdx") < len(names) else 0
    if st.session_state.get("tel_short"):
        st.caption(f"Race {st.session_state['tel_short']}")
    c = st.columns(4)
    c[0].metric("Track", str((h.get("track") or {}).get("name") or (h.get("track") or {}).get("id") or "-"))
    c[1].metric("Laps", h.get("laps") or (L or {}).get("laps") or "-")
    c[2].metric("Racers", len(names))
    c[3].metric("Snapshots", f"{len(rec['snapshots']):,}")
    if not names:
        st.warning("The recording has no racer list, so only the raw structure below can be shown.")
    rows = PTL.results(rec, names)
    if rows:
        st.markdown("**Result**")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    t_laps, t_gain, t_pos, t_spd, t_build, t_ev, t_raw = st.tabs(["Laps", "Lap gains", "Positions", "Speed", "Builds", "Events", "Raw"])
    with t_laps:
        if L:
            lt = pd.DataFrame(PTL.lap_table(L, names))
            st.dataframe(lt, hide_index=True, width="stretch")
            st.caption(f"Lap 1 includes the standing start. Track length {L['length']:g}, {L['rate']:g} readings a second. Best laps: " +
                       ", ".join(f"{n} {min(x for x in lt[n].dropna()):.3f}s" for n in names if not lt[n].dropna().empty))
            pick_l = st.multiselect("Racers on the chart", names, default=_tel_default(lt, names, me), key="tel_lap_pick", max_selections=CH.MAX_SERIES)
            skip1 = st.checkbox("Leave out lap 1 (the standing start)", value=len(lt) > 3, key="tel_lap_skip1", help="Lap 1 is much slower than the rest, so it squashes the other laps together.")
            if pick_l:
                sl = _slots("tel_lap_slots", pick_l)
                body = lt.iloc[1:] if skip1 and len(lt) > 3 else lt
                best_note = ", ".join(f"{n} {body[n].min():.3f}s (lap {int(body.loc[body[n].idxmin(), 'Lap'])})" for n in pick_l if not body[n].dropna().empty)
                show_chart(CH.line_chart([{"name": n, "values": body[n].tolist(), "slot": sl[n]} for n in pick_l], [str(int(x)) for x in body["Lap"]], title="Lap time by lap",
                                         subtitle="Lower is faster. Hover a lap to compare everyone picked.", x_title="Lap", y_title="Lap time (seconds)", y_fmt={"dec": 1},
                                         note=("Best lap shown: " + best_note) if best_note else ""))
        else:
            st.info("No lap data could be worked out (the recording has no track length or distance readings). See the Raw tab.")
    with t_gain:
        if L and len(names) > 1:
            a, b = st.columns(2)
            m = a.selectbox("You", names, index=me, key="tel_me")
            r = b.selectbox("Compare with", [n for n in names if n != m], key="tel_rv")
            g = pd.DataFrame(PTL.gains(L, names.index(m), names.index(r)))
            st.dataframe(g, hide_index=True, width="stretch")
            st.caption("Lap gain: seconds faster (+) or slower (-) than the other racer on that lap. Gap after lap: positive means you are ahead.")
            show_chart(CH.line_chart([{"name": "Gap after lap", "values": g["Gap after lap"].tolist(), "slot": 0, "area": True}, {"name": "Lap gain", "values": g["Lap gain"].tolist(), "slot": 1}],
                                     [str(int(x)) for x in g["Lap"]], title=f"{m} against {r}", subtitle="Above the line you are ahead. Lap gain is what that lap won or lost; the gap is the running total.",
                                     x_title="Lap", y_title="Seconds", zero_line=True, ann_top=f"{m} ahead", ann_bottom=f"{r} ahead", y_fmt={"dec": 2}))
        else:
            st.info("Needs lap data and at least two racers.")
    with t_pos:
        if L:
            pos = pd.DataFrame(PTL.positions(L, names))
            st.dataframe(pos, hide_index=True, width="stretch")
            st.caption("Running order at the end of each lap.")
            pick_p = st.multiselect("Racers on the chart", names, default=_tel_default(pd.DataFrame(PTL.lap_table(L, names)), names, me), key="tel_pos_pick", max_selections=CH.MAX_SERIES)
            if pick_p:
                sp_ = _slots("tel_pos_slots", pick_p)
                show_chart(CH.line_chart([{"name": n, "values": pos[n].tolist(), "slot": sp_[n]} for n in pick_p], [str(int(x)) for x in pos["Lap"]], title="Running order",
                                         subtitle="First place is at the top. Hover a lap to see who was where.", x_title="Lap", y_title="Position", invert_y=True, y_int=True, y_min=1,
                                         y_max=max(2, len(names)), y_fmt={"dec": 0}))
    with t_spd:
        sp = PTL.speeds(rec, names)
        if sp:
            st.dataframe(pd.DataFrame(sp), hide_index=True, width="stretch")
            pick = st.multiselect("Speed trace", names, default=[names[me]] if names else [], key="tel_tr")
            tr = PTL.speed_trace(rec, [names.index(n) for n in pick])
            if tr:
                tdf = pd.DataFrame(tr)
                cols = [c for c in tdf.columns if c != "Time"]
                sl_ = _slots("tel_spd_slots", cols)
                show_chart(CH.line_chart([{"name": c, "values": tdf[c].tolist(), "slot": sl_[c], "markers": False, "width": 1.6} for c in cols], [f"{t:g}" for t in tdf["Time"]], x_values=tdf["Time"].tolist(),
                                         title="Speed through the race", subtitle="Hover the chart to read each racer's speed at that moment.", x_title="Time into the recording (seconds)",
                                         y_title="Speed", y_fmt={"dec": 0}, end_labels=len(cols) <= 4))
            st.caption("Speed is in the game's own unit.")
    with t_build:
        bl = PTL.builds(rec)
        seen = {p["name"] for p in PM.perspectives(rec)}
        if (rec.get("merged") or {}).get("count", 0) > 1:
            st.info(f"Combined from {(rec.get('merged') or {}).get('count', len(seen))} drivers' recordings: {', '.join(sorted(seen))}. Their own exact setups are read, so more of the field is filled in.")
        allp = st.toggle("Show every part", value=False, key="tel_allparts", help="Off: area totals, pit crew and driver attributes. On: each part level too.")
        comb = pd.DataFrame(PB.combined(bl, seen=seen, parts=allp))
        st.dataframe(comb, hide_index=True, width="stretch")
        st.caption("Car, pit crew and driver read together, one row per racer. Setup says whether that driver's own exact setup was recorded or it comes from what the game shows everyone. Levels above 10 are dev levels. Empty means the game did not send it.")
        with st.expander("Cards and anything not recognised"):
            st.dataframe(pd.DataFrame([{"Racer": n, "Cards": ", ".join(b["Cards"])} for n, b in bl if b["Cards"]]), hide_index=True, width="stretch")
            un = [{"Racer": n, "Field": k, "Value": v} for n, b in bl for k, v in b["Unread"].items()]
            if un:
                st.dataframe(pd.DataFrame(un), hide_index=True, width="stretch")
            else:
                st.caption("Everything the game sent was recognised.")
        with st.expander("Everything the game sent, as plain values"):
            st.dataframe(pd.DataFrame([{k: v for k, v in r.items() if k != "idx"} for r in rs]), hide_index=True, width="stretch")
    with t_ev:
        ev = PTL.events(rec, names)
        if ev:
            st.dataframe(pd.DataFrame(ev), hide_index=True, width="stretch")
        else:
            st.caption("No events recorded.")
    with t_raw:
        st.json(PTL.structure(rec))
        st.caption("The field names the game sent. If something above looks wrong or empty, this is what to check.")
    if rs and st.button("Save this race to the PLL Telemetry tab", key="tel_save"):
        try:
            wt = _tab("PLL Telemetry", PTL.SHEET_HEADER, rows=5000)
            gone = PM_saved_rows(wt.get_values("A1:G5000"), rec)
            for r_ in sorted(gone, reverse=True):   # bottom first, so the row numbers above do not move
                wt.delete_rows(r_)
            wt.append_rows(PTL.sheet_rows(rec, link_owner(), dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), st.session_state.get("tel_short") or ""), value_input_option="RAW")
            st.success("Saved, one row per racer." + (f" Replaced {len(gone)} earlier row(s) of this same race." if gone else ""))
        except Exception as e:
            save_error(e)
    with st.expander("Races saved so far (your own rows)"):
        if st.button("Load", key="tel_load"):
            try:
                got = _tab("PLL Telemetry", PTL.SHEET_HEADER, rows=5000).get_values("A1:W5000")
                mine = [r for r in got[1:] if len(r) > 7 and r[7] == "me"][-40:]
                if mine:
                    sv = pd.DataFrame([r + [""] * (len(PTL.SHEET_HEADER) - len(r)) for r in mine], columns=PTL.SHEET_HEADER)
                    parts_ = ["Engine build", "Handling build", "Aero build", "Reliability build", "Pit build", "Driver attributes"]
                    sv["Car, pit and driver"] = sv[parts_].apply(lambda r_: "  |  ".join(f"{c.split(' ')[0]}: {v}" for c, v in zip(parts_, r_) if str(v).strip()), axis=1)   # read together, not in six columns
                    st.dataframe(sv.drop(columns=["Owner", "Me", "Racer", "Build"] + parts_), hide_index=True, width="stretch")
                else:
                    st.caption("Nothing saved yet.")
            except Exception as e:
                st.caption(f"Could not read the tab: {why(e, 120)}")


def tab_synergy(d, admin, role):
    """Pair synergy. Admins see every team; a team login sees its own pairs."""
    syn = d["syn"]
    if syn is None or syn.empty:
        empty_state("garage", "No synergy data yet.")
        return
    if not admin and "Team" in syn.columns:
        syn = syn[syn["Team"].astype(str).str.strip() == role]
    st.dataframe(syn, hide_index=True, width="stretch")


def _open_profile(sub="Overview"):
    st.session_state["page"] = "Profile"
    st.session_state["nav_s_Profile"] = sub


# ---------------------------------------------------------------- direct link to the game account (beta, admins)
LINK_HEADER = ["Owner", "Sealed session", "Linked", "Last sync", "Status"]
INV_HEADER = ["Time", "Owner", "Coins", "Pit Bucks", "Level", "Ladder rank", "League tier", "Season rank", "Ballast %", "Engine", "Handling", "Aero", "Reliability", "Nitro", "Cards", "Game handle", "Game team", "Tracked as"]
CARD_HEADER = ["Owner", "Type", "Name", "Rarity", "Copies", "Uses left", "Uses total", "Equipped", "Updated"]


def link_key():
    try:
        return str(st.secrets["app"].get("LINK_KEY") or "")
    except Exception:
        return ""


def link_owner():
    return str(st.session_state.get("user") or st.session_state.get("role") or "")


def link_ws(create=False):
    import gspread
    sh = book(PERSONAL_ID)
    try:
        return sh.worksheet("PLL Links")
    except gspread.exceptions.WorksheetNotFound:
        if not create:
            return None
        ws = sh.add_worksheet("PLL Links", rows=200, cols=len(LINK_HEADER))
        ws.append_row(LINK_HEADER)
        return ws


@st.cache_data(ttl=20, show_spinner=False)
def _link_rows():
    """The PLL Links tab, shared for 20 seconds. Pages ask about links on almost every run, so this saves a Google read each time."""
    ws = link_ws()
    return ws.get_values("A1:E200") if ws else None


def link_row(owner, fresh=False):
    """(worksheet, (row number, row)) for this owner. Reads are shared for 20 s; anything that changes a row asks for fresh=True."""
    ws = link_ws()
    if not ws:
        return None, None
    if fresh:
        _link_rows.clear()
    rows = _link_rows()
    for i, r in enumerate(rows or [], start=1):
        if i > 1 and r and r[0] == owner:
            return ws, (i, r + [""] * (5 - len(r)))
    return ws, None


def link_load(owner):
    """The saved game session for this owner, or None."""
    _, hit = link_row(owner)
    if not hit or hit[1][4] != "connected":
        return None
    return PLK.unpack(PLK.unseal(link_key(), hit[1][1], owner) or "")


def link_save(owner, cookies):
    ws = link_ws(create=True)
    _, hit = link_row(owner, fresh=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    row = [owner, PLK.seal(link_key(), PLK.pack(cookies), owner), now, now, "connected"]
    if hit:
        ws.update(range_name=f"A{hit[0]}:E{hit[0]}", values=[row], value_input_option="RAW")
    else:
        ws.append_row(row, value_input_option="RAW")
    _link_rows.clear()


def link_delete(owner):
    ws, hit = link_row(owner, fresh=True)
    if hit:
        ws.delete_rows(hit[0])
    _link_rows.clear()


def link_mark(owner, status):
    ws, hit = link_row(owner, fresh=True)
    if hit:
        ws.update(range_name=f"D{hit[0]}:E{hit[0]}", values=[[dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), status]], value_input_option="RAW")
    _link_rows.clear()


def _tab(name, header, rows=2000, key="PLLSTATS_ID"):
    import gspread
    sh = book(key)
    try:
        ws = sh.worksheet(name)
    except gspread.exceptions.WorksheetNotFound:
        real = DP.find_tab_title([w.title for w in sh.worksheets()], name)  # Google treats names as the same whatever their capitals
        if real:
            ws = sh.worksheet(real)
        else:
            ws = sh.add_worksheet(name, rows=rows, cols=len(header))
            ws.append_row(header)
            return ws
    if ws.col_count < len(header):
        ws.add_cols(len(header) - ws.col_count)
    if (ws.get_values("A1:A1") or [[""]])[0][0] == header[0]:
        ws.update(range_name="A1", values=[header])
    return ws


_INV_LAST = {}   # owner -> signature of the last inventory row written by this process (a restart can cost one repeated row, never more)


def inv_log(owner, g, inv, ident=None, tracked=""):
    """One row per CHANGE on the PLL Inventory tab (identical syncs are skipped), and the latest card list per owner on the PLL Cards tab (rewritten only when it changed)."""
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    car, lad, ss, bal = g.get("car", {}), g.get("ladder") or {}, g.get("season") or {}, g.get("ballast") or {}
    cards = (inv or {}).get("cards", [])
    vals = [g.get("coins"), g.get("pit_bucks"), (g.get("driver") or {}).get("level"), lad.get("rank"), lad.get("tier"), ss.get("rank"),
            bal.get("pct"), car.get("engine"), car.get("handling"), car.get("aero"), car.get("reliability"), car.get("nitro"),
            sum(c["Copies"] for c in cards),
            (ident or {}).get("handle", ""), (f"{ident['team']} [{ident['tag']}]" if (ident or {}).get("team") and ident.get("tag") else (ident or {}).get("team", "")), tracked]
    sig = repr(vals)
    if _INV_LAST.get(owner) != sig:
        _tab("PLL Inventory", INV_HEADER).append_row([now, owner] + vals, value_input_option="RAW")
        _INV_LAST[owner] = sig
    if inv:
        ws = _tab("PLL Cards", CARD_HEADER, rows=3000)
        rows = [r for r in ws.get_values("A2:I3000") if r and r[0]]
        mine = [r for r in rows if r[0] == owner]
        keep = [r for r in rows if r[0] != owner]
        new = [[owner, c["Type"], c["Name"], c["Rarity"], c["Copies"], c["Uses left"], c["Uses total"], c["Equipped"], now] for c in cards]
        key = lambda r: tuple(str(x) for x in (list(r) + [""] * 9)[:8])
        if sorted(map(key, mine)) == sorted(map(key, new)):
            return   # nothing changed: no rewrite, no new timestamp, no quota
        out = keep + new
        ws.update(range_name="A2", values=out, value_input_option="RAW")   # write first, then clear only the leftover tail: a failure never loses the list
        if len(rows) > len(out):
            ws.batch_clear([f"A{len(out) + 2}:I3000"])


PLLDRIVERS_DEFAULT = "1FQRoGhpEXUEZa54PVW0XirSQJ49XIPd7mrzm5optPUA"


def drivers_sheet_id():
    try:
        return str(st.secrets["app"].get("PLLDRIVERS_ID") or PLLDRIVERS_DEFAULT)
    except Exception:
        return PLLDRIVERS_DEFAULT


def sync_context(d, g, inv, pick=None):
    """Which sheet driver this game account is, and the cards under the sheet's own names.
    -> (driver or None, cards, game card names that matched nothing, equipped cards). The driver comes from the handle saved on the Settings tab,
    else the handle on the Accounts tab; an admin can pick one by hand."""
    handles = {}
    try:
        handles.update(PSY.handles_from_accounts(accounts_rows()))
    except Exception:
        pass
    if d:
        handles.update({k: v for k, v in d["handles"].items() if (v or {}).get("handle")})
    drv = pick or PSY.driver_for_handle(handles, g.get("handle"))
    if drv and not is_admin() and drv not in (st.session_state.get("own") or {}):
        drv = None  # a player's sync never writes to a driver they have not claimed
    cat = lambda k: sorted(d[k]["Name"].dropna().unique()) if d and k in d and not d[k].empty else []
    sk, sp = cat("skills"), cat("sponsors")
    if not sk and not sp:  # no card list to match against: keep the game's own names
        return drv, (inv or {}).get("cards", []), [], (inv or {}).get("equipped", [])
    cards, left = PSY.map_cards((inv or {}).get("cards", []), sk, sp)
    return drv, cards, left, PSY.map_equipped((inv or {}).get("equipped"), sk, sp)


def write_driver_page(d, drv, g, inv, cards, equipped, left, team=None, handle=None):
    """Rewrites this driver's tab in the PLLDrivers sheet and adds one line to its history. Needs the sheet shared with the app's service account."""
    import gspread
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sh = book_by_id(drivers_sheet_id())
    name = DP.safe_tab_name(drv)
    try:
        ws = sh.worksheet(name)
    except gspread.exceptions.WorksheetNotFound:
        real = DP.find_tab_title([w.title for w in sh.worksheets()], name)  # "Gregory" is the tab "gregory" to Google
        if real:
            ws = sh.worksheet(real)  # already there under another capitalisation: use it and leave its look alone
        else:
            ws = sh.add_worksheet(name, rows=700, cols=14)
            try:  # a new tab gets the house look at once
                sh.batch_update({"requests": DP.format_requests(ws.id, CH.team_color(team if team is not None else (team_of(d, drv) if d else "")))})
            except Exception:
                pass  # looks only
    team = team if team is not None else (team_of(d, drv) if d else "")
    handle = handle or (d["handles"].get(drv, {}).get("handle") if d else "") or g.get("handle", "")
    rows, heads = DP.build_snapshot(drv, team, handle, g, inv, cards, equipped, left, now)
    old = _with_retry(lambda: ws.get_values(f"{DP.HIST_COL}1:M{DP.HIST_MAX + 5}"))
    hist = DP.merge_history(old, DP.history_row(g, inv, now))
    _with_retry(lambda: ws.batch_clear([DP.SNAP_COLS, f"{DP.HIST_COL}1:M{DP.HIST_MAX + 5}"]))
    if ws.row_count < len(rows) + 5:
        ws.add_rows(len(rows) + 5 - ws.row_count)
    _with_retry(lambda: ws.update(range_name="A1", values=rows, value_input_option="RAW"))
    _with_retry(lambda: ws.update(range_name=f"{DP.HIST_COL}1", values=hist, value_input_option="RAW"))
    try:
        fm = {"textFormat": {"bold": True}}
        ws.batch_format([{"range": f"A{h}:F{h}", "format": fm} for h in heads] + [{"range": f"{DP.HIST_COL}1:M1", "format": fm}])
    except Exception:
        pass  # looks only
    return name


def ensure_driver_tabs(d):
    """Gives every driver on the stats sheet a tab in PLLDrivers, not only the ones who synced. A new tab holds what the stats sheet already knows;
    the first game sync replaces it. Existing tabs are never touched. One request creates the tabs and one fills them. Returns the names added."""
    sh = book_by_id(drivers_sheet_id())
    existing = sh.worksheets()
    have = {w.title.strip().casefold() for w in existing}   # Google counts "Gregory" and "gregory" as one name
    names = [n for n in dict.fromkeys(str(x).strip() for x in d["drivers"]["Driver"]) if n and DP.safe_tab_name(n).casefold() not in have]
    if not names:
        return []
    fresh = {n: DP.safe_tab_name(n) for n in names}
    first = max([w.id for w in existing] + [0]) + 1   # explicit ids, so the same request can format each new tab
    ids = {n: first + i for i, n in enumerate(fresh)}
    reqs = [{"addSheet": {"properties": {"sheetId": ids[n], "title": t, "gridProperties": {"rowCount": 700, "columnCount": 14}}}} for n, t in fresh.items()]
    for n in fresh:
        reqs += DP.format_requests(ids[n], CH.team_color(team_of(d, n)))
    sh.batch_update({"requests": reqs})
    data = []
    for n, t in fresh.items():
        rows, _ = DP.build_starter(n, team_of(d, n), (d["handles"].get(n, {}) or {}).get("handle", ""), car_levels(d, n), driver_stats(d, n)[0], driver_stats(d, n)[1])
        data.append({"range": f"'{t}'!A1", "values": rows})
        data.append({"range": f"'{t}'!{DP.HIST_COL}1", "values": [DP.HIST_HEADER]})
    sh.values_batch_update({"valueInputOption": "RAW", "data": data})
    return list(fresh.values())


def apply_results(d, drv, g, rounds):
    """The game account's race results onto PLLTrack: Daily and Vej finishes, the real ladder rounds (the race finish of each round) and the league tier.
    Only blank cells and cells that differ from the game are written. -> one line for the sync notes."""
    res = scan_profiles(d, [drv], write=True, profs={drv: PLG.to_profile(g, rounds)})[0]
    lad = g.get("ladder") or {}
    got = sum(1 for w in res["writes"] if w["tab"] == "Ladder")
    bits = [f"{res['Filled']} result cell(s) written ({got} on Ladder)" if res["Status"] == "Scanned" else (res["Status"] or "nothing to write")]
    if lad.get("tier") is not None:
        bits.append(f"league tier {lad['tier']}")
    if rounds:
        bits.append(f"{len(rounds)} ladder round(s) read")
    elif lad.get("href"):
        bits.append("no ladder rounds found on the league page")
    missing = [n for n in res["Notes"] if n.startswith("No ") and "column" in n]
    if missing:
        bits.append(missing[0])
    return "Results: " + ", ".join(bits) + "."


def apply_sync(d, drv, g, inv, cards, eq_cards, left, rounds=None):
    """After a sync: the driver's page in PLLDrivers, the Stash tab, the Loadout Log and the race results (Daily, Vej, Ladder) all take what the game says. Returns what happened, one line each.
    Each part runs on its own, so one failing does not stop the others."""
    out = []
    try:
        out.append(f"{write_driver_page(d, drv, g, inv, cards, eq_cards, left)}'s page in PLLDrivers updated.")
    except Exception as e:
        out.append(f"Driver page not written: {why(e, 160)}")
    try:
        _, write = PSY.car_diff(car_levels(d, drv) or {}, g.get("parts", {}), car_parts(d))
        if write:
            write_car(drv, write)
        out.append(f"Car: {len(write)} part level(s) written." if write else "Car already matched the game.")
    except Exception as e:
        out.append(f"Car not written: {why(e, 160)}")
    try:
        gd = g.get("driver") or {}
        sst, slv = driver_stats(d, drv)
        _, stats, lv, changed = PSY.driver_diff(sst, slv, gd)
        if changed:
            write_driver(drv, stats, lv)
        out.append("Driver stats and level written." if changed else "Driver stats already matched the game.")
    except Exception as e:
        out.append(f"Driver stats not written: {why(e, 160)}")
    try:
        held = {(e["Type"], e["Name"], e["Rarity"]): e["Uses"] for e in stash_entries(d, drv)}
        entries, _ = PSY.stash_plan(held, cards)
        if entries:
            save_stash(team_of(d, drv), drv, entries)
        out.append(f"Stash: {len(entries)} change(s) written." if entries else "Stash already matched the game.")
    except Exception as e:
        out.append(f"Stash not written: {why(e, 160)}")
    try:
        sk = next((e for e in eq_cards if e["Type"] == "Skill"), None)
        sp = next((e for e in eq_cards if e["Type"] == "Sponsor"), None)
        if sk or sp:
            lg = d["log"]
            mine = lg[lg["Driver"] == drv].sort_values("_row", ascending=False) if not lg.empty else lg
            last = mine.iloc[0] if not mine.empty else None
            now = ((sk or {}).get("Name", ""), (sk or {}).get("Rarity", ""), (sp or {}).get("Name", ""), (sp or {}).get("Rarity", ""))
            if last is not None and (last["Skill"], last["Skill rarity"], last["Sponsor"], last["Sponsor rarity"]) == now:
                out.append("Loadout already matched the game.")
            else:
                append_row("PLLSTATS_ID", "Loadout Log", [str(dt.date.today()), team_of(d, drv), drv, "Game", now[0], now[1], now[2], now[3], "", "From game sync", "", ""])
                out.append("Loadout logged from the game.")
        else:
            out.append("Nothing is equipped in the game, so no loadout was logged.")
    except Exception as e:
        out.append(f"Loadout not written: {why(e, 160)}")
    try:
        out.append(apply_results(d, drv, g, rounds or []))
    except Exception as e:
        out.append(f"Results not written: {why(e, 160)}")
    try:
        out.append(ballast_auto(d, drv, g))
    except Exception as e:
        out.append(f"Ballast not written: {why(e, 160)}")
    try:
        out.append(group_save(d, drv, rounds or []))
    except Exception as e:
        out.append(f"Group A not saved: {why(e, 160)}")
    try:
        out.append(comeback_save(d, drv, rounds or []))
    except Exception as e:
        out.append(f"Comeback not saved: {why(e, 160)}")
    load.clear()
    return out


def _pll_results(g, inv, d, rounds=None, sx=""):
    """What the last sync found, with buttons that copy it onto the sheet. Nothing is written until a button is pressed."""
    car, lad, ss = g.get("car", {}), g.get("ladder") or {}, g.get("season") or {}
    m = st.columns(4)
    m[0].metric("Coins", f"{g['coins']:,}")
    m[1].metric("Pit Bucks", g["pit_bucks"])
    m[2].metric("Ladder", f"P{lad['rank']} of {lad['of']}" if lad.get("rank") else "-", f"tier {lad['tier']}" if lad.get("tier") is not None else None, delta_color="off")
    m[3].metric("Daily season", f"P{ss['rank']} of {ss['of']}" if ss.get("rank") else "-", delta_color="off")
    _a = SP.pb_advice(g["pit_bucks"])
    st.info(_a["headline"][:1].upper() + _a["headline"][1:] + ". " + _a["detail"])
    names = sorted(d["drivers"]["Driver"].tolist()) if d else []
    if not is_admin():
        names = [n for n in names if n in (st.session_state.get("own") or {})]
    pick = None
    if names:
        ch = st.selectbox("Write to driver", ["Match by handle"] + names, key="plk_target"+sx, help="Normally the driver whose handle matches this game account (Settings tab, or the Accounts tab).")
        pick = None if ch == "Match by handle" else ch
    drv, cards, left, eq_cards = sync_context(d, g, inv, pick) if d else (None, (inv or {}).get("cards", []), [], (inv or {}).get("equipped", []))
    if not drv:
        st.info(f"No driver matches the handle {g.get('handle') or '(unknown)'}. Pick one above, or save the handle under Build, Race data.")
    else:
        st.caption(f"Writing to driver **{drv}**" + (" (picked by hand)." if pick else f" (handle {g.get('handle')})."))
    for line in st.session_state.get("plk_page"+sx) or []:
        if "not written" in line:
            st.error(line)
        else:
            st.caption("📄 " + line)
    if drv and d and st.button(f"Copy this to {drv}'s page, stash and loadout", key="plk_page_btn"+sx):
        try:
            st.session_state["plk_page"+sx] = apply_sync(d, drv, g, inv, cards, eq_cards, left, rounds)
            st.rerun()
        except Exception as e:
            st.error(f"The driver page was not written: {why(e, 300)}")
    if left:
        st.warning("Not on the Skills or Sponsors tab, so not copied: " + ", ".join(left))
    t_car, t_drv, t_cards, t_res = st.tabs(["Car", "Driver", "Cards", "Results"])
    with t_car:
        st.caption(f"Car model {car.get('model') or '-'}. Nitro {car.get('nitro')} of {car.get('nitro_cap')}.")
        if drv:
            rows, write = PSY.car_diff(car_levels(d, drv) or {}, g.get("parts", {}), car_parts(d))
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            if write and st.button(f"Update {len(write)} part level(s) for {drv}", key="plk_ap_car"+sx):
                try:
                    write_car(drv, write)
                    st.success("Car tab updated.")
                except Exception as e:
                    save_error(e)
        else:
            st.dataframe(pd.DataFrame([{"Part": k, "Game": v} for k, v in g.get("parts", {}).items()]), hide_index=True, width="stretch")
        dev_rows = []
        for part, v in (g.get("dev") or {}).items():
            if v["level"] > 10 or v["spent"]:
                c = L.dev_check(d["costs"], v["level"], v["spent"])
                note = "OK" if c["ok"] else (f"Points add up to level {c['implied']}" if c["implied"] else "Points don't match the sheet's table")
                dev_rows.append({"Part": part, "Game level": c["level"], "Dev points invested": c["spent"], "Sheet says it takes": c["expected"], "Check": note})
        if dev_rows:
            st.markdown("**Dev points check**")
            st.dataframe(pd.DataFrame(dev_rows), hide_index=True, width="stretch", column_config={
                "Dev points invested": st.column_config.NumberColumn(format="%d"), "Sheet says it takes": st.column_config.NumberColumn(format="%d")})
            bad = [r["Part"] for r in dev_rows if r["Check"] != "OK"]
            st.caption("Each level above 10 costs the dev points on the Car tab's Point Cost table (for example level 13 takes 4, level 15 takes 9). "
                       + (f"{', '.join(bad)} do not match, so check the game or the table. The level written is the one the game shows." if bad else "All match."))
        if g.get("combos"):
            st.caption("Combos in the game: " + ", ".join(f"{c['name']} {c['pct']}%" for c in g["combos"]))
    with t_drv:
        gd = g.get("driver") or {}
        if drv and gd:
            sst, slv = driver_stats(d, drv)
            rows, stats, lv, changed = PSY.driver_diff(sst, slv, gd)
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            if changed and st.button(f"Update {drv}'s stats and level", key="plk_ap_drv"+sx):
                try:
                    write_driver(drv, stats, lv)
                    st.success("Driver tab updated.")
                except Exception as e:
                    save_error(e)
        else:
            st.write(gd.get("stats") or "No driver data.")
    with t_cards:
        if not inv:
            st.caption("The card page did not read. Try again, or check it still opens in the game.")
        else:
            st.caption(f"{sum(c['Copies'] for c in inv['cards'])} cards, {len(inv['chests'])} chest(s) waiting, slots: skill {inv['slots'].get('skill')}, sponsor {inv['slots'].get('sponsor')}.")
            if drv:
                held = {(e["Type"], e["Name"], e["Rarity"]): e["Uses"] for e in stash_entries(d, drv)}
                entries, rows = PSY.stash_plan(held, cards)
                if rows:
                    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
                    if st.button(f"Update {drv}'s stash ({len(entries)} change(s))", key="plk_ap_cards"+sx):
                        try:
                            save_stash(team_of(d, drv), drv, entries)
                            st.success(f"Stash updated ({len(entries)} row(s)).")
                        except Exception as e:
                            st.error(f"The stash update failed: {why(e, 300)}")
                else:
                    st.success("The stash already matches the game.")
            eq = eq_cards
            sk = next((e for e in eq if e["Type"] == "Skill"), None)
            sp = next((e for e in eq if e["Type"] == "Sponsor"), None)
            st.markdown("**Equipped loadout**")
            if not eq:
                st.caption("Nothing is equipped in the game right now.")
            else:
                st.write(f"Skill: {sk['Name'] + ' ' + sk['Rarity'] if sk else 'none'} · Sponsor: {sp['Name'] + ' ' + sp['Rarity'] if sp else 'none'}")
                if drv:
                    lg = d["log"]
                    mine = lg[lg["Driver"] == drv].sort_values("_row", ascending=False) if not lg.empty else lg
                    last_lo = mine.iloc[0] if not mine.empty else None
                    same = last_lo is not None and (last_lo["Skill"], last_lo["Skill rarity"], last_lo["Sponsor"], last_lo["Sponsor rarity"]) == \
                        ((sk or {}).get("Name", ""), (sk or {}).get("Rarity", ""), (sp or {}).get("Name", ""), (sp or {}).get("Rarity", ""))
                    if same:
                        st.success("Your latest logged loadout already matches.")
                    elif st.button("Log this as my loadout", key="plk_ap_lo"+sx):
                        try:
                            need_edit(drv)
                            append_row("PLLSTATS_ID", "Loadout Log", [str(dt.date.today()), team_of(d, drv), drv, "Game", (sk or {}).get("Name", ""), (sk or {}).get("Rarity", ""),
                                                                        (sp or {}).get("Name", ""), (sp or {}).get("Rarity", ""), "", "From game sync", "", ""])
                            st.success("Loadout logged.")
                        except Exception as e:
                            save_error(e)
            st.dataframe(pd.DataFrame(cards), hide_index=True, width="stretch")
    with t_res:
        lname = (g.get("ladder") or {}).get("name") or "ladder league"
        st.markdown(f"**{lname}: your rounds**")
        if rounds:
            st.dataframe(pd.DataFrame([{"Round": r["round"], "Date": str(r["date"] or ""), "Track": r["track"], "Group": r["group"], "Quali": r["quali"], "Race": r["race"] if r["race"] is not None else "DNF",
                                        "Points": r["points"]} for r in sorted(rounds, key=lambda x: x["round"])]), hide_index=True, width="stretch")
            st.caption("Only these real league rounds go into the Ladder tab, as the race finish. Friendly leagues are never used.")
        else:
            st.caption("No ladder rounds were found on the league page.")
        st.markdown("**Daily and Vej**")
        races = g.get("races", [])
        st.dataframe(pd.DataFrame([{"Race": r["race"], "Date": str(r["date"]), "Finish": r["finish"]} for r in races]), hide_index=True, width="stretch")
        if drv and st.button("Fill Daily, Vej and Ladder from this", key="plk_ap_res"+sx):
            try:
                res = scan_profiles(d, [drv], write=True, profs={drv: PLG.to_profile(g, rounds)})
                st.success(f"{res[0]['Filled']} cell(s) written. " + (" ".join(res[0]["Notes"][:3]) if res[0]["Notes"] else ""))
            except Exception as e:
                save_error(e)


@st.cache_data(ttl=300, show_spinner=False)
def _wallets_from_sheet(owner):
    """Coins and Pit Bucks for every linked account of this owner (slots owner, owner#2 ...), each from its latest row on the PLL Inventory tab."""
    ws = book("PLLSTATS_ID").worksheet("PLL Inventory")
    out = {}
    for r in reversed(ws.get_values("A2:D2000")):
        if len(r) >= 4 and (r[1] == owner or r[1].startswith(owner + "#")) and r[1] not in out:
            try:
                out[r[1]] = (int(float(r[2])), int(float(r[3])), r[0])
            except ValueError:
                pass
    return out


@st.cache_data(ttl=15, show_spinner=False)
def _rounds_feed(linked):
    """The ranked schedule, shared by everyone for 15 seconds. Tries without a sign-in; with `linked` it may also use the owner's saved game session."""
    def saved():  # only called if the game does not answer without a sign-in
        try:
            return link_load(link_owner()) if linked else None
        except Exception:
            return None
    return PR.fetch_ranked(saved)  # (schedule or None, reason)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _daily_time():
    return PR.fetch_daily_time()


@st.fragment(run_every="20s")
def rounds_banner(role):
    """Beta banner: the ranked round in front of the player (map, type, timer), the two after it, and the daily race timer. The page only refetches every 20 seconds; the timers tick in the browser."""
    linked = bool(beta_on() and is_admin() and len(link_key()) >= 24)
    now = int(time.time() * 1000)
    hm = _daily_time()
    sched, why = _rounds_feed(linked)
    EMB.embed_html(PR.banner_html(sched, PR.next_daily_ms(now, hm) if hm else None, now, THEMES.get(tk(role), THEMES["admin"])["accent"], why), 118)


def _wallet_map(owner):
    """{slot: (coins, pb, when)} for this owner: last logged rows, overridden by the freshest sync in this session."""
    try:
        w = dict(_wallets_from_sheet(owner))
    except Exception:
        w = {}
    for slot, v in (st.session_state.get("plk_wallets") or {}).items():
        if slot == owner or slot.startswith(owner + "#"):
            w[slot] = v
    return w


def pb_box():
    """Pit Bucks advice for the linked accounts: always the Legendary chest at 100 PB."""
    if not ((is_admin() or st.session_state.get("user")) and len(link_key()) >= 24):
        return
    w = _wallet_map(link_owner())
    if not w:
        return
    rows = SP.pb_rows({k: v[1] for k, v in w.items()})
    with st.container(border=True):
        st.markdown("**Pit Bucks: go for the Legendary chest (100 PB)**")
        for r in rows:
            a = SP.pb_advice(r["Pit Bucks"], f"Account {r['Account']}" if len(rows) > 1 else "")
            st.write(a["headline"][:1].upper() + a["headline"][1:])
            st.caption(a["detail"])


def wallet_card():
    """Coins and Pit Bucks for the side menu (beta, linked admins): one row per linked game account, fresh from the last sync, else from the last logged one."""
    if not ((is_admin() or st.session_state.get("user")) and len(link_key()) >= 24):
        return ""
    owner = link_owner()
    w = _wallet_map(owner)
    if not w:
        return ""
    slots = sorted(w, key=lambda x: int(x.split("#")[1]) if "#" in x else 1)
    dot = lambda c: f'<i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:{c};margin-right:5px"></i>'
    rows = ""
    for slot in slots:
        coins, pb, when = w[slot]
        tag = f'<small style="opacity:.7;display:block;margin-top:4px">Account {slot.split("#")[1] if "#" in slot else 1}</small>' if len(slots) > 1 else ""
        rows += (f'<div title="{html_mod.escape("Last synced " + str(when))}">{tag}<div style="display:flex;gap:12px;font-weight:700;font-size:.85rem">'
                 f'<span>{dot("#F5C542")}{coins:,}</span><span>{dot("#5AA9FF")}{pb:,}</span></div>'
                 f'<small style="opacity:.75">{"Legendary chest ready" if pb >= SP.LEGENDARY_PB else f"{SP.LEGENDARY_PB - pb} PB to a Legendary chest"}</small></div>')
    return ('<div style="border:1px solid rgba(128,128,128,.3);border-radius:12px;padding:8px 12px;margin:4px 0 8px">'
            '<small style="opacity:.7">Coins &nbsp;·&nbsp; Pit Bucks</small>' + rows + '</div>')


def team_text(ident):
    """The game's own words for a player's team ('Name [TAG]'), or 'No team'. Only text; no team is ever created from it."""
    ident = ident or {}
    if ident.get("team"):
        return f"{ident['team']} [{ident['tag']}]" if ident.get("tag") else ident["team"]
    return "No team" if ident.get("handle") else ""


def _next_row(ws, cols="A1:B200"):
    """The first empty row after the last filled one in the first two columns of a tab."""
    return len(_with_retry(lambda: ws.get_values(cols))) + 1


def register_player(d, owner, g, ident):
    """Make a game account that is not on the roster a full driver of the login that linked it, without touching any team.
    Adds the player under a short nickname (see pll_identity.short_name) to the Driver and Car tabs with the plain label Independent, saves the real
    game handle on the Settings tab so syncs find them again, and gives the linking login an Active Accounts row so every assistant feature treats them as its own driver.
    The next steps of the sync (apply_sync) then write their car, stats, stash, loadout and PLLDrivers page like any driver's.
    -> (nickname or "", notes)."""
    handle = ident.get("handle") or g.get("handle") or ""
    if not PID.HANDLE.match(handle):
        return "", ["The game did not show this player's name, so nobody was added."]
    names = set(d["drivers"]["Driver"]) if d else set()
    taken = names | set(d["handles"]) if d else set()
    nick = PID.short_name(handle, taken)
    base = str(owner).split("#")[0]
    links = AC.user_links(accounts_rows(), base) if base else []
    plan = PID.register_plan(handle, nick, names, {k: (v or {}).get("handle", "") for k, v in (d["handles"].items() if d else [])}, links)
    nick = plan["driver"] or nick
    notes = []
    try:
        sh = book("PLLSTATS_ID")
        if plan["add_driver"]:
            for tab in ("Driver", "Car"):
                ws = sh.worksheet(tab)
                r = _next_row(ws)
                _with_retry(lambda: ws.update(range_name=f"A{r}:B{r}", values=[[nick, AC.INDEPENDENT]], value_input_option="RAW"))
        if plan["add_handle"]:
            set_handle_in_settings(nick, handle)
        if plan["add_claim"] and links:
            first = links[0]
            ws = accounts_ws()
            now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            ws.append_row([first["Username"], first["Credential"], nick, AC.INDEPENDENT, handle, "Active", now, "", "driver", first.get("Discord name", "")], value_input_option="RAW")
            accounts_rows.clear()
        load.clear()
        roster.clear()
    except Exception as e:
        return "", [f"Player not added as a driver: {why(e, 160)}"]
    if links:
        st.session_state.setdefault("own", {})[nick] = handle
        notes.append(f"@{handle} is now your driver {nick} ({ident.get('team') or 'no team'}), listed as {AC.INDEPENDENT}. No team was created.")
    else:
        notes.append(f"@{handle} is now the driver {nick}, listed as {AC.INDEPENDENT}. This login is not a personal account, so nobody has claimed them yet.")
    return nick, notes


def track_player(d, g, inv, cards, equipped, left):
    """A player who is not one of the roster drivers: read their name and team from the game and start tracking their stats.
    Their page in PLLDrivers (car, driver stats, cards, wallet, a line of history) is written under their game handle, with their game team as plain text.
    Nothing is created for the team, and the stats sheet's own driver, car, stash and loadout tabs are left alone. -> (tracked name or "", notes)."""
    ident = g.get("identity") or {}
    handle = ident.get("handle") or g.get("handle") or ""
    if not PID.HANDLE.match(handle):
        return "", ["The game did not show this player's name, so nothing was written. Try again after opening the garage in the game."]
    page = PID.tracked_page(handle, set(d["drivers"]["Driver"]) if d else set())
    try:
        write_driver_page(d, page, g, inv, cards, equipped, left, team=team_text(ident), handle=handle)
    except Exception as e:
        return page, [f"Player page not written: {why(e, 160)}"]
    where = f"{team_text(ident)}" + (f", {ident['role']}" if ident.get("role") else "")
    return page, [f"@{handle} ({where}) is now tracked. Their page '{page}' in PLLDrivers was written; no team was created."]


def link_sync(d, owner, saved, only_unmatched=False):
    """Sync one connected game account: read the game, log it, and copy it onto the sheets. One place for the Sync now button and Sync all.
    A player who is not a roster driver is read (name and game team) and tracked on their own page, see track_player.
    only_unmatched=True re-checks an earlier sync: roster drivers are left alone and only players that were not tracked yet are written.
    -> {"state": "ok" | "matched" | "expired" | "layout", "g", "inv", "rounds", "notes", "driver", "ident", "outside"}"""
    code, hud = PLK.get_hud(saved)
    if code == 401:
        link_mark(owner, "expired")
        return {"state": "expired", "notes": [], "driver": None}
    g, inv = PLK.get_garage(saved), PLK.get_inventory(saved)
    if not g:
        return {"state": "layout", "notes": [], "driver": None}
    dv, cds, lft, eqc = sync_context(d, g, inv) if d else (None, (inv or {}).get("cards", []), [], (inv or {}).get("equipped", []))
    ident = g.get("identity") or {}
    if only_unmatched and dv:   # re-checking an earlier sync: a player already on the roster is left exactly as it was
        return {"state": "matched", "g": g, "inv": inv, "rounds": [], "notes": [], "driver": dv, "ident": ident}
    st.session_state["plk_wallets"] = {**(st.session_state.get("plk_wallets") or {}), owner: (g["coins"], g["pit_bucks"], dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))}
    rounds = []
    try:
        rounds = PLK.get_league_rounds(saved, (g.get("ladder") or {}).get("href", ""))
    except Exception:
        pass
    notes, tracked = [], dv
    roster_hit = PSY.driver_for_handle({k: v for k, v in d["handles"].items() if (v or {}).get("handle")}, ident.get("handle") or g.get("handle")) if d else None
    if d and not dv and roster_hit:   # a roster driver this login has not claimed: never written to from here
        notes.append("This game account matches a roster driver that is not claimed by your login, so nothing was copied to the sheets.")
    elif d and not dv:   # not on our roster (another team, or not set up here): read who they are, add them as a driver of this login, then sync like any driver
        nick, rn = register_player(d, owner, g, ident)
        notes += rn
        if nick:
            d = load()
            dv, cds, lft, eqc = sync_context(d, g, inv)
            tracked = dv or nick
        else:
            tracked, pn = track_player(d, g, inv, cds, eqc, lft)
            notes += pn
    try:
        inv_log(owner, g, inv, ident, tracked or "")
        link_mark(owner, "connected")
    except Exception as e:
        notes.append(f"Sync log not written: {why(e, 160)}")
    _wallets_from_sheet.clear()
    if d and dv:
        notes += apply_sync(d, dv, g, inv, cds, eqc, lft, rounds)
    return {"state": "ok", "g": g, "inv": inv, "rounds": rounds, "notes": notes, "driver": tracked, "ident": ident, "outside": bool(d and tracked and not roster_hit)}


def sync_all(d, owners=None, only_unmatched=False):
    """Sync every connected game account on the PLL Links tab, one after the other. A failure on one never stops the rest.
    Pauses between accounts so Google's write limit is not hit, and waits once and retries when it is. Results are kept in the session."""
    rows = _link_rows() or []
    if owners is None:
        owners = [r[0] for i, r in enumerate(rows) if i and r and r[0] and len(r) > 4 and r[4] == "connected"]
    out = []
    bar = st.progress(0.0, text=f"Syncing {len(owners)} game account(s)")
    for n, owner in enumerate(owners):
        bar.progress(n / max(len(owners), 1), text=f"Syncing {owner} ({n + 1} of {len(owners)})")
        row = {"Game account": owner, "Player": "-", "Game team": "-", "Driver": "-", "Result": "", "Results and ladder": "", "Detail": ""}
        for attempt in (1, 2):
            try:
                saved = link_load(owner)
                if not saved:
                    row.update(Result="Skipped", Detail="No saved session (connect it again).")
                    break
                res = link_sync(d, owner, saved, only_unmatched=only_unmatched)
                if res.get("ident"):
                    row.update(Player=res.get("driver") or PID.short_name(res["ident"].get("handle")) or "?", **{"Game team": team_text(res["ident"]) or "-"})
                if res["state"] == "expired":
                    row.update(Result="Needs reconnecting", Detail="The game ended that session.")
                elif res["state"] == "matched":
                    row.update(Driver=res["driver"], Result="Already on the roster", Detail="Left as it was.")
                elif res.get("outside"):
                    bad = [x for x in res["notes"] if "not written" in x]
                    row.update(Driver=res["driver"], Result="Now tracked" if not bad else "Partly", Detail=" | ".join(bad) if bad else "Player page written in PLLDrivers; no team created.")
                elif res["state"] == "layout":
                    row.update(Result="Not read", Detail="The garage page did not look the way I expect.")
                else:
                    bad = [x for x in res["notes"] if "not written" in x or "No driver" in x]
                    row.update(Driver=res["driver"] or "-", Result="Synced" if not bad else "Partly", Detail=" | ".join(bad) if bad else f"{len(res['notes'])} step(s) done",
                               **{"Results and ladder": next((x[len("Results: "):] for x in res["notes"] if x.startswith("Results: ")), "")})
                break
            except Exception as e:
                if attempt == 1 and "429" in str(e):
                    time.sleep(30)
                    continue
                row.update(Result="Failed", Detail=why(e, 140))
                break
        out.append(row)
        if n + 1 < len(owners):
            time.sleep(3)
    bar.empty()
    return out


def _link_one(d, owner):
    """One game-account link, saved under its own slot id. Only the sealed session is kept; never the email or the code."""
    sx = "_" + owner.replace("#", "_")  # widget and state keys differ per slot
    if True:
        saved = None
        try:
            saved = link_load(owner)
        except Exception:
            st.caption("Could not read the saved link just now.")
        if saved:
            st.success("Connected. The app holds a sealed game session, not your email or any code.")
            c1, c2 = st.columns(2)
            if c1.button("Sync now", key="plk_sync"+sx, type="primary"):
                res = link_sync(d, owner, saved)
                if res["state"] == "expired":
                    st.warning("The game ended that session. Connect again below.")
                    return
                if res["state"] == "layout":
                    st.warning("The game answered, but the garage page did not look the way I expect. It may have changed.")
                else:
                    st.session_state["plk_last"+sx] = {"g": res["g"], "inv": res["inv"], "owner": owner, "rounds": res["rounds"]}
                    st.session_state["plk_page"+sx] = res["notes"]
                    st.rerun()  # redraws the page so the chip at the top shows the new coins
            if c2.button("Disconnect and delete", key="plk_off"+sx):
                link_delete(owner)
                st.session_state.pop("plk_last"+sx, None)
                st.rerun()
            last = st.session_state.get("plk_last"+sx)
            if last and last.get("owner") == owner:
                _pll_results(last["g"], last["inv"], d, last.get("rounds"), sx)
            return
        st.caption("Sign in with the game's own code. The app swaps it for a session and keeps only that sealed. The email, the Instagram message and the code are not stored. "
                   "Only connect an account that is yours.")
        how = st.radio("Sign in with", ["Email code", "Instagram code"], horizontal=True, key="plk_how"+sx,
                       help="Instagram is the same link, for players who only have their Instagram login. It uses the game's own Instagram sign-in.")
        if how == "Instagram code":
            st.caption("Comment **login** on the game's latest Instagram post. The game sends you a message with a login link or code. Paste it here (the whole link is fine).")
            ic = st.text_input("Code or link from the Instagram message", key="plk_igc"+sx, type="password")
            c1, c2 = st.columns(2)
            if c1.button("Connect with Instagram", key="plk_igo"+sx, type="primary", disabled=not ic.strip()):
                ok, ck, msg = PLK.claim_login(ic)
                if ok:
                    try:
                        link_save(owner, ck)
                    except Exception:
                        st.error("Connected, but the session could not be saved. Nothing was kept.")
                        return
                    st.session_state.pop("plk_igc"+sx, None)
                    st.rerun()
                else:
                    st.warning(msg)
            return
        st.caption("The game emails you a 6-digit code.")
        pend = st.session_state.get("plk_pending"+sx)
        if not pend:
            em = st.text_input("Email you use for Pit Lane Legends", key="plk_email"+sx)
            if st.button("Send code", key="plk_send"+sx):
                ok, msg = PLK.start_login(em)
                if ok:
                    st.session_state["plk_pending"+sx] = em.strip()
                    st.session_state.pop("plk_email"+sx, None)
                    st.rerun()
                else:
                    st.warning(msg)
        else:
            st.caption("Code sent. Check your email.")
            cd = st.text_input("6-digit code", key="plk_code"+sx, max_chars=7)
            c1, c2 = st.columns(2)
            if c1.button("Connect", key="plk_go"+sx, type="primary"):
                ok, ck, msg = PLK.verify_login(pend, cd)
                if ok:
                    try:
                        link_save(owner, ck)
                    except Exception:
                        st.error("Connected, but the session could not be saved. Nothing was kept.")
                        return
                    st.session_state.pop("plk_pending"+sx, None)
                    st.session_state.pop("plk_code"+sx, None)
                    st.rerun()
                else:
                    st.warning(msg)
            if c2.button("Start over", key="plk_back"+sx):
                st.session_state.pop("plk_pending"+sx, None)
                st.session_state.pop("plk_code"+sx, None)
                st.rerun()


def link_used(owner):
    """The slot ids this profile already has saved: its own name, then name#2, name#3 ..."""
    ws = link_ws()
    if not ws:
        return []
    ids = [r[0] for i, r in enumerate(_link_rows() or []) if i and r and (r[0] == owner or r[0].startswith(owner + "#"))]
    return sorted(ids, key=lambda x: int(x.split("#")[1]) if "#" in x else 1)


def link_next(owner, used):
    n = 1
    while (owner if n == 1 else f"{owner}#{n}") in used:
        n += 1
    return n


LINK_MAX = 6
SYNC_BATCH = 8   # accounts one admin sync run takes: each is several game pages and several sheet writes


def catalog_fill_panel():
    """Admin: find card data the catalogs lack and that the held cards prove. Use Count (uses on one copy) is the same at every rarity of a card,
    so a blank one is filled from a held copy when every held copy agrees; cards nobody holds are listed and left alone. Nothing else is touched."""
    with st.expander("Fill missing card data from what players hold", expanded=False):
        st.caption("Reads the PLL Cards tab (every linked account's cards) and the Skills and Sponsors catalogs. Only blank Use Count cells that the held cards prove are filled.")
        if st.button("Check the catalogs", key="cat_check"):
            try:
                sh = book("PLLSTATS_ID")
                rows = _tab("PLL Cards", CARD_HEADER, rows=3000).get_values("A2:I3000")
                cards = [dict(zip(CARD_HEADER, r + [""] * 9)) for r in rows if r and len(r) > 2]
                res = {}
                for kind, tab, col in (("Skill", "Skills", "X"), ("Sponsor", "Sponsors", "H")):
                    ab, use = _vals(sh, [f"{tab}!A2:B400", f"{tab}!{col}2:{col}400"])
                    cat = [(i + 2, r[0].strip(), (r[1].strip() if len(r) > 1 else ""), (use[i][0] if i < len(use) and use[i] else "")) for i, r in enumerate(ab) if r and r[0].strip()]
                    held, unknown = CAT.per_copy(cards, sorted({c[1] for c in cat}) if kind == "Skill" else [], sorted({c[1] for c in cat}) if kind == "Sponsor" else [])
                    res[kind] = {**CAT.plan(cat, held, unknown, kind), "tab": tab, "col": col}
                st.session_state["cat_plan"] = res
            except Exception as e:
                st.error(f"Could not read the catalogs: {why(e, 160)}")
        res = st.session_state.get("cat_plan")
        if res:
            total = 0
            for kind, r in res.items():
                st.markdown(f"**{kind}s**: {len(r['fill'])} blank Use Count cell(s) can be filled" + ("" if r["rule_holds"] else " (not filled: the catalog's own counts differ between rarities of one card)"))
                total += len(r["fill"]) if r["rule_holds"] else 0
                for name in r["unseen"]:
                    st.caption(f"{name}: no Use Count and nobody holds it, so it stays blank.")
                for c in r["conflicts"]:
                    st.warning(c)
                for u in r["unknown"]:
                    st.caption(f"Held card with no catalog name: {u[1]} ({u[2]})")
                for n, rar in r["missing_rows"]:
                    st.caption(f"Held but not in the catalog: {n} {rar}")
            if total and st.button(f"Fill {total} cell(s)", key="cat_apply", type="primary"):
                sh = book("PLLSTATS_ID")
                for kind, r in res.items():
                    if r["rule_holds"] and r["fill"]:
                        sh.worksheet(r["tab"]).batch_update([{"range": f"{r['col']}{row}", "values": [[val]]} for row, val, _ in r["fill"]], value_input_option="RAW")
                load.clear()
                st.session_state.pop("cat_plan", None)
                st.success(f"Filled {total} cell(s).")
            elif not total:
                st.info("Nothing to fill: every Use Count the held cards can prove is already there.")


def pll_link_panel(d=None, scans_only=False):
    """Connect game accounts with the game's own email code. A profile can hold several (one per game account), each sealed on its own.
    scans_only (the Scans page): just the sync buttons and their results, without the connect and disconnect boxes."""
    owner = link_owner()
    with st.expander(lbl("🔗", "Connect my PLL accounts"), expanded=True):
        if not link_key() or len(link_key()) < 24:
            st.info("Not switched on yet. Add a long random LINK_KEY (24+ characters) under [app] in this app's Secrets, then reload.")
            return
        try:
            used = link_used(owner)
        except Exception:
            used = []
            st.caption("Could not read the saved links just now.")
        n = link_next(owner, used)
        slots = list(used) + ([owner if n == 1 else f"{owner}#{n}"] if len(used) < LINK_MAX else [])
        st.caption(f"{len(used)} game account(s) connected. You can connect up to {LINK_MAX}, one per account you play.")
        allc = [r for i, r in enumerate(_link_rows() or []) if i and r and r[0] and len(r) > 4 and r[4] == "connected"] if is_admin() else []
        if used and d:   # everyone: all of their own accounts in one go (a full sync, at most LINK_MAX of them)
            if st.button(f"Sync all my accounts ({len(used)})", key="plk_mine", type="primary",
                         help="Each of your connected game accounts, one after the other: driver page, car, stats, stash, loadout, and the Daily, Vej and Ladder results with the league tier."):
                st.session_state["plk_all_res"] = sync_all(d, owners=list(used))
                st.rerun()
        if allc and d:   # admin: choose accounts instead of syncing every connected account at once, which is slow and grows with every player
            with st.expander(f"Choose accounts to sync ({len(allc)} connected)"):
                st.caption(f"Pick up to {SYNC_BATCH} at a time. A full sync reads the game's pages for each account and writes to several sheets, so a batch keeps it inside Google's limits and this page's time. "
                           "The list is ordered by who was synced longest ago.")
                ordered = sorted(allc, key=lambda r: (r[3] if len(r) > 3 else "") or "")
                label = {r[0]: f"{r[0]} (synced {r[3]})" if len(r) > 3 and r[3] else f"{r[0]} (never synced)" for r in ordered}
                st.multiselect("Accounts", list(label), key="plk_pick", format_func=lambda x: label.get(x, x), max_selections=SYNC_BATCH)
                st.button(f"Pick the {SYNC_BATCH} synced longest ago", key="plk_oldest", on_click=lambda: st.session_state.update(plk_pick=[r[0] for r in ordered[:SYNC_BATCH]]))
                chosen = list(st.session_state.get("plk_pick") or [])
                c1, c2 = st.columns(2)
                if c1.button(f"Sync {len(chosen)} selected", key="plk_sel", type="primary", disabled=not chosen):
                    st.session_state["plk_all_res"] = sync_all(d, owners=chosen)
                    st.rerun()
                if c2.button(f"Add {len(chosen)} selected to Build", key="plk_sel_build", disabled=not chosen,
                             help="For each selected account that is not a roster driver (an individual player, or one tracked earlier only on its PLLDrivers page): reads who it is, adds it as a driver of the login that connected it, "
                                  "then writes its car, stats, stash and loadout so it shows in Build, the planner and every assistant feature. Roster drivers are left alone."):
                    st.session_state["plk_all_res"] = sync_all(d, owners=chosen, only_unmatched=True)
                    st.rerun()
        elif used and d and not is_admin():
            if st.button(f"Add my game accounts to Build ({len(used)})", key="plk_add_mine",
                         help="Adds each of your connected game accounts as a driver of this login (if it is not one yet) and copies its car, stats, stash and loadout, so it shows in Build and the planner."):
                st.session_state["plk_all_res"] = sync_all(d, owners=list(used), only_unmatched=True)
                st.rerun()
        if is_admin() and not scans_only:
            catalog_fill_panel()
        if st.session_state.get("plk_all_res"):
            res = st.session_state["plk_all_res"]
            okn = sum(1 for r in res if r["Result"] in ("Synced", "Now tracked", "Already on the roster"))
            (st.success if okn == len(res) else st.warning)(f"{okn} of {len(res)} synced.")
            st.dataframe(pd.DataFrame(res), hide_index=True, width="stretch")
        for i, sid in enumerate(slots, start=1):
            if scans_only:
                break
            with st.container(border=True):
                st.markdown(f"**Game account {i}**" + ("" if sid in used else " (new)"))
                _link_one(d, sid)


def account_panel(d=None):
    """Account settings for personal logins: password and extra game accounts. Team and admin logins are shared, so nothing to change here."""
    if is_admin() or st.session_state.get("user"):
        pll_link_panel(d)
    if is_admin():
        with st.expander(lbl("🔒", "Stay signed in: check")):
            try:
                has = bool(st.context.cookies.get(COOKIE))
            except Exception:
                has = False
            st.write(f"Cookie reached the app on this page load: **{'yes' if has else 'no'}**")
            st.write(f"Last page-load check: **{st.session_state.get('_restore_note', 'not needed, you signed in on this page')}**")
            st.write(f"SESSION_SECRET set in Secrets: **{'yes' if str(st.secrets.get('app', {}).get('SESSION_SECRET', '') or '') else 'no (falls back to the passwords)'}**")
            st.write(f"Sign-in token in the page address: **{'yes' if st.query_params.get(LINK_PARAM) else 'no'}**")
            st.caption("Some browsers refuse the cookie on the app's host, so the same signed token is also kept in the page address (the s= part). "
                       "After signing in with Keep me signed in ticked, bookmark the page or reload it and you stay in. Treat that address like a password: do not share it. Log out removes it.")
    user = st.session_state.get("user")
    if not user:
        st.info("This is a shared team login, so there are no personal settings here. Make your own login from the login page (Claim your profile) to get a password and game accounts of your own."
                + (" Admin accounts are managed under Admin, Accounts." if is_admin() else ""))
        return
    st.subheader(f"⚙️ {user}")
    change_password_panel()
    with st.expander(lbl("🔗", "Link another game account")):
        st.caption("This claims one more driver profile for your login (it needs that driver's Discord /link code). To sync a game account's coins, garage and ladder, use Connect my PLL accounts above.")
        claim_flow("in", user=user)


def dcfg(name):
    """A setting from the [discord] section of Secrets: announce_webhook, feedback_webhook, updates_webhook, invite_url."""
    try:
        return str(st.secrets.get("discord", {}).get(name, "") or "").strip()
    except Exception:
        return ""


def discord_send(kind, embeds):
    """Post to the webhook for `kind` ('announce', 'feedback' or 'updates'). Returns (ok, message); quietly (False, '') when it is not set up."""
    url = dcfg(kind + "_webhook") or (dcfg("announce_webhook") if kind == "updates" else "")
    if not url:
        return False, ""
    ok, msg = PD.post(url, embeds=embeds)
    fallback = dcfg("announce_webhook")
    if not ok and kind == "updates" and fallback and fallback != url:   # the updates channel was removed: use the announcements channel instead
        return PD.post(fallback, embeds=embeds)
    return ok, msg


ANN_HEADER = ["Time", "Author", "Title", "Message", "Until", "Discord"]
FB_HEADER = ["Time", "From", "Team", "Kind", "Message", "Page", "Version", "Status"]


@st.cache_data(ttl=60, show_spinner=False)
def announcements_active():
    """Announcements that have not ended yet, newest first, as dicts with a sheet row number. Shared for a minute so every page view does not read Google."""
    try:
        ws = book("PLLSTATS_ID").worksheet("Announcements")
        vals = ws.get_values("A1:F80")
    except Exception:
        return []
    today = dt.date.today().isoformat()
    out = []
    for i, r in enumerate(vals, start=1):
        if i == 1 or not r or len(r) < 4 or not str(r[3]).strip():
            continue
        r = r + [""] * (6 - len(r))
        if not r[4] or r[4] >= today:
            out.append({"row": i, "time": r[0], "author": r[1], "title": r[2], "message": r[3], "until": r[4]})
    return out[::-1][:3]


def ann_md(text):
    """An announcement as markdown: the writer's line breaks are kept, so text pasted from Discord (bold, bullets, blank lines) looks the same.
    Raw HTML is not drawn, because st.markdown leaves it as text."""
    return "\n".join(l.rstrip() + "  " if l.strip() else "" for l in str(text).replace("\r\n", "\n").split("\n"))


def announcement_banner():
    """Up to three live announcements at the top of every page. A player can hide one for this visit."""
    hidden = st.session_state.setdefault("ann_hidden", set())
    for a in announcements_active():
        if a["row"] in hidden:
            continue
        with st.container(border=True):
            c1, c2 = st.columns([8, 1])
            c1.markdown(f"📣 **{(a['title'] or 'Announcement').replace('*', '')}**")
            if len(a["message"]) > 500:  # a long note shows its start, the rest opens on a click
                c1.markdown(ann_md(a["message"][:300].rsplit("\n", 1)[0] if "\n" in a["message"][:300] else a["message"][:300]) + " …")
                with c1.expander("Read the full announcement"):
                    st.markdown(ann_md(a["message"]))
            else:
                c1.markdown(ann_md(a["message"]))
            if c2.button("Hide", key=f"ann_hide_{a['row']}"):
                hidden.add(a["row"])
                st.rerun()


def page_announce(d=None):
    """Admin page: write an announcement everyone sees at the top of the app, and optionally send it to Discord."""
    st.subheader("Announcements")
    st.caption("Shown at the top of every page until the end date. You can paste straight from Discord: **bold**, bullet points, blank lines and links keep their look. Up to 3900 characters.")
    with st.form("ann_form", clear_on_submit=True):
        title = st.text_input("Title", max_chars=120)
        msg = st.text_area("Message", max_chars=3900, height=260)
        until = st.date_input("Show until", value=dt.date.today() + dt.timedelta(days=7))
        can_dc = bool(dcfg("announce_webhook"))
        also = st.checkbox("Also post it in Discord", value=can_dc, disabled=not can_dc, help="Set announce_webhook under [discord] in Secrets to turn this on.")
        go = st.form_submit_button("Post announcement", type="primary")
    if go:
        if not msg.strip():
            st.error("Write a message first.")
        else:
            try:
                ws = _tab("Announcements", ANN_HEADER, rows=300)
                ws.append_row([dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), str(st.session_state.get("user") or "admin"), title.strip(), msg.strip(),
                               until.isoformat(), "yes" if also else ""], value_input_option="RAW")
                announcements_active.clear()
                note = ""
                if also:
                    ok, m = discord_send("announce", [PD.announcement_embed(title.strip(), msg.strip(), str(st.session_state.get("user") or "admin"))])
                    note = " Sent to Discord." if ok else f" Discord: {m}"
                st.success("Announcement is live." + note)
            except Exception as e:
                st.error(f"Could not save it: {why(e)}")
    live = announcements_active()
    st.markdown("**Live now**" if live else "_Nothing live._")
    for a in live:
        with st.container(border=True):
            st.markdown(f"**{(a['title'] or 'Announcement').replace('*', '')}** · until {a['until'] or 'no end date'}")
            st.markdown(ann_md(a["message"]))
            if st.button("End now", key=f"ann_end_{a['row']}"):
                try:
                    book("PLLSTATS_ID").worksheet("Announcements").update_acell(f"E{a['row']}", (dt.date.today() - dt.timedelta(days=1)).isoformat())
                    announcements_active.clear()
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not end it: {why(e)}")

    if d:
        st.markdown("---")
        st.markdown("**Driver pages**")
        st.caption("Every driver on the stats sheet gets a tab in the PLLDrivers sheet. Tabs for drivers who have not synced yet start from what the stats sheet holds; their first sync replaces it.")
        if st.button("Create missing driver pages"):
            try:
                made = ensure_driver_tabs(d)
                st.success(f"Added {len(made)} page(s): {', '.join(made)}." if made else "Every driver already has a page.")
            except Exception as e:
                st.error(f"Could not create them: {why(e)}")


def page_feedback(role):
    """Every player: report a bug, suggest something, or ask a question. Goes to the Feedback tab and, if set up, a Discord channel."""
    from patch_notes_beta import BETA_VERSION
    st.subheader("Send feedback")
    st.caption("Found a bug, have an idea, or stuck on something? Tell us here. Admins read every message.")
    sent = st.session_state.setdefault("fb_sent", [])
    now = time.time()
    sent[:] = [t for t in sent if now - t < 3600]
    with st.form("fb_form", clear_on_submit=True):
        kind = st.selectbox("What is it?", ["Bug", "Idea", "Question", "Other"])
        msg = st.text_area("Tell us what happened or what you would like", max_chars=1500, height=140,
                           help="For a bug: what you did, what you expected, what you saw, and on which page.")
        go = st.form_submit_button("Send", type="primary")
    if go:
        if len(msg.strip()) < 10:
            st.error("A little more detail please (at least 10 characters).")
        elif len(sent) >= 5:
            st.error("That is 5 messages in the last hour. Please try again later.")
        else:
            who = str(st.session_state.get("user") or role)
            page = str(st.session_state.get("page") or "")
            try:
                ws = _tab("Feedback", FB_HEADER, rows=1000, key=PERSONAL_ID)
                ws.append_row([dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), who, role, kind, msg.strip(), page, BETA_VERSION, "new"], value_input_option="RAW")
                sent.append(now)
                discord_send("feedback", [PD.feedback_embed(kind, msg.strip(), who, role, page, BETA_VERSION)])
                st.success("Thank you, that went to the admins.")
            except Exception as e:
                st.error(f"Could not send it right now: {why(e)}")
    if is_admin():
        with st.expander("Admin: recent feedback"):
            try:
                rows = book(PERSONAL_ID).worksheet("Feedback").get_values("A1:H400")
                st.dataframe(pd.DataFrame(rows[1:][::-1][:50], columns=rows[0][:8]) if len(rows) > 1 else pd.DataFrame(), hide_index=True, width="stretch")
            except Exception:
                st.caption("No feedback yet.")


def page_rate_cards(d):
    """Admin only: type card ratings into a table instead of looking through the sheets. Nothing is written until Save, and then only Rating cells."""
    if not is_admin():
        st.error("This page is for admins only.")
        return
    flash = st.session_state.pop("rate_msg", None)
    if flash:
        (st.success if flash["ok"] else st.info)(flash["head"])
        for line in flash["lines"]:
            st.warning(line)
    rows = RC.table(d["skills"].to_dict("records"), d["sponsors"].to_dict("records"), d.get("scores"))
    if not rows:
        st.info("No cards in the sheet yet.")
        return
    pending = st.session_state.setdefault("rate_pending", {})
    rated = sum(1 for r in rows if r["Rating"])
    m1, m2, m3 = st.columns(3)
    m1.metric("Card rows", len(rows))
    m2.metric("Rated", rated)
    m3.metric("Not rated yet", len(rows) - rated)
    with st.expander("How to type a rating"):
        st.markdown(
            "- **Stars:** `4` or `3.5` (out of 5). **Out of 10:** `7/10`. **Out of 100:** `85` or `85%`. The app reads it the same way the sheet does, and the preview below shows what each one means.\n"
            "- A rating on one rarity rates that rarity alone. A rarity with no rating of its own uses the card's first rating (the **Counts as** column).\n"
            f"- Sell lines: Bronze and Silver are always sold. Gold is sold under {CS.line('Gold')}/100, Platinum under {CS.line('Platinum')} and Diamond under {CS.line('Diamond')}, "
            "so those two are usually kept. Gold, Platinum and Diamond are only judged once you have rated them.\n"
            "- **Auto** is what the card's own numbers say against its peers. Empty a rating to remove it (you confirm that before it is saved).")
    f1, f2 = st.columns(2)
    kind = f1.radio("Type", ["Both", "Skills", "Sponsors"], horizontal=True, key="rate_kind")
    show = f2.radio("Show", ["Not rated yet", "Rated", "All"], horizontal=True, key="rate_show")
    g1, g2 = st.columns(2)
    rars = g1.multiselect("Rarity", L.RARITY_ORDER, default=L.RARITY_ORDER, key="rate_rar")
    q = g2.text_input("Find a card", key="rate_q").strip().lower()
    shown = [r for r in rows if (kind == "Both" or r["Type"] == kind[:-1]) and (r["Rarity"] in rars or r["Rarity"] not in L.RARITY_ORDER) and (not q or q in r["Card"].lower())
             and {"Not rated yet": not r["Rating"], "Rated": bool(r["Rating"]), "All": True}[show]]
    st.caption(f"{len(shown)} of {len(rows)} rows. Type in the last column. Your typing is kept while you change the filters, and nothing is written until you press Save.")
    if shown:
        view = pd.DataFrame([{"Type": r["Type"], "Card": r["Card"], "Rarity": f"{RARITY_ICON.get(r['Rarity'], '')} {r['Rarity']}", "Effects": r["Effects"], "Auto": r["Auto"],
                              "Counts as": r["Counts as"], "Your rating": pending.get(r["key"], r["Rating"])} for r in shown])
        for c in ("Auto", "Counts as"):
            view[c] = pd.to_numeric(view[c], errors="coerce")   # blanks as empty numbers, so a column with no values at all is still a number column
        sig = hashlib.md5(repr((kind, show, sorted(rars), q)).encode()).hexdigest()[:10]
        ed = st.data_editor(view, hide_index=True, width="stretch", key=f"rate_ed_{st.session_state.get('rate_epoch', 0)}_{sig}",
                            disabled=[c for c in view.columns if c != "Your rating"],
                            column_config={"Auto": st.column_config.NumberColumn("Auto", format="%d", help="What the card's own numbers say, out of 100, against the other cards of its rarity."),
                                           "Counts as": st.column_config.NumberColumn("Counts as", format="%d", help="The score that applies to this row today: its own rating, or the card's first rating."),
                                           "Your rating": st.column_config.TextColumn("Your rating", max_chars=12, help="4 or 3.5 stars, 7/10, 85 or 85%. Empty = no rating.")})
        pending = RC.merge_edits(pending, shown, {r["key"]: v for r, v in zip(shown, ed["Your rating"])})
        st.session_state["rate_pending"] = pending
    else:
        st.info("No cards match these filters." + (" Your typed ratings are still kept." if pending else ""))
    pl = RC.plan(rows, pending)
    if not (pl["set"] or pl["clear"] or pl["bad"]):
        st.caption("No changes yet.")
        return
    if pl["bad"]:
        st.error(f"{len(pl['bad'])} rating(s) cannot be read, so they will not be saved. {RC.BAD_HINT}")
        st.dataframe(pd.DataFrame([{"Type": i["Type"], "Card": i["Card"], "Rarity": i["Rarity"], "You typed": i["New"]} for i in pl["bad"]]), hide_index=True, width="stretch")
    todo = list(pl["set"])
    if pl["set"]:
        st.markdown(f"**Ready to save ({len(pl['set'])})**")
        st.dataframe(pd.DataFrame([{"Type": i["Type"], "Card": i["Card"], "Rarity": i["Rarity"], "Was": i["Was"] or "-", "New": i["New"], "Reads as": i["note"]} for i in pl["set"]]),
                     hide_index=True, width="stretch")
    if pl["clear"]:
        st.markdown(f"**Emptied ({len(pl['clear'])})**: these cards would lose their rating")
        st.dataframe(pd.DataFrame([{"Type": i["Type"], "Card": i["Card"], "Rarity": i["Rarity"], "Was": i["Was"]} for i in pl["clear"]]), hide_index=True, width="stretch")
        if st.checkbox(f"Also remove these {len(pl['clear'])} rating(s)", key="rate_allow_clear"):
            todo += pl["clear"]
    b1, b2 = st.columns(2)
    if b1.button(f"Save {len(todo)} rating(s)", type="primary", key="rate_save", disabled=not todo):
        try:
            done, skipped, note = write_ratings(todo)
        except Exception as e:
            save_error(e)
        else:
            keep = {k: v for k, v in pending.items() if k not in {i["key"] for i in done}}
            st.session_state["rate_pending"] = keep
            st.session_state["rate_epoch"] = st.session_state.get("rate_epoch", 0) + 1   # a fresh editor, so nothing typed before the save comes back
            lines = [f"{i['Card']} ({i['Rarity']}) was not changed: {why}." for i, why in skipped] + ([note] if note else [])
            st.session_state["rate_msg"] = {"ok": bool(done), "head": (f"Saved {len(done)} rating(s)." if done else "Nothing was saved."), "lines": lines}
            st.rerun()
    if b2.button("Discard my changes", key="rate_discard"):
        st.session_state["rate_pending"] = {}
        st.session_state["rate_epoch"] = st.session_state.get("rate_epoch", 0) + 1
        st.rerun()


SCANS = [
    ("Game accounts", "Syncs the connected game accounts: driver page, car, stats, stash, loadout, and the Daily, Vej and Ladder results. This is what fills driver profiles."),
    ("Driver results", "Reads each driver's public profile on the game site and fills the Daily, Vej and Ladder cells and the league tier. Matches site handles too."),
    ("Card data", "Fills blank Use Count cells in the Skills and Sponsors tables from the cards players hold."),
    ("Card changes", "Compares the Skills and Sponsors tables with the last saved snapshot and logs what the game changed."),
    ("Releases", "Writes every released build from the Release tab into the Ranked tab of PLLStats."),
    ("Test races", "Imports new test races into each map's tab, ticks off the plan and plans the next round."),
    ("Test data", "Shows what the collected test runs say, and fills the newer columns on older runs."),
]


def page_scans(d):
    """Admin: every scan and sync for the league data in one place. Pick one and its own controls open below."""
    st.caption("Every scan and sync in one place. Pick one; its controls open right below. Each one writes to the sheets the same way as where it lives in the app.")
    pick = st.radio("Scan", [n for n, _ in SCANS], key="scans_pick", horizontal=True, label_visibility="collapsed")
    st.caption(dict(SCANS)[pick])
    if pick == "Game accounts":
        pll_link_panel(d, scans_only=True)
    elif pick == "Driver results":
        tab_scan(d, sorted(d["drivers"]["Driver"].dropna().astype(str).unique()), "all")
    elif pick == "Card data":
        catalog_fill_panel()
    elif pick == "Card changes":
        catalog_changes_panel()
    elif pick == "Releases":
        release_panel()
    elif pick == "Test races":
        testloop_panel()
    elif pick == "Test data":
        insights_panel()


def page_body(page, sub, d, pairs, role, admin, mine_drivers):
    """What each menu page shows (experimental menu layout). `sub` is the section picked in the drop-down."""
    if page == "Home":
        ribbon(d, role, admin, mine_drivers)
        if sub == "Teams":
            tab_teams(d, admin, role)
        else:
            tab_standings(d, pairs, admin, role)
    elif page == "Build":
        tab_profile(d, mine_drivers, pairs, section=sub)
    elif page == "Profile":
        if sub == "Account":
            account_panel(d)
        else:
            tab_profile(d, mine_drivers, pairs, section=sub)
    elif page == "Patch notes":
        patch_notes_page()
    elif page == "Feedback":
        page_feedback(role)
    elif page == "Announce" and admin:
        page_announce(d)
    elif page == "Knowledge":
        tab_knowledge(d, role, mine_drivers, section=sub)
    elif page == "Ranked":
        tab_ranked(d, section=sub)
    elif page == "Synergy" and admin:
        tab_synergy(d, admin, role)
    elif page == "Telemetry" and admin:
        tab_telemetry(d)
    elif page == "Accounts" and admin:
        tab_accounts_admin(d)
    elif page == "Scans" and admin:
        page_scans(d)
    elif page == "Rate cards" and admin:
        page_rate_cards(d)
    elif page == "Trends":
        tab_trends(d, section=sub)
    elif page == "Assistant" and ai_on():
        if admin:
            tab_assistant(d, mine_drivers, "admin (all teams)", pairs.to_csv(index=False) if not pairs.empty else "")
        else:
            tab_assistant(d, mine_drivers, f"a driver on team {role}", pairs[pairs["Team"] == role].to_csv(index=False) if not pairs.empty else "")


@st.cache_data(ttl=300, show_spinner="Reading trends...")
def trend_data():
    track = book("PLLTRACK_ID")
    v, l = _vals(track, ["Vej!A1:Z60", "Ladder!A1:Z60"], "UNFORMATTED_VALUE")
    return TR.parse_series(v, 3), TR.parse_series(l, 5)


def _trend_block(series, what, key):
    if not series:
        empty_state("chart", f"No {what} results yet.")
        return
    days = TR.by_day(series)
    sm = TR.summary(series)
    st.caption("Lower is better. DNF and AFG are left out of the numbers and listed under Misses.")
    c1, c2, c3 = st.columns(3)
    full = days[days["Entries"] >= max(3, int(days["Entries"].max() * 0.6))]
    last = full.iloc[-1] if not full.empty else days.iloc[-1]
    c1.metric(f"Latest full day ({last['Day']}) median", f"{last['Median']:.0f}")
    c2.metric("Days of data", len(days))
    c3.metric("Drivers", len(sm))
    st.markdown("**League by day**")
    thin = days["Entries"] < days["Entries"].max() * 0.6
    show_chart(CH.line_chart([{"name": f"Median {what} placement", "values": days["Median"].tolist(), "slot": 0}], days["Day"].tolist(),
                             title=f"{what} placement by day", subtitle="Lower is better, so 1 is at the top." + (" The band runs from each day's best to its worst result." if what == "Vej" else ""),
                             x_title="Day", y_title="Placement (1 = best)", invert_y=True, y_int=True, y_min=1, y_fmt={"dec": 0},
                             band={"name": "Best to worst", "lo": days["Best"].tolist(), "hi": days["Worst"].tolist()} if what == "Vej" else None,
                             hollow=[i for i, t in enumerate(thin.tolist()) if t], extra=[f"{int(n)} entries" for n in days["Entries"]],
                             note="Hollow points are days with few entries (still filling in), so they are not comparable with full days." if thin.any() else ""))
    st.markdown("**Team medians**")
    tm = sm.groupby("Team")["Median"].median().sort_values().round(1).rename("Median of driver medians").reset_index()
    st.dataframe(tm, hide_index=True, width="stretch")
    st.markdown("**Drivers**")
    st.dataframe(sm.sort_values("Median"), hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(c, format="%.0f") for c in ["Median", "Best", "Worst", "First", "Latest", "Change"]})
    st.markdown("**Outliers**")
    ratio = st.select_slider("How odd counts as an outlier (times the driver's usual)", options=[2, 2.5, 3, 4, 5, 8], value=3, key=f"tr_ratio_{key}")
    out = TR.outliers(series, ratio)
    if out.empty:
        st.caption("Nothing that far from a driver's usual.")
    else:
        st.dataframe(out, hide_index=True, width="stretch", column_config={"Usual": st.column_config.NumberColumn("Usual", format="%.0f"), "Times": st.column_config.NumberColumn("Times", format="%.1fx")})
        st.caption("Usual = the median of that driver's other results. Needs 3+ results per driver; with only 3, treat it as a hint.")
    st.markdown("**Compare drivers**")
    names = [s["driver"] for s in series]
    pick = st.multiselect("Drivers", names, default=[n for n in ["H0n0r", "Precise", "Riley"] if n in names][:3], key=f"tr_pick_{key}", max_selections=CH.MAX_SERIES,
                          help="Up to eight drivers. Each keeps its colour while you add or remove others.")
    if pick:
        ser = {s["driver"]: {lab: v for lab, v, _ in s["days"]} for s in series if s["driver"] in pick}
        slots = _slots(f"tr_slots_{key}", pick)
        frame = pd.DataFrame(ser).reindex([x for x in days["Day"]])
        show_chart(CH.line_chart([{"name": n, "values": frame[n].tolist(), "slot": slots[n]} for n in pick if n in frame.columns], days["Day"].tolist(),
                                 title=f"{what}: driver by driver", subtitle="Lower is better. The dashed line is the league median for the day; a gap means the driver did not play.",
                                 x_title="Day", y_title="Placement (1 = best)", invert_y=True, y_int=True, y_min=1, y_fmt={"dec": 0},
                                 ref={"name": "League median", "values": days["Median"].tolist()}, extra=[f"{int(n)} entries in the league" for n in days["Entries"]]))


def _trend_builds(d, vej, lad):
    df, cors = TR.build_vs_results(d["car"], d["ovr"], vej, lad)
    if df.empty:
        empty_state("garage", "No builds filled in yet.")
        return
    st.caption(f"{len(df)} drivers have a build in the sheet. Totals add Engine to ECU, like the sheet. Negative = more stats, better finishes.")
    st.dataframe(cors, hide_index=True, width="stretch", column_config={c2: st.column_config.NumberColumn(c2, format="%.2f") for c2 in ["Total stats", "Engine only"]})
    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={"Daily": st.column_config.NumberColumn("Daily", format="%.0f"), "Vej": st.column_config.NumberColumn("Vej", format="%.0f"),
                                "Ladder": st.column_config.NumberColumn("Ladder", format="%.0f"), "Composite": st.column_config.NumberColumn("Composite", format="%.2f"),
                                "Vs build": st.column_config.NumberColumn("Vs build", format="%+d", help="Build rank minus result rank. Positive = doing better than the build suggests.")})
    st.caption("A small group and mostly one team, so this shows a lean, not a rule. Driver level moves together with build.")


def tab_trends(d, section=None):
    try:
        vej, lad = trend_data()
    except Exception as e:
        st.error("Could not read the Vej and Ladder tabs right now." + (f" ({e.__class__.__name__})" if is_admin() else ""))
        return
    shows = {"Vej": lambda: _trend_block(vej, "Vej", "vej"), "Ladder": lambda: _trend_block(lad, "Ladder", "lad")}
    if is_admin():  # every team's car builds next to their results: admins only
        shows["Builds vs results"] = lambda: _trend_builds(d, vej, lad)
    if section:  # menu layout: one section at a time
        shows.get(section, shows["Vej"])()
        return
    for tab, fn in zip(st.tabs(list(shows)), shows.values()):
        with tab:
            fn()


def empty_state(kind, text):
    role = st.session_state.get("role") or "admin"
    acc = THEMES.get(tk(role), THEMES["admin"])["accent"]
    if not beta_on():
        st.info(text)
        return
    st.markdown(f'<div style="text-align:center;padding:18px 0;opacity:.9">{ART.empty_svg(kind, acc)}<div style="margin-top:6px">{html_mod.escape(text)}</div></div>', unsafe_allow_html=True)


def release_panel():
    """Where the Ranked pages get their builds from, and for an admin the button that writes the releases into the Ranked tab."""
    rel = release_data()
    if st.session_state.get("rk_sync_msg"):
        st.success(st.session_state.pop("rk_sync_msg"))
    if rel:
        st.caption(f"Builds follow the Release tab ({len(rel['rows'])} maps, updated {rel['updated'] or 'time not shown'} UTC). The notes and Priority are the sheet's own.")
        wx = REL.weather_rows(rel.get("weather"))
        if wx:
            with st.expander(f"Builds for rain and changing weather ({len(wx)})"):
                st.caption("The best setup found for races that start dry and turn wet, and for fully wet races, so the build can follow the forecast. The Ranked table above is the dry build.")
                st.dataframe(pd.DataFrame(wx), hide_index=True, width="stretch")
        if is_admin():
            fc = REL.feed_counts(rel["rows"])
            bits = [f"{n} {k}" for k, n in fc.items() if k != "maps" and n]
            st.caption(f"Feed to the PLLStats Ranked tab: {', '.join(bits) or 'nothing to publish'} (of {fc['maps']} released maps)." + (" Set the script property STATS_ID in the Apps Script project to start the feed." if fc["not linked"] else ""))
    elif is_admin():
        st.caption("The Release tab could not be read, so these are the Ranked tab's own rows.")
    if is_admin() and rel and st.button("Sync releases to the Ranked tab", key="rk_sync_rel", help="Writes every released build into the Ranked tab of PLLStats (one read, one write). New maps get a row; a row you named differently only gets its numbers; notes and Priority are never touched."):
        try:
            st.session_state["rk_sync_msg"] = ranked_sync_releases()   # kept for the next run: the page reloads at once, which would wipe a message drawn now
            st.rerun()
        except Exception as e:
            save_error(e)


def _ranked_maps(d):
    rk_all = ranked_view(d)
    release_panel()
    c1, c2 = st.columns([2, 3])
    q = c1.text_input("Search maps", placeholder="Type a map name", key="rk_search")
    pr = c2.radio("Priority", ["All"] + list(RK.PRIO_COLORS), horizontal=True, key="rk_prio")
    st.markdown(RK.legend_html(), unsafe_allow_html=True)
    rk = RK.filter_maps(rk_all, q, pr)
    html = RK.map_cards_html(rk)
    if html:
        st.markdown(html, unsafe_allow_html=True)
    else:
        empty_state("search" if len(rk_all) else "garage", "No maps match." if len(rk_all) else "No ranked maps logged yet.")


@st.cache_data(ttl=120, show_spinner=False)
def release_data():
    """The Release tab of the test workbook and its Weather release tab (one cheap read of both, shared by every session, at most every 2 minutes). None when the Release tab cannot be read, so the Ranked pages
    fall back to the sheet's own rows. The weather builds are optional: 'weather' is [] when that tab is missing or empty."""
    try:
        sh = book_by_id(testloop_id())
        try:
            got_v, wx_v = _with_retry(lambda: _vals(sh, [REL.REL_RANGE, REL.WX_RANGE]))[:2]
        except Exception:   # a workbook without the Weather release tab: one tab is still read
            got_v, wx_v = _with_retry(lambda: _vals(sh, [REL.REL_RANGE]))[0], []
        got = REL.parse(got_v)
        got["weather"] = REL.parse(wx_v)["rows"] if wx_v else []
        return got if got["rows"] else None
    except Exception:
        return None


def ranked_view(d):
    """The Ranked table with the releases applied on top (display only), so the pages follow the Release tab. Falls back to the sheet's rows when the Release tab is not readable."""
    rel = release_data()
    rk = d["ranked"]
    if not rel:
        return rk.assign(**{"Release": "", "Race plan": ""}) if len(rk.columns) else rk
    return REL.overlay(rk, rel["rows"], int(st.session_state.get("ins_pub_laps", 6)))


def ranked_sync_releases(only=None):
    """Admin: write the releases into the Ranked tab of PLLStats in one read and one write. New maps get a row, a row the person named differently only gets its numbers,
    notes and Priority are never touched. Returns a short message."""
    if not is_admin():
        raise PermissionError("Only admins can change the Ranked tab.")
    from gspread.utils import rowcol_to_a1
    release_data.clear()   # a sync reads the Release tab fresh
    rel = release_data()
    if not rel:
        return "The Release tab could not be read, nothing was changed."
    ws = book("PLLSTATS_ID").worksheet("Ranked")
    vals = _with_retry(lambda: ws.get_values("A1:V200"))
    hdr = [str(h).strip() for h in vals[0]]
    steps = REL.plan_sync(vals, rel["rows"], int(st.session_state.get("ins_pub_laps", 6)), only=only)
    if not steps:
        return "The Ranked tab already matches the releases."
    top = max([s.get("new_row", 0) for s in steps] + [len(vals)])
    if top > ws.row_count:
        ws.add_rows(top - ws.row_count + 10)
    ups = []
    for s in steps:
        r = s["row"] or s["new_row"]
        ups += [{"range": rowcol_to_a1(r, hdr.index(c) + 1), "values": [[v]]} for c, v in s["fields"].items() if c in hdr]
    _with_retry(lambda: ws.batch_update(ups, value_input_option="USER_ENTERED"))
    load.clear()
    n_new = sum(1 for s in steps if s["kind"] in ("new", "placeholder"))
    return f"Ranked tab updated for {len(steps)} map(s): {n_new} added, {len(steps) - n_new} changed."


def ranked_write_map(map_name, fields):
    """Admin: set cells on one map's row of the Ranked tab, adding the map when it is new. fields = {column header: text}."""
    if not is_admin():
        raise PermissionError("Only admins can change the Ranked tab.")
    from gspread.utils import rowcol_to_a1
    ws = book("PLLSTATS_ID").worksheet("Ranked")
    vals = _with_retry(lambda: ws.get_values("A1:V200"))
    hdr = vals[0]
    name = map_name.strip()
    if not name:
        raise ValueError("The map needs a name.")
    r = next((i + 1 for i, row in enumerate(vals) if i > 0 and row and row[0].strip().lower() == name.lower()), None)
    if r is None:
        r = max(len(vals), 1) + 1
        fields = {"Map": name, **fields}
        if r > ws.row_count:
            ws.add_rows(r - ws.row_count + 10)
    ups = [{"range": rowcol_to_a1(r, hdr.index(c) + 1), "values": [["" if v is None else str(v).strip()]]} for c, v in fields.items() if c in hdr]
    if ups:
        _with_retry(lambda: ws.batch_update(ups, value_input_option="USER_ENTERED"))
    load.clear()
    return r


def ranked_publish_best(map_name, values, laps=6):
    """Admin: put the best build the tests found for this map on its Ranked row, so it is the only build listed for the map. `values` = the map tab's values (header first).
    Returns a short message. Nothing is written until a setup has enough runs counted in its score."""
    runs = TL.runs_from_sheet(values)
    key, ent = TL.best_build(runs)
    if not key:
        return f"No setup has {TL.PUBLISH_MIN_RUNS} counted runs yet, nothing published."
    ws = book("PLLSTATS_ID").worksheet("Ranked")
    vals = _with_retry(lambda: ws.get_values("A1:V200"))
    hdr = vals[0]
    row = next((dict(zip(hdr, r)) for i, r in enumerate(vals) if i > 0 and r and r[0].strip().lower() == map_name.strip().lower()), {})
    fields = TL.publish_fields(key, ent, hdr, row, laps, len(runs))
    ranked_write_map(map_name, fields)
    return f"Published the best build ({ent['n']} runs) to the Ranked row for {map_name}."


def _strategy_editor(d):
    """Admin: edit one map's tire plans, pits, priority and notes straight into the Ranked tab."""
    rk = d["ranked"]
    maps = [str(m).strip() for m in rk["Map"].tolist() if str(m).strip()] if not rk.empty else []
    with st.expander("✏️ Edit strategy (admin)"):
        st.caption("Writes straight to the Ranked tab. Pick a map, change what you want, press Save. Leave a tire box empty for not tested yet.")
        pick = st.selectbox("Map", ["New map"] + maps, key="rk_ed_map")
        row = rk[rk["Map"].astype(str).str.strip() == pick].iloc[0].to_dict() if pick != "New map" else {}
        k = f"rk_ed_{pick}"
        name = pick if pick != "New map" else st.text_input("New map name", key=f"{k}_name")
        prios = [""] + list(RK.PRIO_COLORS)
        cur_p = str(row.get("Priority", "")).strip()
        pr = st.selectbox("Priority", prios, index=prios.index(cur_p) if cur_p in prios else 0, key=f"{k}_prio")
        pits = st.text_input("Pits", value=str(row.get("Pits", "") or ""), key=f"{k}_pits", help="For example 6/4/1/1")
        plain, fuel = RK.tire_cols(rk)
        vals = {}
        for label, cols in (("Tires", plain), ("Tires with fuel", fuel)):
            if cols:
                st.markdown(f"**{label}**")
                cc = st.columns(len(cols))
                for c_, (n, col) in zip(cc, cols):
                    vals[col] = c_.text_input(f"{n} laps", value=str(row.get(col, "") or ""), key=f"{k}_{col}", help="For example H(Balanced) or S/S(Push)")
        ncol = next((c for c in rk.columns if str(c).lower().startswith("notes")), None)
        notes = st.text_area("Notes", value=str(row.get(ncol, "") or "") if ncol else "", key=f"{k}_notes", disabled=ncol is None) if ncol else ""
        if st.button("Save to the Ranked tab", key=f"{k}_save", type="primary"):
            try:
                f = {"Priority": pr, "Pits": pits, **vals}
                if ncol:
                    f[ncol] = notes
                r = ranked_write_map(name, f)
                st.success(f"{name} saved (row {r}).")
                st.rerun()
            except Exception as e:
                save_error(e)


def _ranked_strategy(d):
    rk = ranked_view(d)
    release_panel()
    st.caption("Tire and fuel plans tested per map, for each run length. A plan reads as the team logged it.")
    with st.expander("By run length", expanded=True):
        st.caption("What has been tested for each run length, with the maps. The word in brackets after a plan is the approach logged with it.")
        st.dataframe(RK.tire_summary(rk), hide_index=True, width="stretch")
    if is_admin():
        _strategy_editor(d)
    q = st.text_input("Search maps", placeholder="Type a map name", key="rk_search_s")
    html = RK.strategy_html(RK.filter_maps(rk, q))
    if html:
        st.markdown(html, unsafe_allow_html=True)
    else:
        empty_state("search" if len(rk) else "garage", "No maps match." if len(rk) else "No ranked maps logged yet.")


def tab_ranked(d, section=None):
    if section == "Maps":
        _ranked_maps(d)
    elif section == "Strategy":
        _ranked_strategy(d)
    else:  # the old tab layout
        q = st.text_input("Search maps", placeholder="Type a map name", key="rk_search_all")
        rk = ranked_view(d)
        if q.strip():
            rk = rk[rk["Map"].astype(str).str.contains(q.strip(), case=False, regex=False)]
        st.dataframe(rk, hide_index=True, width="stretch")
        if rk.empty:
            st.caption("No maps match.")


def composite_chart(ovr, n=15):
    """The best composites as bars: coloured by team (named next to each driver too), your drivers starred, every component in the tooltip."""
    def f(v, dec):
        v = pd.to_numeric(v, errors="coerce")
        return "-" if pd.isna(v) else f"{v:.{dec}f}"
    top = ovr.dropna(subset=["Composite"]).nsmallest(n, "Composite")
    rows, teams = [], []
    for _, r in top.iterrows():
        name = str(r["Driver"]).replace(" ⭐", "")
        team = str(r.get("Team", "") or "").strip() or "Independent"
        if team not in teams:
            teams.append(team)
        tip = [("League rank", f(r.get("Rank"), 0)), ("Tier", f(r.get("Tier"), 0)), ("Daily average", f(r.get("Daily AVG"), 1)), ("Ballast", f(r.get("Ballast"), 2)),
               ("Daily skill", f(r.get("Daily Skill"), 1)), ("Ladder skill", f(r.get("Ladder Skill"), 2)), ("Vej", f(r.get("Vej"), 1))]
        if str(r.get("Partner", "") or "").strip():
            tip.append(("Partner", str(r["Partner"])))
        rows.append({"label": name, "sub": team, "value": r["Composite"], "color": CH.team_color(team), "tip": tip, "mark": "⭐" if str(r["Driver"]).endswith("⭐") else ""})
    return CH.bar_chart(rows, title=f"Best {len(rows)} composites", subtitle="Lower is better: the shortest bar is the best composite. Hover a bar for its parts.", x_title="Composite",
                        legend=[(t, CH.team_color(t)) for t in teams], value_fmt={"dec": 2})


def tab_standings(d, pairs, admin, role):
    ovr = d["ovr"].copy()
    pm = partner_map(pairs) if not pairs.empty else {}
    ovr["Partner"] = ovr["Driver"].map(lambda n: pm.get(n, ("", "", ""))[0])
    ovr["Pair rank"] = ovr["Driver"].map(lambda n: pm.get(n, ("", "", ""))[1])
    medal = {1: "🥇", 2: "🥈", 3: "🥉"}
    own = set(st.session_state.get("own", {}))
    mark = (lambda df: df.assign(Driver=df["Driver"].map(lambda n: f"{n} ⭐" if n in own else n))) if own else (lambda df: df)
    star = " ⭐ marks your drivers." if own else ""
    if admin:
        ovr["#"] = ovr["Rank"].map(lambda r: medal.get(int(r), str(int(r))) if pd.notna(r) else "")
        podium(ovr)
        ovr = mark(ovr)
        st.caption("Lower is better. Pair rank orders the CURRENT pairs by their average composite (a pair waiting on a first result is listed last)." + star)
        show_table(by_rank(ovr)[["#"] + [c for c in ovr.columns if c not in ("#", "Rank")]])   # the medal chip column replaces the plain Rank
        show_chart(composite_chart(ovr))
        cols = ["Pair rank", "Team", "Driver A", "Driver B", "Avg composite", "Spread", "Tier gap", "Ladder overlap", "Known synergy"]
    else:
        # A team sees its own leaderboard first: ranked within the team, with the league rank alongside.
        mine = by_rank(ovr[ovr["Team"] == role]).copy()
        mine["League rank"] = pd.to_numeric(mine["Rank"], errors="coerce").astype("Int64")
        mine["Rank"] = pd.to_numeric(mine["Composite"], errors="coerce").rank(method="min")
        mine["#"] = mine["Rank"].map(lambda r: medal.get(int(r), str(int(r))) if pd.notna(r) else "")
        st.subheader(f"{role} leaderboard")
        podium(mine)
        mine = mark(mine)
        st.caption(f"Drivers ranked within {role} by composite. Lower is better. League rank is the place across every team." + star)
        show_table(mine.sort_values("Rank", na_position="last", kind="stable")[["#", "Driver", "Composite", "Daily AVG", "League rank", "Partner"]])
        with st.expander("League leaderboard (all teams)"):
            ovr["#"] = ovr["Rank"].map(lambda r: medal.get(int(r), str(int(r))) if pd.notna(r) else "")
            show_table(by_rank(mark(ovr))[["#", "Driver", "Team", "Composite", "Partner", "Pair rank"]])
        cols = ["Pair rank", "Team", "Driver A", "Driver B", "Avg composite", "Known synergy"]
    st.markdown("**Team ranking**")
    tr = team_ranking(d["teams"])
    if tr is None or tr.empty:
        st.caption("No team data yet.")
    else:
        show_table(tr[[c for c in ["#", "Team", "Median composite", "Best driver (Daily)", "Best Daily average", "Median Daily average", "Drivers in composite top 10", "Drivers with a Daily average"] if c in tr]])
        st.caption("Teams are ordered by their median composite, best first. Lower is better.")
    st.markdown("**Pair ranking**")
    if pairs.empty:
        st.caption("No pairs yet.")
    elif admin:
        show_table(pairs[cols])
    else:
        mp = pairs[pairs["Team"] == role].copy()
        if mp.empty:
            st.caption("No pairs for your team yet.")
        else:
            mp = mp.rename(columns={"Pair rank": "League pair rank"})
            mp.insert(0, "Pair rank", pd.to_numeric(mp["Avg composite"], errors="coerce").rank(method="min").astype("Int64"))
            st.caption(f"{role}'s current pairs, ranked within the team. League pair rank is the place across every team.")
            show_table(mp[["Pair rank", "Driver A", "Driver B", "Avg composite", "League pair rank", "Known synergy"]])
        with st.expander("League pair ranking (all teams)"):
            show_table(pairs[cols])


def tab_knowledge(d, role, mine_drivers, section=None):
    if section:  # menu layout: one section at a time
        {"Cards": lambda: tab_cards(d), "Combos": lambda: tab_combos(d, role, mine_drivers), "Prices": lambda: tab_prices(d)}.get(section, lambda: tab_cards(d))()
        return
    t1, t2, t3 = st.tabs(["Cards", "Combos", "Prices"])
    with t1:
        tab_cards(d)
    with t2:
        tab_combos(d, role, mine_drivers)
    with t3:
        tab_prices(d)


def tab_combos(d, role, mine_drivers):
    import combo_visual
    import inspect
    if "team" not in inspect.signature(combo_visual.build_html).parameters:  # a running app can keep an older cached copy of a module after an update
        import pll_car
        importlib.reload(pll_car)
        combo_visual = importlib.reload(combo_visual)

    st.caption("Each card is a combo and lists the parts it needs. Pick a combo or a part to light it up on the car, and use − and + to try other levels." + (" Pins on the car show every part's level." if beta_on() else ""))
    opts = ["All parts at 5"] + list(mine_drivers)
    pick = st.selectbox("Start from", opts, key="cv_driver")
    car = car_parts(d)
    levels = (car_levels(d, pick) if pick != opts[0] else None) or {p: 5 for p in car}
    assign = d.get("assign") or {}
    combos, used = [], []
    for c in d["costs"]["combos"]:
        req = L.resolve_parts(c["requires"], car)
        if req:
            combos.append({"n": c["name"], "b": str(c["boosts"]), "p": req, "cats": L.combo_categories(c["name"], req, assign) or "E"})
            used += [p for p in req if p not in used]
    order = {"E": 0, "H": 1, "A": 2, "R": 3, "P": 4}
    used.sort(key=lambda p: (order.get(L.PART_CAT.get(p, "P"), 4), car.index(p)))
    parts = [{"n": p, "c": L.PART_CAT.get(p, "P"), "top": 20 if L.part_group(p) == "Main" else 10} for p in used]
    if not combos:
        st.info("No car combos found in the sheet yet.")
    else:
        t = THEMES.get(tk(role), THEMES["admin"])
        car_all = [{"n": p, "c": L.PART_CAT.get(p, "P"), "top": 20 if L.part_group(p) == "Main" else 10} for p in car] if beta_on() else None
        EMB.embed_html(combo_visual.build_html(parts, combos, levels, t, car=car_all, team=tk(role) if tk(role) in THEMES else "admin"), (370 if car_all else 90) + 175 * ((len(combos) + 1) // 2) + 90 + 34 * max(len(parts), len(combos)), scrolling=True)
        st.caption("Pin ring = the area a part improves. Combo bonus = lowest part level x 10% (unlocks at 5, full at 10). "
                   "Which category a combo improves comes from the Settings tab.")
    comp = {r["Driver"]: float(r["Composite"]) for _, r in d["ovr"].iterrows() if pd.notna(r["Composite"])}
    all_levels = {}
    for drv in d["drivers"]["Driver"]:
        lv = car_levels(d, drv)
        if lv and any(v for v in lv.values()):
            all_levels[drv] = lv
    rows = L.combo_table(d["costs"], d["costs"]["combos"], all_levels, assign)
    if rows:
        cheap = min(rows, key=lambda r: r["Cost to unlock (all to 5)"])
        counted = [r for r in rows if r["Drivers counted"]]
        m1, m2, m3 = st.columns(3)
        m1.metric("Cheapest to unlock", cheap["Combo"], f"{cheap['Cost to unlock (all to 5)']:,.0f} coins", delta_color="off")
        if counted:
            top = max(counted, key=lambda r: (r["Drivers active"], r["Avg strength %"] or 0))
            low = min(counted, key=lambda r: (r["Drivers active"], r["Avg strength %"] or 0))
            m2.metric("Most run combo", top["Combo"], f"{top['Drivers active']} of {top['Drivers counted']} drivers", delta_color="off")
            m3.metric("Least run combo", low["Combo"], f"{low['Drivers active']} of {low['Drivers counted']} drivers", delta_color="off")
        st.markdown("**Combo scoreboard**")
        st.dataframe(pd.DataFrame(rows).drop(columns=["Drivers counted"]), hide_index=True, width="stretch", column_config={
            "Cost to unlock (all to 5)": st.column_config.NumberColumn(format="%d"), "Cost to max (all to 10)": st.column_config.NumberColumn(format="%d"),
            "Avg strength %": st.column_config.ProgressColumn("Avg strength", min_value=0, max_value=100, format="%d%%")})
        st.caption("Costs are from level 0 using the sheet's prices. Strength is across every driver with car data. Usual bottleneck is the part that most often holds the combo back.")
    lev = L.part_leverage(d["costs"], d["costs"]["combos"], car_parts(d))
    if lev:
        st.markdown("**Best-value parts**: parts that feed more than one combo give more for the coins")
        st.dataframe(pd.DataFrame(lev), hide_index=True, width="stretch", column_config={
            "Cost to 10": st.column_config.NumberColumn(format="%d"), "Cost per combo": st.column_config.NumberColumn(format="%d")})
    grid = []
    for drv in mine_drivers:
        lv = all_levels.get(drv)
        if lv:
            st_ = {c["name"]: c["strength"] for c in L.combo_status(lv, d["costs"]["combos"])}
            grid.append({"Driver": drv, **st_})
    if grid:
        st.markdown("**Your drivers, combo by combo**")
        gdf = pd.DataFrame(grid)
        st.dataframe(gdf, hide_index=True, width="stretch", column_config={
            c: st.column_config.ProgressColumn(c, min_value=0, max_value=100, format="%d%%") for c in gdf.columns if c != "Driver"})
    n, rho = L.combo_vs_composite(all_levels, comp, d["costs"]["combos"])
    if rho is None or n < 5:
        st.caption(f"Link to results: needs 5 drivers with both a car and a composite (have {n}).")
    else:
        claim = ("there is no clear link between active combos and results" if abs(rho) < 0.3
                 else f"cars with more active combos {'tend to place better' if rho < 0 else 'tend to place worse'}")
        st.caption(f"Link to results: across {n} drivers, {claim} (rank correlation {rho:+.2f}). Small sample, and a link is not proof of cause.")


def r0(v):
    return None if v is None else int(round(v))


def cards_ranking(d, kind):
    """Every card of a kind ranked one by one: score (yours blended with what the card's numbers say), rank, and the sell/keep advice."""
    k = "Skill" if kind == "Skills" else "Sponsor"
    recs = [v for kk, v in d.get("scores", {}).items() if kk[0] == k]
    if not recs:
        st.info("No cards in the sheet yet.")
        return
    f1, f2, f3 = st.columns(3)
    rars = f1.multiselect("Rarity", L.RARITY_ORDER, default=L.RARITY_ORDER, key=f"rank_rar_{k}")
    show = f2.radio("Cards", ["All", "Rated by you", "Not rated yet", "No data"], key=f"rank_show_{k}", horizontal=True,
                    help="Rated by you: the Rating cell is filled. Not rated yet: no rating, so only the auto score counts. No data: no rating and no card numbers yet.")
    sort = f3.selectbox("Sort", ["Rank", "Score", "Your rating", "Auto score", "Name"], key=f"rank_sort_{k}")
    rows = [v for v in recs if v["Rarity"] in rars]
    rows = [v for v in rows if {"All": True, "Rated by you": v["Manual"] is not None, "Not rated yet": v["Manual"] is None and v["Auto"] is not None,
                                "No data": v["Score"] is None}[show]]
    none_last = lambda x: (x is None, -(x or 0))
    rows.sort(key={"Rank": lambda v: (v["Rank"] is None, v["Rank"] or 0, v["Name"]), "Score": lambda v: none_last(v["Score"]), "Your rating": lambda v: none_last(v["Manual"]),
                   "Auto score": lambda v: none_last(v["Auto"]), "Name": lambda v: (v["Name"].lower(), L.rarity_index(v["Rarity"]))}[sort])
    breakdown = st.checkbox("Show the breakdown (Power, Safety, Uses)", key=f"rank_bd_{k}")
    out = []
    for v in rows:
        row = {"Rank": v["Rank"], "Card": v["Name"], "Rarity": f"{RARITY_ICON.get(v['Rarity'], '')} {v['Rarity']}", "Score": r0(v["Score"]), "Yours": r0(v["Manual"]), "Auto": r0(v["Auto"]),
               "Advice": CS.advice(CS.decision_score(v), v["Rarity"]), "Source": v["Source"] or "No data"}
        if breakdown:
            row.update({"Power": r0(v["Power"]), "Safety": r0(v["Safety"]), "Uses": r0(v["Uses"]), "In tier": v["Tier rank"]})
        out.append(row)
    st.caption(f"{len(out)} of {len(recs)} cards. Rank 1 is the strongest {k.lower()}; ties share a rank.")
    cfg = {"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d"),
           "Yours": st.column_config.NumberColumn("Yours", help="Your Rating cell as a score out of 100 (5 stars = 100)."),
           "Auto": st.column_config.NumberColumn("Auto", help="Worked out from the card's own numbers against the other cards of its rarity.")}
    st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch", column_config=cfg)
    with st.expander("How cards are scored"):
        st.markdown(
            "- **Yours:** the Rating cell in the sheet. Stars still work (4, 4/5, ★★★★) and it can be finer: 3.5, 7/10, 85/100 or 85%. A rating on one rarity's row rates that rarity alone; "
            "a rating on any row covers the rarities that have none of their own.\n"
            "- **Auto:** the card's numbers against the other cards of its rarity. **Power** is what it adds, **Safety** is how little its drawbacks take back, **Uses** is how many uses a stack gives "
            "(sponsors score on payout and uses). A card with no numbers in the sheet yet has no auto score.\n"
            f"- **Score:** yours and auto blended (yours counts for {round(CS.MANUAL_WEIGHT * 100)}%), or whichever exists. **Rank** follows the score plus a little credit for the tier, so a Diamond of average quality sits above an average Gold.\n"
            f"- **Advice:** Bronze and Silver are always sold. Gold is sold under {CS.line('Gold')}, Platinum under {CS.line('Platinum')} and Diamond under {CS.line('Diamond')}, so those two are usually kept. "
            "Gold, Platinum and Diamond are only judged once the card has your rating; an auto score alone ranks a card but never sells it. Cards in your loadout are always kept.")


def tab_cards(d):
    st.subheader("Cards")
    kind = st.radio("Show", ["Skills", "Sponsors"], horizontal=True)
    if st.radio("View", ["One card", "Ranking"], horizontal=True, key="cards_view") == "Ranking":
        cards_ranking(d, kind)
        return
    df = d["skills"] if kind == "Skills" else d["sponsors"]
    df = df[df["Name"].astype(str).str.strip() != ""]
    want = "Any effect"
    if kind == "Skills":
        eff = [c for c in df.columns if c not in ("Name", "Rarity", "Type", "Use Count", "Rating") and (df[c].astype(str).str.strip() != "").any()]
        want = st.selectbox("Only cards with this effect", ["Any effect"] + eff)
        if want != "Any effect":
            df = df[df[want].astype(str).str.strip() != ""]
    names = sorted(df["Name"].unique())
    if not names:
        st.info("No cards match.")
        return
    pick = st.selectbox("Card", names, key=f"cards_pick_{kind}_{want}")  # the first card is selected for you
    sub = df[df["Name"] == pick].copy()
    sub["_o"] = sub["Rarity"].map(L.rarity_index)
    sub = sub.sort_values("_o").drop(columns="_o")
    keep = [c for c in sub.columns if c in ("Name", "Rarity") or (c not in ("Type", "Rating") and (sub[c].astype(str).str.strip() != "").any())]
    shown = sub[keep].drop(columns="Name").rename(columns={"Use Count": "Uses per stack"})
    if "Sell" not in " ".join(shown.columns) and d.get("sells"):
        shown.insert(1, "Sell value", shown["Rarity"].map(d["sells"]))
    ck = "Skill" if kind == "Skills" else "Sponsor"
    shown.insert(1, "Score", shown["Rarity"].map(lambda r: r0(card_score(d, ck, pick, r))))
    shown.insert(2, "Rank", shown["Rarity"].map(lambda r: card_info(d, ck, pick, r).get("Rank")))
    shown["Advice"] = shown["Rarity"].map(lambda r: CS.advice(card_decision(d, ck, pick, r), r))
    shown["Rarity"] = shown["Rarity"].map(lambda r: f"{RARITY_ICON.get(r, '')} {r}")
    st.markdown(f"**{pick}** {stars_for(d, 'Skill' if kind == 'Skills' else 'Sponsor', pick)}: {len(sub)} rarit{'y' if len(sub) == 1 else 'ies'} in the sheet")
    st.dataframe(shown, hide_index=True, width="stretch")
    if not [c for c in keep if c not in ("Name", "Rarity", "Use Count")]:
        st.caption("No effect values for this card in the sheet yet.")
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


ASSISTANT_TOOLS = [
    {"name": "driver_overview", "description": "Driver stats, level, car part levels, combo strengths, the stash cards they hold and their latest loadout. Use before advising on a driver.",
     "input_schema": {"type": "object", "properties": {"driver": {"type": "string"}}, "required": ["driver"]}},
    {"name": "price_plan", "description": "Exact coin cost, dev points and ordered upgrade path to take a driver's car from its current levels to target levels. "
     "Always use this for costs; never add prices up yourself.",
     "input_schema": {"type": "object", "properties": {"driver": {"type": "string"},
                                                       "targets": {"type": "object", "description": "part name -> target level (subs max 10, Main parts max 20)",
                                                                   "additionalProperties": {"type": "integer"}}}, "required": ["driver", "targets"]}},
    {"name": "league_trends", "description": "What the better half of drivers with data run (stats, car parts) and what Ranked maps ask for, with the sample size.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "pit_bucks_advice", "description": "What to do with Pit Bucks (PB). The answer is always the Legendary chest at 100 PB: how many the balance buys, or how many PB are missing.",
     "input_schema": {"type": "object", "properties": {"pit_bucks": {"type": "integer"}}, "required": ["pit_bucks"]}},
    {"name": "auto_car_build", "description": "Suggested car targets for a coin budget, using league trends and combos. Returns targets, cost and the ordered path.",
     "input_schema": {"type": "object", "properties": {"driver": {"type": "string"}, "coins": {"type": "integer"}}, "required": ["driver", "coins"]}},
    {"name": "auto_driver_build", "description": "Where to spend N stat points for a driver, using league trends.",
     "input_schema": {"type": "object", "properties": {"driver": {"type": "string"}, "points": {"type": "integer"}}, "required": ["driver", "points"]}},
    {"name": "compare_plans", "description": "Cost and combo result of several candidate car plans side by side.",
     "input_schema": {"type": "object", "properties": {"driver": {"type": "string"}, "plans": {"type": "array", "items": {"type": "object", "properties": {
         "name": {"type": "string"}, "targets": {"type": "object", "additionalProperties": {"type": "integer"}}}, "required": ["name", "targets"]}}}, "required": ["driver", "plans"]}},
    {"name": "recommend_loadouts", "description": "Best skill + sponsor loadouts from the cards in the driver's stash for a style.",
     "input_schema": {"type": "object", "properties": {"driver": {"type": "string"}, "mode": {"type": "string", "enum": L.MODES}}, "required": ["driver", "mode"]}},
]


def run_assistant_tool(d, scope, name, args):
    """Runs one assistant tool. Only drivers in scope are visible. Returns a JSON-able dict."""
    drv = str(args.get("driver", ""))
    if name == "league_trends":
        return trends_for(d)
    if drv not in scope:
        return {"error": f"No access to driver '{drv}'. Allowed: {', '.join(scope)}"}
    cur = car_levels(d, drv)
    if name == "driver_overview":
        stats, level = driver_stats(d, drv)
        combos = ([{"combo": c["name"], "status": c["status"], "strength_pct": c["strength"], "parts": c["parts"], "lowest_part_level": c["lowest"]}
                   for c in L.combo_status(cur, d["costs"]["combos"])] if cur else [])
        return {"driver": drv, "team": team_of(d, drv), "stats": stats or "unknown", "level": level or "unknown",
                "car_levels": cur or "no car data on file", "combos": combos, "stash_cards": len(stash_entries(d, drv)),
                "stash": [f"{e['Type']} {e['Name']} {e['Rarity']}: {e['Uses']} uses" for e in sorted(stash_entries(d, drv), key=lambda e: (e["Type"], e["Name"]))[:60]],
                "latest_loadout": (loadout_label(_lo.iloc[0]) if not (_lo := (d["log"][d["log"]["Driver"] == drv].sort_values("_row", ascending=False) if not d["log"].empty else d["log"])).empty else "none logged")}
    if name == "price_plan":
        if not cur:
            return {"error": "No car data on file for this driver."}
        tgt, bad = dict(cur), []
        for p, v in (args.get("targets") or {}).items():
            top = 20 if L.part_group(p) == "Main" else 10
            if p not in cur:
                bad.append(f"unknown part {p}")
            elif not 0 <= int(v) <= top:
                bad.append(f"{p} must be 0-{top}")
            else:
                tgt[p] = int(v)
        if bad:
            return {"error": "; ".join(bad)}
        by, total, pts = L.plan_cost(d["costs"], cur, tgt)
        steps, _, _, dev_after = L.upgrade_path(d["costs"], cur, tgt, d["costs"]["combos"], assign=d.get("assign"))
        return {"total_coins": total, "by_group": by, "new_dev_points": pts, "dev_points_after": dev_after, "dev_cap": L.DEV_CAP,
                "path": [{k: s_[k] for k in ("Step", "Part", "From", "To", "Coins", "Combo effect")} for s_ in steps]}
    if name == "pit_bucks_advice":
        return SP.pb_advice(int(args.get("pit_bucks", 0)))
    if name == "auto_car_build":
        if not cur:
            return {"error": "No car data on file for this driver."}
        res = L.auto_car_plan(d["costs"], cur, d["costs"]["combos"], int(args.get("coins", 0)), trends_for(d), d.get("assign"))
        by, total, pts = L.plan_cost(d["costs"], cur, res["targets"])
        steps, _, _, after = L.upgrade_path(d["costs"], cur, res["targets"], d["costs"]["combos"], assign=d.get("assign"))
        return {"targets": {p: v for p, v in res["targets"].items() if v != cur[p]}, "total_coins": total, "by_group": by, "dev_points_after": after,
                "combo_notes": res["why"], "path": [{k: s_[k] for k in ("Step", "Part", "From", "To", "Coins", "Combo effect")} for s_ in steps]}
    if name == "auto_driver_build":
        stats, _ = driver_stats(d, drv)
        if len(stats) < len(STAT_COLS):
            return {"error": "No driver stats on file for this driver."}
        res = L.auto_driver_build(stats, int(args.get("points", 0)), trends_for(d))
        return {"suggested_stats": res["stats"], "added": res["added"], "why": list(res["why"].values())}
    if name == "compare_plans":
        if not cur:
            return {"error": "No car data on file for this driver."}
        out = []
        for pl in args.get("plans", [])[:4]:
            tgt = dict(cur)
            tgt.update({p: min(int(v), 20 if L.part_group(p) == "Main" else 10) for p, v in (pl.get("targets") or {}).items() if p in cur})
            by, total, pts = L.plan_cost(d["costs"], cur, tgt)
            out.append({"plan": pl.get("name"), "total_coins": total, "dev_points_added": pts,
                        "combos": {c["name"]: c["strength"] for c in L.combo_status(tgt, d["costs"]["combos"])}})
        return {"now": {c["name"]: c["strength"] for c in L.combo_status(cur, d["costs"]["combos"])}, "plans": out}
    if name == "recommend_loadouts":
        picks, note = L.recommend_loadouts(stash_entries(d, drv), d["skills"].to_dict("records"), d["sponsors"].to_dict("records"), str(args.get("mode")),
                                       build=L.build_strength(car_levels(d, drv)), effect_cat=d.get("emap"), ratings=d.get("ratings", {}).get("Skill"))
        return {"loadouts": [{k: v for k, v in p.items() if not k.startswith("_")} for p in picks], "note": note}
    return {"error": f"unknown tool {name}"}


def assistant_system(d, scope_drivers, scope_label, pairs_text):
    ovr = d["ovr"][d["ovr"]["Driver"].isin(scope_drivers)]
    combos = [{"combo": c["name"], "needs": c["requires"], "boost": c["boosts"],
               "improves": L.combo_categories(c["name"], [], d.get("assign"))} for c in d["costs"]["combos"]]
    return (
        "You are the race-league assistant for the game Pit Lane Legends. Lower placement and composite are better. "
        "Data covers only a few days, so say when a conclusion rests on small samples. Never invent stats, prices or card values; "
        "if something is blank, say it is unknown. For ANY coin cost or upgrade order, call price_plan; for loadouts call recommend_loadouts; "
        "for a driver's current state call driver_overview. Do not do price arithmetic yourself. "
        "You can run situations: use auto_car_build for 'what if I had N coins', auto_driver_build for stat points, compare_plans for side-by-side plans, "
        "recommend_loadouts for each of the four styles, and league_trends for what better drivers do. Chain several tools when a question needs it, "
        "then give a short recommendation with the numbers from the tools. Trends come from few drivers, so state the sample size (drivers_with_data) and keep claims modest. "
        "Rules: car parts level 1-10 for subs, Main parts (Engine, Handling, Aerodynamics, Reliability) go to 20; levels above 10 cost dev points "
        f"(shared, cap {L.DEV_CAP} per car). A combo needs all its parts at 5+ and its bonus is lowest part level x 10%. "
        "Each driver stat runs 1-10 and each stat point is one level. Car and driver data of the other teams is not public, so it is blank. "
        f"You are talking to: {scope_label}. Drivers you can look up: {', '.join(scope_drivers)}.\n\nRANKINGS:\n{ovr.to_csv(index=False)}"
        f"\n\nCOMBOS:\n{pd.DataFrame(combos).to_csv(index=False)}\n\nPAIRS:\n{pairs_text}")


def tab_assistant(d, scope_drivers, scope_label, pairs_text):
    key = st.secrets.get("anthropic", {}).get("api_key", "")
    if not key:
        st.info("Assistant is off. Add an Anthropic API key under [anthropic] in the app secrets to turn it on.")
        return
    import anthropic

    api = anthropic.Anthropic(api_key=key)
    model = st.secrets["anthropic"].get("model", "claude-sonnet-5-5")
    system = assistant_system(d, scope_drivers, scope_label, pairs_text)
    focus = st.selectbox("Talking about", scope_drivers, key="as_driver")
    hist = st.session_state.setdefault("chat", [])
    quick = ["What should I upgrade next?", "Which combos are closest to unlocking?", "Best loadout from my stash for a safe run?", "Plan the cheapest path to unlock every combo"]
    cols = st.columns(len(quick))
    asked = next((q for c, q in zip(cols, quick) if c.button(q, key=f"as_q_{q}")), None)
    with st.expander("Run a situation"):
        sc = st.selectbox("Situation", ["I have this many coins to spend", "I have this many stat points to spend", "Compare my loadout styles",
                                        "What do the better drivers do differently from me?"], key="as_sc")
        amount = 0
        if sc.startswith("I have this many coins"):
            amount = int(st.number_input("Coins", 1000, 100_000_000, 100_000, 5_000, key="as_sc_n"))
        elif sc.startswith("I have this many stat"):
            amount = int(st.number_input("Stat points", 1, 54, 3, 1, key="as_sc_p"))
        if st.button("Run it", key="as_sc_go"):
            asked = {
                "I have this many coins to spend": f"Situation: I have {amount:,} coins to spend on my car. Run it and tell me the best order to buy things and what I end up with.",
                "I have this many stat points to spend": f"Situation: I have {amount} stat points to spend on my driver. Where should they go?",
                "Compare my loadout styles": "Situation: compare what each loadout style (all four) would give me from my stash and tell me which fits best.",
                "What do the better drivers do differently from me?": "Situation: compare my car and driver stats with what the better drivers run and tell me the biggest gaps.",
            }[sc]
    for m in hist:
        st.chat_message(m["role"]).write(m["content"])
    q = st.chat_input("Ask about builds, combos, prices, loadouts...") or asked
    if q:
        if len(hist) >= 40:
            st.warning("Chat is long; press Clear chat.")
            return
        st.session_state["as_count"] = st.session_state.get("as_count", 0) + 1
        if not is_admin() and st.session_state["as_count"] > 40:
            st.warning("You have reached the question limit for this session. Log out and back in to reset it.")
            return
        hist.append({"role": "user", "content": q})
        st.chat_message("user").write(q)
        msgs = [{"role": m["role"], "content": m["content"]} for m in hist[:-1]] + [{"role": "user", "content": f"[Driver in focus: {focus}] {q}"}]
        answer = ""
        try:
            for _ in range(6):
                resp = api.messages.create(model=model, max_tokens=1200, system=system, tools=ASSISTANT_TOOLS, messages=msgs)
                if resp.stop_reason != "tool_use":
                    answer = "".join(b.text for b in resp.content if b.type == "text")
                    break
                msgs.append({"role": "assistant", "content": resp.content})
                results = [{"type": "tool_result", "tool_use_id": b.id,
                            "content": json.dumps(run_assistant_tool(d, scope_drivers, b.name, b.input), default=str)}
                           for b in resp.content if b.type == "tool_use"]
                msgs.append({"role": "user", "content": results})
            answer = answer or "I could not finish that. Try a narrower question."
        except Exception as e:
            answer = f"The assistant hit an error: {e}" if is_admin() else "The assistant is unavailable right now."
        hist.append({"role": "assistant", "content": answer})
        st.chat_message("assistant").write(answer)
    if hist and st.button("Clear chat"):
        st.session_state["chat"] = []
        st.rerun()


# ---------------------------------------------------------------- main
def pov_enter():
    """Beta: a real admin can look at the app as one of the team logins. The session is swapped for the run and put back afterwards."""
    pick = st.session_state.get("view_as_sel")
    if beta_on() and st.session_state.get("role") == "admin" and pick in TEAMS_ALL:
        st.session_state["_real"] = {k: st.session_state.get(k) for k in ("role", "user", "own")}
        st.session_state.update(role=pick, user=None, own={})
        return pick
    return None


def pov_exit():
    real = st.session_state.pop("_real", None)
    if real:  # log out clears the whole session, so nothing is put back then
        for k, v in real.items():
            if v is None:
                st.session_state.pop(k, None)
            else:
                st.session_state[k] = v


def main():
    if not secrets_ok():
        return
    if not login():
        return
    revalidate_session()
    role = st.session_state["role"]
    if closed_beta() and role != "admin":
        st.markdown(css(role), unsafe_allow_html=True)
        st.markdown('<div class="hero"><div><div class="htag">Pit Lane Legends</div><h1>🧪 Closed alpha</h1><p>This version is not open yet.</p></div></div><div class="flagbar"></div>', unsafe_allow_html=True)
        empty_state("beta", "This is the private test version. The normal PLL Assistant is still where you left it.")
        if st.button("Log out"):
            forget()
            st.rerun()
        return
    pov = pov_enter()
    try:
        _main(pov)
    finally:
        pov_exit()


@st.cache_data(ttl=120, show_spinner=False)
def _guide_rows():
    """The 'PLL Guide' tab (Username, Guide seen). None when it could not be read: the guide is then not shown, so a read failure never nags anyone."""
    try:
        return _tab(GD.TAB, GD.HEADER, rows=500).get_values("A1:B2000")
    except Exception:
        return None


def _guide_open(i=0):
    st.session_state["guide_open"] = True
    st.session_state["guide_i"] = i


def first_login_guide():
    """A short, dismissible guide card for a personal login that has not seen it yet. It can be reopened from the account menu. 'Got it' records it on the PLL Guide tab
    so it is not shown again; 'Not now' hides it for this visit only."""
    user = st.session_state.get("user")
    if not st.session_state.get("guide_open"):
        if not user or st.session_state.get("guide_hide") == user:
            return
        rows = _guide_rows()
        if rows is None or GD.has_seen(rows, user):
            return
    S = GD.steps(True)
    i = min(max(int(st.session_state.get("guide_i", 0)), 0), len(S) - 1)
    with st.container(border=True, key="guide_card"):
        st.markdown(f"**{S[i]['title']}** · {i + 1} of {len(S)}")
        st.write(S[i]["body"])
        c = st.columns([1, 1, 1.4, 1.2])
        if c[0].button("Back", key="guide_back", disabled=i == 0):
            st.session_state["guide_i"] = i - 1
            st.rerun()
        if i < len(S) - 1:
            if c[1].button("Next", key="guide_next", type="primary"):
                st.session_state["guide_i"] = i + 1
                st.rerun()
        elif c[1].button("Got it", key="guide_done", type="primary"):
            try:
                if user and not GD.has_seen(_guide_rows() or [], user):
                    _tab(GD.TAB, GD.HEADER, rows=500).append_row([user, str(dt.date.today())], value_input_option="RAW")
                    _guide_rows.clear()
            except Exception:
                pass   # not saving only means it may show once more
            st.session_state["guide_open"] = False
            st.session_state["guide_hide"] = user
            st.session_state["guide_i"] = 0
            st.rerun()
        if c[3].button("Not now", key="guide_skip"):
            st.session_state["guide_open"] = False
            st.session_state["guide_hide"] = user or "-"
            st.rerun()


def _main(pov=None):
    role = st.session_state["role"]
    admin = role == "admin"
    try:
        d = load()
    except Exception as e:
        code = getattr(getattr(e, "response", None), "status_code", 0)
        hint = {403: "A sheet is not shared with the app's service account (or sharing was changed).", 404: "A sheet ID in the app settings is wrong or the sheet was deleted.",
                429: "Google is limiting reads right now. Wait a minute and press Refresh data."}.get(code, "")
        st.error("Could not read the sheets right now. " + (hint if is_admin() or code == 429 else "Tell your team lead.") + (f" (status {code})" if is_admin() and code else ""))
        if st.button("Try again"):
            load.clear()
            st.rerun()
        return
    live_watch(d)
    pairs = all_pairs(d["pairs"])
    mine = (TEAMS + [AC.INDEPENDENT]) if admin else [role]
    mine_drivers = sorted(d["drivers"][d["drivers"]["Team"].isin(mine)]["Driver"].unique())
    if st.session_state.get("user") and not admin:  # a personal login sees only the drivers it has claimed
        mine_drivers = sorted(x for x in st.session_state.get("own", {}) if x in set(d["drivers"]["Driver"]))

    drivers_assistant = ai_on() and str(st.secrets.get("app", {}).get("ASSISTANT_FOR_DRIVERS", "true")).lower() not in ("0", "false", "no")
    menu_layout = beta_on() and st.session_state.get("exp_layout", True)  # experimental: pages in the side menu instead of tabs
    page = sub = None
    with st.sidebar:
        _u = str(st.session_state.get("user") or role)
        if menu_layout:  # the logged-in pill opens your profile, and Log out sits right under it
            with st.container(key="pillbox"):  # the avatar card is the pill; the popover sits invisibly on top of it
                st.markdown(f'<div class="sidecard"><div class="sav">{html_mod.escape(_u[:2].upper())}</div><div><small>Logged in</small><b>{html_mod.escape(_u)}</b>'
                            f'{"<small>" + html_mod.escape(role) + "</small>" if st.session_state.get("user") else ""}</div><span class="chev">▾</span></div>', unsafe_allow_html=True)
                try:
                    pop = st.popover("Account", width="stretch")
                except TypeError:
                    pop = st.popover("Account", width="stretch")
                with pop:  # drops down with Profile, Account settings and Log out
                    st.button(lbl("👤", "My profile"), key="pill_profile", width="stretch", on_click=_open_profile, args=("Overview",))
                    if st.session_state.get("user") or (beta_on() and is_admin()):
                        st.button(lbl("⚙️", "Account settings"), key="pill_account", width="stretch", on_click=_open_profile, args=("Account",))
                    st.button(lbl("❔", "How it works"), key="pill_guide", width="stretch", on_click=_guide_open)
                    if st.button("Log out", key="pill_logout", width="stretch"):
                        forget()
                        st.rerun()
        else:
            st.markdown(f'<div class="sidecard"><div class="sav">{html_mod.escape(_u[:2].upper())}</div><div><small>Logged in</small><b>{html_mod.escape(_u)}</b>'
                        f'{"<small>" + html_mod.escape(role) + "</small>" if st.session_state.get("user") else ""}</div></div>', unsafe_allow_html=True)
        _wc = wallet_card()
        if _wc:
            st.markdown(_wc, unsafe_allow_html=True)
        if beta_on() and (pov or st.session_state.get("role") == "admin"):
            st.selectbox(lbl("👁", "View as"), ["Admin"] + TEAMS_ALL, key="view_as_sel", help="Look at the app the way a team login sees it. Saves are real.")
        _po = palette_options()
        if _po:
            st.session_state.setdefault("palette", role)
            if st.session_state["palette"] not in _po:
                st.session_state["palette"] = role if role in _po else _po[0]
            st.selectbox(lbl("🎨", "Colors"), _po, key="palette", format_func=lambda k: "Gold and silver (admin)" if k == "admin" else k, help="Pick the color palette you want the app drawn in. It does not change what you can open.")
        if menu_layout:
            main_pages = ["Home", "Build", "Knowledge", "Ranked", "Trends"] + (["Assistant"] if (drivers_assistant and not admin) else []) + ["Patch notes", "Feedback"]
            admin_pages = ["Announce", "Synergy", "Telemetry", "Accounts", "Scans", "Rate cards"] + (["Assistant"] if ai_on() else []) if admin else []
            page, sub = nav_menu(main_pages, admin_pages, hidden=["Profile"])
            st.divider()
        else:
            change_password_panel()
        patch_notes_panel()
        if st.button("Refresh data"):
            load.clear()
            st.rerun()
        if not menu_layout:
            st.button("How it works", key="side_guide", on_click=_guide_open)
        if not menu_layout and st.button("Log out"):
            forget()
            st.rerun()
        ago = int((__import__("time").time() - d.get("loaded_at", __import__("time").time())) / 60)
        st.caption(f"Data updated {'just now' if ago < 1 else f'{ago} min ago'}. It refreshes by itself every 5 minutes.")
        if st.query_params.get(LINK_PARAM):
            st.caption("🔒 Staying signed in on this device. Bookmark this page to come straight back; do not share its address.")
        st.link_button("🏁 Open the game leaderboard", SITE, width="stretch")
        if dcfg("invite_url").startswith("https://discord.gg/") or dcfg("invite_url").startswith("https://discord.com/invite/"):
            st.link_button("💬 Join the league Discord", dcfg("invite_url"), width="stretch")
        for h in sorted({v for v in st.session_state.get("own", {}).values() if v})[:3]:
            st.link_button(f"👤 My game profile: {h}", f"https://racing.mdesigns.dk/racers/{h}", width="stretch")
        if beta_on():
            st.toggle("Menu layout", value=True, key="exp_layout", help="Off = the old tabs along the top.")
        if menu_layout:  # tags each menu item with its icon name (the icons themselves are drawn by CSS)
            try:
                EMB.embed_html(ART.icon_tagger_js(PLAIN_TO_ICON), 0)
            except Exception:
                pass

    st.markdown(css(role), unsafe_allow_html=True)
    who = st.session_state.get("user")
    chips = ('<span class="hchip">🧪 ALPHA</span>' if closed_beta() else "") + f'<span class="hchip">{"ADMIN" if admin else role.upper()}</span>' + (f'<span class="hchip">👤 {html_mod.escape(who)}</span>' if who else "")
    st.markdown(f'<div class="hero"><img src="{team_logo(role)}" alt=""><div><div class="htag">Pit Lane Legends</div><h1>PLL Assistant</h1>'
                f'<p>{"All teams, all drivers" if admin else role + " team hub"}</p><div class="hchips">{chips}</div></div></div>'
                '<div class="flagbar"></div>', unsafe_allow_html=True)
    if admin and not str(st.secrets.get("app", {}).get("SESSION_SECRET", "") or ""):
        st.warning("Admin note: SESSION_SECRET is not set under [app] in Secrets. Sign-in tokens are being signed with a key derived from the password hashes. Set it to a long random text.")
    if pov and pov in HIDDEN_TEAMS:  # an offloaded team: the option stays for the admin, with nothing in it
        empty_state("beta", f"{pov} is offloaded from the app. Its drivers, results and pairs are not shown. Choose another team under View as, or go back to Admin.")
        st.markdown('<div class="foot">PLL Assistant · a fan-made helper for Pit Lane Legends</div>', unsafe_allow_html=True)
        return
    if pov:
        st.warning(f"👁 You are looking at the app as the {pov} team login. Anything you save is saved for real.")
    if beta_on():
        announcement_banner()
        rounds_banner(role)
    first_login_guide()
    if menu_layout:
        page_body(page, sub, d, pairs, role, admin, mine_drivers)
        st.markdown('<div class="foot">PLL Assistant · a fan-made helper for Pit Lane Legends</div>', unsafe_allow_html=True)
        return
    ribbon(d, role, admin, mine_drivers)
    labels = {"Profile": "👤 Profile", "Knowledge": "📚 Knowledge", "Ranked": "🏁 Ranked", "Standings": "🏆 Standings",
              "Teams": "👥 Teams", "Synergy": "🔗 Synergy", "Telemetry": "📡 Telemetry", "Accounts": "🔑 Accounts", "Scans": "🔎 Scans", "Rate cards": "⭐ Rate cards", "Assistant": "🤖 Assistant", "Notes": "📝 Patch notes", "Trends": "📈 Trends"}
    names = ["Profile", "Knowledge", "Ranked", "Standings"]
    names += ["Teams", "Trends"]
    if admin:
        names += ["Synergy", "Telemetry", "Accounts", "Scans", "Rate cards"] + (["Assistant"] if ai_on() else [])
    elif drivers_assistant:
        names += ["Assistant"]
    names += ["Notes"]
    tabs = dict(zip(names, st.tabs([labels[n] for n in names])))

    with tabs["Profile"]:
        tab_profile(d, mine_drivers, pairs)
    with tabs["Knowledge"]:
        tab_knowledge(d, role, mine_drivers)
    with tabs["Ranked"]:
        tab_ranked(d)
    with tabs["Notes"]:
        patch_notes_page()
    with tabs["Standings"]:
        tab_standings(d, pairs, admin, role)
    with tabs["Teams"]:
        show_table(team_ranking(d["teams"]))
    with tabs["Trends"]:
        tab_trends(d)
    if admin:
        with tabs["Synergy"]:
            tab_synergy(d, admin, role)
        with tabs["Telemetry"]:
            tab_telemetry(d)
        with tabs["Accounts"]:
            tab_accounts_admin(d)
        with tabs["Scans"]:
            page_scans(d)
        with tabs["Rate cards"]:
            page_rate_cards(d)
        if ai_on():
            with tabs["Assistant"]:
                pairs_text = pairs.to_csv(index=False) if not pairs.empty else ""
                tab_assistant(d, mine_drivers, "admin (all teams)", pairs_text)
    elif drivers_assistant:
        with tabs["Assistant"]:
            tab_assistant(d, mine_drivers, f"a driver on team {role}", pairs[pairs["Team"] == role].to_csv(index=False) if not pairs.empty else "")
    st.markdown('<div class="foot">PLL Assistant · a fan-made helper for Pit Lane Legends</div>', unsafe_allow_html=True)


main()
