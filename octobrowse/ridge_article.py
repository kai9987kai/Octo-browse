"""The two authored, self-contained pages used by the temporary Ridge Line walkthrough."""

from __future__ import annotations

from html import escape

from .ridge_lesson import chapters

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.64 'Segoe UI',sans-serif;
     --paper:#fffaf0;--ink:#122e30;--accent:#b04220;--muted:#5e6860;--border:#d9d7bb;
     --sky:#f2d493;--sun:#fff6cf;--range:#ccb274;--ridge:#739787;--forest:#235952;--base:#113c38;
     --car:#c64223}
body.late{--paper:#f5f6f2;--ink:#172d43;--accent:#7a4431;--muted:#4f6171;--border:#ced7de;
     --sky:#b5d9df;--sun:#ffefbe;--range:#7ba6b2;--ridge:#537c97;--forest:#295572;--base:#122e4a;
     --car:#e46239}
main,header,footer{max-width:44rem;margin:auto;padding-inline:clamp(1.1rem,6vw,3.5rem)}
header{padding-block:1.5rem 1.1rem}header div{display:flex;justify-content:space-between;gap:1rem}
header div,small,footer{font:700 .7rem/1.6 'Segoe UI',sans-serif;text-transform:uppercase;
                      letter-spacing:.15em;color:var(--muted)}
strong,small{color:var(--accent)}
h1,h2{font-family:Georgia,serif;line-height:1.08;font-weight:normal;letter-spacing:-.045em}
h1{font-size:clamp(2.8rem,12vw,5rem);margin:.68rem 0 .12rem}
h2{font-size:clamp(1.65rem,6vw,2.2rem);margin:.2rem 0 .65rem}
header span{font:italic 1.06rem Georgia,serif;color:var(--muted)}
svg{width:100%;height:auto;display:block;background:var(--sky)}
section{padding-block:1.85rem;border-bottom:1px solid var(--border)}
p{margin:.8em 0 .2em}p + p{padding-left:1rem;border-left:3px solid var(--accent)}
footer{padding-block:3rem 12rem}::selection{color:white;background:var(--forest)}
"""

# Inline geometry, with no scripts, fonts, linked files, interactive elements or image requests.
ART = """<svg viewBox="0 0 640 268" xmlns="http://www.w3.org/2000/svg" role="img"
aria-label="A small red funicular climbing past pine trees toward a sunlit ridge">
<circle cx="470" cy="73" r="44" fill="var(--sun)"/>
<path fill="var(--sun)" d="M49 58H184L144 55 119 49 92 56ZM325 91H414L375 85Z"/>
<path fill="var(--range)" d="M0 155L98 93 126 101 185 65 208 69 233 54 321 139 370 117
 397 123 507 76 588 110 640 75V268H0Z"/>
<path fill="var(--sun)" d="M173 73L185 65 208 69 233 54 262 82 235 66 220 81 215 71 202 77
 187 69ZM472 91L507 76 533 87 512 84 502 89 498 84Z"/>
<path fill="var(--ridge)" d="M0 61L42 80 83 87 199 141 255 151 323 187 640 250V268H0Z"/>
<path fill="var(--forest)" d="M0 212L177 195 312 147 431 121 533 77 598 63 640 37V268H0Z"/>
<path fill="var(--base)" d="M0 261L640 81V268H0Z"/>
<path stroke="var(--ink)" stroke-width="5" d="M-5 252L650 68"/>
<path stroke="var(--sun)" stroke-width="2" d="M-5 249L650 65"/>
<g transform="translate(326 156) rotate(-15.7)">
<rect x="-57" y="-42" width="114" height="39" rx="5" fill="var(--car)"/>
<path stroke="var(--ink)" stroke-width="5" d="M-59 -41H58M-52 -3H52"/>
<path stroke="var(--sun)" stroke-width="2" d="M-57 -13H57"/>
<path fill="var(--sun)" d="M-50 -35H-28V-19H-50ZM-22 -35H-3V-19H-22ZM3 -35H22V-19H3ZM28 -35H50V-19H28Z"/>
</g><g fill="var(--base)">TREES</g></svg>"""


def illustration() -> str:
    trees = []
    for x, y, height in ((0, 277, 151), (40, 270, 110), (68, 270, 134), (116, 274, 64),
                         (152, 272, 110), (489, 216, 83), (531, 197, 58), (574, 190, 97), (638, 160, 151)):
        trees.append(f'<path transform="translate({x} {y}) scale({height / 100:.2f})" '
                     'd="M0 -100L-14 -51H-8L-24 -14H-4V0H4V-14H24L8 -51H14Z"/>')
    return ART.replace("TREES", "".join(trees))


def article(number: int) -> str:
    sections = []
    for i, (title, lines) in enumerate(chapters(number), 1):
        paragraphs = "".join(f"<p>{escape(line)}</p>" for line in lines)
        sections.append(f'<section><small>Stop {i:02}</small><h2>{escape(title)}</h2>{paragraphs}</section>')
    body = "".join(sections)
    color = "early" if number <= 3 else "late"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ridge Line · Guide {number}</title><style>{STYLE}</style></head>
<body class="{color}"><header><div>Museum railway<strong>Edition 0{number}</strong></div>
<h1>Ridge Line</h1><span>A fictional field guide · Offline example</span></header>
{illustration()}<main>{body}</main><footer>Ridge Line / OctoBrowse · End of guide</footer></body></html>"""
