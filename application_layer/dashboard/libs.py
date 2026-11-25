"""What the dashboard serves every app's panel from the panel's own origin (api/apps.py's `Origins`) besides the panel
kit: galaxia_app.fileedit's panel, at /_galaxia/fileedit/...; and, DEPRECATED until the apps move off them, the
libraries the dashboard vendors, at /_ag/lib/<name>... (an app bundles its own: application_layer/galaxia_app/README.md).

    fileedit_file(rel)    (bytes, media type) of a file of galaxia_app.fileedit's panel, by its path under
                          /_galaxia/fileedit/; None: none such. Its code (application_layer/app_kit/js/fileedit/: the
                          ES modules the apps built on it import, its stylesheets, vendor/editor.js, CodeMirror and Yjs)
                          and, at pdfjs/..., the pdf.js viewer it shows a PDF in (PDFJS)
    lib_file(rel)         (bytes, media type) of one of the old libraries' files, by its path under /_ag/lib/; None:
                          none such --
        pdfjs/...         pdf.js and its viewer (web/viewer.html), with a stylesheet that colours it as the page it is
                          in says (`data-docwriter-theme`, the name it came with)
        marked.min.js     marked, Markdown to HTML
        purify.min.js     DOMPurify, HTML made safe to put in a page
        fileedit/...      galaxia_app.fileedit's panel, as at /_galaxia/fileedit/
        kit.js, kit.css   the panel kit's agKit and the theme's colours, as at /_galaxia/

The page's own pdf.js (/vendor/pdfjs/: the Editor's PDF viewer) is the same copy (api/page.py)."""

import mimetypes
import os
from typing import Optional, Tuple

import application_layer.app_kit

VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
KIT = os.path.join(os.path.dirname(os.path.abspath(application_layer.app_kit.__file__)), "js")
FILEEDIT = os.path.join(KIT, "fileedit")
PDFJS = os.path.join(VENDOR, "pdfjs")      # pdf.js's viewer, vendored
LIBS = {"pdfjs": PDFJS, "marked.min.js": os.path.join(VENDOR, "marked.min.js"),
        "purify.min.js": os.path.join(VENDOR, "purify.min.js"), "kit.js": os.path.join(KIT, "kit.js"),
        "kit.css": os.path.join(KIT, "kit.css")}
#: What a file is served as, where Python's mimetypes says otherwise or nothing (pdf.js's modules, fonts and maps).
TYPES = {".mjs": "text/javascript; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
         ".ftl": "text/plain; charset=utf-8", ".bcmap": "application/octet-stream", ".pfb": "application/octet-stream",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".wasm": "application/wasm"}


def fileedit_file(rel: str) -> Optional[Tuple[bytes, str]]:
    name, _, rest = rel.strip("/").partition("/")
    if name == "pdfjs":
        return _read(_under(PDFJS, rest))
    return _read(_under(FILEEDIT, rel.strip("/")))


def lib_file(rel: str) -> Optional[Tuple[bytes, str]]:
    name, _, rest = rel.strip("/").partition("/")
    if name == "fileedit":
        return fileedit_file(rest)
    root = LIBS.get(name)
    if root is None:
        return None
    if os.path.isfile(root):
        return _read(root if not rest else None)
    return _read(_under(root, rest))


def _under(root: str, rest: str) -> Optional[str]:
    """The file `rest` names in the folder `root`; None: it names one outside it."""
    full = os.path.normpath(os.path.join(root, rest))
    return full if full.startswith(root + os.sep) else None


def _read(full: Optional[str]) -> Optional[Tuple[bytes, str]]:
    if not full or not os.path.isfile(full):
        return None
    ext = os.path.splitext(full)[1].lower()
    with open(full, "rb") as fh:
        return fh.read(), TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
