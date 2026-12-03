"""working.py: draws Galaxia's mark for an actor at work -- a gold sun in the middle (the logo's bright core, the
gatherer) with a comet going round it, its colour running through the robots' three (pink, sky, teal) and its tail
the colours it just had, so the tail draws the orbit -- and writes it where it is used:

- frontend/packages/tokens/working.css: `--orbit`, the picture that moves, and `--orbit-still`, the same at rest (for
  reduced motion), as CSS variables. The page (frontend/compositor) and the panels that show an actor at work (Sidebar,
  Monitor, Chat) load that sheet after the theme's and draw it, each in its own places, a box 1em square.

It moves itself: an SVG animation (SMIL) in the picture, not a turn the page gives it, so the page needs no clock for
it. A browser draws every copy of one picture from one document, so all of them go round in step: on the page, in a
panel and across panels (their frames on 127.0.0.1's ports, one site to it).

    python3 application_layer/server/art/working.py
"""

import os
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.join(HERE, "..", "..", "..", "frontend", "packages", "tokens", "working.css")

PINK, SKY, TEAL = "#f472b6", "#38bdf8", "#14b8a6"  # the robots' colours (avatars/kit.py's main shades)
SUN, SUN_LIGHT, SUN_EDGE = "#fbbf24", "#fde68a", "#d97706"  # the logo's core: yellow's main, light and a deeper edge
C = 12  # the middle of the 24-square picture
SUN_R = 4.4  # the sun's radius
ORBIT = 8.6  # the comet's distance from the sun
TURN = 1.4  # seconds a turn
HUES = 2 * TURN  # seconds the comet's colour takes round the three: pink, sky, teal, back to pink
COMET_R = 3.0  # the comet's head
TAIL = 13  # dots in its tail, behind the head...
STEP = 10  # ...this many degrees apart, each smaller and fainter than the one before


def f(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


def sun():
    return (
        f"<circle cx='{C}' cy='{C}' r='{f(SUN_R + 1.2)}' fill='{SUN}' opacity='.3'/>"
        f"<circle cx='{C}' cy='{C}' r='{f(SUN_R)}' fill='{SUN}' stroke='{SUN_EDGE}' stroke-width='.9'/>"
        f"<circle cx='{f(C - SUN_R * 0.32)}' cy='{f(C - SUN_R * 0.32)}' r='{f(SUN_R * 0.34)}' fill='{SUN_LIGHT}'/>"
    )


def tail():
    """The comet, head last (on top): (degrees behind the head, radius, opacity, seconds behind the head's colour)."""
    dots = []
    for i in range(TAIL, 0, -1):
        k = 1 - i / TAIL
        dots.append((i * STEP, 0.9 + 2.0 * k, 0.15 + 0.7 * k, i * STEP / 360 * TURN))
    return dots + [(0, COMET_R, 1, 0.0)]


def colour_at(t):
    """The comet's colour `t` seconds into HUES: from each of the three to the next, evenly."""
    hues = [PINK, SKY, TEAL, PINK]
    at = (t % HUES) / HUES * 3
    i, k = int(at), at - int(at)
    a, b = hues[i], hues[i + 1]
    mix = [round(int(a[j:j + 2], 16) * (1 - k) + int(b[j:j + 2], 16) * k) for j in (1, 3, 5)]
    return "#" + "".join(f"{v:02x}" for v in mix)


def dot(behind, r, opacity, paint):
    return (
        f"<g transform='rotate({f(-behind)} {C} {C})'><circle cx='{C}' cy='{f(C - ORBIT)}' r='{f(r)}' "
        f"opacity='{f(opacity)}' {paint}</circle></g>"
    )


def moving():
    """The comet going round, once every TURN; each dot's colour running round the three, as the head's was when it
    was where that dot is."""
    dots = []
    for behind, r, opacity, lag in tail():
        begin = -((HUES - lag) % HUES) or 0  # (0, not -0)
        dots.append(dot(behind, r, opacity, (
            f"fill='{PINK}'><animate attributeName='fill' values='{PINK};{SKY};{TEAL};{PINK}' "
            "keyTimes='0;0.333;0.667;1' "
            f"dur='{f(HUES)}s' begin='{f(begin)}s' repeatCount='indefinite'/>"
        )))
    return (
        f"<g><animateTransform attributeName='transform' type='rotate' from='0 {C} {C}' to='360 {C} {C}' "
        f"dur='{f(TURN)}s' repeatCount='indefinite'/>{''.join(dots)}</g>"
    )


def still():
    """The comet at the top, as the moving one starts: its tail the colours it had."""
    return "".join(dot(behind, r, opacity, f"fill='{colour_at(-lag)}'>") for behind, r, opacity, lag in tail())


def picture(comet):
    return f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'>{sun()}{comet}</svg>"


def uri(svg):
    return "data:image/svg+xml," + quote(svg, safe="/:=' ,.-()")


def sheet():
    return f"""/* AN ACTOR AT WORK, Galaxia's mark for it: a gold sun, the logo's core (the gatherer), with a comet
   going round it, its colour running through the robots' (pink, sky, teal) and its tail the colours it just had.
   Written by application_layer/server/art/working.py (draw it there, not here). Where an actor is at work, each place
   draws var(--orbit) in a box 1em square, and var(--orbit-still) instead under reduced motion. It moves itself (an
   animation in the picture), so every copy, on the page and in its panels, goes round in step. */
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
