"""An original formula-style race car, drawn side-on as SVG, with one glowing zone per car part.
Each zone is a group marked data-z="<part name>" (the names match the sheet's car parts). The combo map lights them up.
No team or manufacturer artwork is used."""

# part -> category letter is in pll_logic.PART_CAT; zones are listed here so the map can say which parts have no zone
ZONES = ["Engine", "Compressor", "Launch Map", "Injectors", "Variable Intake",
         "Handling", "Anti-Roll", "Brake Discs", "Steering Rack", "Ride Height",
         "Aerodynamics", "Dynamic Wing", "Diffuser", "Bodywork", "Front Wing",
         "Reliability", "Impact", "Chassis", "Cooling", "ECU",
         "Tyre", "Fuel", "Mechanic", "Composure"]

CAR_SVG = r"""
<svg id="car" viewBox="0 36 680 176" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Formula car with glowing parts">
  <defs>
    <linearGradient id="bodyg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--body1)"/><stop offset="1" stop-color="var(--body2)"/></linearGradient>
  </defs>
  <!-- ground -->
  <path d="M30 200H650" stroke="var(--line)" stroke-width="2" stroke-linecap="round" stroke-dasharray="2 9"/>
  <!-- the car itself (neutral), drawn under the glowing zones -->
  <g class="base">
    <path d="M118 150 L134 114 L206 98 L262 90 L296 98 L324 108 L352 104 L450 124 L598 150 L598 160 L560 166 L300 166 L190 166 L126 160 Z" fill="url(#bodyg)" stroke="var(--line)" stroke-width="1.6" stroke-linejoin="round"/>
    <circle cx="170" cy="152" r="44" fill="var(--tyre)"/><circle cx="170" cy="152" r="27" fill="var(--rim)"/><circle cx="170" cy="152" r="7" fill="var(--tyre)"/>
    <circle cx="520" cy="160" r="36" fill="var(--tyre)"/><circle cx="520" cy="160" r="22" fill="var(--rim)"/><circle cx="520" cy="160" r="6" fill="var(--tyre)"/>
    <path d="M330 100 q16 -4 30 4 l-4 8 h-26z" fill="var(--tyre)" opacity=".85"/>
  </g>

  <!-- ENGINE -->
  <g class="z" data-z="Engine"><path d="M150 140 L176 110 L214 98 L270 92 L272 140 Z"/></g>
  <g class="z" data-z="Compressor"><circle cx="226" cy="124" r="13"/><path d="M226 124 m0 -8 a8 8 0 0 1 8 8 M226 124 m8 0 a8 8 0 0 1 -8 8 M226 124 m0 8 a8 8 0 0 1 -8 -8 M226 124 m-8 0 a8 8 0 0 1 8 -8" class="ln"/></g>
  <g class="z" data-z="Injectors"><rect x="246" y="110" width="5" height="22" rx="2"/><rect x="255" y="110" width="5" height="22" rx="2"/><rect x="264" y="110" width="5" height="22" rx="2"/></g>
  <g class="z" data-z="Launch Map"><rect x="122" y="102" width="32" height="26" rx="6"/><circle cx="131" cy="110" r="2.4" class="dot"/><circle cx="145" cy="110" r="2.4" class="dot"/><circle cx="138" cy="120" r="2.4" class="dot"/></g>
  <g class="z" data-z="Variable Intake"><path d="M230 64 L262 62 L268 90 L226 92 Z"/><path d="M236 72 h26" class="ln"/></g>

  <!-- RELIABILITY -->
  <g class="z" data-z="Cooling"><path d="M276 116 l8 -3 v26 l-8 2z"/><path d="M287 112 l7 -2 v26 l-7 2z"/></g>
  <g class="z" data-z="Chassis"><path d="M326 110 L352 106 L450 126 L452 144 L326 144 Z"/></g>
  <g class="z" data-z="ECU"><rect x="338" y="124" width="24" height="13" rx="3"/><path d="M344 130h12" class="ln"/></g>
  <g class="z" data-z="Impact"><path d="M452 126 L598 151 L598 160 L452 150 Z"/></g>
  <g class="z" data-z="Reliability"><path d="M328 90 Q348 62 376 90" class="lnw"/><path d="M376 90 L380 110" class="lnw"/></g>

  <!-- PIT -->
  <g class="z" data-z="Fuel"><path d="M296 102 L322 106 L322 144 L296 144 Z"/><path d="M302 114h14M302 124h14" class="ln"/></g>
  <g class="z" data-z="Composure"><circle cx="346" cy="94" r="12"/><path d="M350 90 h10 v8 h-10z" class="ln"/></g>
  <g class="z" data-z="Tyre"><circle cx="170" cy="152" r="44" class="ring"/><circle cx="520" cy="160" r="36" class="ring"/></g>
  <g class="z" data-z="Mechanic"><path d="M52 190 L82 160 a10 10 0 1 1 8 8 L60 198 a4 4 0 0 1 -8 -8z" class="lnw"/></g>

  <!-- HANDLING -->
  <g class="z" data-z="Handling"><path d="M452 140 L520 160 M452 150 L520 160 M192 132 L170 152 M206 144 L170 152" class="lnw"/></g>
  <g class="z" data-z="Anti-Roll"><path d="M446 128 v28 h16 v-28" class="lnw"/></g>
  <g class="z" data-z="Brake Discs"><circle cx="170" cy="152" r="17"/><circle cx="520" cy="160" r="14"/></g>
  <g class="z" data-z="Steering Rack"><ellipse cx="376" cy="104" rx="5" ry="11" transform="rotate(20 376 104)"/><path d="M372 112 L394 124" class="lnw"/></g>
  <g class="z" data-z="Ride Height"><path d="M130 176 H590" class="lnw"/><path d="M310 168 v14 M306 172 l4 -4 4 4 M306 178 l4 4 4 -4" class="ln"/></g>

  <!-- AERO -->
  <g class="z" data-z="Aerodynamics"><path d="M92 74 C190 36 330 40 420 92 S560 118 640 124" class="flow"/><path d="M92 90 C190 58 320 58 400 104 S540 132 640 140" class="flow"/></g>
  <g class="z" data-z="Dynamic Wing"><rect x="98" y="52" width="7" height="58" rx="2"/><path d="M98 62 L154 56 L156 66 L98 72Z"/><path d="M98 80 L152 74 L154 84 L98 90Z"/><path d="M128 90 L136 120" class="lnw"/></g>
  <g class="z" data-z="Diffuser"><path d="M104 178 L192 168 L196 156 L126 150 Z"/></g>
  <g class="z" data-z="Bodywork"><path d="M296 146 L452 148 L462 168 L300 168 Z"/></g>
  <g class="z" data-z="Front Wing"><path d="M548 172 L626 176 L626 184 L548 182 Z"/><rect x="616" y="160" width="6" height="26" rx="2"/></g>
</svg>
"""
