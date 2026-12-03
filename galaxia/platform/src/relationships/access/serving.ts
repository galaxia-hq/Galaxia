// Which app window serves an agent's tool call, and which apps' tools an agent is given by name when it starts
// (moved from the tool gateway, tool_gateway/tools.ts, which carries the call): both read off access.ts -- who may use
// which window -- and the "+" rule (placing.ts), and a "group" app's window opened for the agent's group and folder on
// its first use. `on` is every app on (the tool gateway's list: installed, but the page's own and those that give
// agents nothing).
import { INSTANCE_ARG, splitToolName, toolOf, type Manifest } from "@galaxia/protocol";
import type { Instance } from "../../protocols/apps.ts";
import { AppError } from "../../protocols/dispatch.ts";
import { pyStr, sortedStrings, str, truthy } from "../../shared/habits.ts";
import { GROUP, GROUP_WHY, lead } from "./access.ts";

type Row = Record<string, unknown>;

/** What serving reads of the rest of relationships/ (as the tool gateway read it through its parts). */
export interface ServingParts {
  usable(row: Row, app?: string | null): Promise<[Instance, string][]>;
  holders(gatherer: string, app: string): Promise<string[]>;
  shown(instance: Instance): string;
  instancesOf(gatherer: string, app: string): Promise<Instance[]>;
  open(
    app: string,
    gatherer: string,
    folder: string | null,
    args: Record<string, unknown>,
    by: string,
  ): Promise<Instance>;
  reusable(gatherer: string, app: string, folder: string | null): Promise<Instance | null>;
  onTask(m: Manifest): string;
}

export class Serving {
  private p: ServingParts;

  constructor(parts: ServingParts) {
    this.p = parts;
  }

  /** The apps whose tools an agent of `gatherer` (any of `channels`) is given by name: each "group" app, and each
   * "task" app it may use an instance of now. `head`, the gatherer's own agent (`lead`): every one on. */
  async offered(on: Manifest[], gatherer: string, channels: readonly string[] = [], head = false): Promise<Manifest[]> {
    if (head) return on;
    const mine = new Set<string>();
    if (channels.length) {
      const row: Row = { gatherer, session_id: channels[0] ?? "", started_as: channels[1] ?? null };
      for (const [i] of await this.p.usable(row)) mine.add(i.app);
    }
    return on.filter((m) => m.access === GROUP || mine.has(m.name));
  }

  private instanceLine(i: Instance, why: string | null = null): string {
    const where = i.folder ? ` in ${i.folder}` : "";
    return `${this.p.shown(i)}${where}` + (why ? `: ${why}` : "");
  }

  /** [app, tool, instance, the tool's own arguments] of a call by the actor of `row` (relationships/' access, asked
   * now):
   *
   * - the app one installed, the tool one of its;
   * - the instance the one it names (`instance`), if it may use it;
   * - else the one it may use, if one; several: refused, each named;
   * - none: a "group" app's (or, for the coordinator agent, any app's) opened for its group and folder, as the app's
   *   `instances` says; a "task" app's refused, saying which tasks hold one and how one comes to be in its task.
   *
   * A "group" app's instance is every agent's of the group, so for one (but the coordinator agent's) it is the one it
   * may use through its task, if one; else the one for its group and folder (`groupS`) -- never refused for several. */
  async resolve(
    on: Manifest[],
    row: Row,
    name: string,
    given: Record<string, unknown>,
  ): Promise<[string, string, Instance, Record<string, unknown>]> {
    const gatherer = String(row.gatherer);
    const head = lead(row);
    const apps = new Map(on.map((m) => [m.name, m]));
    const split = splitToolName(name, apps.keys());
    if (split === null || toolOf(apps.get(split[0]) as Manifest, split[1]) === null)
      throw new AppError(
        `${name}: no such tool of the apps installed (${sortedStrings(apps.keys()).join(", ") || "none"})`,
        404,
      );
    const [app, tool] = split;
    const m = apps.get(app) as Manifest;
    const args = { ...given };
    const named = args[INSTANCE_ARG];
    delete args[INSTANCE_ARG];
    const mine = await this.p.usable(row, app);
    if (truthy(named)) {
      const inst = mine.find(([i]) => i.id === named)?.[0];
      if (inst === undefined) throw new AppError(await this.notYours(row, m, pyStr(named), mine), 403);
      return [app, tool, inst, args];
    }
    const through = mine.filter(([, w]) => w !== GROUP_WHY).map(([i]) => i);
    if (m.access === GROUP && !head)
      return [app, tool, through.length === 1 ? through[0] : await this.groupS(row, m, mine), args];
    if (mine.length === 1) return [app, tool, mine[0][0], args];
    if (mine.length)
      throw new AppError(
        `${mine.length} of ${m.label} you may use: say which with \`instance\` (` +
          mine.map(([i]) => this.instanceLine(i)).join("; ") +
          ")",
      );
    if (head)
      return [app, tool, await this.p.open(app, gatherer, str(row.cwd) || null, {}, String(row.session_id)), args];
    throw new AppError(await this.noneYours(gatherer, m), 403);
  }

  /** A "group" app's instance for the actor of `row`, which may use none through its task (`resolve`): the one the
   * app's `instances` finds for its group and folder (relationships/' `open`: the group's one, or its folder's or its
   * checkout's), opened if there is none -- and, for an app with any number, the one open at its folder and in no task
   * (`reusable`, as the page's `reuse` finds one), else the group's one if exactly one is open (`mine`: the instances
   * it may use, every one of the group's), before a new one is opened there. */
  private async groupS(row: Row, m: Manifest, mine: [Instance, string][]): Promise<Instance> {
    const gatherer = String(row.gatherer);
    const folder = str(row.cwd) || null;
    if (m.instances === "many") {
      const kept = (await this.p.reusable(gatherer, m.name, folder)) ?? (mine.length === 1 ? mine[0][0] : null);
      if (kept !== null) return kept;
    }
    return this.p.open(m.name, gatherer, folder, {}, String(row.session_id));
  }

  private async noneYours(gatherer: string, m: Manifest): Promise<string> {
    const held = await this.p.holders(gatherer, m.name);
    const joins = this.p.onTask(m) === "join";
    const how = joins
      ? 'One is yours to use once it is in your task: the user puts one in it from the platform ("+" on your ' +
        "row, or dragging it onto your row). "
      : "The user has set it not to be put in an actor's task, so none can be yours unless they change that on " +
        "the platform's Apps page. ";
    return (
      `${m.label}: you may use none of its instances. ` +
      how +
      (held.length ? `Open in your group: ${held.join("; ")}.` : "None is open in your group.")
    );
  }

  private async notYours(row: Row, m: Manifest, named: string, mine: [Instance, string][]): Promise<string> {
    const there = (await this.p.instancesOf(String(row.gatherer), m.name)).find((i) => i.id === named);
    const yours = mine.map(([i, w]) => this.instanceLine(i, w)).join("; ") || "none";
    if (there === undefined) return `${named}: no ${m.label} of your group has that id. Yours: ${yours}.`;
    return (
      `${named}: you may not use ${this.p.shown(there)}: it is not in your task. Yours: ${yours}` +
      ". The user can put it in your task from the platform."
    );
  }
}
