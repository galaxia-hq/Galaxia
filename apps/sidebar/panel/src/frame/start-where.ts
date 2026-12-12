// WHERE A NEW AGENT RUNS (DESIGN.md "Step 34", 34b): a "+" line's two picks, as each start carries them -- the
// instance it runs on (`machine`: this home's own, or a full client of it) and, where it is not that one, the instance
// its commands run on (`commands`: this home's, or any client it uses, backend-only ones too) -- turned into
// agents.create's `machine`, `folder` and `commands_on`, and said in a start box's head.
import { folderNamedOn, LOCAL } from "@galaxia/ui/home/executors";
import { instanceName, peerLaunch, peerLaunches } from "@galaxia/ui/home/instances";

import { state } from "../page/state";

/** Where a new agent runs (`machine`; none: this home) and its commands run (`commands`; none: where it runs). */
export interface StartWhere {
  machine?: string;
  commands?: string;
}

/** The picks of a line (AgentPicked's, or none) as a start's StartWhere: only what differs from the defaults. */
export function whereOf(p: StartWhere | null | undefined): StartWhere {
  const machine = p?.machine && p.machine !== LOCAL ? p.machine : undefined;
  const commands = p?.commands && p.commands !== (machine ?? LOCAL) ? p.commands : undefined;
  return { ...(machine ? { machine } : {}), ...(commands ? { commands } : {}) };
}

/** agents.create's arguments for `where`, an agent started in `cwd` here: its run on `machine` (a full client), at
 * `cwd`'s last part there; its commands on `commands_on` where they are not where it runs. */
export function createArgs(
  where: StartWhere,
  cwd: string,
): { machine?: string; folder?: string; commands_on?: string } {
  const { machine, commands } = whereOf(where);
  return {
    ...(machine ? { machine, folder: peerLaunch(machine) ? cwd : folderNamedOn(cwd, machine) } : {}),
    ...(commands ? { commands_on: commands } : {}),
  };
}

/** What a start box's head says of `where`: " · on mac-client", " · its commands on box", both; "" for this home. */
export function whereWords(where: StartWhere): string {
  const { machine, commands } = whereOf(where);
  const label = state.home && peerLaunches(state.home).find((peer) => peer.name === machine)?.label;
  return (
    (machine ? ` · on ${label || instanceName(machine)}` : "") +
    (commands ? ` · its commands on ${instanceName(commands)}` : "")
  );
}
