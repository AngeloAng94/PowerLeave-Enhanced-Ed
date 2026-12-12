#!/usr/bin/env python3
"""Genera i loghi SVG di PowerLeave in frontend/public/brand/.

Fonte del disegno: il logo PowerLeave raster esistente (razzo blu + wordmark
POWERLEAVE verde + "by ANTHERA"), vettorializzato misurando le coordinate del
contorno. Allineamento alla famiglia Anthera:
  - marchio con il gradiente ufficiale Anthera #D6F3FC -> #6FC3F6 -> #2F82E0 -> #0E48B8
    (stessa direzione del marchio Anthera: dalla punta in alto verso la base);
  - wordmark geometrico a tratto, come il wordmark ANTHERA (nessun font);
  - firma "by ANTHERA" con il tracciato ufficiale del wordmark Anthera.

Uso:  python3 frontend/scripts/brand/build_logos.py
Nessuna dipendenza esterna. Per i PNG di fallback vedi render_png.js.
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "public", "brand"))

ANTHERA_STOPS = [(0, "#D6F3FC"), (0.28, "#6FC3F6"), (0.62, "#2F82E0"), (1, "#0E48B8")]

# --------------------------------------------------------------- marchio
# Contorni misurati sul raster originale (1536x1024), poi traslati.
# Ogni punto: (x, y, angolo). angolo=True -> spigolo, False -> curva morbida.
ORIGIN = (664, 186)

BODY = [  # corpo + aletta sinistra (un'unica sagoma, come nell'originale)
    (838, 193, 0), (852, 199, 0), (856, 213, 0), (855, 245, 0), (850, 275, 0),
    (840, 300, 0), (820, 329, 1), (800, 357, 0), (781, 379, 0), (763, 386, 0),
    (745, 381, 0), (728, 370, 0), (720, 362, 1), (700, 364, 0), (679, 365, 0),
    (672, 359, 1), (688, 336, 0), (708, 313, 0), (728, 300, 0), (738, 295, 1),
    (758, 262, 0), (782, 230, 0), (803, 206, 0), (822, 195, 0),
]
RIGHT_FIN = [
    (818, 331, 1), (824, 350, 0), (825, 367, 0), (820, 388, 0), (810, 410, 0),
    (803, 420, 0), (797, 418, 0), (786, 400, 0), (777, 383, 1),
]
FLAME = [
    (712, 381, 1), (760, 402, 1), (762, 408, 1), (740, 446, 1), (729, 441, 1),
    (700, 459, 1), (695, 456, 1), (694, 428, 1), (686, 419, 1), (705, 388, 1),
]
CORE = [  # ombra interna alla base del corpo (profondita', come il "core" Anthera)
    (720, 362, 1), (735, 341, 0), (760, 334, 0), (790, 343, 0), (806, 350, 1),
    (781, 379, 0), (763, 386, 0), (745, 381, 0), (728, 370, 0),
]


def _pt(p):
    return (p[0] - ORIGIN[0], p[1] - ORIGIN[1])


def smooth_path(points, closed=True):
    """Catmull-Rom -> Bezier cubiche; tangente nulla sugli spigoli."""
    pts = [_pt(p) for p in points]
    corner = [bool(p[2]) for p in points]
    n = len(pts)
    f = lambda v: ("%.1f" % v).rstrip("0").rstrip(".")
    d = ["M%s,%s" % (f(pts[0][0]), f(pts[0][1]))]
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        p0, p1 = pts[i - 1], pts[i]
        p2, p3 = pts[(i + 1) % n], pts[(i + 2) % n]
        t = 1 / 6
        if corner[i]:
            c1 = p1
        else:
            c1 = (p1[0] + (p2[0] - p0[0]) * t, p1[1] + (p2[1] - p0[1]) * t)
        if corner[(i + 1) % n]:
            c2 = p2
        else:
            c2 = (p2[0] - (p3[0] - p1[0]) * t, p2[1] - (p3[1] - p1[1]) * t)
        d.append("C%s,%s %s,%s %s,%s" % tuple(f(v) for v in (*c1, *c2, *p2)))
    return " ".join(d) + (" Z" if closed else "")


def gradient(gid, x1, y1, x2, y2, stops, opacity=None):
    op = "" if opacity is None else ' stop-opacity="%s"' % opacity
    s = "".join('<stop offset="%s" stop-color="%s"%s/>' % (o, c, op) for o, c in stops)
    return ('<linearGradient id="%s" x1="%s" y1="%s" x2="%s" y2="%s" '
            'gradientUnits="userSpaceOnUse">%s</linearGradient>' % (gid, x1, y1, x2, y2, s))


MARK_W, MARK_H = 200, 280


def mark_defs(p):
    return "".join([
        gradient(p + "body", 186, 4, 18, 196, ANTHERA_STOPS),
        gradient(p + "fin", 160, 140, 128, 236, [(0, "#6FC3F6"), (0.5, "#2F82E0"), (1, "#0E48B8")]),
        gradient(p + "flame", 96, 192, 26, 272, [(0, "#D6F3FC"), (0.45, "#6FC3F6"), (1, "#2F82E0")]),
        gradient(p + "core", 100, 150, 100, 200, [(0, "#0E48B8"), (1, "#0E48B8")]),
    ])


def mark_group(p):
    # Il tratto dello stesso colore arrotonda gli spigoli come nel disegno originale.
    def part(points, paint, extra=""):
        return ('<path d="%s" fill="url(#%s)" stroke="url(#%s)" stroke-width="5" '
                'stroke-linejoin="round"%s/>' % (smooth_path(points), paint, paint, extra))
    return "".join([
        part(FLAME, p + "flame"),
        part(BODY, p + "body"),
        '<path d="%s" fill="url(#%s)" opacity="0.38"/>' % (smooth_path(CORE), p + "core"),
        part(RIGHT_FIN, p + "fin"),
    ])


# -------------------------------------------------------------- wordmark
# Lettere geometriche a tratto su altezza 40 (stesso principio del wordmark
# ANTHERA: forme pure, spessore costante, spaziatura ampia).
CAP = 40.0
STROKE = 7.0
H = STROKE / 2
GAP = 7.0

GLYPHS = {
    # larghezza, tracciato (coordinate nel box della lettera)
    "P": (29, "M{h},{c2} V{h} H17 A8.75,8.75 0 0 1 17,{p1} H{h}"),
    "O": (40, "M20,{h} A16.5,16.5 0 1 1 19.99,{h} Z"),
    "W": (52, "M1,-6 L14,{c2} L26,6 L38,{c2} L51,-6"),
    "E": (26, "M26,{h} H{h} V{c1} H26 M{h},20 H23.5"),
    "R": (30, "M{h},{c2} V{h} H17 A8.75,8.75 0 0 1 17,{p1} H{h} M15,{p1} L29.5,{c2}"),
    "L": (24, "M{h},-4 V{c1} H24"),
    "A": (40, "M-1,{c2} L20,-2 L41,{c2} M8.5,28 H31.5"),
    "V": (40, "M-1,-6 L20,{c2} L41,-6"),
}


def glyph_path(ch, dx):
    w, tpl = GLYPHS[ch]
    d = tpl.format(h=H, c1=CAP - H, c2=CAP + 6, p1=2 * 8.75 + H)
    return w, '<path d="%s" transform="translate(%s 0)"/>' % (d, dx)


def wordmark(text="POWERLEAVE"):
    x, parts = 0.0, []
    for i, ch in enumerate(text):
        w, p = glyph_path(ch, x)
        parts.append(p)
        x += w + (GAP if i < len(text) - 1 else 0)
    return x, "".join(parts)


WORD_W, WORD_PATHS = wordmark()

with open(os.path.join(HERE, "anthera-wordmark.d")) as fh:
    ANTHERA_D = fh.read().strip()
ANTHERA_BOX = (467.0, 583.0, 601.6, 57.0)  # x, y, larghezza, altezza del tracciato ufficiale

# "by" a tratto sottile, stessa altezza x della firma
BY = ("M2,0 V22 M2,15 A7,7 0 1 0 16,15 A7,7 0 1 0 2,15 "
      "M21,8 L28.5,22 M36,8 L26,30")


# ------------------------------------------------------------ varianti
THEMES = {
    # sfondo scuro: wordmark verde luminoso, firma argento (come Anthera)
    "on-dark": {"word": [(0, "#86EFAC"), (1, "#22C55E")], "sign": "#C7D0DC", "by": "#94A3B8"},
    # sfondo chiaro: verde scuro leggibile (contrasto AA testo grande), firma navy
    "on-light": {"word": [(0, "#16A34A"), (1, "#15803D")], "sign": "#334155", "by": "#64748B"},
}


def svg(w, h, body, title, defs=""):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %s %s" width="%s" height="%s" '
            'role="img" aria-label="%s"><title>%s</title><defs>%s</defs>%s</svg>\n'
            % (w, h, w, h, title, title, defs, body))


def word_block(theme, p, x, y, scale, with_sign=True):
    """Wordmark + firma 'by ANTHERA'. Ritorna (larghezza, altezza, defs, corpo)."""
    t = THEMES[theme]
    defs = gradient(p + "word", 0, 0, 0, CAP, t["word"])
    defs += '<clipPath id="%sclip"><rect x="-2" y="0" width="%s" height="%s"/></clipPath>' % (
        p, WORD_W + 4, CAP)
    body = ('<g transform="translate(%s %s) scale(%s)"><g clip-path="url(#%sclip)" fill="none" '
            'stroke="url(#%sword)" stroke-width="%s" stroke-linejoin="miter" stroke-miterlimit="3">%s</g></g>'
            % (x, y, scale, p, p, STROKE, WORD_PATHS))
    height = CAP * scale
    if with_sign:
        sign_h = CAP * scale * 0.34          # firma alta ~1/3 del wordmark
        s = sign_h / ANTHERA_BOX[3]
        by_s = sign_h / 22                   # "b" alta quanto le maiuscole di ANTHERA
        sy = y + CAP * scale + CAP * scale * 0.42
        body += ('<g transform="translate(%s %s) scale(%s)" fill="none" stroke="%s" stroke-width="3.4" '
                 'stroke-linecap="round"><path d="%s"/></g>' % (x, sy, by_s, t["by"], BY))
        body += ('<g transform="translate(%s %s) scale(%s) translate(%s %s)"><path d="%s" fill="%s"/></g>'
                 % (x + 50 * by_s, sy, s, -ANTHERA_BOX[0], -ANTHERA_BOX[1], ANTHERA_D, t["sign"]))
        height = (sy + 30 * by_s) - y
    return WORD_W * scale, height, defs, body


def build():
    os.makedirs(OUT, exist_ok=True)
    files = {}

    # 1) solo marchio (va bene su fondo chiaro e scuro: gradiente pieno)
    files["powerleave-mark.svg"] = svg(MARK_W, MARK_H, mark_group("m-"), "PowerLeave", mark_defs("m-"))

    # 2) lockup orizzontale marchio + wordmark + firma, per header e login
    for theme in THEMES:
        p = "h-"
        mh = 96.0
        ms = mh / MARK_H
        mark = '<g transform="translate(0 0) scale(%s)">%s</g>' % (ms, mark_group(p))
        ww, wh, wdefs, wbody = word_block(theme, p, MARK_W * ms + 22, 18, 1.0)
        w = MARK_W * ms + 22 + ww + 2
        files["powerleave-logo-horizontal-%s.svg" % theme] = svg(
            round(w, 1), mh, mark + wbody, "PowerLeave by Anthera", mark_defs(p) + wdefs)

    # 3) logo verticale completo (marchio sopra, wordmark e firma sotto), per landing
    for theme in THEMES:
        p = "v-"
        ws = 0.9
        mh = 150.0
        ms = mh / MARK_H
        total_w = WORD_W * ws
        mark = '<g transform="translate(%s 0) scale(%s)">%s</g>' % (
            (total_w - MARK_W * ms) / 2, ms, mark_group(p))
        ww, wh, wdefs, wbody = word_block(theme, p, 0, mh + 26, ws)
        files["powerleave-logo-stacked-%s.svg" % theme] = svg(
            round(total_w, 1), round(mh + 26 + wh + 2, 1), mark + wbody, "PowerLeave by Anthera",
            mark_defs(p) + wdefs)

    # 4) favicon: marchio su tessera navy (leggibile a 16px nelle tab chiare e scure)
    fav = ('<rect width="64" height="64" rx="14" fill="#0E1428"/>'
           '<g transform="translate(9.5 4) scale(0.2)">%s</g>' % mark_group("f-"))
    files["favicon.svg"] = svg(64, 64, fav, "PowerLeave", mark_defs("f-"))

    for name, content in files.items():
        with open(os.path.join(OUT, name), "w") as fh:
            fh.write(content)
        print("scritto", os.path.relpath(os.path.join(OUT, name)))


if __name__ == "__main__":
    build()
