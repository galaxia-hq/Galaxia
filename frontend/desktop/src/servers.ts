// The windows onto Galaxia homes on other machines (DESIGN.md, "Step 27", 2) that this home has open: each a platform
// of this home's run as a window (machines.connect), in <home>/windows/<machine>/, its address in run/address.json
// there and its desktop token in run/desktop-token -- laid out as a home's, so the app's link to it reads its token as
// it reads a home's (browsers.ts's appToken). A page asking to open one of those addresses (Settings' Connect) gets a
// window of the app's own onto it, with its own Browser pages. Plain Node, no Electron, so it is tested on its own
// (test/servers.test.ts).
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

export interface ServerWindow {
  /** the machine whose Galaxia it shows */
  machine: string;
  /** its folder: its token is there, as a home's is */
  folder: string;
  /** its origin: http://127.0.0.1:<port> */
  origin: string;
}

/** The window of `home` whose origin `url` is, if one is open (its address said in its folder) -> it; else null. */
export function serverWindowAt(home: string, url: string): ServerWindow | null {
  let origin: string;
  try {
    origin = new URL(url).origin;
  } catch {
    return null;
  }
  if (!/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(origin)) return null;
  const root = path.join(home, "windows");
  let names: string[];
  try {
    names = readdirSync(root);
  } catch {
    return null;
  }
  for (const machine of names) {
    const folder = path.join(root, machine);
    try {
      const said = JSON.parse(readFileSync(path.join(folder, "run", "address.json"), "utf8")) as { url?: unknown };
      if (typeof said.url === "string" && new URL(said.url).origin === origin) return { machine, folder, origin };
    } catch {
      // (none open there)
    }
  }
  return null;
}
