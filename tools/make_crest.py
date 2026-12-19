"""Draws the alliance crest as an SVG (assets/crest/pll_crest.svg). Every shape here is drawn from scratch as simple vector paths; no emblem image is copied or traced.

The crest borrows one idea from each team's emblem (Ferrari's is left out on purpose):
  Edge   - the platinum shield and its crown of spikes, with a small green gem (the green of its glyph)
  BMW    - the blue-and-black quartered octagon with a gold rim, in the front
  Carbon - red wings, one on each side of the octagon (the winged horse, simplified to feathers)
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


def wing(side):
    """Four feathers fanning up and out from behind the shield's side, like supporters. side = 1 (right) or -1 (left)."""
    feathers = []
    for ang, ln in ((-78, 112), (-56, 138), (-34, 142), (-12, 124), (10, 96)):
        feathers.append(f'<g transform="rotate({ang})"><path d="M0,0 C{ln * 0.30:.0f},-23 {ln * 0.78:.0f},-21 {ln},-3 C{ln * 0.78:.0f},15 {ln * 0.30:.0f},19 0,12 Z" fill="url(#wing)" stroke="{RED_DK}" stroke-width="2.5" stroke-linejoin="round"/></g>')
    return f'<g transform="translate({CX + side * 158} {CY - 2}) scale({side * 0.66:.2f} 0.66)">' + "".join(feathers) + "</g>"


def svg():
    shield = "M92,126 L146,72 L190,124 L256,36 L322,124 L366,72 L420,126 L420,300 C420,392 342,452 256,484 C170,452 92,392 92,300 Z"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="1024" height="1024" role="img" aria-label="Alliance crest">
<defs>
<linearGradient id="plat" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{PLAT_HI}"/><stop offset="0.5" stop-color="{PLAT_MID}"/><stop offset="1" stop-color="{PLAT_LO}"/></linearGradient>
<linearGradient id="wing" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{RED_DK}"/><stop offset="1" stop-color="{RED}"/></linearGradient>
<linearGradient id="blue" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BLUE}"/><stop offset="1" stop-color="{BLUE_HI}"/></linearGradient>
<linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{GOLD_HI}"/><stop offset="1" stop-color="{GOLD}"/></linearGradient>
<linearGradient id="gem" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GREEN_HI}"/><stop offset="1" stop-color="{GREEN}"/></linearGradient>
<clipPath id="shield"><path d="{shield}"/></clipPath>
<clipPath id="oct"><polygon points="{octagon(122)}"/></clipPath>
</defs>
{wing(1)}{wing(-1)}
<path d="{shield}" fill="url(#plat)" stroke="{PLAT_EDGE}" stroke-width="6" stroke-linejoin="round"/>
<path d="M104,138 L146,92 L188,140 L256,58 L324,140 L366,92 L408,138 L408,298 C408,380 338,436 256,466 C174,436 104,380 104,298 Z" fill="none" stroke="#FFFFFF" stroke-opacity="0.7" stroke-width="3"/>
<polygon points="{octagon(136)}" fill="{INK}" stroke="{PLAT_EDGE}" stroke-width="4" stroke-linejoin="round"/>
<g clip-path="url(#oct)">
<rect x="{CX - 140}" y="{CY - 140}" width="140" height="140" fill="url(#blue)"/>
<rect x="{CX}" y="{CY}" width="140" height="140" fill="url(#blue)"/>
<rect x="{CX}" y="{CY - 140}" width="140" height="140" fill="{INK}"/>
<rect x="{CX - 140}" y="{CY}" width="140" height="140" fill="{INK}"/>
</g>
<polygon points="{octagon(122)}" fill="none" stroke="url(#gold)" stroke-width="9" stroke-linejoin="round"/>
<g stroke="{ICE_DK}" stroke-width="11" stroke-linecap="round" opacity="0.9">{snowflake(66)}</g>
<g stroke="{ICE}" stroke-width="6" stroke-linecap="round">{snowflake(66)}</g>
<circle cx="{CX}" cy="{CY}" r="11" fill="{ICE}" stroke="{ICE_DK}" stroke-width="4"/>
<path d="M256,64 L272,90 L256,116 L240,90 Z" fill="url(#gem)" stroke="#0E7A49" stroke-width="3" stroke-linejoin="round"/>
</svg>
"""


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg())
    print("wrote", os.path.abspath(OUT))
