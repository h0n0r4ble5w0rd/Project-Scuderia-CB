"""An original top-down formula car, drawn as SVG in the look of the game's garage screen (white and blue livery, four grey tyre slots,
front and rear wings), and where each part's pin sits on it. combo_visual adds one numbered pin per part at PIN_POS. Names match the sheet's car parts.
Nothing here copies a real team or manufacturer. The car faces right."""

_SVG = r"""
<svg id="car" viewBox="0 0 700 320" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Formula car seen from above with one pin per part">
  <defs>
    <linearGradient id="cb" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="__B1__"/><stop offset="1" stop-color="__B2__"/></linearGradient>
    <linearGradient id="cw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="__W1__"/><stop offset=".5" stop-color="#FFFFFF"/><stop offset="1" stop-color="__W2__"/></linearGradient>
    <linearGradient id="cf" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="__F1__"/><stop offset="1" stop-color="__F2__"/></linearGradient>
  </defs>
  <ellipse cx="360" cy="176" rx="290" ry="50" fill="#000" opacity=".28"/>
  <!-- tyre slots: four grey boxes, a dot in each -->
  <g fill="#1b2029" stroke="#3a4250" stroke-width="2">
    <rect x="150" y="16" width="104" height="76" rx="10"/><rect x="150" y="228" width="104" height="76" rx="10"/>
    <rect x="462" y="20" width="102" height="70" rx="10"/><rect x="462" y="230" width="102" height="70" rx="10"/>
  </g>
  <g fill="#9aa3b2"><circle cx="202" cy="54" r="9"/><circle cx="202" cy="266" r="9"/><circle cx="513" cy="55" r="9"/><circle cx="513" cy="265" r="9"/></g>
  <!-- rear wing -->
  <rect x="28" y="40" width="58" height="14" rx="5" fill="#12161d"/><rect x="28" y="266" width="58" height="14" rx="5" fill="#12161d"/>
  <rect x="40" y="52" width="36" height="216" rx="7" fill="url(#cf)"/><rect x="55" y="68" width="7" height="184" rx="3.5" fill="__SLOT__"/>
  <!-- body -->
  <path d="M84 132L188 118C236 100 300 96 352 108C392 118 424 134 474 146L640 154L664 160L640 166L474 174C424 186 392 202 352 212C300 224 236 220 188 202L84 188Z" fill="url(#cw)" stroke="__EDGE__" stroke-width="2"/>
  <path d="M94 142L190 134L330 134L470 152L640 158L470 168L330 186L190 186L94 178Z" fill="none"/>
  <path d="M110 160H650" stroke="__ST__" stroke-width="9" opacity=".95"/><path d="M110 160H650" stroke="__HI__" stroke-width="2.5"/>
  <path d="M186 124C250 118 320 126 392 140M186 196C250 202 320 194 392 180" fill="none" stroke="__SP__" stroke-width="7" stroke-linecap="round"/>
  <path d="M186 140L300 150M186 180L300 170" stroke="__HI__" stroke-width="2.5" fill="none"/>
  <path d="M120 140C220 122 330 120 470 150L470 158C330 134 220 138 120 150Z" fill="#fff" opacity=".55"/>
  <path d="M120 180C220 198 330 200 470 170L470 163C330 188 220 184 120 172Z" fill="__SP__" opacity=".12"/>
  <rect x="84" y="150" width="5" height="20" rx="2" fill="#ff4b4b"/>
  <!-- vents -->
  <g fill="none" stroke="#12161d" stroke-width="5" stroke-linecap="round"><path d="M276 108Q292 118 292 132"/><path d="M296 106Q312 118 312 134"/><path d="M276 212Q292 202 292 188"/><path d="M296 214Q312 202 312 186"/></g>
  <!-- cockpit and driver -->
  <circle cx="410" cy="160" r="30" fill="#12161d"/><circle cx="410" cy="160" r="21" fill="#E8EDF8"/><circle cx="410" cy="160" r="9" fill="__HI__"/>
  <rect x="428" y="153" width="38" height="14" rx="6" fill="#12161d"/>
  <!-- front wing -->
  <rect x="612" y="32" width="56" height="13" rx="5" fill="#12161d"/><rect x="612" y="275" width="56" height="13" rx="5" fill="#12161d"/>
  <rect x="622" y="44" width="36" height="232" rx="8" fill="url(#cf)"/><rect x="636" y="60" width="7" height="200" rx="3.5" fill="__SLOT__"/>
</svg>
"""

# part name -> (x, y) in the drawing's own units
PIN_POS = {
    "Dynamic Wing": (58, 160), "Diffuser": (104, 160), "Launch Map": (146, 160), "Engine": (190, 160),
    "Compressor": (228, 124), "Injectors": (228, 196), "Variable Intake": (268, 160),
    "Handling": (202, 54), "Anti-Roll": (202, 266),
    "ECU": (330, 160), "Cooling": (322, 112), "Bodywork": (322, 208), "Chassis": (372, 120), "Reliability": (372, 200),
    "Aerodynamics": (456, 126), "Ride Height": (456, 194), "Steering Rack": (492, 160), "Impact": (564, 160),
    "Brake Discs": (513, 55), "Front Wing": (640, 160),
}


# livery per team: B = wing and stripe blues, F = wing ends, W = body white, ST = centre stripe, HI = bright trim, SP = side stripes, SLOT = wing slot, EDGE = body outline
LIVERIES = {
    "Edge":    dict(B1="#0C7A3A", B2="#2ECC71", F1="#075A2A", F2="#1FA85A", SLOT="#04301A", ST="#14A04F", HI="#B6FFD2", SP="#0E8F43", W1="#F4FBF6", W2="#C6DDCF", EDGE="#9fc4ad"),
    "BMW":     dict(B1="#0E3FB8", B2="#2F6FE8", F1="#0B34A0", F2="#1F5FDB", SLOT="#0a1a4d", ST="#1d5ae0", HI="#5CC8FF", SP="#1d4fd0", W1="#F4F7FC", W2="#C9D3E6", EDGE="#9fb0d0"),
    "Ferrari": dict(B1="#A80000", B2="#E23030", F1="#7A0000", F2="#C41A1A", SLOT="#3A0000", ST="#D01F1F", HI="#FFD200", SP="#B80F0F", W1="#FBF5F4", W2="#E0C9C6", EDGE="#c9a09c"),
    "Snow":    dict(B1="#4FA8D8", B2="#9BD8F5", F1="#3A8FBF", F2="#7CC4EA", SLOT="#173F55", ST="#6EC0EA", HI="#FFFFFF", SP="#5BB3E0", W1="#FFFFFF", W2="#D6E6F0", EDGE="#a9c6d6"),
    "Carbon":  dict(B1="#3A3A3A", B2="#6A6A6A", F1="#8E1111", F2="#C21B1B", SLOT="#000000", ST="#D00000", HI="#FF6A6A", SP="#C00000", W1="#6A6E75", W2="#2B2D31", EDGE="#16181c"),
    "admin":   dict(B1="#1F5FDB", B2="#3A94FF", F1="#232C3A", F2="#3A465A", SLOT="#0C1016", ST="#D8232A", HI="#FFE9A8", SP="#E3B341", W1="#F6F8FA", W2="#B9C2CD", EDGE="#8B97A8"),
}


def car_svg(team="admin"):
    """The car drawing in a team's colours (Edge green, BMW blue, Ferrari red, Snow ice blue, Carbon black and red, admin the alliance crest: silver with blue, red and gold)."""
    out = _SVG
    for k, v in LIVERIES.get(team, LIVERIES["admin"]).items():
        out = out.replace(f"__{k}__", v)
    return out


CAR_SVG = car_svg("BMW")
