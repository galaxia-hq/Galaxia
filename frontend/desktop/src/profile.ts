// The app's own files, its Electron profile, in Galaxia's own folder of the home: <home>/galaxia/desktop/ (DESIGN.md,
// "The end", step 13; application_layer/server/galaxia_home.py).
import path from "node:path";

export const OWN = "galaxia"; // Galaxia's own folder of a home (application_layer/installer/finding.py's OWN)
export const PROFILE = "desktop"; // the app's own folder in it

/** The app's profile's folder in `home`. */
export function profileOf(home: string): string {
  return path.join(home, OWN, PROFILE);
}
