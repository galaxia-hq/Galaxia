// WHERE SOMETHING RUNS, BY GALAXIA INSTANCE (DESIGN.md "Step 34"): every agent and app instance runs on a Galaxia
// instance -- this home (the server: "This Galaxia"), or a client of it, full (one that joined it, with a Galaxia of its
// own there: machines.list's `client`) or backend-only (a machine it reaches, its commands and panel-less apps alone)
// -- named by its name, its kind the detail after it. And what a new agent's "+" offers (step 34b): where it runs (this
// home, or a full client) and where its commands run (any instance this home uses), each by instance.
import { LOCAL, machinesOffered, type MachineSeen } from "./executors";

type Home = { machines?: readonly MachineSeen[] | null };

/** What this home is called where an instance is meant. */
export const THIS_GALAXIA = "This Galaxia";

/** An instance's kind: this home (the server), a full client, or a backend-only one. */
export type InstanceKind = "server" | "full client" | "backend-only client";

/** The kind of instance `name` (none, or `local`: this home's own). */
export function kindOf(home: Home | null | undefined, name: string | null | undefined): InstanceKind {
  if (!name || name === LOCAL) return "server";
  return home?.machines?.find((m) => m.name === name)?.client === true ? "full client" : "backend-only client";
}

/** Instance `name` as said: This Galaxia for this home's own, any other by its name. */
export const instanceName = (name: string | null | undefined): string =>
  !name || name === LOCAL ? THIS_GALAXIA : name;

/** Instance `name` with its kind after it -- "This Galaxia", "mac-client · a full client", "box · a backend-only
 * client" -- as a pick offers it. */
export function instanceLabel(home: Home | null | undefined, name: string | null | undefined): string {
  const kind = kindOf(home, name);
  return kind === "server" ? THIS_GALAXIA : `${instanceName(name)} · a ${kind}`;
}

/** An instance as a pick offers it: its name (calls' `machine`), how it is said, and what is wrong with reaching it
 * now ("" none). */
export interface InstanceOffered {
  name: string;
  label: string;
  trouble: string;
  kind: InstanceKind;
}

/** Every instance this home uses, this home first (machinesOffered's, each said by instance): where an agent's
 * commands, or an app without a panel, may run. `ago` says a time. */
export function instancesOffered(
  home: Home,
  ago: (t: number | null | undefined) => string = () => "",
): InstanceOffered[] {
  return machinesOffered(home, ago).map((m) => ({
    name: m.name,
    label: instanceLabel(home, m.name),
    trouble: m.trouble,
    kind: kindOf(home, m.name),
  }));
}

/** Where a new agent, or an app with a panel, may run: this home and its full clients (instancesOffered's), never a
 * backend-only client -- it has no Galaxia of its own to run one in. */
export const runsOnOffered = (home: Home, ago?: (t: number | null | undefined) => string): InstanceOffered[] =>
  instancesOffered(home, ago).filter((i) => i.kind !== "backend-only client");
