// What gateway/ asks of the other parts (DESIGN.md, step 15, section 2: gateway/ serves agents the apps' tools -- no
// part imports it, so it could be a process of its own; main.ts hands it these): the sessions the agent layer runs
// (link/), the apps found (apps/' hosted, the installer's first party), who may use which instance and the instances
// themselves (places/' access, instances, tasks, app policy, the list as an agent walks it), and an app's tool called
// (apps/') -- each as the Python server's tool_gateway.py reached it (its HOST, PLATFORM and access.py).
import type { Manifest } from "@galaxia/protocol";
import type { Caller, Instance, ToolResult } from "./apps.ts";

export type Row = Record<string, unknown>;

export interface GatewayParts {
  /** the sessions the platform started (AgentAPI's transitional `sessions`): each its row */
  sessions(): Promise<Row[]>;
  /** the apps found, by name (app_host.py's `apps`): each its manifest */
  apps(): Map<string, Manifest>;
  /** whether app `m` is first party (the installer's finding: shipped with Galaxia) */
  firstParty(m: Manifest): boolean;
  /** the instances the session `row` may use now (of `app`), as they were opened, each with why (access.py's
   * `usable`) */
  usable(row: Row, app?: string | null): Promise<[Instance, string][]>;
  /** the tasks of `gatherer` holding an instance of `app`, for a refusal to name (access.py's `holders`) */
  holders(gatherer: string, app: string): Promise<string[]>;
  /** an instance as an agent reads it: its app's label, its name, its id (access.py's `shown`) */
  shown(instance: Instance): string;
  /** the group's open instances (of `app`), as they were opened: its records read first */
  instancesOf(gatherer: string, app: string): Promise<Instance[]>;
  /** app `app`'s instance for `gatherer` and `folder`: the open one where there is one to be, else one opened by its
   * backend (app_host.py's `open`), `by` the agent it is opened for */
  open(
    app: string,
    gatherer: string,
    folder: string | null,
    args: Record<string, unknown>,
    by: string,
  ): Promise<Instance>;
  /** app `app`'s instance -- one with any number -- open in `gatherer` at `folder` and in no task, the one an agent's
   * call takes before one is opened for it (access.py's `reusable`: the page's `reuse`); null: none */
  reusable(gatherer: string, app: string, folder: string | null): Promise<Instance | null>;
  /** a tool of app `app` called on `instance` by `caller` (app_host.py's `call`: asked again whether it may);
   * `reachesAll`, a group's own agent, attached to none */
  call(
    app: string,
    instance: Instance,
    tool: string,
    args: Record<string, unknown>,
    caller: Caller,
    reachesAll: boolean,
  ): Promise<ToolResult>;
  /** the group's tasks: {tasks: [{id, name}], tasked: {item: task id}} (tasks.py's `of`) */
  tasks(gatherer: string): { tasks: { id: number; name: string }[]; tasked: Record<string, number> };
  /** what adding app `m` to an actor or a task does, as the user chose ("join", ...: app_policy.py's `of`) */
  onTask(m: Manifest): string;
  /** platform_ls for `actor` (its id): what is in one place of the list, as text an agent reads -- a refusal an Error
   * of the list's words (a ValueError's, or the agent layer's) */
  treeText(actor: string, where: string): Promise<string>;
}
