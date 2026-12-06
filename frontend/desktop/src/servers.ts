// The windows onto Galaxia homes on other machines (DESIGN.md, "Step 27", 2) that this home has open: each a platform
// of this home's run as a window (machines.connect), in <home>/windows/<machine>/, its address in run/address.json
// there and its desktop token in run/desktop-token -- laid out as a home's, so the app's link to it reads its token as
// it reads a home's (browsers.ts's appToken). A page asking to open one of those addresses (Settings' Connect) gets a
// window of the app's own onto it, with its own Browser pages. Plain Node, no Electron, so it is tested on its own
// (test/servers.test.ts).
//
// (Step 32.1) And this machine's CLIENTS of Galaxia servers (galaxia/core/machines/client.py): each a folder of its own
// in ~/.galaxia-clients (GALAXIA_CLIENTS), marked by its client.json, its window onto its server in
// windows/<server>/ -- laid out as a home's window, so it is opened as one (`clientWindows`).
import { readdirSync, readFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

export interface ServerWindow {
  /** the machine whose Galaxia it shows */
  machine: string;
  /** its folder: its token is there, as a home's is */
  folder: string;
  /** its origin: http://127.0.0.1:<port> */
  origin: string;
}

/** (step 32.1) Where this machine's clients live: GALAXIA_CLIENTS, else ~/.galaxia-clients. */
export function clientsRoot(env: NodeJS.ProcessEnv): string {
  const given = env.GALAXIA_CLIENTS || "~/.galaxia-clients";
  return path.resolve(given.startsWith("~") ? path.join(os.homedir(), given.slice(1)) : given);
}

function addressIn(folder: string): string | null {
  try {
    const said = JSON.parse(readFileSync(path.join(folder, "run", "address.json"), "utf8")) as { url?: unknown };
    return typeof said.url === "string" ? new URL(said.url).origin : null;
  } catch {
    return null; // (none open there)
  }
}

/** (step 32.1) Each client in `root`, running or not: its folder and its server's name (its client.json's). */
export function clientFolders(root: string): { folder: string; server: string }[] {
  let names: string[];
  try {
    names = readdirSync(root).sort();
  } catch {
    return [];
  }
  const out: { folder: string; server: string }[] = [];
  for (const name of names) {
    let server: unknown;
    try {
      server = (JSON.parse(readFileSync(path.join(root, name, "client.json"), "utf8")) as { server?: unknown }).server;
    } catch {
      continue; // (not a client's folder)
    }
    if (typeof server === "string" && server) out.push({ folder: path.join(root, name), server });
  }
  return out;
}

/** (step 32.1) Each client in `root` whose window onto its server is open: its window, by its server's name. */
export function clientWindows(root: string): ServerWindow[] {
  const out: ServerWindow[] = [];
  for (const c of clientFolders(root)) {
    const folder = path.join(c.folder, "windows", c.server);
    const origin = addressIn(folder);
    if (origin) out.push({ machine: c.server, folder, origin });
  }
  return out;
}

/** The window of `home` whose origin `url` is, if one is open (its address said in its folder) -> it; else, (step
 * 32.1) a client's in `clients` whose it is; else null. */
export function serverWindowAt(home: string, url: string, clients?: string): ServerWindow | null {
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
    names = [];
  }
  for (const machine of names) {
    const folder = path.join(root, machine);
    if (addressIn(folder) === origin) return { machine, folder, origin };
  }
  return (clients ? clientWindows(clients) : []).find((c) => c.origin === origin) ?? null;
}
