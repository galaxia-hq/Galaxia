// An app's backend on another machine (DESIGN.md, step 23, 6 and 7): a process of that machine's supervisor, reached
// through its link -- the platform its client there, as on the home -- in the app's folder there, where the installer
// put it (installer/on_machine.ts: <its Galaxia folder there>/apps/<name>, Galaxia's SDK beside it in .galaxia/sdk),
// on that machine's Python 3 and an environment of its own: nothing of the home's (its paths, its variables) goes
// with it. Its log is there too (<its folder>/log); the platform's own lines about it, the home's (apps/<name>/log.<machine>).
// An app not placed there -- its folder not there, or no manifest in it -- is refused before its backend is started
// (`placedThere`), saying it must be placed first: started, it would end before saying hello.
import { randomBytes } from "node:crypto";
import path from "node:path";
import { appFolderOn, SDK_THERE } from "../../interfaces/machines.ts";
import type { SupervisorCalls } from "../../interfaces/services.ts";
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

/** seconds the look for an app's folder on a machine may take */
export const PLACED_WAIT = 30;

/** Whether app `name` is placed on the machine of `sup`, whose Galaxia folder there is `there`: its manifest in its
 * folder there (installer/on_machine.ts's `placeOn` puts it there), looked for by a job of its own there. Not in time,
 * or the job not started: an error, as the machine's. */
export async function placedThere(sup: SupervisorCalls, there: string, name: string): Promise<boolean> {
  const job = `placed-${randomBytes(6).toString("hex")}`;
  await sup.start({
    name: job,
    argv: ["/bin/sh", "-c", 'test -f "$1/app.toml"', "galaxia-placed", appFolderOn(there, name)],
    env: { PATH: "/usr/local/bin:/usr/bin:/bin" },
    cwd: "/",
    output: "ring",
    restart: "never",
  });
  try {
    const code = await sup.wait(job, PLACED_WAIT);
    if (code === null) throw new Error(`the look for ${name}'s folder there did not end in ${PLACED_WAIT} s`);
    return code === 0;
  } finally {
    await sup.stop(job).catch(() => undefined);
    await sup.collect(job).catch(() => null);
  }
}
