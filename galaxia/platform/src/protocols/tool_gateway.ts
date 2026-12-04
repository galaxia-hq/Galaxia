// What tool_gateway/ asks of the other parts (DESIGN.md, step 15, section 2: tool_gateway/ serves agents the apps'
// tools -- no part imports it, so it could be a process of its own; main.ts hands it these): the sessions the agent
// layer runs (connections/services/), the apps found (apps/' hosted, the installer's first party), who may use which
// instance and the instances themselves (relationships/' access, instances, tasks, app policy, the list as an agent
// walks it), and an app's tool called (apps/') -- each as the Python server's tool_gateway.py reached it (its HOST,
// PLATFORM and access.py).
import type { Manifest } from "@galaxia/protocol";
import type { Caller, Instance, ToolResult } from "./apps.ts";

export type Row = Record<string, unknown>;

export interface ToolGatewayParts {
  /** the sessions the platform started (AgentAPI's transitional `sessions`): each its row */
  sessions(): Promise<Row[]>;
  /** the apps found, by name (app_host.py's `apps`): each its manifest */
  apps(): Map<string, Manifest>;
  /** whether app `m` is first party (the installer's finding: shipped with Galaxia) */
  firstParty(m: Manifest): boolean;
  /** the instances the session `row` may use now (of `app`), as they were opened, each with why (access.py's
   * `usable`) */
  usable(row: Row, app?: string | null): Promise<[Instance, string][]>;
  /** an instance as an agent reads it: its app's label, its name, its id (access.py's `shown`) */
  shown(instance: Instance): string;
  /** the apps whose tools an agent is given by name, of those `on` (relationships/' serving.ts) */
  offered(on: Manifest[], gatherer: string, channels: readonly string[], head: boolean): Promise<Manifest[]>;
  /** [app, tool, instance, its own arguments]: the window that serves a call by the actor of `row` (relationships/'
   * serving.ts: its access asked now, a "group" app's window opened on first use; a refusal an AppError) */
  resolve(
    on: Manifest[],
    row: Row,
    name: string,
    given: Record<string, unknown>,
  ): Promise<[string, string, Instance, Record<string, unknown>]>;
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
  /** the app of the executor that runs the machine tools of the agent of `row` -- its task's executor window's, else
   * the Local executor's where every agent is given one; null: none (relationships/' serving.ts) */
  executorApp(executors: readonly Manifest[], row: Row): Promise<string | null>;
  /** [app, tool, instance, its own arguments]: the window that runs a machine tool's call (an executor's tool, as its
   * translation calls it) by the agent of `row` (serving.ts's executor rule; a refusal an AppError) */
  machine(
    executors: readonly Manifest[],
    row: Row,
    name: string,
    given: Record<string, unknown>,
  ): Promise<[string, string, Instance, Record<string, unknown>]>;
  /** the group's tasks: {tasks: [{id, name}], tasked: {item: task id}} (tasks.py's `of`) */
  tasks(gatherer: string): { tasks: { id: number; name: string }[]; tasked: Record<string, number> };
  /** platform_ls for `actor` (its id): what is in one place of the list, as text an agent reads -- a refusal an Error
   * of the list's words (a ValueError's, or the agent layer's) */
  treeText(actor: string, where: string): Promise<string>;
}
