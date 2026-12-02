"""working.py: draws Galaxia's mark for an actor at work -- a small solar system seen tilted: a gold sun in the
middle (the logo's bright core, the gatherer) and the robots' three colours as planets, pink on a near orbit, sky and
teal on a far one, going round it, the near one faster, each passing behind the sun and then in front of it -- and
writes it where it is used:

- frontend/packages/tokens/working.css: `--orbit`, the picture that moves, and `--orbit-still`, the same at rest (for
  reduced motion), as CSS variables. The page (frontend/compositor) and the panels that show an actor at work (Sidebar,
  Monitor, Chat) load that sheet after the theme's and draw it, each in its own places, a box 1em square.

It moves itself: an SVG animation (SMIL) in the picture, not a turn the page gives it, so the page needs no clock for
it. A browser draws every copy of one picture from one document, so all of them go round in step: on the page, in a
panel and across panels (their frames on 127.0.0.1's ports, one site to it).

    python3 application_layer/server/art/working.py
"""

import math
import os
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.join(HERE, "..", "..", "..", "frontend", "packages", "tokens", "working.css")

PINK, SKY, TEAL = "#f472b6", "#38bdf8", "#14b8a6"  # the robots' colours (avatars/kit.py's main shades)
SUN, SUN_LIGHT, SUN_EDGE = "#fbbf24", "#fde68a", "#d97706"  # the logo's core: yellow's main, light and a deeper edge
RING = "#94a3b8"  # an orbit's line, half seen: grey enough for the light theme and the dark
C = 12  # the middle of the 24-square picture
TILT = -18  # degrees the system is turned: its orbits rise to the right
# the orbits, flat ellipses round the sun: (across, up and down, the planet's radius, its colour, seconds a turn,
# how far round it starts, as a share of a turn)
PLANETS = [
    (6.6, 2.5, 2.0, PINK, 1.2, 0.0),
    (10.4, 4.2, 2.2, SKY, 2.2, 0.35),
    (10.4, 4.2, 2.2, TEAL, 2.2, 0.85),
]


def f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def sun(r=3.0):
    return (
        f"<circle cx='{C}' cy='{C}' r='{f(r + 1.3)}' fill='{SUN}' opacity='.28'/>"
        f"<circle cx='{C}' cy='{C}' r='{f(r)}' fill='{SUN}' stroke='{SUN_EDGE}' stroke-width='.6'/>"
        f"<circle cx='{f(C - r * 0.3)}' cy='{f(C - r * 0.3)}' r='{f(r * 0.35)}' fill='{SUN_LIGHT}'/>"
    )


def rings():
    orbits = sorted({(rx, ry) for rx, ry, *_ in PLANETS})
    return "".join(
        f"<ellipse cx='{C}' cy='{C}' rx='{f(rx)}' ry='{f(ry)}' fill='none' stroke='{RING}' stroke-width='.7' "
        "opacity='.5'/>"
        for rx, ry in orbits
    )


def moving():
    """The planets going round: each along its ellipse, from its right end down (in front of the sun) to its left end
    and back over the top (behind it)."""
    out = []
    for rx, ry, r, colour, turn, start in PLANETS:
        path = f"M{f(C + rx)},{C} A{f(rx)},{f(ry)} 0 1,1 {f(C - rx)},{C} A{f(rx)},{f(ry)} 0 1,1 {f(C + rx)},{C}"
        out.append(
            f"<circle r='{f(r)}' fill='{colour}'><animateMotion path='{path}' dur='{f(turn)}s' "
            f"begin='{f(-start * turn)}s' repeatCount='indefinite'/></circle>"
        )
    return "".join(out)


def still():
    """The planets where they start (their places at time 0 of `moving`'s)."""
    out = []
    for rx, ry, r, colour, _, start in PLANETS:
        a = 2 * math.pi * start  # (by angle, not by length along the ellipse: near enough for a picture at rest)
        x, y = C + rx * math.cos(a), C + ry * math.sin(a)
        out.append(f"<circle cx='{f(x)}' cy='{f(y)}' r='{f(r)}' fill='{colour}'/>")
    return "".join(out)


def picture(planets):
    """The system: its orbits, then the planets twice over -- once under the sun, cut to the orbits' far half, and once
    over it, cut to their near half -- so a planet goes behind the sun and comes out in front of it."""
    half = lambda name, y: (  # noqa: E731
        f"<clipPath id='{name}'><rect x='-4' y='{y}' width='32' height='{C + 4}'/></clipPath>"
    )
    turned = f"rotate({TILT} {C} {C})"
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'>"
        f"<defs>{half('far', -4)}{half('near', C)}</defs>"
        f"<g transform='{turned}'>{rings()}<g clip-path='url(#far)'>{planets}</g></g>"
        f"{sun()}"
        f"<g transform='{turned}'><g clip-path='url(#near)'>{planets}</g></g>"
        "</svg>"
    )


def uri(svg):
    return "data:image/svg+xml," + quote(svg, safe="/:=' ,.-()")


def sheet():
    return f"""/* AN ACTOR AT WORK, Galaxia's mark for it: a small solar system seen tilted -- a gold sun, the logo's core
   (the gatherer), and the robots' colours (pink, sky, teal) as planets on two flat orbits, passing behind the sun and in
   front of it, the near one faster. Written by application_layer/server/art/working.py (draw it there, not here). Where
   an actor is at work, each place draws var(--orbit) in a box 1em square, and var(--orbit-still) instead under reduced
   motion. It moves itself (an animation in the picture), so every copy, on the page and in its panels, goes round in
   step. */
:root {{
  --orbit: url("{uri(picture(moving()))}");
  --orbit-still: url("{uri(picture(still()))}");
}}
"""


def main():
    with open(SHEET, "w") as fh:
        fh.write(sheet())
    print(f"wrote {os.path.relpath(SHEET)} ({os.path.getsize(SHEET)} bytes)")


if __name__ == "__main__":
    main()
