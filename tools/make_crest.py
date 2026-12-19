"""Draws the alliance crest as an SVG (assets/crest/pll_crest.svg). Every shape here is drawn from scratch as simple vector paths; no emblem image is copied or traced.

The crest borrows one idea from each team's emblem (Ferrari's is left out on purpose):
  Edge   - the platinum shield and its crown of spikes, with a small green gem (the green of its glyph)
  BMW    - the blue-and-black quartered octagon with a gold rim, in the front
  Carbon - two large swept-up red wings that frame the whole shield (the winged horse, reduced to its wings), and a carbon-fibre weave in the octagon's dark quarters
           with a thin red keyline inside the gold rim
  Snow   - the ice-blue six-armed snowflake in the centre

  python tools/make_crest.py                # writes the SVG
  rsvg-convert -w 1024 -h 1024 assets/crest/pll_crest.svg -o assets/crest/pll_crest_1024.png
"""
import math
import os

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "crest", "pll_crest.svg")

PLAT_HI, PLAT_MID, PLAT_LO, PLAT_EDGE = "#F6F8FA", "#DDE3EA", "#B9C2CD", "#7E8998"
BLUE, BLUE_HI, INK, GOLD, GOLD_HI = "#1F5FDB", "#3A94FF", "#10151D", "#D9A22B", "#F3CF6B"
RED, RED_DK = "#D8232A", "#8F151B"
ICE, ICE_DK = "#E8F7FF", "#7FD0F2"
GREEN, GREEN_HI = "#19B26B", "#8BF0A8"
CX, CY = 256, 262


def octagon(r, rot=22.5):
    return " ".join(f"{CX + r * math.cos(math.radians(rot + 45 * k)):.2f},{CY + r * math.sin(math.radians(rot + 45 * k)):.2f}" for k in range(8))


def snowflake(r):
    """Six arms, each with two short side branches, as round-capped strokes."""
    parts = []
    for k in range(6):
        a = math.radians(60 * k - 90)
        ux, uy = math.cos(a), math.sin(a)
        ex, ey = CX + r * ux, CY + r * uy
        parts.append(f'<line x1="{CX}" y1="{CY}" x2="{ex:.1f}" y2="{ey:.1f}"/>')
        for f, ln in ((0.50, 0.27), (0.74, 0.19)):
            bx, by = CX + r * f * ux, CY + r * f * uy
            for s in (-1, 1):
                b = a + s * math.radians(52)
                parts.append(f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{bx + r * ln * math.cos(b):.1f}" y2="{by + r * ln * math.sin(b):.1f}"/>')
    return "".join(parts)


def feather(angle, length, width, fill, stroke):
    """One tapered feather from the shoulder (0,0), pointing along `angle` degrees, with a lighter centre vein."""
    L, w = length, width
    body = f"M0,0 C{L * 0.22:.1f},{-w:.1f} {L * 0.66:.1f},{-w * 0.95:.1f} {L},0 C{L * 0.68:.1f},{w * 0.55:.1f} {L * 0.24:.1f},{w * 0.62:.1f} 0,{w * 0.25:.1f} Z"
    vein = f"M{L * 0.10:.1f},{-w * 0.05:.1f} Q{L * 0.55:.1f},{-w * 0.22:.1f} {L * 0.93:.1f},-0.5"
    return (f'<g transform="rotate({angle})"><path d="{body}" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="{vein}" fill="none" stroke="#FFB0A8" stroke-opacity="0.55" stroke-width="2.2" stroke-linecap="round"/></g>')


def wing(side):
    """A big swept-up wing in two rows of feathers (darker row behind, brighter row in front), rising from behind the shield's shoulder.
    side = 1 (right) or -1 (left). Coordinates are the canvas's own; the shoulder sits at the shield's edge."""
    back = [(-84, 176, 30), (-66, 188, 32), (-48, 176, 31), (-30, 156, 29), (-12, 132, 27), (6, 108, 25)]
    front = [(-76, 146, 29), (-56, 150, 30), (-37, 138, 28), (-19, 118, 26), (-2, 96, 24), (15, 74, 22)]
    inner = "".join(feather(a, l, w, "url(#wingdark)", RED_DK) for a, l, w in back) + "".join(feather(a, l, w, "url(#wing)", RED_DK) for a, l, w in front)
    return f'<g transform="translate({256 + side * 132} 240) scale({side * 0.86:.2f} 0.86)">{inner}</g>'


def weave():
    """Twill carbon-fibre fill for the octagon's dark quarters: dark base, two offset lighter squares per cell, drawn diagonally."""
    return (f'<pattern id="weave" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="14" height="14" fill="#0C1016"/><rect x="0" y="0" width="7" height="7" fill="#232C3A"/><rect x="7" y="7" width="7" height="7" fill="#1A2230"/>'
            f'<rect x="0" y="0" width="7" height="2.2" fill="#3A465A" opacity="0.7"/><rect x="7" y="7" width="7" height="2.2" fill="#2E394B" opacity="0.7"/></pattern>')


def svg():
    shield = "M92,126 L146,72 L190,124 L256,36 L322,124 L366,72 L420,126 L420,300 C420,392 342,452 256,484 C170,452 92,392 92,300 Z"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="1024" height="1024" role="img" aria-label="Alliance crest">
<defs>
<linearGradient id="plat" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{PLAT_HI}"/><stop offset="0.5" stop-color="{PLAT_MID}"/><stop offset="1" stop-color="{PLAT_LO}"/></linearGradient>
<linearGradient id="wing" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{RED_DK}"/><stop offset="0.55" stop-color="{RED}"/><stop offset="1" stop-color="#FF5A4F"/></linearGradient>
<linearGradient id="wingdark" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5E0E13"/><stop offset="1" stop-color="{RED_DK}"/></linearGradient>
{weave()}
<linearGradient id="blue" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BLUE}"/><stop offset="1" stop-color="{BLUE_HI}"/></linearGradient>
<linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{GOLD_HI}"/><stop offset="1" stop-color="{GOLD}"/></linearGradient>
<linearGradient id="gem" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GREEN_HI}"/><stop offset="1" stop-color="{GREEN}"/></linearGradient>
<clipPath id="shield"><path d="{shield}"/></clipPath>
<clipPath id="oct"><polygon points="{octagon(122)}"/></clipPath>
</defs>
{wing(1)}{wing(-1)}
<g transform="translate(38 36) scale(0.85)">
<path d="{shield}" fill="url(#plat)" stroke="{PLAT_EDGE}" stroke-width="6" stroke-linejoin="round"/>
<path d="M104,138 L146,92 L188,140 L256,58 L324,140 L366,92 L408,138 L408,298 C408,380 338,436 256,466 C174,436 104,380 104,298 Z" fill="none" stroke="#FFFFFF" stroke-opacity="0.7" stroke-width="3"/>
<polygon points="{octagon(136)}" fill="{INK}" stroke="{PLAT_EDGE}" stroke-width="4" stroke-linejoin="round"/>
<g clip-path="url(#oct)">
<rect x="{CX - 140}" y="{CY - 140}" width="140" height="140" fill="url(#blue)"/>
<rect x="{CX}" y="{CY}" width="140" height="140" fill="url(#blue)"/>
<rect x="{CX}" y="{CY - 140}" width="140" height="140" fill="url(#weave)"/>
<rect x="{CX - 140}" y="{CY}" width="140" height="140" fill="url(#weave)"/>
</g>
<polygon points="{octagon(114)}" fill="none" stroke="{RED}" stroke-width="3.5" stroke-linejoin="round"/>
<polygon points="{octagon(122)}" fill="none" stroke="url(#gold)" stroke-width="9" stroke-linejoin="round"/>
<g stroke="{ICE_DK}" stroke-width="11" stroke-linecap="round" opacity="0.9">{snowflake(66)}</g>
<g stroke="{ICE}" stroke-width="6" stroke-linecap="round">{snowflake(66)}</g>
<circle cx="{CX}" cy="{CY}" r="11" fill="{ICE}" stroke="{ICE_DK}" stroke-width="4"/>
<path d="M256,64 L272,90 L256,116 L240,90 Z" fill="url(#gem)" stroke="#0E7A49" stroke-width="3" stroke-linejoin="round"/>
</g>
</svg>
"""


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg())
    print("wrote", os.path.abspath(OUT))
