"""
Generates the cartoon logos (SVG) for DCS Monitor Tool:
  logo_tool.svg     - tool logo (monitor + MFD screen with the three aircraft popping out)
  logo_discord.svg  - Discord server icon (round squadron-patch with the three aircraft in formation)
Aircraft are original chibi / "egg plane" drawings: A-10C, F-14, AH-64D.
Run:  python make_logos.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "#2b3138"          # outline colour
SW = 3.2                 # outline width

DEFS = f"""
<defs>
  <linearGradient id="gA10" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#eef1f4"/><stop offset="0.45" stop-color="#b4bcc4"/><stop offset="1" stop-color="#7a838c"/>
  </linearGradient>
  <linearGradient id="gA10d" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#a7b0b8"/><stop offset="1" stop-color="#6b747d"/>
  </linearGradient>
  <linearGradient id="gF14" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#f4f7fa"/><stop offset="0.5" stop-color="#c3cbd3"/><stop offset="1" stop-color="#8e979f"/>
  </linearGradient>
  <linearGradient id="gF14d" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#b5bec7"/><stop offset="1" stop-color="#7f8891"/>
  </linearGradient>
  <linearGradient id="gOlive" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#9aab66"/><stop offset="0.5" stop-color="#66753f"/><stop offset="1" stop-color="#3f4927"/>
  </linearGradient>
  <linearGradient id="gOlived" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#6c7b44"/><stop offset="1" stop-color="#363f20"/>
  </linearGradient>
  <linearGradient id="gGlass" x1="0" y1="0" x2="0.3" y2="1">
    <stop offset="0" stop-color="#f2fbff"/><stop offset="0.35" stop-color="#9cc8e6"/><stop offset="1" stop-color="#284a68"/>
  </linearGradient>
  <radialGradient id="gIntake" cx="40%" cy="45%" r="60%">
    <stop offset="0" stop-color="#5a626b"/><stop offset="1" stop-color="#15181b"/>
  </radialGradient>
  <linearGradient id="gBomb" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#9fae6e"/><stop offset="1" stop-color="#4f5c2e"/>
  </linearGradient>
  <linearGradient id="gMissile" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#b9c0c7"/>
  </linearGradient>
  <linearGradient id="gSky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#2f7fd6"/><stop offset="0.7" stop-color="#8cc8f2"/><stop offset="1" stop-color="#d6efff"/>
  </linearGradient>
  <linearGradient id="gBezel" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#4a5361"/><stop offset="1" stop-color="#1f242c"/>
  </linearGradient>
  <radialGradient id="gMfd" cx="50%" cy="45%" r="65%">
    <stop offset="0" stop-color="#14401f"/><stop offset="1" stop-color="#03100a"/>
  </radialGradient>
  <radialGradient id="gPatch" cx="50%" cy="35%" r="70%">
    <stop offset="0" stop-color="#7cc4f5"/><stop offset="0.75" stop-color="#2d78c8"/><stop offset="1" stop-color="#1b4f8f"/>
  </radialGradient>
  <filter id="soft" x="-20%" y="-20%" width="140%" height="160%">
    <feDropShadow dx="0" dy="6" stdDeviation="6" flood-color="#000" flood-opacity="0.35"/>
  </filter>
</defs>
"""

S = f'stroke="{OUT}" stroke-width="{SW}" stroke-linejoin="round" stroke-linecap="round"'
S2 = f'stroke="{OUT}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"'
PANEL = 'stroke="#000" stroke-opacity="0.22" stroke-width="1.6" fill="none" stroke-linecap="round"'
SHINE = 'fill="#fff" fill-opacity="0.45"'

# --------------------------------------------------------------------------- A-10C (nose left, ~420x260)
A10 = f"""
<g id="a10">
  <!-- far tail fin + far engine -->
  <rect x="372" y="32" width="34" height="112" rx="15" fill="url(#gA10d)" {S}/>
  <rect x="262" y="34" width="132" height="64" rx="32" fill="url(#gA10d)" {S}/>
  <!-- horizontal stabiliser -->
  <rect x="318" y="140" width="96" height="20" rx="10" fill="url(#gA10)" {S}/>
  <!-- fuselage -->
  <path d="M60 150 C60 98 120 70 200 72 C290 74 360 100 382 140 C392 166 362 190 300 197 C220 205 120 206 86 196 C66 189 60 172 60 150 Z" fill="url(#gA10)" {S}/>
  <path d="M200 76 C150 80 110 95 90 120" {PANEL}/>
  <path d="M250 120 L250 190 M300 118 L304 192" {PANEL}/>
  <ellipse cx="190" cy="105" rx="70" ry="12" {SHINE} transform="rotate(-6 190 105)"/>
  <!-- canopy -->
  <path d="M122 100 C124 58 156 40 184 40 C216 40 236 64 238 100 Z" fill="url(#gGlass)" {S}/>
  <circle cx="186" cy="74" r="15" fill="#3b4652"/>
  <path d="M172 72 Q186 58 200 72" fill="#5b6773"/>
  <path d="M150 54 C160 46 172 44 182 45" stroke="#fff" stroke-width="5" stroke-linecap="round" fill="none" opacity="0.85"/>
  <!-- near engine -->
  <rect x="240" y="50" width="146" height="74" rx="37" fill="url(#gA10)" {S}/>
  <ellipse cx="250" cy="87" rx="17" ry="34" fill="url(#gIntake)" {S}/>
  <ellipse cx="252" cy="87" rx="6" ry="13" fill="#7d868f"/>
  <path d="M300 54 L300 120 M350 56 L350 118" {PANEL}/>
  <ellipse cx="320" cy="64" rx="40" ry="7" {SHINE}/>
  <!-- near tail fin -->
  <rect x="380" y="58" width="34" height="116" rx="15" fill="url(#gA10)" {S}/>
  <!-- gun -->
  <rect x="14" y="152" width="52" height="26" rx="7" fill="#5d656d" {S}/>
  <ellipse cx="16" cy="165" rx="7" ry="13" fill="#3a4047" {S2}/>
  <g fill="#15181b"><circle cx="16" cy="158" r="2.6"/><circle cx="16" cy="165" r="2.6"/><circle cx="16" cy="172" r="2.6"/></g>
  <!-- shark mouth -->
  <path d="M64 158 Q112 170 168 158 Q148 199 96 200 Q68 194 64 178 Z" fill="#c62832" stroke="#1b1e22" stroke-width="3.5" stroke-linejoin="round"/>
  <path d="M68 160 L76 172 L84 163 L92 176 L101 165 L110 178 L119 166 L128 178 L137 165 L146 176 L155 162 L162 170 L166 160 Q112 172 68 160 Z" fill="#fff" stroke="#1b1e22" stroke-width="1.5" stroke-linejoin="round"/>
  <path d="M80 194 L86 184 L93 196 L101 184 L109 197 L117 185 L125 196 L133 183 L140 192 Q118 201 96 199 Q86 198 80 194 Z" fill="#fff" stroke="#1b1e22" stroke-width="1.5" stroke-linejoin="round"/>
  <!-- eye -->
  <path d="M86 128 Q104 112 128 124 Q108 140 86 128 Z" fill="#fff" stroke="#1b1e22" stroke-width="2.5"/>
  <circle cx="110" cy="126" r="6" fill="#1b1e22"/>
  <path d="M84 118 L128 112" stroke="#1b1e22" stroke-width="4" stroke-linecap="round"/>
  <!-- near wing -->
  <path d="M158 176 L302 170 Q322 172 318 188 L300 224 Q290 234 270 232 L182 216 Q156 210 158 176 Z" fill="url(#gA10)" {S}/>
  <ellipse cx="236" cy="190" rx="50" ry="6" {SHINE}/>
  <!-- bomb -->
  <g>
    <ellipse cx="236" cy="246" rx="38" ry="13" fill="url(#gBomb)" {S}/>
    <path d="M270 238 L288 232 L288 260 L270 254 Z" fill="#4f5c2e" {S2}/>
    <rect x="228" y="222" width="10" height="14" fill="#6b747d" {S2}/>
  </g>
</g>
"""

# --------------------------------------------------------------------------- F-14 (nose left, ~440x240)
F14 = f"""
<g id="f14">
  <!-- far fin -->
  <path d="M332 46 L364 42 L392 134 L330 136 Z" fill="url(#gF14d)" {S}/>
  <!-- fuselage -->
  <path d="M22 146 C26 120 80 86 170 80 C262 74 352 92 404 120 C426 132 422 164 398 172 C332 190 182 196 94 188 C48 182 20 166 22 146 Z" fill="url(#gF14)" {S}/>
  <!-- radome -->
  <path d="M22 146 C24 126 56 100 92 92 L96 187 C50 182 20 166 22 146 Z" fill="#8a939c" {S}/>
  <ellipse cx="200" cy="110" rx="80" ry="9" {SHINE}/>
  <path d="M150 96 L150 178 M330 106 L336 172" {PANEL}/>
  <!-- canopy (tandem) -->
  <path d="M104 96 C112 52 154 34 200 36 C246 38 270 62 278 94 Z" fill="url(#gGlass)" {S}/>
  <line x1="190" y1="38" x2="192" y2="95" stroke="{OUT}" stroke-width="3"/>
  <circle cx="156" cy="68" r="15" fill="#3b4652"/><circle cx="230" cy="68" r="15" fill="#3b4652"/>
  <path d="M142 66 Q156 52 170 66 M216 66 Q230 52 244 66" fill="#5b6773"/>
  <path d="M124 62 C136 50 156 44 172 44" stroke="#fff" stroke-width="5" stroke-linecap="round" fill="none" opacity="0.85"/>
  <!-- intake -->
  <path d="M204 118 L292 110 L304 152 L210 158 Z" fill="url(#gF14d)" {S}/>
  <path d="M204 118 L224 117 L228 156 L210 158 Z" fill="url(#gIntake)" {S2}/>
  <!-- missile -->
  <g>
    <rect x="150" y="196" width="120" height="18" rx="9" fill="url(#gMissile)" {S}/>
    <path d="M250 196 L268 184 L272 196 Z M250 214 L268 226 L272 214 Z" fill="#c3cbd3" {S2}/>
    <rect x="200" y="188" width="10" height="10" fill="#7f8891" {S2}/>
  </g>
  <!-- swept wing -->
  <path d="M236 148 L330 142 L424 206 Q430 218 414 217 L296 192 Z" fill="url(#gF14)" {S}/>
  <path d="M300 160 L392 205" {PANEL}/>
  <!-- tail -->
  <path d="M356 154 L432 166 Q438 176 428 177 L362 170 Z" fill="url(#gF14)" {S}/>
  <path d="M344 50 L378 46 L408 140 L340 142 Z" fill="url(#gF14)" {S}/>
  <path d="M352 64 L382 61 L388 82 L357 84 Z" fill="#2d5aa8" {S2}/>
  <path d="M372 58 L380 57" stroke="#fff" stroke-width="3" stroke-linecap="round"/>
  <!-- exhaust -->
  <ellipse cx="412" cy="146" rx="11" ry="18" fill="url(#gIntake)" {S}/>
</g>
"""

# --------------------------------------------------------------------------- AH-64D (nose left, ~440x290)
AH64 = f"""
<g id="ah64">
  <!-- tail boom, fin, tail rotor -->
  <path d="M246 140 L400 132 L404 154 L262 186 Z" fill="url(#gOlived)" {S}/>
  <path d="M378 86 L406 84 L418 166 L390 168 Z" fill="url(#gOlive)" {S}/>
  <path d="M362 162 L434 166 Q440 174 432 176 L364 172 Z" fill="url(#gOlive)" {S}/>
  <circle cx="404" cy="102" r="36" fill="#1b1e22" fill-opacity="0.16"/>
  <path d="M376 80 L432 124 M432 80 L376 124" stroke="#2a2f24" stroke-width="5" stroke-linecap="round"/>
  <circle cx="404" cy="102" r="6" fill="#3a4227" {S2}/>
  <!-- body -->
  <path d="M62 152 C62 106 120 76 200 78 C262 80 294 110 294 146 C294 182 252 202 192 204 C120 206 62 192 62 152 Z" fill="url(#gOlive)" {S}/>
  <ellipse cx="180" cy="98" rx="60" ry="8" {SHINE}/>
  <path d="M230 90 L236 196" {PANEL}/>
  <!-- engine nacelle -->
  <rect x="196" y="86" width="108" height="44" rx="22" fill="url(#gOlived)" {S}/>
  <ellipse cx="300" cy="108" rx="9" ry="16" fill="#1a1d14" {S2}/>
  <!-- stepped tandem canopy -->
  <path d="M84 134 C88 110 110 98 138 98 L152 98 L154 134 Z" fill="url(#gGlass)" {S}/>
  <path d="M146 110 C152 82 174 72 198 74 L212 76 L216 112 Z" fill="url(#gGlass)" {S}/>
  <circle cx="126" cy="118" r="11" fill="#3b4652"/><circle cx="186" cy="94" r="11" fill="#3b4652"/>
  <path d="M100 112 C108 104 118 101 128 101 M160 90 C166 82 176 78 186 78" stroke="#fff" stroke-width="4.5" stroke-linecap="round" fill="none" opacity="0.85"/>
  <!-- nose sensor turret -->
  <circle cx="64" cy="160" r="26" fill="#454b3a" {S}/>
  <circle cx="54" cy="152" r="8" fill="#1c2a3a" stroke="#0e1114" stroke-width="2"/>
  <circle cx="51" cy="149" r="2.6" fill="#bfe3ff"/>
  <circle cx="58" cy="172" r="6" fill="#1c2a3a" stroke="#0e1114" stroke-width="2"/>
  <!-- chin gun -->
  <circle cx="122" cy="206" r="11" fill="#3a3f33" {S2}/>
  <rect x="84" y="202" width="40" height="8" rx="4" fill="#2a2e24" {S2}/>
  <!-- stub wing + stores -->
  <rect x="150" y="152" width="112" height="18" rx="9" fill="url(#gOlive)" {S}/>
  <g>
    <rect x="152" y="176" width="58" height="32" rx="14" fill="url(#gOlived)" {S}/>
    <ellipse cx="154" cy="192" rx="5" ry="14" fill="#262b1b" {S2}/>
    <g fill="#111"><circle cx="154" cy="185" r="2"/><circle cx="154" cy="192" r="2"/><circle cx="154" cy="199" r="2"/></g>
    <rect x="176" y="166" width="8" height="12" fill="#3a4227" {S2}/>
  </g>
  <g>
    <rect x="222" y="178" width="46" height="10" rx="5" fill="#8b8f86" {S2}/>
    <rect x="222" y="192" width="46" height="10" rx="5" fill="#8b8f86" {S2}/>
    <rect x="240" y="166" width="8" height="12" fill="#3a4227" {S2}/>
  </g>
  <!-- main rotor -->
  <rect x="212" y="40" width="16" height="44" rx="6" fill="#3a4227" {S}/>
  <ellipse cx="220" cy="38" rx="206" ry="15" fill="#1b1e22" fill-opacity="0.15"/>
  <path d="M22 44 Q120 30 220 38 Q320 46 418 32" stroke="#2a2f24" stroke-width="7" stroke-linecap="round" fill="none"/>
  <path d="M70 30 Q150 40 220 38" stroke="#2a2f24" stroke-width="5" stroke-linecap="round" fill="none" opacity="0.5"/>
  <ellipse cx="220" cy="38" rx="14" ry="9" fill="#4a5332" {S2}/>
</g>
"""

AIRCRAFT = A10 + F14 + AH64


def use(id_, x, y, scale, flip=False, rot=0):
    """Place a drawn aircraft; (x, y) = position of its local origin. flip = face right."""
    if flip:
        return f'<use href="#{id_}" transform="translate({x} {y}) rotate({rot}) scale({-scale} {scale})"/>'
    return f'<use href="#{id_}" transform="translate({x} {y}) rotate({rot}) scale({scale})"/>'


def cloud(cx, cy, s, op=0.95):
    return (f'<g transform="translate({cx} {cy}) scale({s})" fill="#fff" fill-opacity="{op}">'
            '<ellipse cx="0" cy="0" rx="46" ry="20"/><circle cx="-22" cy="-10" r="20"/>'
            '<circle cx="8" cy="-20" r="26"/><circle cx="32" cy="-6" r="18"/></g>')


def svg(body, w=512, h=512):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
            f'{DEFS}<defs>{AIRCRAFT}</defs>{body}</svg>')


# --------------------------------------------------------------------------- tool logo
def mfd_button_row():
    out = []
    for i in range(5):
        f = 18 + i * 16
        out.append(f'<rect x="{f}" y="4" width="9" height="7" rx="2"/><rect x="{f}" y="109" width="9" height="7" rx="2"/>')
        out.append(f'<rect x="4" y="{f}" width="7" height="9" rx="2"/><rect x="109" y="{f}" width="7" height="9" rx="2"/>')
    return "".join(out)


TOOL = f"""
<g filter="url(#soft)">
  <!-- main monitor -->
  <rect x="40" y="70" width="350" height="236" rx="26" fill="url(#gBezel)" stroke="#11151a" stroke-width="5"/>
  <rect x="58" y="88" width="314" height="196" rx="12" fill="url(#gSky)"/>
  {cloud(120, 250, 0.9)}{cloud(300, 150, 0.7, 0.85)}{cloud(330, 262, 0.8)}
  <path d="M170 306 L260 306 L270 344 L160 344 Z" fill="#2a3038" stroke="#11151a" stroke-width="5" stroke-linejoin="round"/>
  <rect x="120" y="338" width="190" height="20" rx="10" fill="#353c46" stroke="#11151a" stroke-width="5"/>
  <circle cx="370" cy="296" r="4" fill="#7cf08f"/>
  <!-- MFD screen -->
  <g transform="translate(352 196)">
    <rect x="0" y="0" width="120" height="120" rx="16" fill="url(#gBezel)" stroke="#11151a" stroke-width="5"/>
    <rect x="16" y="16" width="88" height="88" rx="4" fill="url(#gMfd)"/>
    <g fill="#7b838d" stroke="#11151a" stroke-width="1.2">{mfd_button_row()}</g>
    <g stroke="#3fe36b" stroke-width="2" fill="none" opacity="0.8">
      <circle cx="60" cy="60" r="30"/><circle cx="60" cy="60" r="15"/>
      <path d="M60 22 L60 98 M22 60 L98 60" opacity="0.5"/>
    </g>
    <path d="M60 50 L54 66 L66 66 Z" fill="#3fe36b"/>
  </g>
</g>
<!-- aircraft popping out of the screens -->
{use('ah64', 300, 10, 0.42, rot=-4)}
{use('f14', 36, 104, 0.62, rot=-10)}
{use('a10', 8, 240, 0.5, rot=-4)}
"""

TOOL_TEXT = f"""
<g font-family="Segoe UI Black, Arial Black, Segoe UI, sans-serif" font-weight="900" text-anchor="middle"
   paint-order="stroke" stroke-linejoin="round">
  <text x="256" y="430" font-size="74" fill="#ffd23f" stroke="#1d2836" stroke-width="14">DCS</text>
  <text x="256" y="486" font-size="40" fill="#ffffff" stroke="#1d2836" stroke-width="11" letter-spacing="1">MONITOR TOOL</text>
</g>
"""

# --------------------------------------------------------------------------- Discord logo
STARS = "".join(
    f'<path d="M0 -9 L2.6 -2.8 L9 -2.8 L3.8 1.2 L5.8 7.6 L0 3.6 L-5.8 7.6 L-3.8 1.2 L-9 -2.8 L-2.6 -2.8 Z" '
    f'fill="#ffd23f" transform="rotate({a} 256 256) translate(256 30)"/>'
    for a in range(0, 360, 30))

DISCORD = f"""
<circle cx="256" cy="256" r="252" fill="#14294a"/>
{STARS}
<circle cx="256" cy="256" r="212" fill="url(#gPatch)" stroke="#ffd23f" stroke-width="8"/>
<clipPath id="inner"><circle cx="256" cy="256" r="208"/></clipPath>
<g clip-path="url(#inner)">
  {cloud(130, 380, 1.6)}{cloud(380, 400, 1.9)}{cloud(270, 455, 2.2)}{cloud(390, 150, 0.9, 0.8)}{cloud(110, 170, 0.7, 0.75)}
  <!-- speed lines -->
  <g stroke="#fff" stroke-opacity="0.75" stroke-width="5" stroke-linecap="round">
    <line x1="330" y1="232" x2="420" y2="214"/><line x1="350" y1="252" x2="430" y2="238"/>
    <line x1="300" y1="346" x2="380" y2="336"/><line x1="320" y1="364" x2="392" y2="356"/>
    <line x1="410" y1="120" x2="456" y2="114"/>
  </g>
</g>
<!-- formation: F-14 lead, A-10C and Apache wingmen -->
<g filter="url(#soft)">
  {use('ah64', 236, 92, 0.42, rot=-6)}
  {use('a10', 186, 268, 0.5, rot=-6)}
  {use('f14', 44, 176, 0.68, rot=-10)}
</g>
"""


def main():
    icon = f'<g transform="translate(0 73)">{TOOL}</g>'   # no text, artwork centred: for the .exe/window icon
    for name, body in (("logo_tool.svg", TOOL + TOOL_TEXT), ("logo_discord.svg", DISCORD), ("logo_icon.svg", icon)):
        with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
            f.write(svg(body))
    # one sheet with each aircraft on its own, for checking the drawings
    sheet = (use("a10", 20, 10, 1) + use("f14", 470, 10, 1) + use("ah64", 920, 0, 1))
    with open(os.path.join(HERE, "aircraft_sheet.svg"), "w", encoding="utf-8") as f:
        f.write(svg(f'<rect width="1380" height="320" fill="#d9ecfb"/>{sheet}', 1380, 320))
    print("written")


if __name__ == "__main__":
    main()
