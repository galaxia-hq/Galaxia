// Galaxia's home, and what the platform keeps in it (application_layer/server/galaxia_home.py, its layout and rules):
// GALAXIA_HOME, else ~/.galaxia, or the one --home names. What the platform keeps there:
//
//     galaxia.db            the reader's records of groups and agents (store.ts)
//     app_settings.json     what the reader chose for each app on the Apps page
//     app_schedules.json    the apps' schedules: when each last ran, what waits
//     app_ports.json        each app's panel's port (connections/http/ports.ts)
//     uploads/*             images pasted or dropped into a message box
//     logs/                 the processes' logs
//     test_schedules.json   the apps' schedules as a test looks at them
//     apps/                 the apps installed (installer/finding.ts), each <name>/ with its data folder (data/)
//     first_run.json        the home's first run
//     run/address.json      where the platform serving the home listens: {url, pid, host, cwd} -- what `galaxia stop`,
//                           `restart` and `status` find it by, and `galaxia actors`, ... outside an agent (written as
//                           it starts, removed as it stops)
//     run/desktop-token     the desktop app's link's secret (connections/http/desktop.ts)
//     machine.json          what the home's own machine is called: {name} -- written by `galaxia machines serve` for a
//                           home it starts on another machine, the name that machine is listed by there (step 27);
//                           none: "This Mac" on a Mac, else its host's name (machines/machines.ts's ownLabel)
//
// What the platform needs of the agent layer's side of the home comes through AgentAPI (connections/services/), never
// from its files.
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const DATABASE = "galaxia.db";
export const SETTINGS = "app_settings.json";
export const SCHEDULES = "app_schedules.json";
export const PORTS = "app_ports.json";
export const TOKEN = "desktop-token";
export const UPLOADS = "uploads";
export const ADDRESS = "address.json";
export const LOGS = "logs";
export const TEST_SCHEDULES = "test_schedules.json";
export const APPS = "apps";
export const MACHINE = "machine.json";

/** The home's folder: `given` (--home), else GALAXIA_HOME, else ~/.galaxia -- absolute, as the agent layer's `where`
 * has it. */
export function homeFolder(given?: string, env: NodeJS.ProcessEnv = process.env): string {
  const said = given || env.GALAXIA_HOME || path.join(os.homedir(), ".galaxia");
  return path.resolve(said.startsWith("~") ? path.join(os.homedir(), said.slice(1)) : said);
}

/** The home's files, by what they hold. */
export class Home {
  readonly folder: string;

  constructor(folder: string) {
    this.folder = folder;
  }

  get database(): string {
    return path.join(this.folder, DATABASE);
  }
  get settingsFile(): string {
    return path.join(this.folder, SETTINGS);
  }
  get schedulesFile(): string {
    return path.join(this.folder, SCHEDULES);
  }
  get portsFile(): string {
    return path.join(this.folder, PORTS);
  }
  get tokenFile(): string {
    return path.join(this.folder, "run", TOKEN);
  }
  get addressFile(): string {
    return path.join(this.folder, "run", ADDRESS);
  }
  get logsFolder(): string {
    return path.join(this.folder, LOGS);
  }
  get testSchedulesFile(): string {
    return path.join(this.folder, TEST_SCHEDULES);
  }
  get appsFolder(): string {
    return path.join(this.folder, APPS);
  }
  get machineFile(): string {
    return path.join(this.folder, MACHINE);
  }
  /** The agent service's socket (galaxia/core/home.py's `agents_socket`). */
  get agentSocket(): string {
    return socketPath(this.folder, "galaxia.sock");
  }
  /** The log service's socket (galaxia/core/home.py's `log_socket`). */
  get logSocket(): string {
    return socketPath(this.folder, "log.sock");
  }
  /** The machines service's socket (galaxia/core/home.py's `machines_socket`). */
  get machinesSocket(): string {
    return socketPath(this.folder, "machines.sock");
  }
  /** Machine `name`'s supervisor, as the home reaches it through its link: run/machines/<name>/supervisor.sock, or a
   * file in the temporary folder where that is too long for a socket (galaxia/core/home.py's `machine_socket`). */
  machineSocket(name: string): string {
    const sock = path.join(this.folder, "run", "machines", name, "supervisor.sock");
    let real: string;
    try {
      real = fs.realpathSync(this.folder);
    } catch {
      real = path.resolve(this.folder);
    }
    if (Buffer.byteLength(path.join(real, "run", "machines", name, "supervisor.sock")) >= SOCKET_MAX) {
      const key = createHash("sha256").update(Buffer.concat([Buffer.from(real), Buffer.from([0]), Buffer.from(name)]));
      return path.join(os.tmpdir(), `galaxia-${key.digest("hex").slice(0, 16)}-machine.sock`);
    }
    if (Buffer.byteLength(sock) >= SOCKET_MAX) return path.join(real, "run", "machines", name, "supervisor.sock");
    return sock;
  }

  /** `url` kept as where this platform listens (the address file), with this process, the address it was asked to
   * listen on (`host`: url names 127.0.0.1 for 0.0.0.0) and its working directory (where new actors start), for
   * `galaxia restart` to start it again as it was: the file, or null where it could not be written. */
  writeAddress(url: string, host: string | null): string | null {
    const file = this.addressFile;
    try {
      fs.mkdirSync(path.dirname(file), { recursive: true });
      writeJson(file, { url, pid: process.pid, host, cwd: process.cwd() });
      return file;
    } catch {
      return null;
    }
  }

  /** The address file taken away, if it still names this platform (`url`, this process): not another's since. */
  forgetAddress(file: string, url: string): void {
    try {
      const kept = JSON.parse(fs.readFileSync(file, "utf8")) as {
        url?: unknown;
        pid?: unknown;
      };
      if (kept.url === url && kept.pid === process.pid) fs.rmSync(file);
    } catch {
      // (gone, or not its own)
    }
  }
}

/** JSON written whole or not at all (a file beside it, renamed), indented by one as Python's json.dump(indent=1). */
export function writeJson(file: string, value: unknown, sortKeys = false): void {
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, fileJson(value, sortKeys));
  fs.renameSync(tmp, file);
}

/** A home file's JSON: one space of indent, its objects' keys sorted where `sortKeys`. */
export function fileJson(value: unknown, sortKeys = false): string {
  const replacer = sortKeys
    ? (_k: string, v: unknown) =>
        v && typeof v === "object" && !Array.isArray(v)
          ? Object.fromEntries(
              Object.entries(v as Record<string, unknown>).sort(([x], [y]) => (x < y ? -1 : x > y ? 1 : 0)),
            )
          : v
    : undefined;
  return JSON.stringify(value, replacer, 1);
}

/** sun_path's size on macOS (Linux: 108), its NUL among them (galaxia/core/home.py's SOCKET_MAX). */
export const SOCKET_MAX = 104;

/** `name` (a socket's file name) in the home's run/, or -- where that path is too long for a socket -- a file in the
 * temporary folder named by a hash of the home's real path, galaxia-<hash>-<name less .sock>.sock: what every process
 * of the home finds (galaxia/core/home.py's `socket_path`, the same rule). */
export function socketPath(home: string, name: string): string {
  const sock = path.join(home, "run", name);
  let real: string;
  try {
    real = fs.realpathSync(home);
  } catch {
    real = path.resolve(home);
  }
  if (Buffer.byteLength(path.join(real, "run", name)) >= SOCKET_MAX) {
    const key = createHash("sha256").update(real).digest("hex").slice(0, 16);
    const stem = name.endsWith(".sock") ? name.slice(0, -5) : name;
    return path.join(os.tmpdir(), `galaxia-${key}-${stem}.sock`);
  }
  if (Buffer.byteLength(sock) >= SOCKET_MAX) return path.join(real, "run", name);
  return sock;
}
