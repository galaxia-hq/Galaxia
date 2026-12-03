// What the installer offers the other parts (DESIGN.md, step 15, section 2: `Installed`): the apps found -- each its
// manifest, as @galaxia/protocol reads one -- those whose manifest can't be read (`broken`, each with why), and
// whether an app is first party (shipped with Galaxia).
import type { Manifest } from "@galaxia/protocol";

export interface Found {
  /** each app found, by its name: its manifest */
  apps: Map<string, Manifest>;
  /** each folder holding an app.toml that can't be run here: why */
  broken: Map<string, string>;
}

export interface InstalledApps {
  /** the apps as found now (found again after `changed`) */
  found(): Found;
  /** whether app `m` is first party: shipped with Galaxia (or, a test's, in a folder GALAXIA_FIRST_PARTY_APPS names) */
  firstParty(m: Manifest): boolean;
  /** where an app's folder is: "home" (installed in the home), "galaxia" (shipped with it) or "path" */
  origin(folder: string): string;
}
