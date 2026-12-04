// An app's backend on another machine (DESIGN.md, step 23, 6 and 7): a process of that machine's supervisor, reached
// through its link -- the platform its client there, as on the home -- in the app's folder there, where the installer
// put it (installer/on_machine.ts: <its Galaxia folder there>/apps/<name>, Galaxia's SDK beside it in .galaxia/sdk),
// on that machine's Python 3 and an environment of its own: nothing of the home's (its paths, its variables) goes
// with it. Its log is there too (<its folder>/log); the platform's own lines about it, the home's (apps/<name>/log.<machine>).
import path from "node:path";
import { appFolderOn, SDK_THERE } from "../../protocols/machines.ts";
import type { SupervisorCalls } from "../../protocols/services.ts";
import type { Serve } from "./connection.ts";
import { Log, PYTHONS } from "./process.ts";
import { SupervisedProcess } from "./supervised.ts";

/** The app's backend on machine `machine` (module doc). */
export function machineBackend(
  o: { name: string; command: readonly string[]; serve: Serve; calls: string[]; log: string; client: boolean },
  at: { machine: string; there: string; supervisor: SupervisorCalls },
): SupervisedProcess {
  const folder = appFolderOn(at.there, o.name);
  const command = o.command.map((c, i) => (i === 0 && PYTHONS.includes(c) ? "python3" : c));
  return new SupervisedProcess({
    name: o.name,
    folder,
    command,
    serve: o.serve,
    calls: o.calls,
    log: new Log(`${o.log}.${at.machine}`, Infinity),
    logThere: path.posix.join(folder, "log"),
    env: {
      GALAXIA_APP: o.name,
      PYTHONUNBUFFERED: "1",
      PYTHONPATH: path.posix.join(folder, SDK_THERE),
      PATH: "/usr/local/bin:/usr/bin:/bin",
    },
    supervisor: at.supervisor,
    client: o.client,
  });
}
