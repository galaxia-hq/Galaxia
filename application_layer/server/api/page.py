"""The page and the files it loads: its build (static/), the vendored scripts, the avatars, and what a browser installs
it as an app with (its manifest, its icons) -- each where the page's build puts it beside the page (the front end's:
frontend/packages/vendor, frontend/packages/ui/avatars, frontend/compositor/public). (The reader's own chat views are
Chat's backend's: apps/chat/backend.)"""

import os

from fastapi import APIRouter
from starlette.responses import Response

from .. import avatars, server
from .common import Errors, not_found, send

router = APIRouter(route_class=Errors)

ICONS = os.path.join(server.STATIC, "icons")
MANIFEST = os.path.join(server.STATIC, "manifest.webmanifest")    # (frontend/compositor/public's, as the build copies it)
# the app's icons (icons/, drawn by frontend/packages/ui/art/logo.py): (file, size, purpose) -- "any", the mark on a white rounded
# square, shown as it is; "maskable", on white to its edges, which the browser cuts to its own shape (Chrome on macOS:
# the Dock's rounded square)
APP_ICONS = [("galaxia-192.png", 192, "any"), ("galaxia-512.png", 512, "any"),
             ("galaxia-maskable-192.png", 192, "maskable"), ("galaxia-maskable-512.png", 512, "maskable")]
TOUCH_ICON = "apple-touch-icon.png"  # Safari's: on white to its edges, which Safari rounds itself


@router.get("/manifest.webmanifest")
def manifest() -> Response:
    """The page as an app (its web app manifest, which index.html links): its name and the icons a browser installs it
    with -- Chrome's "Install", Safari's "Add to Dock" -- and shows in the Dock or the task bar; opened in a window of
    its own at this platform's page."""
    try:
        with open(MANIFEST, "rb") as fh:                 # {id, name, short_name, start_url, scope, display,
            body = fh.read()                            # background_color, icons: APP_ICONS'}
    except OSError:
        return not_found()                              # (not built)
    return send(200, body, "application/manifest+json", cache="max-age=3600")


@router.get("/icons/{name}")
def app_icon(name: str) -> Response:
    """One of the app's icons (icons/<name>, a PNG): those the manifest names, and Safari's (apple-touch-icon.png)."""
    if name not in {n for n, _, _ in APP_ICONS} | {TOUCH_ICON}:
        return not_found()
    try:
        with open(os.path.join(ICONS, name), "rb") as fh:
            return send(200, fh.read(), "image/png", cache="max-age=3600")
    except OSError:
        return not_found()                              # (not built)


@router.get("/index.html")
@router.get("/")
def the_page() -> Response:
    """The page: static/index.html, the vendored scripts in it (server.py's `page()`); or, not built yet, how to build
    it."""
    return send(200, server.page().encode("utf-8"), "text/html; charset=utf-8")


@router.get("/assets/{name:path}")
def assets(name: str) -> Response:
    """What the page's build made (static/assets/): its script and styles, kept by the browser for good (named by
    their content)."""
    got = server.asset(name)
    if got is None:
        return not_found()
    return send(200, got, server.ASSET_TYPES.get(os.path.splitext(name)[1], "application/octet-stream"),
                cache="public, max-age=31536000, immutable")


@router.get("/vendor/{name}")
def vendored(name: str) -> Response:
    """A vendored script or stylesheet the page has inside it (marked, DOMPurify, xterm.js and its add-ons), on its
    own, for the page in development (frontend/'s `vite`)."""
    path = server._VENDOR_FILES.get("/vendor/" + name)
    if path is None or not os.path.isfile(path):         # (not one of them; or not built)
        return not_found()
    with open(path, "rb") as fh:
        return send(200, fh.read(), server.ASSET_TYPES.get(os.path.splitext(path)[1], "text/plain"))


@router.get("/avatars/{name:path}.svg")
def avatar(name: str, bare: str = "") -> Response:
    """An avatar's picture (application_layer/server/avatars/<kind>/<name>.svg); ?bare=1: without its circle, the character alone
    (the Chat view's, at work). Kept by the browser a while (the list is drawn again often), its scripts never run
    even opened on its own: a picture put in the folder by hand is the reader's, not ours."""
    found = avatars.path(name)
    if found is None:
        return not_found()
    with open(found, "rb") as fh:
        body = fh.read()
    if bare:
        body = avatars.bare(body)
    return send(200, body, "image/svg+xml", cache="max-age=3600",
                headers={"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'"})
