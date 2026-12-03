// Where what the platform serves is built (build.mjs's `places`): the page's build (static/: the page, its assets,
// the vendored scripts, the avatars, the icons, the web app manifest) and the panel kit's (panel_kit/), beside the
// Python server until step 15.12 moves them under galaxia/platform/; the apps Galaxia ships (apps/, the installer's
// SHIPPED), Galaxia's index of apps to install, and the Python SDK's folder in a checkout (galaxia_app's: what a
// Python the platform runs finds this Galaxia's by). Found from this module's own place: the repository's root is the
// folder above it holding application_layer/server (the bundle in galaxia/platform/dist/, a module of src/ under test).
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

/** The repository's root: the nearest folder above `from` that holds application_layer/server. */
export function rootFrom(from: string): string {
  let at = path.resolve(from);
  for (;;) {
    if (fs.existsSync(path.join(at, "application_layer", "server"))) return at;
    const up = path.dirname(at);
    if (up === at) return path.resolve(from, "..", "..", "..");
    at = up;
  }
}

export function built(root: string): Built {
  const server = path.join(root, "application_layer", "server");
  const STATIC = path.join(server, "static");
  const installed = path.join(root, "application_layer", "installer", "apps"); // (a wheel's copy of apps/)
  const sdk = path.join(root, "application_layer", "sdk");
  return {
    root,
    static: STATIC,
    index: path.join(STATIC, "index.html"),
    kit: path.join(server, "panel_kit"),
    shipped: fs.existsSync(installed) ? installed : path.join(root, "apps"),
    appsIndex: path.join(root, "application_layer", "installer", "index.toml"),
    sdk: fs.existsSync(path.join(sdk, "galaxia_app", "__init__.py")) ? sdk : null,
  };
}
