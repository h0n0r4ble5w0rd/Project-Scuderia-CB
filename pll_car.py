"""An original formula-style race car, drawn side-on as SVG, and where each part's pin sits on it.
The drawing is plain (no glow); combo_visual adds one numbered pin per part at PIN_POS. Names match the sheet's car parts.
Nothing here copies a real team or manufacturer."""

CAR_SVG = r"""
<svg id="car" viewBox="0 30 700 192" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Formula car with one pin per part">
  <defs>
    <linearGradient id="bg1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--body)" stop-opacity=".95"/><stop offset="1" stop-color="var(--body2)"/></linearGradient>
    <linearGradient id="bg2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--body)" stop-opacity=".6"/><stop offset="1" stop-color="var(--body2)" stop-opacity=".9"/></linearGradient>
  </defs>
  <path class="gnd" d="M40 212H670" stroke-width="2" stroke-linecap="round" stroke-dasharray="2 9"/>
  <g stroke-width="1.6" stroke-linejoin="round" class="shape">
    <!-- floor and diffuser -->
    <path d="M104 178H612L626 186H98Z" fill="url(#bg2)"/>
    <path d="M104 180L204 178L208 150L134 146Z" fill="url(#bg2)"/>
    <!-- rear wing -->
    <path d="M100 56L174 50L176 62L100 68Z" fill="url(#bg1)"/><path d="M100 76L162 72L164 82L100 88Z" fill="url(#bg1)"/>
    <path d="M126 88L142 140" class="line" stroke-width="5" stroke-linecap="round"/>
    <rect x="93" y="46" width="7" height="66" rx="2" fill="url(#bg1)"/>
    <!-- engine cover, airbox, gearbox -->
    <path d="M190 152L204 118L238 96L296 80L314 102L314 152Z" fill="url(#bg1)"/>
    <path class="soft" d="M250 98L270 60L302 58L306 102Z"/>
    <!-- monocoque and nose -->
    <path d="M300 152L312 114L352 106L372 84L400 84L414 108L470 124L560 152L612 166V180H300Z" fill="url(#bg1)"/>
    <!-- sidepod -->
    <path class="soft" d="M326 128L446 132L458 174H318Z"/>
    <!-- halo and driver -->
    <path class="line" d="M354 106Q378 64 412 104" stroke-width="4" stroke-linecap="round"/>
    <circle cx="384" cy="95" r="11" fill="url(#bg1)"/>
    <!-- front wing -->
    <path d="M566 180L650 184V194L566 192Z" fill="url(#bg1)"/><rect x="640" y="168" width="8" height="30" rx="2" fill="url(#bg1)"/>
  </g>
  <!-- wheels -->
  <circle cx="170" cy="158" r="44" class="tyre"/><circle cx="170" cy="158" r="27" class="rim"/><circle cx="170" cy="158" r="6" class="tyre"/>
  <circle cx="540" cy="168" r="34" class="tyre"/><circle cx="540" cy="168" r="21" class="rim"/><circle cx="540" cy="168" r="5" class="tyre"/>
</svg>
"""

# part name -> (x, y) in the drawing's own units
PIN_POS = {
    "Variable Intake": (278, 62), "Compressor": (255, 98), "Injectors": (232, 128), "Engine": (282, 134), "Launch Map": (200, 126),
    "Dynamic Wing": (132, 62), "Diffuser": (112, 166), "Aerodynamics": (450, 100), "Bodywork": (378, 152), "Front Wing": (612, 170),
    "Anti-Roll": (172, 158), "Handling": (292, 172), "Brake Discs": (540, 168), "Steering Rack": (506, 130), "Ride Height": (410, 194),
    "ECU": (298, 104), "Chassis": (330, 130), "Cooling": (414, 138), "Impact": (586, 148), "Reliability": (348, 176),
}
