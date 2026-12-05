"""Original vector art for the PLL Assistant: menu icons, rank and tier badges, header art, empty-state pictures and the favicon.
Everything is plain SVG built here (no images to download) so it stays sharp and can be recoloured per team. Nothing copies a real logo."""
import base64

# ------------------------------------------------------------------ icons (24 x 24 grid, drawn with a 1.8 round stroke, coloured by the menu text)
ICONS = {
    "Home": '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v10h4.5v-6h4v6h4.5V10"/>',
    "Build": '<path d="M14.5 6.5a4 4 0 0 0-5 5L4 17l3 3 5.5-5.5a4 4 0 0 0 5-5l-2.5 2.5-2.5-.5-.5-2.5z"/>',
    "Knowledge": '<path d="M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 1h13v-3"/><path d="M9 7.5h6"/>',
    "Ranked": '<path d="M5 21V3.5"/><path d="M5 4.5h13l-3 4 3 4H5"/><path d="M9.5 4.5v8M14 4.5v8" stroke-width="1.2"/>',
    "Trends": '<path d="M3.5 20.5h17"/><path d="M5 16l4-5 3.5 3L19 6.5"/><path d="M15 6.5h4v4"/>',
    "Admin": '<path d="M12 3 20 6v6c0 4.8-3.3 7.8-8 9-4.7-1.2-8-4.2-8-9V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    "Synergy": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "Accounts": '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9"/><path d="m16 7 3 3"/>',
    "Assistant": '<path d="m12 3 2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>',
    "Profile": '<circle cx="12" cy="8" r="4"/><path d="M4.5 21c0-4 3.4-7 7.5-7s7.5 3 7.5 7"/>',
    # sections
    "Standings": '<path d="M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3"/><path d="M12 14v4M8 21h8"/>',
    "Teams": '<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><path d="M16.5 5.5a2.5 2.5 0 0 1 0 5M17 14c2.8 0 5 2.2 5 5.5"/>',
    "Car Planner": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "Driver Skills": '<path d="M13 3 5 14h6l-1 7 8-11h-6z"/>',
    "Loadout": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
    "Stash": '<path d="m3 8 9-5 9 5v9l-9 5-9-5z"/><path d="m3 8 9 5 9-5M12 13v9"/>',
    "Overview": '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/>',
    "Race data": '<path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 4v5h-5"/>',
    "Account": '<circle cx="12" cy="12" r="3.3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    "Cards": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    "Combos": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "Prices": '<circle cx="12" cy="12" r="9"/><path d="M14.8 9.2c-.4-1-1.4-1.5-2.8-1.5-1.6 0-2.7.8-2.7 2s1.1 1.6 2.7 2 2.8.8 2.8 2-1.2 2-2.8 2c-1.4 0-2.5-.6-2.9-1.6M12 6v1.7M12 16.3V18"/>',
    "Vej": '<path d="M8.5 3 4 21M15.5 3 20 21"/><path d="M12 4v3M12 10.5v3M12 17v3"/>',
    "Ladder": '<path d="M7 3v18M17 3v18M7 7.5h10M7 12h10M7 16.5h10"/>',
    "Builds vs results": '<path d="M6 20.5V11M12 20.5V4M18 20.5v-6.5"/><path d="M3.5 20.5h17"/>',
    "Maps": '<path d="M9 4 3 6.5v13L9 17l6 3 6-2.5v-13L15 7z"/><path d="M9 4v13M15 7v13"/>',
    "Strategy": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.5"/><path d="M12 3v5.5M12 15.5V21M3 12h5.5M15.5 12H21"/>',
    "Basic knowledge": '<path d="M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 1h13v-3"/><path d="M9 7.5h6"/>',
    # utilities, systems and notes
    "Log out": '<path d="M9 4H5v16h4"/><path d="m16 8 4 4-4 4M20 12H9"/>',
    "Refresh": '<path d="M20 11a8 8 0 0 0-14-4M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14 4M20 20v-4h-4"/>',
    "View as": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "Patch notes": '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
    "Password": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "Search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "Save": '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
    "Scan": '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M4 12h16"/>',
    "Notes": '<path d="M5 4h14v12l-5 5H5z"/><path d="M14 21v-5h5M8 9h8M8 13h5"/>',
    "Tires": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/><path d="m5.6 5.6 3.5 3.5M14.9 14.9l3.5 3.5M18.4 5.6l-3.5 3.5M9.1 14.9l-3.5 3.5"/>',
    "Fuel": '<path d="M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16"/><path d="M4 21h12M8 8h4"/><path d="M15 9h2a2 2 0 0 1 2 2v5a1.5 1.5 0 0 0 3 0V8l-3-3"/>',
    "Nitro": '<path d="M12 3c3 4 6 6.5 6 11a6 6 0 0 1-12 0c0-2 1-3.5 2.2-4.8.3 1.3 1 2 1.8 2.3C10 8.5 10.5 5.5 12 3z"/>',
    "Systems": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="10" y="10" width="4" height="4"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
    "Pit": '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M9.5 2.5h5"/>',
    "Engine": '<path d="M4 9h3l2-2h6l2 2h3v7h-3l-2 2H9l-2-2H4z"/><path d="M2 12v2M22 12v2"/>',
    "Handling": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.2"/><path d="M3.3 11h6.5M14.2 11h6.5M12 14.2V21"/>',
    "Aero": '<path d="M3 8h11a3 3 0 1 0-3-3"/><path d="M3 12h16a3 3 0 1 1-3 3"/><path d="M3 16h7"/>',
    "Reliability": '<path d="M12 3 20 6v6c0 4.8-3.3 7.8-8 9-4.7-1.2-8-4.2-8-9V6z"/>',
    "Push": '<path d="m6 6 6 6-6 6M13 6l6 6-6 6"/>',
    "Attack": '<path d="M5 19 19 5M9 5h10v10"/>',
    "Stats": '<path d="M5 20V10M12 20V4M19 20v-8"/>',
}


def icon_svg(name, size=20, color="currentColor"):
    body = ICONS.get(name, ICONS["Stats"])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def data_uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def inline_icon(name, size=16, color="currentColor"):
    """A small coloured icon for use inside text (headings, card footers). It is a CSS mask, so it takes any colour."""
    uri = data_uri(icon_svg(name, 24, "#000"))
    return (f'<span style="display:inline-block;vertical-align:-3px;width:{size}px;height:{size}px;margin-right:7px;background:{color};'
            f'-webkit-mask:url({uri}) center/contain no-repeat;mask:url({uri}) center/contain no-repeat"></span>')


def icon_css(selector, names, size=18, color=None):
    """CSS that puts each name's icon in front of the matching radio label under `selector` (labels counted in order).
    The icon is `color` (a team colour) when given, else the text colour. The picked item always uses its own text colour, so it stays readable on the filled pill."""
    out = []
    for i, n in enumerate(names, 1):
        uri = data_uri(icon_svg(n, 24, "#000"))
        out.append(f'{selector} label:nth-of-type({i})::before{{content:"";display:inline-block;vertical-align:middle;flex:none;width:{size}px;height:{size}px;margin-right:9px;background:{color or "currentColor"};'
                   f'-webkit-mask:url({uri}) center/contain no-repeat;mask:url({uri}) center/contain no-repeat}}')
    if color:
        out.append(f'.stApp {selector} label:has(input:checked)::before{{background:currentColor !important}}')
    return "".join(out)


def icon_css_by_name(color, size=18):
    """Icons keyed by a data-ico="Name" attribute that a tiny script puts on each menu item (matched by its text), so it needs no widget keys.
    The picked item uses its own text colour so it stays readable on the filled pill."""
    base = '[data-testid="stSidebar"] [role="radiogroup"] label[data-ico="%s"]::before'
    out = []
    for n in ICONS:
        uri = data_uri(icon_svg(n, 24, "#000"))
        out.append((base % n) + f'{{content:"";display:inline-block;vertical-align:middle;flex:none;width:{size}px;height:{size}px;margin-right:9px;background:{color};'
                    f'-webkit-mask:url({uri}) center/contain no-repeat;mask:url({uri}) center/contain no-repeat}}')
    out.append('.stApp [data-testid="stSidebar"] [role="radiogroup"] label[data-ico]:has(input:checked)::before{background:currentColor !important}')
    # buttons, expander titles and widget labels get the same icons, in their own text colour
    for n in ICONS:
        uri = data_uri(icon_svg(n, 24, "#000"))
        for host in ('[data-testid="stSidebar"] button[data-ico="%s"] p', '[data-testid="stPopoverBody"] button[data-ico="%s"] p',
                     '[data-testid="stSidebar"] summary[data-ico="%s"] p', '[data-testid="stSidebar"] [data-testid="stWidgetLabel"][data-ico="%s"] p'):
            out.append((host % n) + f'::before{{content:"";display:inline-block;vertical-align:-3px;width:{size}px;height:{size}px;margin-right:8px;background:currentColor;'
                        f'-webkit-mask:url({uri}) center/contain no-repeat;mask:url({uri}) center/contain no-repeat}}')
    return "".join(out)


def icon_tagger_js(extra=None):
    """A script that tags each sidebar menu item with data-ico (its icon name) and keeps doing so when the page reruns. Runs in the parent page.
    Menu items match their exact text; buttons, expander titles and widget labels match the start of their text (leading emoji ignored)."""
    import json
    m = {n: n for n in ICONS}
    m.update(extra or {})
    return ("<script>(function(){try{var w=window.parent,d=w.document,m=" + json.dumps(m) + ",ks=Object.keys(m).sort(function(a,b){return b.length-a.length;});"
            "function tx(e){var c=e.querySelector('p')||e.querySelector('[data-testid=\"stMarkdownContainer\"]');return((c||e).textContent||'').trim();}"
            "function pre(t){t=t.replace(/^[^A-Za-z0-9]+/,'');for(var i=0;i<ks.length;i++){if(t.indexOf(ks[i])===0)return m[ks[i]];}return null;}"
            "function ap(){d.querySelectorAll('[data-testid=\"stSidebar\"] [role=\"radiogroup\"] label').forEach(function(l){"
            "var t=tx(l);if(m[t]){if(l.getAttribute('data-ico')!==m[t])l.setAttribute('data-ico',m[t]);}"
            "else if(l.hasAttribute('data-ico'))l.removeAttribute('data-ico');});"
            "d.querySelectorAll('[data-testid=\"stSidebar\"] button,[data-testid=\"stPopoverBody\"] button,[data-testid=\"stSidebar\"] summary,[data-testid=\"stSidebar\"] [data-testid=\"stWidgetLabel\"]').forEach(function(e){"
            "if(e.closest('[role=\"radiogroup\"]'))return;var n=pre(tx(e));if(n){if(e.getAttribute('data-ico')!==n)e.setAttribute('data-ico',n);}else if(e.hasAttribute('data-ico'))e.removeAttribute('data-ico');});}"
            "w.__pllIcoAp=ap;ap();"
            "if(!w.__pllIcoObs){w.__pllIcoObs=new w.MutationObserver(function(){w.requestAnimationFrame(function(){if(w.__pllIcoAp)w.__pllIcoAp();});});"
            "w.__pllIcoObs.observe(d.body,{childList:true,subtree:true,characterData:true});}}catch(e){}})();</script>")


# ------------------------------------------------------------------ rank medals and tier badges (fixed colours, so they read the same on every team theme)
MEDAL = {1: ("#FFE27A", "#E0A21B", "#8A5A00"), 2: ("#F1F4F8", "#AEB8C4", "#5C6773"), 3: ("#F2B98A", "#C97B3F", "#6E3A12")}


def rank_badge(n, size=44):
    """A medal for 1st, 2nd and 3rd, a ring badge for the rest of the top 10, and None below that."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return None
    if n in MEDAL:
        a, b, c = MEDAL[n]
        gid = f"m{n}"
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 48 48">'
                f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient></defs>'
                f'<path d="M14 2h8l4 14h-8zM34 2h-8l-4 14h8z" fill="{c}" opacity=".85"/>'
                f'<circle cx="24" cy="29" r="15" fill="url(#{gid})" stroke="{c}" stroke-width="2"/>'
                f'<circle cx="24" cy="29" r="10.5" fill="none" stroke="{c}" stroke-width="1.2" opacity=".5"/>'
                f'<text x="24" y="35" text-anchor="middle" font-family="Rajdhani,Arial,sans-serif" font-weight="800" font-size="17" fill="{c}">{n}</text></svg>')
    if 4 <= n <= 10:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 48 48"><circle cx="24" cy="24" r="17" fill="none" stroke="currentColor" stroke-width="2.5" opacity=".75"/>'
                f'<text x="24" y="30" text-anchor="middle" font-family="Rajdhani,Arial,sans-serif" font-weight="800" font-size="{16 if n < 10 else 14}" fill="currentColor">{n}</text></svg>')
    return None


TIER_COLORS = {1: ("#E3A66F", "#8F5A2B"), 2: ("#E3A66F", "#8F5A2B"), 3: ("#E4E9EF", "#8B97A5"), 4: ("#E4E9EF", "#8B97A5"), 5: ("#FFE27A", "#D39A12"),
               6: ("#FFE27A", "#D39A12"), 7: ("#9FE3F2", "#2C9DB8"), 8: ("#9FE3F2", "#2C9DB8"), 9: ("#B6D4FF", "#8A63F0"), 10: ("#FF9A6B", "#E0245E")}


def tier_badge(tier, size=34):
    """A hexagon with the league tier, bronze at the bottom up to a bright top tier."""
    try:
        t = max(1, min(10, int(float(tier))))
    except (TypeError, ValueError):
        return None
    a, b = TIER_COLORS[t]
    gid = f"t{t}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 40 40">'
            f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient></defs>'
            f'<path d="M20 2.5 35 11v18L20 37.5 5 29V11z" fill="url(#{gid})" stroke="#1b1f27" stroke-opacity=".45" stroke-width="1.6" stroke-linejoin="round"/>'
            f'<path d="M20 7 31 13.3v13.4L20 33 9 26.7V13.3z" fill="none" stroke="#fff" stroke-opacity=".45" stroke-width="1"/>'
            f'<text x="20" y="25.5" text-anchor="middle" font-family="Rajdhani,Arial,sans-serif" font-weight="800" font-size="{14 if t < 10 else 12}" fill="#1b1f27">{t}</text></svg>')


# ------------------------------------------------------------------ header art: speed streaks, a track curve and a chequered corner, drawn in white/black alpha so it sits on any team colour
def hero_art():
    streaks = "".join(f'<path d="M{x} 260 L{x + 150} -20" stroke="#fff" stroke-opacity="{o}" stroke-width="{w}"/>'
                      for x, o, w in [(380, .10, 26), (470, .06, 10), (560, .12, 34), (690, .07, 12), (780, .10, 22), (900, .06, 40), (1010, .09, 14), (1100, .07, 28)])
    checks = "".join(f'<rect x="{1180 - c * 20}" y="{r * 20}" width="20" height="20" fill="#000" fill-opacity=".20"/>' for r in range(2) for c in range(8) if (r + c) % 2 == 0)
    track = ('<path d="M-20 214 C 160 214 190 120 330 120 S 520 190 640 150 S 860 70 1010 96 S 1170 170 1230 150" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width="3" stroke-dasharray="2 12" stroke-linecap="round"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 240" preserveAspectRatio="xMaxYMid slice">{streaks}{track}{checks}</svg>')


# ------------------------------------------------------------------ empty-state pictures (accent comes from the team theme)
def empty_svg(kind, accent="#E10600"):
    ink = "currentColor"
    if kind == "locked":
        body = (f'<rect x="58" y="52" width="44" height="36" rx="7" fill="{accent}" fill-opacity=".18" stroke="{ink}" stroke-width="3"/>'
                f'<path d="M66 52V42a14 14 0 0 1 28 0v10" fill="none" stroke="{ink}" stroke-width="3" stroke-linecap="round"/>'
                f'<circle cx="80" cy="68" r="4.5" fill="{accent}"/><path d="M80 72v8" stroke="{accent}" stroke-width="3.5" stroke-linecap="round"/>')
    elif kind == "beta":
        body = (f'<path d="M72 26h16M75 26v22L58 80a7 7 0 0 0 6 10h32a7 7 0 0 0 6-10L85 48V26" fill="{accent}" fill-opacity=".14" stroke="{ink}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
                f'<path d="M64 72h32" stroke="{accent}" stroke-width="3" stroke-linecap="round"/><circle cx="74" cy="60" r="2.6" fill="{accent}"/><circle cx="86" cy="66" r="3.4" fill="{accent}"/>'
                f'<path d="M104 30v-14M104 16h16l-4 5 4 5h-16" fill="none" stroke="{ink}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    elif kind == "search":
        body = (f'<circle cx="72" cy="52" r="26" fill="{accent}" fill-opacity=".14" stroke="{ink}" stroke-width="3"/><path d="m92 72 24 24" stroke="{ink}" stroke-width="5" stroke-linecap="round"/>'
                f'<path d="M62 52h20" stroke="{accent}" stroke-width="3" stroke-linecap="round" stroke-dasharray="4 4"/>')
    elif kind == "chart":
        body = (f'<path d="M34 90h92M40 90V30" stroke="{ink}" stroke-width="3" stroke-linecap="round"/>'
                f'<rect x="52" y="64" width="14" height="26" rx="3" fill="none" stroke="{ink}" stroke-width="2.6" stroke-dasharray="4 4"/>'
                f'<rect x="76" y="46" width="14" height="44" rx="3" fill="none" stroke="{ink}" stroke-width="2.6" stroke-dasharray="4 4"/>'
                f'<rect x="100" y="56" width="14" height="34" rx="3" fill="{accent}" fill-opacity=".18" stroke="{accent}" stroke-width="2.6" stroke-dasharray="4 4"/>')
    else:  # "garage": an empty bay with a car outline
        body = (f'<path d="M26 92V46l54-24 54 24v46" fill="none" stroke="{ink}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
                f'<path d="M26 92h108" stroke="{ink}" stroke-width="3" stroke-linecap="round"/>'
                f'<path d="M48 84c0-9 5-14 12-16l8-9h24l10 9c8 1 14 6 14 16z" fill="{accent}" fill-opacity=".14" stroke="{accent}" stroke-width="2.6" stroke-dasharray="5 4" stroke-linejoin="round"/>'
                f'<circle cx="64" cy="86" r="6" fill="none" stroke="{accent}" stroke-width="2.6"/><circle cx="104" cy="86" r="6" fill="none" stroke="{accent}" stroke-width="2.6"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 110" width="150" height="103" role="img">{body}</svg>'


def favicon_svg():
    squares = "".join(f'<rect x="{29 + c * 8}" y="{13 + r * 8}" width="8" height="8" fill="#fff"/>' for r in range(3) for c in range(4) if (r + c) % 2 == 0)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#14161c"/>'
            '<path d="M-4 46 L 40 14 L 52 14 L 8 46z" fill="#E10600"/><path d="M6 54 L 44 28 L 50 28 L 14 54z" fill="#E10600" opacity=".55"/>'
            f'{squares}</svg>')
