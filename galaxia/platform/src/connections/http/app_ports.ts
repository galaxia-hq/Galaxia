// Each app's panel on a port of its own (application_layer/server/app_ports.py, its rules): its origin is
// http://127.0.0.1:<port> -- another port, another origin, so its page can't read the platform's or call its /api --
// and the platform listens there too, answering only that app's panel files and its backend's routes (origins.ts,
// which knows a request's app by the port it came in on).
//
// A port is chosen once per home, the first time the app is found, and kept in <home>/app_ports.json ({name: port}):
// the panel's origin, and so what the browser keeps for it (its localStorage, its IndexedDB), is the same after a
// restart. The system chooses it (a free port of its own range), unless the one kept is taken as the platform starts
// (another program has it now): then another is chosen, and kept instead. An app uninstalled keeps its line, for when
// it is installed again. This module alone reads and writes the file (connections/http/ owns it).
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileJson } from "../../shared/home_folder.ts";

/** where every app's port is: this machine only, as the origin names it */
export const HOST = "127.0.0.1";

export class Ports {
  readonly file: string;
  /** each app's port, as this platform has it now */
  readonly ports = new Map<string, number>();
  /** its apps, by the port each is listened on */
  readonly names = new Map<number, string>();

  constructor(file: string) {
    this.file = file;
  }

  /** {name: port} as the home keeps them. */
  kept(): Record<string, number> {
    try {
      const got = JSON.parse(fs.readFileSync(this.file, "utf8")) as unknown;
      if (!got || typeof got !== "object" || Array.isArray(got)) return {};
      return Object.fromEntries(
        Object.entries(got as Record<string, unknown>).filter(
          (e): e is [string, number] => Number.isInteger(e[1]) && (e[1] as number) > 0 && (e[1] as number) < 65536,
        ),
      );
    } catch {
      return {};
    }
  }

  /** App `name`'s port kept as `port`, written sorted and indented as Python's json.dump(indent=1, sort_keys=True). */
  keep(name: string, port: number): void {
    const got = this.kept();
    if (got[name] === port) return;
    got[name] = port;
    fs.mkdirSync(path.dirname(this.file), { recursive: true });
    const tmp = `${this.file}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, fileJson(got, true));
    fs.renameSync(tmp, this.file);
  }

  /** The app's panel's origin, where it has a port (listened on, or kept); null: none yet. */
  origin(name: string): string | null {
    const port = this.ports.get(name) ?? this.kept()[name];
    return port ? `http://${HOST}:${port}` : null;
  }

  /** The app whose port `port` is, of those listened on. */
  nameAt(port: number): string | null {
    return this.names.get(port) ?? null;
  }

  /** A server listening on the port of each app of `names` that has none yet: the one kept, unless it is taken
   * (another chosen then, and kept) -> the names newly listened on. `serve(server)` makes a server of the platform's
   * listen. */
  async listen(names: Iterable<string>, serve: () => net.Server): Promise<string[]> {
    const added: string[] = [];
    for (const name of names) {
      if (this.ports.has(name) && this.names.get(this.ports.get(name) as number) === name) continue;
      const want = this.ports.get(name) ?? this.kept()[name];
      let port = 0;
      if (want) {
        try {
          port = await listenOn(serve(), want);
        } catch (err) {
          process.stderr.write(
            `platform: ${name}'s port ${want} is taken (${(err as Error).message}): another chosen\n`,
          );
        }
      }
      if (!port) port = await listenOn(serve(), 0);
      if (port !== want) this.keep(name, port);
      this.ports.set(name, port);
      this.names.set(port, name);
      added.push(name);
    }
    return added;
  }
}

/** `server` listening at HOST:`port` (0: one the system chooses) -> its port. */
export function listenOn(server: net.Server, port: number, host = HOST): Promise<number> {
  return new Promise((resolve, reject) => {
    const failed = (err: Error) => {
      server.close();
      reject(err);
    };
    server.once("error", failed);
    server.listen({ host, port, backlog: 2048, exclusive: true }, () => {
      server.removeListener("error", failed);
      resolve((server.address() as net.AddressInfo).port);
    });
  });
}
