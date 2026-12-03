"""logo.py: draws Galaxia's mark -- a night sky, a rounded square, with a spiral galaxy in it: one bright core, the
gatherer, its three arms running out to the antennas of three robot actors (sky, pink, teal) floating round it, turned so
each antenna meets its arm -- with the avatars' own kit (avatars/kit.py: its palette, its kawaii face), and writes it
where it is used:

- frontend/compositor/src/app/logo.ts, between /*LOGO*/ and /*/LOGO*/: the mark in the page's top bar (the App draws it:
  src/app/Chrome.tsx); it brings its own sky, so it is the same on the light and dark themes, and a frame in the robots'
  colours round it, so it stands apart from a bar as dark as it;
- frontend/compositor/index.html, between <!--FAVICON--> and <!--/FAVICON-->: the same, framed, as the page's icon;
- frontend/compositor/public/icons/galaxia.svg: that icon, as a file;
- the app's icon, the sky the icon itself (no frame: the Dock's own edge is its), as pictures (PNG, drawn by a headless Chrome: $CHROME, else where it is
  installed): frontend/compositor/public/icons/, what the page's manifest names -- the icon a browser installs the page as an app
  with, as Chrome's "Install" does, and puts in the Dock or the task bar -- and frontend/desktop/icon.png, the desktop app's
  in the Dock, drawn as a macOS app's icon is (its rounded square inset, a shadow under it), with frontend/desktop/icon.icns,
  the same as its bundle's icon file (made by macOS's iconutil).

    python3 frontend/packages/ui/art/logo.py
"""

import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "avatars"))
from kit import CREAM, P, face, shine  # noqa: E402

ROOT = os.path.join(HERE, "..", "..", "..", "..")
PAGE = os.path.join(ROOT, "frontend", "compositor", "index.html")
MARK = os.path.join(ROOT, "frontend", "compositor", "src", "app", "logo.ts")
ICON = os.path.join(ROOT, "frontend", "compositor", "public", "icons", "galaxia.svg")
ICONS = os.path.join(ROOT, "frontend", "compositor", "public", "icons")
DESKTOP_ICON = os.path.join(ROOT, "frontend", "desktop", "icon.png")
DESKTOP_ICNS = os.path.join(ROOT, "frontend", "desktop", "icon.icns")

# the app's icons (the server's manifest names each, api/page.py): (file, how it is drawn, its size in pixels) --
# "tile", the sky to the canvas's edges, its corners rounded, for where an icon is shown as it is; "full", the sky square
# to its edges, the galaxy inside the middle 80% every mask keeps (a "maskable" icon: Chrome on macOS cuts it to the
# Dock's rounded square, Safari to its own)
APP_ICONS = [("galaxia-192.png", "tile", 192), ("galaxia-512.png", "tile", 512), ("galaxia-maskable-192.png", "full", 192),
             ("galaxia-maskable-512.png", "full", 512), ("apple-touch-icon.png", "full", 180)]

f = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")  # noqa: E731

NIGHT = "#1c1f48"  # the cut round each robot, so it stands apart from the sky behind it
YELLOW, PURPLE, BLUE = P("yellow"), P("purple"), P("blue")
ROUNDED = '<rect x=".5" y=".5" width="63" height="63" rx="14"/>'  # the sky's shape, as an app's icon is
SQUARE = '<rect width="64" height="64"/>'  # the sky to the edges, for a mask to cut


def robot(hue, kind):
    """A robot on the avatars' 64x64 canvas, no circle: its antenna, head, ear bolts, a cream screen, the face on it; and
    where its antenna's bulb is (the galaxy's arm ends there)."""
    p, s = P(hue), []
    if kind == "box":  # a square head
        s.append(f'<path d="M32 13.5 V7.5" stroke="{p.dark}" stroke-width="2.4" stroke-linecap="round"/>')
        s.append(f'<circle cx="32" cy="6.6" r="3.6" fill="{p.light}" stroke="{p.dark}" stroke-width="1.6"/>')
        s.append(f'<rect x="5.5" y="27" width="7" height="13" rx="3" fill="{p.dark}"/>'
                 f'<rect x="51.5" y="27" width="7" height="13" rx="3" fill="{p.dark}"/>')
        s.append(f'<rect x="10" y="13" width="44" height="40" rx="13" fill="{p.main}"/>')
        s.append(shine(19, 18.5, 4.6, 2.3))
        s.append(f'<rect x="16" y="22" width="32" height="24" rx="9" fill="{CREAM}"/>')
        s.append(face(32, 32.5, gap=7.6, r=2.6, cheek_dx=10.4, cheek_dy=4.2, mouth_dy=4))
        bulb = (32, 6.6)
    elif kind == "dome":  # a round head
        s.append(f'<path d="M32 14 V8" stroke="{p.dark}" stroke-width="2.4" stroke-linecap="round"/>')
        s.append(f'<circle cx="32" cy="6.6" r="3.6" fill="{p.light}" stroke="{p.dark}" stroke-width="1.6"/>')
        s.append(f'<ellipse cx="9.5" cy="34" rx="4" ry="6.5" fill="{p.dark}"/>'
                 f'<ellipse cx="54.5" cy="34" rx="4" ry="6.5" fill="{p.dark}"/>')
        s.append(f'<ellipse cx="32" cy="34" rx="23" ry="21" fill="{p.main}"/>')
        s.append(shine(20, 21, 5, 2.4))
        s.append(f'<ellipse cx="32" cy="35.5" rx="16.5" ry="12.5" fill="{CREAM}"/>')
        s.append(face(32, 34.5, gap=7, r=2.6, cheek_dx=10.2, cheek_dy=4, mouth_dy=4))
        bulb = (32, 6.6)
    else:  # "tv": a wide head, a short antenna on a little base, a cat's mouth
        s.append(f'<path d="M32 11 V6.6" stroke="{p.dark}" stroke-width="2.6" stroke-linecap="round"/>')
        s.append(f'<circle cx="32" cy="5.2" r="3.9" fill="{p.light}" stroke="{p.dark}" stroke-width="1.6"/>')
        s.append(f'<rect x="27.5" y="9.6" width="9" height="3.6" rx="1.5" fill="{p.dark}"/>')
        s.append(f'<circle cx="7.5" cy="34" r="4.2" fill="{p.dark}"/><circle cx="56.5" cy="34" r="4.2" fill="{p.dark}"/>')
        s.append(f'<rect x="8" y="12" width="48" height="42" rx="15" fill="{p.main}"/>')
        s.append(shine(18, 17.5, 4.6, 2.3))
        s.append(f'<rect x="15" y="22" width="34" height="25" rx="10" fill="{CREAM}"/>')
        s.append(face(32, 33, gap=8, r=2.6, cheek_dx=11, cheek_dy=4.2, mouth_dy=4, mouth="w"))
        bulb = (32, 5.2)
    return "".join(s), bulb


def cut(body):
    """`body` as a silhouette in the night's colour, a little fatter: drawn under a robot, it parts it from the sky."""
    plain = re.sub(r' (?:fill|stroke|stroke-width|stroke-linecap|stroke-linejoin|opacity)="[^"]*"', "", body)
    return re.sub(r"<(path|circle|ellipse|rect)\b",
                  rf'<\1 fill="{NIGHT}" stroke="{NIGHT}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"',
                  plain)


def placed(body, cx, cy, scale, turn):
    """A robot at (cx, cy), scaled and turned (degrees, clockwise): first its cut, then it."""
    at = f"translate({f(cx)} {f(cy)}) rotate({f(turn)}) scale({scale}) translate(-32 -32)"
    return f'<g transform="{at}">{cut(body)}</g><g transform="{at}">{body}</g>'


def on(point, cx, cy, scale, turn):
    """Where `point` of a robot's own canvas is, placed at (cx, cy), scaled and turned."""
    x, y, a = (point[0] - 32) * scale, (point[1] - 32) * scale, math.radians(turn)
    return cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)


def pt(r, deg):
    """The point `r` from the middle at `deg` (counterclockwise from the right, as on a clock face turned)."""
    a = math.radians(deg)
    return 32 + r * math.cos(a), 32 - r * math.sin(a)


def arm(r0, r1, a0, a1, w0, w1, n=48):
    """A spiral arm, tapering, as one filled shape: from radius r0 at a0 degrees (w0 wide) to r1 at a1 (w1 wide)."""
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        x, y = pt(r0 + (r1 - r0) * t, a0 + (a1 - a0) * t)
        u = min(1, t + 1e-3) if t < 1 else t - 1e-3  # a point beside it along the curve, for its normal
        xb, yb = pt(r0 + (r1 - r0) * u, a0 + (a1 - a0) * u)
        if u < t:
            xb, yb = 2 * x - xb, 2 * y - yb
        ln = math.hypot(xb - x, yb - y) or 1
        nx, ny, w = -(yb - y) / ln, (xb - x) / ln, w0 + (w1 - w0) * t
        left.append((x + nx * w / 2, y + ny * w / 2))
        right.append((x - nx * w / 2, y - ny * w / 2))
    return "M" + " L".join(f"{f(x)} {f(y)}" for x, y in left + right[::-1]) + "Z"


def sparkle(cx, cy, r, fill):
    """A four-pointed twinkle, `r` from its middle to a point."""
    k = r * .28
    return (f'<path d="M{f(cx)} {f(cy - r)} Q{f(cx + k)} {f(cy - k)} {f(cx + r)} {f(cy)} Q{f(cx + k)} {f(cy + k)} '
            f'{f(cx)} {f(cy + r)} Q{f(cx - k)} {f(cy + k)} {f(cx - r)} {f(cy)} Q{f(cx - k)} {f(cy - k)} {f(cx)} '
            f'{f(cy - r)}Z" fill="{fill}"/>')


# the robots, round the core: (hue, kind, where, degrees round from the right); each turned so its antenna points in
ROBOTS = (("teal", "tv", 270), ("pink", "box", 30), ("sky", "dome", 150))
R, SCALE, SWEEP = 21, .35, 150  # how far out they float, their size, how far round each arm winds
FRAME = 1.6  # the frame's width, inside the sky's edge


def mark(ground=ROUNDED, inset=1, frame=False):
    """The mark on a 64x64 canvas: the sky (`ground`'s shape), a tilted haze, the galaxy's arms, strands and stars, the
    core, and the three robots, each arm ending at a robot's antenna bulb. `inset`: everything but the sky that much
    smaller, about the middle (a mask's safe zone). `frame`: the sky's edge drawn in the robots' colours, pink at the top
    to sky to teal at the bottom, so the square stands apart from a page as dark as it (the page's mark, its icon)."""
    rnd = random.Random(7)  # the stars along the arms: scattered, the same each time
    defs = ('<radialGradient id="galaxia-night" cx=".4" cy=".35" r=".8"><stop offset="0" stop-color="#2d2a6e"/>'
            '<stop offset="1" stop-color="#141634"/></radialGradient>'
            f'<radialGradient id="galaxia-haze"><stop offset="0" stop-color="{PURPLE.light}" stop-opacity=".75"/>'
            f'<stop offset=".55" stop-color="{BLUE.light}" stop-opacity=".3"/>'
            f'<stop offset="1" stop-color="{BLUE.light}" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="galaxia-core"><stop offset="0" stop-color="#fff"/><stop offset=".35" '
            f'stop-color="{YELLOW.light}"/><stop offset="1" stop-color="{YELLOW.light}" stop-opacity="0"/></radialGradient>'
            f'<clipPath id="galaxia-ground">{ground}</clipPath>')
    sky = [ground.replace("/>", ' fill="url(#galaxia-night)"/>'),
           '<ellipse cx="32" cy="32" rx="35" ry="25" fill="url(#galaxia-haze)" transform="rotate(-28 32 32)"/>']
    arms, stars, bots = [], [], []
    for hue, kind, deg in ROBOTS:
        p = P(hue)
        turn = math.degrees(math.atan2(-math.cos(math.radians(deg)), -math.sin(math.radians(deg))))
        body, bulb = robot(hue, kind)
        cx, cy = pt(R, deg)
        bx, by = on(bulb, cx, cy, SCALE, turn)
        rb, ab = math.hypot(bx - 32, 32 - by), math.degrees(math.atan2(32 - by, bx - 32))
        x0, y0 = pt(3, ab - SWEEP)
        defs += (f'<linearGradient id="galaxia-{hue}" gradientUnits="userSpaceOnUse" x1="{f(x0)}" y1="{f(y0)}" '
                 f'x2="{f(bx)}" y2="{f(by)}"><stop offset="0" stop-color="{p.light}" stop-opacity=".35"/><stop '
                 f'offset=".6" stop-color="{p.main}" stop-opacity=".85"/><stop offset="1" stop-color="{p.main}"/>'
                 '</linearGradient>')
        # a faint strand beside the arm, as a galaxy's arms fray; the arm, the core out to the bulb
        sky.append(f'<path d="{arm(5, rb - 6, ab - SWEEP + 60, ab - 12, .4, 2.6)}" fill="{p.light}" opacity=".5"/>')
        arms.append(f'<path d="{arm(2.5, rb, ab - SWEEP, ab, 1.2, 6.4)}" fill="url(#galaxia-{hue})"/>')
        # stars along it, in clusters, as along a galaxy's arms
        for i in range(1, 10):
            t = i / 9
            x, y = pt(5 + (rb - 7) * t, ab - SWEEP + 18 + (SWEEP - 24) * t)
            jx, jy = rnd.uniform(-1.6, 1.6), rnd.uniform(-1.6, 1.6)
            stars.append(f'<circle cx="{f(x + jx)}" cy="{f(y + jy)}" r="{f(rnd.uniform(.35, .7))}" fill="#fff" '
                         f'opacity="{f(rnd.uniform(.6, .95))}"/>')
        bots.append(placed(body, cx, cy, SCALE, turn))
    # the sky's stars, out to its corners
    for x, y, r, o in ((6, 30, .6, .8), (58, 38, .55, .8), (20, 58, .5, .8), (45, 6, .55, .8), (12, 8, .5, .8),
                       (57, 22, .45, .8), (40, 59, .5, .8), (4, 44, .45, .8), (26, 3.5, .45, .8), (5, 5, .6, .9),
                       (10, 14, .4, .7), (58, 5, .5, .8), (59, 58, .6, .9), (5, 59, .5, .8), (51, 60, .4, .7),
                       (13, 61, .45, .7), (60, 46, .4, .6), (3, 20, .4, .7), (38, 2.5, .4, .7), (18, 2.5, .35, .6),
                       (61, 29, .4, .6)):
        stars.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fff" opacity="{o}"/>')
    twinkles = (sparkle(52.5, 51, 2.5, YELLOW.main) + sparkle(10, 50, 1.9, "#fff") + sparkle(32, 6.5, 2, YELLOW.main)
                + sparkle(7.5, 33, 1.2, "#fff"))
    core = '<circle cx="32" cy="32" r="10.5" fill="url(#galaxia-core)"/>'
    inner = ("".join(sky[1:]) + core + "".join(arms) + "".join(stars) + '<circle cx="32" cy="32" r="2.7" fill="#fff"/>'
             + twinkles)
    if inset != 1:
        inner = f'<g transform="translate(32 32) scale({inset}) translate(-32 -32)">{inner}</g>'
        bots = [f'<g transform="translate(32 32) scale({inset}) translate(-32 -32)">{"".join(bots)}</g>']
    rim = ""
    if frame:
        defs += (f'<linearGradient id="galaxia-frame" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{P("pink").main}"/>'
                 f'<stop offset=".5" stop-color="{P("sky").main}"/><stop offset="1" stop-color="{P("teal").main}"/></linearGradient>')
        rim = (f'<rect x="{f(.5 + FRAME / 2)}" y="{f(.5 + FRAME / 2)}" width="{f(63 - FRAME)}" height="{f(63 - FRAME)}" '
               f'rx="{f(14 - FRAME / 2)}" fill="none" stroke="url(#galaxia-frame)" stroke-width="{f(FRAME)}"/>')
    return f'<defs>{defs}</defs><g clip-path="url(#galaxia-ground)">{sky[0]}{inner}</g>{rim}{"".join(bots)}'


def page_mark():
    return f'<svg class="ag-logo" viewBox="0 0 64 64" aria-hidden="true">{mark(frame=True)}</svg>'


def icon():
    """The mark as a file."""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{mark(frame=True)}</svg>\n'


def put(text, name, inner, where=PAGE):
    """`text` with what is between <!--name--> and <!--/name--> replaced by `inner`."""
    pat = re.compile(f"(<!--{name}-->).*?(<!--/{name}-->)", re.S)
    if not pat.search(text):
        sys.exit(f"{where}: no <!--{name}--> ... <!--/{name}--> in it")
    return pat.sub(lambda m: m.group(1) + inner + m.group(2), text)


def put_mark(text, inner):
    """`text` (logo.ts) with the template string between /*LOGO*/ and /*/LOGO*/ made `inner`."""
    pat = re.compile(r"(/\*LOGO\*/`).*?(`;?\s*/\*/LOGO\*/)", re.S)
    if not pat.search(text):
        sys.exit(f"{MARK}: no /*LOGO*/`...`/*/LOGO*/ in it")
    return pat.sub(lambda m: m.group(1) + inner + m.group(2), text)


def app_icon(kind, px):
    """The app's icon, `px` pixels square, on a 1024 canvas: the sky is the icon. "mac": Apple's grid -- a rounded square
    824 across, 100 in, a soft shadow under it; "tile": the rounded sky to the canvas's edges; "full": the sky square to
    its edges, the galaxy and the robots inside the middle 80% (what a mask keeps)."""
    if kind == "mac":
        body = ('<filter id="drop" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="10" '
                'stdDeviation="12" flood-color="#000" flood-opacity=".3"/></filter><g filter="url(#drop)">'
                f'<svg x="100" y="100" width="824" height="824" viewBox=".5 .5 63 63">{mark()}</svg></g>')
    elif kind == "tile":
        body = f'<svg width="1024" height="1024" viewBox=".5 .5 63 63">{mark()}</svg>'
    else:
        body = f'<svg width="1024" height="1024" viewBox="0 0 64 64">{mark(SQUARE, inset=.8)}</svg>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 1024 1024">{body}</svg>\n')


def chrome():
    """A Chrome to draw the app's icons with: $CHROME, else Chrome or Chromium where macOS installs them, else on the
    PATH."""
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for top in ("/Applications", os.path.expanduser("~/Applications")):
        for app in ("Google Chrome.app/Contents/MacOS/Google Chrome", "Chromium.app/Contents/MacOS/Chromium"):
            if os.access(os.path.join(top, app), os.X_OK):
                return os.path.join(top, app)
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    sys.exit("no Chrome to draw the app's icons with: set CHROME to one")


def draw(svg, px, out):
    """`svg` drawn as a PNG `px` pixels square at `out`, its background clear, by a headless Chrome of its own."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "icon.svg")
        with open(src, "w") as fh:
            fh.write(svg)
        subprocess.run([chrome(), "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--default-background-color=00000000", f"--window-size={px},{px}", "--no-first-run",
                        "--no-default-browser-check", f"--user-data-dir={os.path.join(tmp, 'profile')}",
                        f"--screenshot={os.path.abspath(out)}", "file://" + src],
                       check=True, capture_output=True, timeout=120)


def icns(png, out):
    """The 1024 picture `png` as a macOS icon file (.icns, every size the Finder and the Dock ask for), by macOS's own
    sips and iconutil: the desktop app's bundle's (frontend/desktop/scripts/bundle.mjs)."""
    with tempfile.TemporaryDirectory() as tmp:
        kit = os.path.join(tmp, "galaxia.iconset")
        os.makedirs(kit)
        for px in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                name = f"icon_{px}x{px}{'@2x' if scale == 2 else ''}.png"
                subprocess.run(["sips", "-z", str(px * scale), str(px * scale), png, "--out", os.path.join(kit, name)],
                               check=True, capture_output=True)
        subprocess.run(["iconutil", "-c", "icns", kit, "-o", out], check=True, capture_output=True)


def main():
    svg = icon()
    with open(ICON, "w") as fh:
        fh.write(svg)
    with open(PAGE) as fh:
        text = fh.read()
    text = put(text, "FAVICON", f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,{quote(svg.strip(), safe=" =:;/,")}">')
    with open(PAGE, "w") as fh:
        fh.write(text)
    with open(MARK) as fh:
        text = fh.read()
    text = put_mark(text, page_mark())
    with open(MARK, "w") as fh:
        fh.write(text)
    print(f"wrote {os.path.relpath(ICON, ROOT)}, the icon in {os.path.relpath(PAGE, ROOT)} and the mark in "
          f"{os.path.relpath(MARK, ROOT)}")
    os.makedirs(ICONS, exist_ok=True)
    for name, kind, px in APP_ICONS:
        draw(app_icon(kind, px), px, os.path.join(ICONS, name))
    draw(app_icon("mac", 1024), 1024, DESKTOP_ICON)
    if shutil.which("iconutil"):
        icns(DESKTOP_ICON, DESKTOP_ICNS)
    else:
        print(f"left {os.path.relpath(DESKTOP_ICNS, ROOT)} as it was: no iconutil (macOS's) here")
    print(f"drew the app's icons in {os.path.relpath(ICONS, ROOT)}/ and {os.path.relpath(DESKTOP_ICON, ROOT)}")


if __name__ == "__main__":
    main()
