// Where what the platform serves is built (build.mjs's `places`), beside the platform in galaxia/platform/: the page's
// build (static/: the page, its assets, the vendored scripts, the avatars, the icons, the web app manifest) and the panel
// kit's (panel_kit/); the apps Galaxia ships (apps/ at the repository's root, the installer's SHIPPED -- a wheel's copy
// of it in galaxia/platform/apps/), Galaxia's index of apps to install (galaxia/platform/index.toml), and the Python
// SDK's folder in a checkout (galaxia/sdk: galaxia_app's and galaxia_interface's, what a Python the platform runs finds
// this Galaxia's by). Found from this module's own place: the repository's root is the folder above it holding
// galaxia/platform (the bundle in galaxia/platform/dist/, a module of src/ under test) -- in a wheel, site-packages.
import fs from "node:fs";
import path from "node:path";

export interface Built {
  root: string;
  /** the page's build */
  static: string;
  index: string;
  /** the panel kit's build */
  kit: string;
  /** the apps Galaxia ships, first party */
  shipped: string;
  /** Galaxia's index of apps to install (the installer's index.toml, shipped with the package) */
  appsIndex?: string;
  /** the folder this Galaxia's galaxia_app (the Python SDK) is in, in a checkout -- what a Python run by the platform
   * finds it by (PYTHONPATH) -- or null: a wheel's, installed beside Galaxia */
  sdk?: string | null;
}

/** The repository's root: the nearest folder above `from` that holds galaxia/platform. */
export function rootFrom(from: string): string {
  let at = path.resolve(from);
  for (;;) {
    if (fs.existsSync(path.join(at, "galaxia", "platform"))) return at;
    const up = path.dirname(at);
    if (up === at) return path.resolve(from, "..", "..", "..");
    at = up;
  }
}

export function built(root: string): Built {
  const platform = path.join(root, "galaxia", "platform");
  const STATIC = path.join(platform, "static");
  const installed = path.join(platform, "apps"); // (a wheel's copy of apps/)
  const sdk = path.join(root, "galaxia", "sdk");
  return {
    root,
    static: STATIC,
    index: path.join(STATIC, "index.html"),
    kit: path.join(platform, "panel_kit"),
    shipped: fs.existsSync(installed) ? installed : path.join(root, "apps"),
    appsIndex: path.join(platform, "index.toml"),
    sdk: fs.existsSync(path.join(sdk, "galaxia_app", "__init__.py")) ? sdk : null,
  };
}
