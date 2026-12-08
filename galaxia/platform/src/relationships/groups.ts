// Changes of groups (application_layer/server/folders/groups.py's; since S2 of step 35's untie, apart from the list):
// who shares context with whom is the agent layer's -- AgentAPI's `move`, `merge_groups`, `split_group`, `make_group`
// -- and a group is no place in the list, so none of these files, moves or makes anything there: each actor and app
// window stays where it is filed (tree/filing.ts).
//
//     plan(gatherer, to, items)     what a move would do, for the page to ask first: AgentAPI's `move_plan`
//     move(gatherer, to, items)     it done: AgentAPI's `move` -> {actors, apps, joined, from, to}
//     alone(gatherer, channel)      an actor taken out of every group (AgentAPI's `split_group` of one): on its own
//     make(title)                   a new group, with no actor yet (AgentAPI's `make_group`)
//     mergePlan / merge(gatherer, to)   every actor and app of `gatherer` put in `to` (AgentAPI's `merge_groups`),
//                                   `gatherer` gone; its coordinator agent over the group `to`'s where `to` has none,
//                                   else closed -- a group has one at most
//
// A refusal of the list's is a FolderError, thrown before anything changes; one of the agent layer's is AgentAPI's
// Refused, thrown as it gives it.
import { quoted } from "../shared/text.ts";
import type { Agents, Row } from "./agent_calls.ts";
import { FolderError } from "./errors.ts";
import type { CoordinatorOver } from "./titles.ts";
import { folderName } from "./tree/folders.ts";

export const ALONE = "self:";
const COORDINATOR = "coordinator";

export function isAlone(group: unknown): boolean {
  return String(group || "").startsWith(ALONE);
}

export class Groups {
  private agents: Agents;
  private over: CoordinatorOver;
  constructor(agents: Agents, over: CoordinatorOver) {
    this.agents = agents;
    this.over = over;
  }

  private async check(gatherer: string, to: string): Promise<void> {
    if (to === gatherer) throw new FolderError(`already in ${to}`);
    if (!(await this.agents.groupNames()).includes(to)) throw new FolderError(`no group ${quoted(to)}`);
  }

  async plan(gatherer: string, to: string, items: Iterable<string>): Promise<Row> {
    await this.check(gatherer, to);
    const got = await this.agents.movePlan([...items].map(String).sort(), to, gatherer);
    const rest = Object.fromEntries(Object.entries(got).filter(([k]) => !["actors", "from", "to"].includes(k)));
    return { actors: got.actors, from: got.from, to: got.to, ...rest };
  }

  async move(gatherer: string, to: string, items: Iterable<string>): Promise<Row> {
    await this.check(gatherer, to);
    return this.agents.move([...items].map(String).sort(), to, gatherer);
  }

  async alone(gatherer: string, channel: string): Promise<Row> {
    return this.agents.splitGroup(gatherer, [String(channel || "").trim()], null);
  }

  async make(title: unknown): Promise<Row> {
    return this.agents.makeGroup(folderName(title), true);
  }

  private async merging(gatherer: string, to: string): Promise<void> {
    await this.check(gatherer, to);
    if (isAlone(gatherer) || isAlone(to))
      throw new FolderError("an actor on its own can only join a group by moving into it");
  }

  /** The coordinator agents over group `g` itself (none over a node of their own), by their sessions' ids. */
  private async crewOf(g: string, rows: Row[]): Promise<string[]> {
    const overs = this.over.overs();
    return rows
      .filter((r) => r.role === COORDINATOR && r.gatherer === g && !overs[String(r.session_id)])
      .map((r) => String(r.session_id));
  }

  /** What `merge` would do, nothing done, for the page to ask first: AgentAPI's `merge_plan` -- {from, to, actors,
   * before, apps, ...} -- and what becomes of `gatherer`'s coordinator agent (`crew`: "joins", over `to` now; "closed",
   * `to` has one; none: it has none). */
  async mergePlan(gatherer: string, to: string): Promise<Row> {
    await this.merging(gatherer, to);
    const got = await this.agents.mergePlan(gatherer, to);
    const rest = Object.fromEntries(Object.entries(got).filter(([k]) => !["from", "to"].includes(k)));
    const rows = await this.agents.sessions();
    const mine = await this.crewOf(gatherer, rows);
    const crew = mine.length ? ((await this.crewOf(to, rows)).length ? "closed" : "joins") : null;
    return { from: got.from, to: got.to, ...rest, ...(crew ? { crew } : {}) };
  }

  /** The merge done (module doc) -> {group: `to`, actors, apps, joined, from, crew?}. Nothing in the list moves. */
  async merge(gatherer: string, to: string): Promise<Row> {
    await this.merging(gatherer, to);
    const rows = await this.agents.sessions();
    const mine = await this.crewOf(gatherer, rows);
    const theirs = await this.crewOf(to, rows);
    const merged = await this.agents.mergeGroups(gatherer, to);
    if (mine.length && theirs.length) for (const c of mine) await this.agents.stop(c).catch(() => null);
    return {
      group: merged.group,
      actors: merged.actors,
      apps: merged.apps,
      joined: merged.joined,
      from: gatherer,
      ...(mine.length ? { crew: theirs.length ? "closed" : "joins" } : {}),
    };
  }
}
